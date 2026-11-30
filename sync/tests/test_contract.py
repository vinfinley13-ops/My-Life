"""Vertrag SQL <-> models.py <-> web/src/types/db.ts (SPEC 3.3, 9.1).

Fehlt die TS-Datei (anderer Agent schreibt sie parallel), werden nur die TS-Tests uebersprungen - mit klarer Meldung.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from sync import models
from sync import scoring as S
from sync.tests.sqlschema import SCHEMA_PATH, Column, check_constraints, parse_schema

DB_TS = Path(__file__).resolve().parents[2] / "web" / "src" / "types" / "db.ts"
NEED_TS = pytest.mark.skipif(
    not DB_TS.exists(), reason=f"web/src/types/db.ts fehlt ({DB_TS}) - TS-Vertrag wird erst nach Anlage geprueft")

TABLE_TO_INTERFACE = {
    "settings": "SettingsRow", "daily_metrics": "DailyMetricsRow", "intraday_series": "IntradaySeriesRow",
    "activities": "ActivityRow", "journal_questions": "JournalQuestionRow", "journal_entries": "JournalEntryRow",
    "journal_impacts": "JournalImpactRow", "events": "EventRow", "sync_runs": "SyncRunRow",
    "sync_state": "SyncStateRow", "probe_dumps": "ProbeDumpRow",
}
NO_TS_TABLES = {"raw_payloads"}     # nur Service-Role, nie im Frontend (SPEC 3.3)


# ------------------------------------------------------------------ SQL <-> models.py
@pytest.fixture(scope="module")
def schema() -> dict[str, dict[str, Column]]:
    return parse_schema()


def test_schema_file_exists_and_has_all_tables(schema) -> None:
    assert SCHEMA_PATH.exists()
    assert set(schema) == set(models.TABLE_TYPES)
    assert len(schema) == 12


def test_models_columns_equal_sql_columns(schema) -> None:
    for table, cols in schema.items():
        assert list(models.TABLE_TYPES[table]) == list(cols), f"{table}: Spaltenreihenfolge/-menge weicht von SQL ab"
        assert models.TABLE_COLUMNS[table] == tuple(cols)


def test_models_types_equal_sql_types(schema) -> None:
    for table, cols in schema.items():
        for name, col in cols.items():
            assert models.TABLE_TYPES[table][name] == col.sql_type, f"{table}.{name}"


def test_conflict_keys_are_primary_or_unique_keys(schema) -> None:
    """`on_conflict` von PostgREST braucht einen eindeutigen Index genau auf diesen Spalten."""
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    for table, keys in models.CONFLICT_KEYS.items():
        pk = tuple(c for c, col in schema[table].items() if col.primary_key)
        body = re.search(rf"create table if not exists public\.{table}\s*\((.*?)\n\);", sql, re.S).group(1)
        uniques = [tuple(x.strip() for x in m.split(",")) for m in re.findall(r"unique\s*\(([^)]*)\)", body, re.I)]
        candidates = [tuple(sorted(pk))] + [tuple(sorted(u)) for u in uniques]
        assert tuple(sorted(keys)) in candidates, f"{table}: on_conflict {keys} ist weder PK {pk} noch UNIQUE {uniques}"


def test_schema_is_idempotent_by_construction() -> None:
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    creates = re.findall(r"^create (?:table|index|unique index)\b.*$", sql, re.M | re.I)
    assert creates and all("if not exists" in c.lower() for c in creates), "CREATE ohne IF NOT EXISTS"
    assert "create policy" not in re.sub(r"execute format\([^;]*", "", sql, flags=re.S).lower() or \
        "drop policy if exists" in sql.lower()


def test_rls_enabled_everywhere_and_raw_payloads_has_no_policy() -> None:
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    for table in models.TABLE_TYPES:
        assert re.search(rf"alter table public\.{table}\s+enable row level security", sql), table
    for table in models.FRONTEND_READABLE_TABLES:
        assert f"public.{table}" in sql
    policy_tables = re.findall(r"array\[([^\]]*)\]", sql)
    named = {t for group in policy_tables for t in re.findall(r"'(\w+)'", group)}
    assert "raw_payloads" not in named and "raw_payloads" not in {m for m in re.findall(r"to authenticated[^;]*public\.(\w+)", sql)}
    assert "revoke all on all tables in schema public from anon" in sql


def test_user_input_tables_are_writable_by_owner_only() -> None:
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    for table in models.USER_INPUT_TABLES:
        assert f"'{table}'" in sql and f"public.{table}" in sql
    assert set(models.USER_INPUT_TABLES) == {"settings", "journal_questions", "journal_entries", "events"}


def test_int_columns_are_known_to_models(schema) -> None:
    for table, cols in schema.items():
        for name, col in cols.items():
            if col.sql_type in ("smallint", "integer", "bigint"):
                assert col.sql_type in models.INT_TYPES
            if col.sql_type == "real":
                assert col.sql_type in models.FLOAT_TYPES


# ------------------------------------------------------------------ minimaler TS-Parser
def _strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def _split_top(body: str) -> list[str]:
    """Teilt einen Interface-Rumpf an `;` und Zeilenumbruechen auf Klammer-Tiefe 0."""
    parts, depth, cur = [], 0, []
    for ch in body:
        if ch in "{[(<":
            depth += 1
        elif ch in "}])>":
            depth -= 1
        if ch in ";\n" and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def parse_ts(text: str) -> tuple[dict[str, dict[str, tuple[str, bool]]], dict[str, str]]:
    """-> (interfaces: Name -> {feld: (typ, optional)}, aliases: Name -> typ-Text)."""
    text = _strip_comments(text)
    interfaces: dict[str, dict[str, tuple[str, bool]]] = {}
    for m in re.finditer(r"export interface (\w+)\s*\{", text):
        depth, i = 1, m.end()
        while depth and i < len(text):
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        fields: dict[str, tuple[str, bool]] = {}
        for item in _split_top(text[m.end(): i - 1]):
            fm = re.match(r"^(\w+)(\?)?\s*:\s*(.+)$", item, re.S)
            if fm:
                fields[fm.group(1)] = (" ".join(fm.group(3).split()), bool(fm.group(2)))
        interfaces[m.group(1)] = fields
    aliases: dict[str, str] = {}
    for m in re.finditer(r"export type (\w+)\s*=\s*([^;]*);", text):
        aliases[m.group(1)] = " ".join(m.group(2).split())
    # `export type A = string; export type B = string;` auf einer Zeile wird von obigem Muster erfasst.
    return interfaces, aliases


@pytest.fixture(scope="module")
def ts() -> tuple[dict, dict]:
    if not DB_TS.exists():
        pytest.skip(f"web/src/types/db.ts fehlt ({DB_TS})")
    return parse_ts(DB_TS.read_text(encoding="utf-8"))


def _literals(type_text: str, aliases: dict[str, str]) -> set[str]:
    """Alle String-/Zahl-Literale eines Typausdrucks, Aliase werden aufgeloest."""
    out = set(re.findall(r"'([^']*)'", type_text))
    out |= {n for n in re.findall(r"(?<![\w.'])(\d+)(?![\w.'])", type_text)}
    for name in re.findall(r"\b([A-Z]\w+)\b", type_text):
        if name in aliases and aliases[name] != type_text:
            out |= _literals(aliases[name], aliases)
    return out


def _is_nullable(type_text: str) -> bool:
    """`| null` auf Klammer-Tiefe 0 (`(number | null)[]` ist nicht nullable, nur seine Elemente)."""
    depth, token = 0, ""
    for ch in type_text + "|":
        if ch in "({[<":
            depth += 1
        elif ch in ")}]>":
            depth -= 1
        if ch == "|" and depth == 0:
            if token.strip() == "null":
                return True
            token = ""
        elif depth >= 0:
            token += ch
    return False


def _ts_kind(type_text: str, aliases: dict[str, str]) -> str:
    """Grobe Typklasse: string | number | boolean | array-number | array-other | json."""
    t = re.sub(r"\|\s*null\b", "", type_text).strip()
    t = re.sub(r"^\(\s*(.*?)\s*\)(\[\])$", lambda m: f"({m.group(1)}){m.group(2)}", t)
    if t.endswith("[]"):
        inner = t[:-2].strip().strip("()")
        inner = re.sub(r"\|\s*null\b", "", inner).strip()
        return "array-number" if _ts_kind(inner, aliases) == "number" else "array-other"
    if t in aliases and t not in ("ISODate", "ISODateTime", "TimeOfDay"):
        return _ts_kind(aliases[t], aliases)
    if t in ("string", "ISODate", "ISODateTime", "TimeOfDay"):
        return "string"
    if t == "number":
        return "number"
    if t == "boolean":
        return "boolean"
    parts = [p.strip() for p in t.split("|") if p.strip()]
    if parts and all(re.fullmatch(r"'[^']*'", p) for p in parts):
        return "string"
    if parts and all(re.fullmatch(r"\d+", p) for p in parts):
        return "number"
    return "json"


SQL_TO_TS_KIND = {
    "uuid": "string", "text": "string", "date": "string", "timestamptz": "string", "time": "string",
    "smallint": "number", "integer": "number", "bigint": "number", "real": "number", "boolean": "boolean",
    "integer[]": "array-number", "smallint[]": "array-number", "text[]": "array-other", "jsonb": "json",
}
SQL_TO_TS_ALIAS = {"date": "ISODate", "timestamptz": "ISODateTime", "time": "TimeOfDay"}


# ------------------------------------------------------------------ SQL <-> db.ts
@NEED_TS
def test_ts_parser_sanity(ts) -> None:
    interfaces, aliases = ts
    assert set(TABLE_TO_INTERFACE.values()) <= set(interfaces), set(interfaces)
    assert len(interfaces["DailyMetricsRow"]) >= 50
    assert {"ISODate", "ISODateTime", "TimeOfDay", "DataFlag", "RecoveryZone"} <= set(aliases)


@NEED_TS
def test_every_sql_table_has_ts_interface_except_raw_payloads(schema, ts) -> None:
    interfaces, _ = ts
    assert set(schema) - NO_TS_TABLES == set(TABLE_TO_INTERFACE)
    for table in NO_TS_TABLES:
        assert not any(table.replace("_", "") in name.lower().replace("_", "") for name in interfaces), \
            f"{table} darf kein TS-Interface haben (nur Service-Role)"


@NEED_TS
@pytest.mark.parametrize("table", sorted(TABLE_TO_INTERFACE))
def test_column_names_match(table, schema, ts) -> None:
    interfaces, _ = ts
    ts_cols = set(interfaces[TABLE_TO_INTERFACE[table]])
    sql_cols = set(schema[table])
    assert ts_cols == sql_cols, f"{table}: nur SQL={sorted(sql_cols - ts_cols)} nur TS={sorted(ts_cols - sql_cols)}"
    assert not any(opt for _, opt in interfaces[TABLE_TO_INTERFACE[table]].values()), "optionale TS-Felder (?) sind nicht erlaubt"


@NEED_TS
@pytest.mark.parametrize("table", sorted(TABLE_TO_INTERFACE))
def test_nullability_matches(table, schema, ts) -> None:
    interfaces, _ = ts
    fields = interfaces[TABLE_TO_INTERFACE[table]]
    for name, col in schema[table].items():
        ts_type, _ = fields[name]
        # `unknown` (jsonb ohne Struktur) schliesst null bereits ein.
        if ts_type == "unknown":
            continue
        assert _is_nullable(ts_type) == (not col.not_null), \
            f"{table}.{name}: SQL {'NOT NULL' if col.not_null else 'nullable'} <-> TS `{ts_type}`"


@NEED_TS
@pytest.mark.parametrize("table", sorted(TABLE_TO_INTERFACE))
def test_types_are_compatible(table, schema, ts) -> None:
    interfaces, aliases = ts
    fields = interfaces[TABLE_TO_INTERFACE[table]]
    for name, col in schema[table].items():
        ts_type, _ = fields[name]
        kind = _ts_kind(ts_type, aliases)
        want = SQL_TO_TS_KIND[col.sql_type]
        if want == "json":
            continue                      # jsonb: beliebige Struktur; Felder werden unten einzeln geprueft
        assert kind == want, f"{table}.{name}: SQL {col.sql_type} erwartet TS-{want}, gefunden `{ts_type}` ({kind})"
        alias = SQL_TO_TS_ALIAS.get(col.sql_type)
        bare = re.sub(r"\|\s*null\b", "", ts_type).strip()
        if alias and bare in ("string", "ISODate", "ISODateTime", "TimeOfDay"):
            assert bare == alias, f"{table}.{name}: {col.sql_type} sollte `{alias}` heissen, nicht `{bare}`"


@NEED_TS
def test_check_constraints_match_ts_unions(ts) -> None:
    interfaces, aliases = ts
    checked = 0
    for (table, col), values in check_constraints().items():
        ts_type, _ = interfaces[TABLE_TO_INTERFACE[table]][col]
        assert _literals(ts_type, aliases) == set(values), \
            f"{table}.{col}: CHECK {values} <-> TS `{ts_type}` -> {sorted(_literals(ts_type, aliases))}"
        checked += 1
    assert checked >= 10


@NEED_TS
def test_data_flag_union_equals_python_flags(ts) -> None:
    _, aliases = ts
    ts_flags = set(re.findall(r"'([a-z_]+)'", aliases["DataFlag"]))
    assert ts_flags == set(S.ALL_FLAGS)
    assert len(ts_flags) == 11


@NEED_TS
def test_daily_metrics_flag_array_uses_dataflag(ts) -> None:
    interfaces, _ = ts
    assert interfaces["DailyMetricsRow"]["data_flags"][0].replace(" ", "") == "DataFlag[]"


@NEED_TS
def test_health_flag_shape_matches_scoring(ts) -> None:
    interfaces, aliases = ts
    hf = interfaces["HealthFlag"]
    sample = S.health_metric("resting_hr", 58, [48.0, 52.0] * 7)
    assert set(hf) == set(sample), f"HealthFlag-Felder {sorted(hf)} <-> scoring {sorted(sample)}"
    assert _literals(hf["metric"][0], aliases) == set(S.HEALTH_METRICS)
    assert _literals(hf["status"][0], aliases) == {"ok", "warn", "alert", "insufficient"}


@NEED_TS
def test_baseline_shape_matches_scoring(ts) -> None:
    interfaces, _ = ts
    days = {}
    today = date(2026, 11, 20)
    for k in range(10, -1, -1):
        d = today - timedelta(days=k)
        days[d] = S.DayData(d, {"resting_hr": 51 + k % 3, "hrv_ms": 60.0 + k, "respiration_rate": 14.0 + (k % 2) * 0.5})
    out = S.score_days(days, [today], S.SettingsRecord(), today=today + timedelta(days=2))[today]
    baseline = out.columns["baseline"]
    assert baseline is not None
    assert set(baseline) == set(interfaces["Baseline"]), f"{sorted(baseline)} <-> {sorted(interfaces['Baseline'])}"


@NEED_TS
def test_scorer_output_columns_are_a_subset_of_daily_metrics(ts) -> None:
    interfaces, _ = ts
    d = date(2026, 11, 20)
    days = {d - timedelta(days=k): S.DayData(d - timedelta(days=k), {"resting_hr": 52, "hrv_ms": 70.0}) for k in range(8)}
    out = S.score_days(days, [d], S.SettingsRecord(), today=d + timedelta(days=2))[d]
    assert set(out.columns) <= set(interfaces["DailyMetricsRow"]), set(out.columns) - set(interfaces["DailyMetricsRow"])
    assert set(out.columns) <= set(models.DAILY_METRICS_COLUMNS)


@NEED_TS
def test_json_columns_have_structured_ts_types(ts) -> None:
    interfaces, _ = ts
    assert interfaces["SyncRunRow"]["endpoints_failed"][0] == "Record<string, string>"
    assert interfaces["SyncStateRow"]["disabled_endpoints"][0] == "Record<string, string>"
    assert "endpoint: string" in interfaces["SyncRunRow"]["parse_warnings"][0]
    assert "zone_seconds" in interfaces["DailyMetricsRow"] and "number[]" in interfaces["DailyMetricsRow"]["zone_seconds"][0]


def test_missing_ts_file_skips_with_clear_message() -> None:
    """Dokumentiert das Skip-Verhalten: die TS-Tests tragen eine erklaerende Meldung."""
    marker = NEED_TS.mark
    assert "db.ts" in marker.kwargs["reason"]


# ------------------------------------------------------------------ Mutationstests: der Vertragstest kann fehlschlagen
@NEED_TS
def test_contract_detects_renamed_column(schema) -> None:
    text = DB_TS.read_text(encoding="utf-8").replace("resting_hr: number | null;", "resting_heart: number | null;", 1)
    interfaces, _ = parse_ts(text)
    assert set(interfaces["DailyMetricsRow"]) != set(schema["daily_metrics"])


@NEED_TS
def test_contract_detects_lost_nullability(schema) -> None:
    text = DB_TS.read_text(encoding="utf-8").replace("age: number | null;", "age: number;", 1)
    interfaces, _ = parse_ts(text)
    ts_type = interfaces["SettingsRow"]["age"][0]
    assert _is_nullable(ts_type) != (not schema["settings"]["age"].not_null)


@NEED_TS
def test_contract_detects_changed_enum() -> None:
    text = DB_TS.read_text(encoding="utf-8").replace("'red' | 'yellow' | 'green'", "'red' | 'green'", 1)
    interfaces, aliases = parse_ts(text)
    values = check_constraints()[("daily_metrics", "recovery_zone")]
    assert _literals(interfaces["DailyMetricsRow"]["recovery_zone"][0], aliases) != set(values)


def test_nullable_helper_only_looks_at_top_level() -> None:
    assert _is_nullable("number | null")
    assert not _is_nullable("(number | null)[]")
    assert _is_nullable("(number | null)[] | null")
    assert not _is_nullable("Record<string, string>")
