"""Minimaler PostgREST-Client mit `requests` (SPEC 2.4). Kein supabase-py.

Header: immer `apikey: <Service-Key>`; `Authorization: Bearer <Service-Key>` nur bei Legacy-JWT-Keys (`eyJ...`).
Fehler: `SupabaseError` enthaelt nur Statuscode, Fehlercode und den Meldungsanfang vor dem ersten
Doppelpunkt - nie Zeilenwerte (PostgreSQL schreibt Werte in `details` und hinter den Doppelpunkt).
"""

from __future__ import annotations

import json
import logging
import math
import time as _time
from datetime import date, datetime, time, timezone
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence

import requests

from . import models
from .config import redact, register_secret

_LOGGER = logging.getLogger("sync.supa")
UTC = timezone.utc


Filters = "Mapping[str, str] | Sequence[tuple[str, str]] | None"


def _filter_pairs(filters: Any) -> list[tuple[str, Any]]:
    """PostgREST-Filter als Paare (erlaubt dieselbe Spalte mehrfach, z. B. date=gte.X und date=lte.Y)."""
    if not filters:
        return []
    return list(filters.items()) if isinstance(filters, Mapping) else list(filters)


def date_between(lo: date | None, hi: date | None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    if lo is not None:
        out.append(("date", f"gte.{lo.isoformat()}"))
    if hi is not None:
        out.append(("date", f"lte.{hi.isoformat()}"))
    return out


class SupabaseError(Exception):
    """Fehler bei einer Supabase-Anfrage (bereinigt, ohne Werte)."""

    public_message = True

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


# --------------------------------------------------------------------------------------
# (De-)Serialisierung
# --------------------------------------------------------------------------------------
def _rhu(x: float) -> int:
    return int(math.floor(x + 0.5))


def iso_utc(ts: datetime) -> str:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    ts = ts.astimezone(UTC)
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ") if ts.microsecond == 0 else ts.isoformat().replace("+00:00", "Z")


def json_safe(obj: Any) -> Any:
    """Rekursiv JSON-tauglich: NaN/inf -> None, date/datetime/time -> String, Tupel -> Liste."""
    if obj is None or isinstance(obj, (bool, str)):
        return obj
    if isinstance(obj, int):
        return obj
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, datetime):
        return iso_utc(obj)
    if isinstance(obj, date):
        return obj.isoformat()
    if isinstance(obj, time):
        return obj.strftime("%H:%M:%S")
    if isinstance(obj, Mapping):
        return {str(k): json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [json_safe(v) for v in obj]
    return str(obj)


def encode_value(sql_type: str, value: Any) -> Any:
    """Python-Wert -> JSON-Wert passend zum SQL-Typ (PostgREST lehnt z. B. `52.0` fuer smallint ab)."""
    if value is None:
        return None
    if sql_type in models.INT_TYPES:
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return _rhu(value) if math.isfinite(value) else None
        return None
    if sql_type in models.FLOAT_TYPES:
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
            return float(value)
        return None
    if sql_type in models.INT_ARRAY_TYPES:
        return [None if v is None else encode_value("integer", v) for v in value]
    if sql_type == "text[]":
        return [str(v) for v in value]
    if sql_type == "timestamptz":
        return iso_utc(value) if isinstance(value, datetime) else value
    if sql_type == "date":
        if isinstance(value, datetime):
            return value.date().isoformat()
        return value.isoformat() if isinstance(value, date) else value
    if sql_type == "time":
        return value.strftime("%H:%M:%S") if isinstance(value, time) else value
    if sql_type == "jsonb":
        return json_safe(value)
    if sql_type == "boolean":
        return bool(value)
    return value if isinstance(value, str) else str(value)


def decode_value(sql_type: str, value: Any) -> Any:
    """JSON-Wert aus PostgREST -> native Python-Typen."""
    if value is None:
        return None
    if sql_type == "timestamptz" and isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    if sql_type == "date" and isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    if sql_type == "time" and isinstance(value, str):
        try:
            return time.fromisoformat(value)
        except ValueError:
            return None
    return value


def encode_row(table: str, row: Mapping[str, Any]) -> dict[str, Any]:
    types = models.TABLE_TYPES[table]
    unknown = [k for k in row if k not in types]
    if unknown:
        raise ValueError(f"Unbekannte Spalten fuer {table}: {', '.join(sorted(unknown))}")
    return {k: encode_value(types[k], v) for k, v in row.items()}


def decode_row(table: str, row: Mapping[str, Any]) -> dict[str, Any]:
    types = models.TABLE_TYPES[table]
    return {k: decode_value(types.get(k, ""), v) for k, v in row.items()}


def uniform_rows(table: str, rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Alle Zeilen eines Batches bekommen dieselbe Schluesselmenge; Fehlendes wird explizit `null`."""
    enc = [encode_row(table, r) for r in rows]
    keys: list[str] = []
    for r in enc:
        for k in r:
            if k not in keys:
                keys.append(k)
    return [{k: r.get(k) for k in keys} for r in enc]


# --------------------------------------------------------------------------------------
# Client
# --------------------------------------------------------------------------------------
def _sanitize_error(resp: requests.Response) -> str:
    """HTTP-Status + PostgREST-Fehlercode + Meldungsanfang (vor dem ersten ':'), nie `details`."""
    msg = f"HTTP {resp.status_code}"
    try:
        body = resp.json()
    except ValueError:
        return msg
    if isinstance(body, dict):
        code = body.get("code")
        message = body.get("message")
        if isinstance(code, str) and code:
            msg += f" [{code[:12]}]"
        if isinstance(message, str) and message:
            msg += ": " + redact(message.split(":", 1)[0])[:160]
    return msg


class SupaClient:
    def __init__(
        self,
        url: str,
        service_key: str,
        owner_id: str,
        *,
        session: Any = None,
        sleep: Callable[[float], None] = _time.sleep,
        retry_delays: Sequence[float] = (2.0, 5.0),
        timeout: float = 60.0,
    ) -> None:
        self.base = url.rstrip("/")
        self.owner = owner_id
        self._session = session if session is not None else requests.Session()
        self._sleep = sleep
        self._delays = tuple(retry_delays)
        self._timeout = timeout
        self._headers = {"apikey": service_key}
        if service_key.startswith("eyJ"):
            self._headers["Authorization"] = f"Bearer {service_key}"
        register_secret(service_key)
        register_secret(owner_id)
        self.requests_made = 0

    # ---- Grundoperation -------------------------------------------------------------
    def request(
        self, method: str, path: str, *, params: Mapping[str, Any] | Sequence[tuple[str, Any]] | None = None,
        body: Any = None, prefer: str | None = None, extra_headers: Mapping[str, str] | None = None,
        ok_statuses: Iterable[int] = (),
    ) -> requests.Response:
        url = f"{self.base}{path}"
        headers = dict(self._headers)
        if body is not None:
            headers["Content-Type"] = "application/json"
        if prefer:
            headers["Prefer"] = prefer
        if extra_headers:
            headers.update(extra_headers)
        param_list = list(params.items()) if isinstance(params, Mapping) else list(params or [])
        attempts = len(self._delays) + 1
        last = "unbekannt"
        for attempt in range(attempts):
            retryable = False
            try:
                resp = self._session.request(
                    method, url, headers=headers, params=param_list,
                    data=None if body is None else json.dumps(body, allow_nan=False, separators=(",", ":")),
                    timeout=self._timeout,
                )
                self.requests_made += 1
            except requests.RequestException as exc:
                last = f"Netzwerkfehler ({type(exc).__name__})"
                retryable = True
                resp = None
            if resp is not None:
                if resp.status_code < 400 or resp.status_code in tuple(ok_statuses):
                    return resp
                last = _sanitize_error(resp)
                retryable = resp.status_code >= 500 or resp.status_code == 429
                if not retryable:
                    raise SupabaseError(f"Supabase {method} {self._table_of(path)}: {last}",
                                        status=resp.status_code)
            if not retryable or attempt >= len(self._delays):
                break
            _LOGGER.warning("Supabase %s %s: %s - Wiederholung in %.0f s", method, self._table_of(path),
                            last, self._delays[attempt])
            self._sleep(self._delays[attempt])
        raise SupabaseError(f"Supabase {method} {self._table_of(path)}: {last}",
                            status=None)

    @staticmethod
    def _table_of(path: str) -> str:
        bare = path.split("?", 1)[0]
        if bare.startswith("/auth/"):
            return "auth.users"          # die Nutzer-ID (OWNER_USER_ID ist ein Secret) gehoert nicht in Meldungen
        return bare.rsplit("/", 1)[-1]

    # ---- Lesen ----------------------------------------------------------------------
    def select(
        self, table: str, *, columns: str = "*", filters: Filters = None,
        order: str | None = None, limit: int | None = None, offset: int | None = None,
    ) -> list[dict[str, Any]]:
        params: list[tuple[str, Any]] = [("select", columns)]
        params.extend(_filter_pairs(filters))
        if order:
            params.append(("order", order))
        if limit is not None:
            params.append(("limit", limit))
        if offset:
            params.append(("offset", offset))
        resp = self.request("GET", f"/rest/v1/{table}", params=params)
        data = resp.json()
        if not isinstance(data, list):
            raise SupabaseError(f"Supabase GET {table}: unerwartete Antwortform")
        return data

    def iter_select(
        self, table: str, *, columns: str = "*", filters: Filters = None,
        order: str | None = None, page: int = 1000,
    ) -> Iterator[list[dict[str, Any]]]:
        """Blaettert (limit/offset), da PostgREST standardmaessig nur 1000 Zeilen liefert."""
        offset = 0
        while True:
            rows = self.select(table, columns=columns, filters=filters, order=order, limit=page, offset=offset)
            if rows:
                yield rows
            if len(rows) < page:
                return
            offset += page

    def select_all(
        self, table: str, *, columns: str = "*", filters: Filters = None,
        order: str | None = None, page: int = 1000,
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for rows in self.iter_select(table, columns=columns, filters=filters, order=order, page=page):
            out.extend(rows)
        return out

    # ---- Schreiben ------------------------------------------------------------------
    def upsert(
        self, table: str, rows: Sequence[Mapping[str, Any]], *, on_conflict: Sequence[str] | None = None,
        ignore_duplicates: bool = False, batch: int = 500,
    ) -> int:
        """Idempotenter Upsert (merge-duplicates bzw. ignore-duplicates), Batches mit gleichen Schluesseln."""
        if not rows:
            return 0
        conflict = tuple(on_conflict or models.CONFLICT_KEYS[table])
        prefer = ("resolution=ignore-duplicates" if ignore_duplicates else "resolution=merge-duplicates") \
            + ",return=minimal"
        total = 0
        for i in range(0, len(rows), batch):
            chunk = uniform_rows(table, rows[i:i + batch])
            self.request("POST", f"/rest/v1/{table}", params={"on_conflict": ",".join(conflict)},
                         body=chunk, prefer=prefer)
            total += len(chunk)
        return total

    def insert(self, table: str, row: Mapping[str, Any], *, returning: bool = True) -> dict[str, Any] | None:
        resp = self.request(
            "POST", f"/rest/v1/{table}", body=[encode_row(table, row)],
            prefer="return=representation" if returning else "return=minimal")
        if not returning:
            return None
        data = resp.json()
        return data[0] if isinstance(data, list) and data else None

    def patch(self, table: str, filters: Filters, values: Mapping[str, Any]) -> None:
        self.request("PATCH", f"/rest/v1/{table}", params=_filter_pairs(filters),
                     body=encode_row(table, values), prefer="return=minimal")

    def delete(self, table: str, filters: Filters) -> None:
        pairs = _filter_pairs(filters)
        if not pairs:
            raise ValueError("DELETE ohne Filter ist nicht erlaubt")
        self.request("DELETE", f"/rest/v1/{table}", params=pairs, prefer="return=minimal")

    # ---- Sonstiges ------------------------------------------------------------------
    def table_exists(self, table: str) -> tuple[bool, str]:
        """GET ?select=*&limit=0 -> (ok, Kurzgrund)."""
        try:
            self.request("GET", f"/rest/v1/{table}", params={"select": "*", "limit": 0})
            return True, "ok"
        except SupabaseError as exc:
            return False, str(exc)

    def auth_user_exists(self, user_id: str) -> tuple[bool, str]:
        try:
            self.request("GET", f"/auth/v1/admin/users/{user_id}")
            return True, "ok"
        except SupabaseError as exc:
            return False, str(exc)

    # ---- Ersteinrichtung (SPEC 3.2) ---------------------------------------------------
    def ensure_owner_rows(self) -> None:
        """Legt settings, sync_state und die Standardfragen an, falls fehlend (ignore-duplicates)."""
        self.upsert("settings", [{"user_id": self.owner}], on_conflict=("user_id",), ignore_duplicates=True)
        self.upsert("sync_state", [{"user_id": self.owner}], on_conflict=("user_id",), ignore_duplicates=True)
        questions = [
            {"user_id": self.owner, "key": key, "text": text, "sort": i}
            for i, (key, text) in enumerate(models.DEFAULT_JOURNAL_QUESTIONS)
        ]
        self.upsert("journal_questions", questions, on_conflict=("user_id", "key"), ignore_duplicates=True)
