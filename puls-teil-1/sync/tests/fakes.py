"""Test-Doubles ohne Netz: Garmin-Session (Muster `StubSession` des Garmin-Clients) und ein
kleiner PostgREST-Emulator, der Schema-Regeln aus supabase/schema.sql durchsetzt
(NOT NULL, Typen, CHECK-Aufzaehlungen, einheitliche Schluessel je Batch)."""

from __future__ import annotations

import base64
import json
import re
import uuid
from collections import defaultdict
from typing import Any

import requests

from sync.tests.sqlschema import check_constraints, parse_schema

GARMIN_BASE = "https://personal.connectapi.garmin.com"
SUPA_URL = "https://abcdefgh.supabase.co"
OWNER = "11111111-2222-3333-4444-555555555555"
GARMIN_KEY = "garmin-secret-api-key-0123456789abcdef"
SERVICE_KEY = "sb_secret_TESTSERVICEKEY1234567890"
LEGACY_SERVICE_KEY = "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.c2lnbmF0dXJlLXRlc3Q"


def make_jwt(exp: float, extra: dict | None = None) -> str:
    def enc(obj: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")
    return f"{enc({'alg': 'none'})}.{enc({'exp': exp, **(extra or {})})}.c2ln"


def make_response(payload: Any = None, *, status: int = 200, text: str | None = None) -> requests.Response:
    r = requests.Response()
    r.status_code = status
    r.headers["Content-Type"] = "application/json"
    if text is not None:
        body = text
    elif payload is None:
        body = ""
    else:
        body = json.dumps(payload)
    r._content = body.encode("utf-8")
    r.encoding = "utf-8"
    return r


class Resp:
    """Antwort mit Statuscode und Text (Fehlerfaelle)."""

    def __init__(self, status: int, text: str = "") -> None:
        self.status, self.text = status, text


class FakeGarmin:
    """Ersetzt `requests.Session` fuer Authenticator und Client."""

    def __init__(self, *, now: float = 1_800_000_000.0, token_status: int = 200, token_text: str | None = None,
                 token_ttl: float = 24 * 3600) -> None:
        self.routes: dict[str, Any] = {}
        self.calls: list[tuple[str, str, dict]] = []     # (Methode, Pfad, Query)
        self.headers_seen: list[dict] = []
        self.token_calls = 0
        self.token_status = token_status
        self.token_text = token_text
        self.now = now
        self.token_ttl = token_ttl
        self.closed = False
        self.valid_tokens: set[str] | None = None        # None = alle gueltig
        self.issued: list[str] = []

    def route(self, path: str, handler: Any) -> None:
        self.routes[path] = handler

    def _find(self, path: str) -> Any:
        if path in self.routes:
            return self.routes[path]
        best = None
        for key in self.routes:
            if key.endswith("/*") and path.startswith(key[:-1]) and (best is None or len(key) > len(best)):
                best = key
        return self.routes[best] if best else None

    def post(self, url: str, **kwargs: Any) -> requests.Response:
        self.token_calls += 1
        self.calls.append(("POST", url.replace(GARMIN_BASE, ""), {}))
        if self.token_status != 200:
            return make_response(status=self.token_status, text=self.token_text or "denied")
        token = make_jwt(self.now + self.token_ttl, {"jti": f"t{self.token_calls}"})
        self.issued.append(token)
        return make_response(status=200, text=self.token_text or token)

    def get(self, url: str, headers: dict | None = None, params: dict | None = None, **kwargs: Any) -> requests.Response:
        path = url.replace(GARMIN_BASE, "")
        self.calls.append(("GET", path, dict(params or {})))
        self.headers_seen.append(dict(headers or {}))
        auth = (headers or {}).get("Authorization", "")
        if self.valid_tokens is not None and auth.replace("Bearer ", "") not in self.valid_tokens:
            return make_response(status=401, text="expired")
        handler = self._find(path)
        if handler is None:
            return make_response(status=404, text="not found")
        value = handler(path, dict(params or {})) if callable(handler) else handler
        if isinstance(value, BaseException):
            raise value
        if isinstance(value, Resp):
            return make_response(status=value.status, text=value.text)
        return make_response(value)

    def close(self) -> None:
        self.closed = True

    # Hilfen fuer Assertions
    def paths(self) -> list[str]:
        return [p for m, p, _ in self.calls if m == "GET"]

    def count(self, prefix: str) -> int:
        return sum(1 for p in self.paths() if p.startswith(prefix))


# --------------------------------------------------------------------------------------
# PostgREST-Emulator
# --------------------------------------------------------------------------------------
_SCHEMA = parse_schema()
_CHECKS = check_constraints()
_RANGES = {("daily_metrics", "recovery"): (1, 99), ("daily_metrics", "strain"): (0, 21),
           ("daily_metrics", "stress_score"): (0, 3)}
_DEFAULTS: dict[str, dict[str, Any]] = {
    "settings": {"sex": "male", "base_sleep_need_min": 480, "wake_time_weekday": "06:30:00",
                 "wake_time_weekend": "08:30:00", "sleep_goal_pct": 100, "baseline_window_days": 14,
                 "timezone": "Europe/Berlin", "updated_at": "2026-01-01T00:00:00Z"},
    "sync_state": {"backfill_complete": False, "disabled_endpoints": {}},
    "journal_questions": {"active": True, "sort": 0, "created_at": "2026-01-01T00:00:00Z"},
    "daily_metrics": {"data_flags": []},
    "activities": {"raw_updated_at": "2026-01-01T00:00:00Z"},
    "sync_runs": {"started_at": "2026-01-01T00:00:00Z", "days_fetched": 0, "days_scored": 0,
                  "garmin_requests": 0, "endpoints_failed": {}, "parse_warnings": []},
    "raw_payloads": {"fetched_at": "2026-01-01T00:00:00Z"},
    "probe_dumps": {"created_at": "2026-01-01T00:00:00Z"},
    "journal_impacts": {"computed_at": "2026-01-01T00:00:00Z"},
}
_PK_CONFLICT = {t: [c for c, col in cols.items() if col.primary_key] for t, cols in _SCHEMA.items()}
_INT_TYPES = {"smallint", "integer", "bigint"}


def _cmp_key(v: Any) -> Any:
    return (1, "") if v is None else (0, v)


class PgError(Exception):
    def __init__(self, status: int, code: str, message: str, details: str = "") -> None:
        self.status, self.code, self.message, self.details = status, code, message, details


class FakePostgrest:
    """In-Memory-PostgREST. `tables[name]` = Liste von Zeilen (JSON-Werte wie gesendet)."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.calls: list[tuple[str, str, list, Any]] = []   # (Methode, Pfad, params, body)
        self.faults: list[dict[str, Any]] = []              # {"match": fn, "status": int, "times": n, "body": ..}
        self.users: set[str] = {OWNER}
        self._identity: dict[str, int] = defaultdict(int)
        self.headers_seen: list[dict] = []

    # ---- Hilfen fuer Tests
    def fail(self, method: str, table: str, status: int, *, times: int = 1, body: Any = None) -> None:
        self.faults.append({"method": method, "table": table, "status": status, "times": times,
                            "body": body if body is not None else {}})

    def rows(self, table: str) -> list[dict[str, Any]]:
        return self.tables[table]

    def posts(self, table: str) -> list[Any]:
        return [b for m, p, _, b in self.calls if m == "POST" and p.endswith(f"/rest/v1/{table}")]

    # ---- requests.Session-Schnittstelle
    def request(self, method: str, url: str, headers: dict | None = None, params: Any = None,
                data: str | None = None, timeout: Any = None, **kw: Any) -> requests.Response:
        path = url.replace(SUPA_URL, "")
        plist = list(params.items()) if isinstance(params, dict) else list(params or [])
        body = json.loads(data) if data else None
        self.calls.append((method, path, plist, body))
        self.headers_seen.append(dict(headers or {}))
        table = path.rsplit("/", 1)[-1]
        for f in self.faults:
            if f["times"] > 0 and f["method"] == method and f["table"] == table:
                f["times"] -= 1
                return make_response(f["body"], status=f["status"])
        try:
            if path.startswith("/auth/v1/admin/users/"):
                uid = path.rsplit("/", 1)[-1]
                return make_response({"id": uid}) if uid in self.users else make_response(
                    {"msg": "User not found"}, status=404)
            if not path.startswith("/rest/v1/"):
                raise PgError(404, "PGRST125", "Invalid path")
            if table not in _SCHEMA:
                raise PgError(404, "42P01", f'relation "public.{table}" does not exist')
            if method == "GET":
                return make_response(self._select(table, plist))
            if method == "POST":
                return self._post(table, plist, body, headers or {})
            if method == "PATCH":
                return self._patch(table, plist, body)
            if method == "DELETE":
                return self._delete(table, plist)
            raise PgError(405, "PGRST117", "method")
        except PgError as e:
            return make_response({"code": e.code, "message": e.message, "details": e.details}, status=e.status)

    # ---- Filter
    @staticmethod
    def _match(row: dict[str, Any], col: str, expr: str) -> bool:
        op, _, val = expr.partition(".")
        cur = row.get(col)
        if op == "eq":
            return (str(cur).lower() if isinstance(cur, bool) else str(cur)) == val
        if op == "neq":
            return str(cur) != val
        if op == "in":
            items = [x.strip('"') for x in val.strip("()").split(",")]
            return str(cur) in items
        if cur is None:
            return False
        a: Any = cur
        b: Any = val
        if not isinstance(cur, str):
            try:
                b = float(val)
            except ValueError:
                return False
        else:
            a = cur
        return {"gte": a >= b, "lte": a <= b, "gt": a > b, "lt": a < b}.get(op, False)

    def _filtered(self, table: str, plist: list) -> list[dict[str, Any]]:
        reserved = {"select", "order", "limit", "offset", "on_conflict"}
        rows = list(self.tables[table])
        for k, v in plist:
            if k in reserved:
                continue
            if k not in _SCHEMA[table]:
                raise PgError(400, "42703", f"column {table}.{k} does not exist")
            rows = [r for r in rows if self._match(r, k, str(v))]
        return rows

    def _select(self, table: str, plist: list) -> list[dict[str, Any]]:
        rows = self._filtered(table, plist)
        q = {k: v for k, v in plist if k in ("select", "order", "limit", "offset")}
        if "order" in q:
            for spec in reversed(q["order"].split(",")):
                col, _, direction = spec.partition(".")
                rows.sort(key=lambda r, c=col: _cmp_key(r.get(c)), reverse=(direction == "desc"))
        offset = int(q.get("offset", 0))
        rows = rows[offset:]
        if "limit" in q:
            rows = rows[: int(q["limit"])]
        sel = q.get("select", "*")
        if sel != "*":
            cols = [c.strip() for c in sel.split(",")]
            for c in cols:
                if c not in _SCHEMA[table]:
                    raise PgError(400, "42703", f"column {table}.{c} does not exist")
            rows = [{c: r.get(c) for c in cols} for r in rows]
        return json.loads(json.dumps(rows))

    # ---- Validierung
    def _validate(self, table: str, row: dict[str, Any], *, complete: bool) -> None:
        cols = _SCHEMA[table]
        for k, v in row.items():
            if k not in cols:
                raise PgError(400, "PGRST204", f"Could not find the '{k}' column of '{table}' in the schema cache")
            col = cols[k]
            if v is None:
                if col.not_null:
                    raise PgError(400, "23502", f'null value in column "{k}" of relation "{table}" violates '
                                  "not-null constraint", f"Failing row contains ({k}=null)")
                continue
            t = col.sql_type
            if t in _INT_TYPES and (isinstance(v, bool) or not isinstance(v, int)):
                raise PgError(400, "22P02", f"invalid input syntax for type {t}: \"{v}\"")
            if t == "real" and (isinstance(v, bool) or not isinstance(v, (int, float))):
                raise PgError(400, "22P02", f"invalid input syntax for type real: \"{v}\"")
            if t == "boolean" and not isinstance(v, bool):
                raise PgError(400, "22P02", "invalid input syntax for type boolean")
            if t in ("text", "date", "time", "timestamptz", "uuid") and not isinstance(v, str):
                raise PgError(400, "22P02", f"invalid input syntax for type {t}")
            if t == "date" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                raise PgError(400, "22007", "invalid input syntax for type date")
            if t == "time" and not re.fullmatch(r"\d{2}:\d{2}(:\d{2})?", v):
                raise PgError(400, "22007", "invalid input syntax for type time")
            if t == "timestamptz" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})", v):
                raise PgError(400, "22007", "invalid input syntax for type timestamp with time zone")
            if (table, k) in _CHECKS and str(v) not in _CHECKS[(table, k)]:
                raise PgError(400, "23514", f'new row for relation "{table}" violates check constraint "{table}_{k}_check"',
                              f"Failing row contains ({v})")
            if (table, k) in _RANGES and not (_RANGES[(table, k)][0] <= v <= _RANGES[(table, k)][1]):
                raise PgError(400, "23514", f'new row for relation "{table}" violates check constraint "{table}_{k}_check"',
                              f"Failing row contains ({v})")
        # Array-Spalten (der Parser liefert sql_type ohne []): Listen pruefen
        for k, v in row.items():
            col = cols.get(k)
            if col is not None and v is not None and isinstance(v, list) and col.sql_type in ("integer[]", "smallint[]"):
                if any(x is not None and (isinstance(x, bool) or not isinstance(x, int)) for x in v):
                    raise PgError(400, "22P02", f"invalid input syntax for type integer in array {k}")
        if complete:
            for k, col in cols.items():
                if col.not_null and not col.has_default and k not in row:
                    raise PgError(400, "23502", f'null value in column "{k}" violates not-null constraint')

    def _apply_defaults(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        out = dict(_DEFAULTS.get(table, {}))
        out.update(row)
        if table == "journal_questions":
            out.setdefault("id", str(uuid.uuid4()))
        if table in ("sync_runs", "probe_dumps") and "id" not in out:
            self._identity[table] += 1
            out["id"] = self._identity[table]
        return out

    def _post(self, table: str, plist: list, body: Any, headers: dict) -> requests.Response:
        if not isinstance(body, list) or not body:
            raise PgError(400, "PGRST102", "Empty or invalid json")
        keys = {frozenset(r) for r in body}
        if len(keys) != 1:
            raise PgError(400, "PGRST102", "All object keys must match")
        prefer = headers.get("Prefer", "")
        conflict = dict(plist).get("on_conflict")
        ignore = "ignore-duplicates" in prefer
        merge = "merge-duplicates" in prefer
        out_rows: list[dict[str, Any]] = []
        for row in body:
            self._validate(table, row, complete=False)
            ckeys = conflict.split(",") if conflict else _PK_CONFLICT.get(table, [])
            existing = None
            if (merge or ignore) and conflict:
                for r in self.tables[table]:
                    if all(r.get(k) == row.get(k) for k in ckeys):
                        existing = r
                        break
            if existing is not None:
                if ignore:
                    continue
                existing.update(row)
                out_rows.append(existing)
                continue
            new = self._apply_defaults(table, row)
            self._validate(table, new, complete=True)
            self.tables[table].append(json.loads(json.dumps(new)))
            out_rows.append(new)
        if "return=representation" in prefer:
            return make_response(json.loads(json.dumps(out_rows)), status=201)
        return make_response(status=201, text="")

    def _patch(self, table: str, plist: list, body: Any) -> requests.Response:
        self._validate(table, body, complete=False)
        for r in self._filtered(table, plist):
            r.update(body)
        return make_response(status=204, text="")

    def _delete(self, table: str, plist: list) -> requests.Response:
        if not [p for p in plist if p[0] not in ("select",)]:
            raise PgError(400, "21000", "DELETE requires a WHERE clause")
        victims = self._filtered(table, plist)
        self.tables[table] = [r for r in self.tables[table] if not any(r is v for v in victims)]
        return make_response(status=204, text="")
