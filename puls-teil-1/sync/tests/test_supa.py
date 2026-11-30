"""Supabase-Client (SPEC 2.4, 4.6): Header, Typ-Kodierung, Upsert, Wiederholung, bereinigte Fehler."""

from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

import pytest
import requests

from sync import config, models
from sync.supa import (
    SupabaseError, SupaClient, date_between, decode_row, decode_value, encode_row, encode_value, iso_utc,
    json_safe, uniform_rows,
)
from sync.tests.fakes import LEGACY_SERVICE_KEY, OWNER, SERVICE_KEY, SUPA_URL, FakePostgrest

DAY = date(2026, 11, 28)


def client(pg: FakePostgrest | None = None, key: str = SERVICE_KEY, delays: tuple[float, ...] = (2.0, 5.0)):
    pg = pg or FakePostgrest()
    slept: list[float] = []
    return SupaClient(SUPA_URL, key, OWNER, session=pg, sleep=slept.append, retry_delays=delays), pg, slept


def drow(day: date = DAY, **kw: Any) -> dict[str, Any]:
    return {"user_id": OWNER, "date": day, **kw}


# -------------------------------------------------------------------------------------- Header
def test_new_style_key_is_sent_as_apikey_only() -> None:
    c, pg, _ = client()
    c.upsert("daily_metrics", [drow(steps=1)])
    h = pg.headers_seen[-1]
    assert h["apikey"] == SERVICE_KEY and "Authorization" not in h


def test_legacy_jwt_key_is_sent_as_apikey_and_bearer() -> None:
    c, pg, _ = client(key=LEGACY_SERVICE_KEY)
    c.upsert("daily_metrics", [drow(steps=1)])
    h = pg.headers_seen[-1]
    assert h["apikey"] == LEGACY_SERVICE_KEY and h["Authorization"] == f"Bearer {LEGACY_SERVICE_KEY}"


def test_service_key_is_registered_for_redaction() -> None:
    client()
    assert config.redact(f"oops {SERVICE_KEY}") == "oops ***"


def test_post_uses_json_content_type_and_prefer() -> None:
    c, pg, _ = client()
    c.upsert("daily_metrics", [drow(steps=1)])
    h = pg.headers_seen[-1]
    assert h["Content-Type"] == "application/json" and h["Prefer"] == "resolution=merge-duplicates,return=minimal"
    method, path, params, body = pg.calls[-1]
    assert (method, path) == ("POST", "/rest/v1/daily_metrics") and ("on_conflict", "user_id,date") in params


# -------------------------------------------------------------------------------------- Kodierung
@pytest.mark.parametrize("sql,value,want", [
    ("smallint", 52.0, 52), ("smallint", 52.5, 53), ("smallint", 2.5, 3), ("smallint", 51.4999, 51),
    ("smallint", True, 1), ("smallint", float("nan"), None), ("smallint", float("inf"), None),
    ("smallint", "52", None), ("integer", 7, 7), ("bigint", 123456789012, 123456789012),
    ("real", 3, 3.0), ("real", 3.14, 3.14), ("real", float("nan"), None), ("real", True, None),
    ("text", "abc", "abc"), ("text", 5, "5"), ("boolean", 1, True), ("uuid", OWNER, OWNER),
])
def test_encode_scalars(sql: str, value: Any, want: Any) -> None:
    got = encode_value(sql, value)
    assert got == want and type(got) is type(want)


def test_int_columns_never_serialize_as_floats() -> None:
    row = encode_row("daily_metrics", {"user_id": OWNER, "date": DAY, "resting_hr": 52.0, "recovery": 56.0,
                                       "steps": 11873.0, "sleep_need_min": 510.4})
    for col in ("resting_hr", "recovery", "steps", "sleep_need_min"):
        assert type(row[col]) is int, col
    assert row["sleep_need_min"] == 510


def test_encode_time_date_timestamp() -> None:
    assert encode_value("time", time(21, 45)) == "21:45:00"
    assert encode_value("date", date(2026, 1, 2)) == "2026-01-02"
    assert encode_value("date", datetime(2026, 1, 2, 23, 0, tzinfo=timezone.utc)) == "2026-01-02"
    aware = datetime(2026, 11, 28, 6, 40, tzinfo=timezone(timedelta(hours=1)))
    assert encode_value("timestamptz", aware) == "2026-11-28T05:40:00Z"
    assert iso_utc(datetime(2026, 11, 28, 5, 40)) == "2026-11-28T05:40:00Z"                 # naiv = UTC
    assert iso_utc(datetime(2026, 11, 28, 5, 40, 0, 500, tzinfo=timezone.utc)).endswith("Z")


def test_encode_arrays() -> None:
    assert encode_value("smallint[]", [1.0, None, 3.6]) == [1, None, 4]
    assert encode_value("integer[]", (10, 20)) == [10, 20]
    assert encode_value("text[]", ["a", "b"]) == ["a", "b"]


def test_json_safe_removes_nan_and_converts_types() -> None:
    out = json_safe({"a": float("nan"), "b": [float("inf"), 1.5, (1, 2)], "c": DAY, "d": time(1, 2), "e": {1, }})
    assert out == {"a": None, "b": [None, 1.5, [1, 2]], "c": "2026-11-28", "d": "01:02:00", "e": [1]}


def test_uniform_rows_fill_missing_keys_with_null() -> None:
    rows = uniform_rows("daily_metrics", [drow(steps=1), drow(DAY - timedelta(days=1), hrv_ms=60.0, resting_hr=51.0)])
    assert len(rows) == 2 and set(rows[0]) == set(rows[1]) == {"user_id", "date", "steps", "hrv_ms", "resting_hr"}
    assert rows[0]["hrv_ms"] is None and rows[1]["steps"] is None and rows[1]["resting_hr"] == 51


def test_unknown_column_is_rejected_without_leaking_values() -> None:
    with pytest.raises(ValueError) as exc:
        encode_row("daily_metrics", {"user_id": OWNER, "date": DAY, "geheim_spalte": "wert-12345"})
    assert "geheim_spalte" in str(exc.value) and "wert-12345" not in str(exc.value)


def test_decode_roundtrip_for_daily_metrics_row() -> None:
    src = drow(resting_hr=52, hrv_ms=66.37, sleep_start=datetime(2026, 11, 27, 22, 10, tzinfo=timezone.utc),
               recommended_bedtime=time(21, 45), zone_seconds=[1, 2, 3, 4, 5, 6], data_flags=["no_hrv"],
               health_flags=[{"metric": "hrv", "z": None}])
    back = decode_row("daily_metrics", encode_row("daily_metrics", src))
    assert back == src


@pytest.mark.parametrize("sql,raw,want", [
    ("timestamptz", "2026-11-28T05:40:00+00:00", datetime(2026, 11, 28, 5, 40, tzinfo=timezone.utc)),
    ("timestamptz", "2026-11-28T06:40:00+01:00", datetime(2026, 11, 28, 5, 40, tzinfo=timezone.utc)),
    ("timestamptz", "2026-11-28T05:40:00", datetime(2026, 11, 28, 5, 40, tzinfo=timezone.utc)),
    ("timestamptz", "kaputt", None), ("date", "2026-11-28", DAY), ("date", "2026-11-28T00:00:00", DAY),
    ("date", "x", None), ("time", "21:45:00", time(21, 45)), ("time", "nope", None), ("smallint", 5, 5),
])
def test_decode_scalars(sql: str, raw: Any, want: Any) -> None:
    assert decode_value(sql, raw) == want


def test_date_between_filters() -> None:
    assert date_between(DAY, DAY + timedelta(days=2)) == [("date", "gte.2026-11-28"), ("date", "lte.2026-11-30")]
    assert date_between(None, None) == []


# -------------------------------------------------------------------------------------- Upsert
def test_upsert_is_idempotent_and_merges() -> None:
    c, pg, _ = client()
    c.upsert("daily_metrics", [drow(steps=100, resting_hr=50)])
    c.upsert("daily_metrics", [drow(steps=200)])                                  # `resting_hr` fehlt im zweiten Batch
    rows = pg.rows("daily_metrics")
    assert len(rows) == 1 and rows[0]["steps"] == 200 and rows[0]["resting_hr"] == 50
    c.upsert("daily_metrics", [drow(steps=200)])
    assert len(pg.rows("daily_metrics")) == 1


def test_upsert_ignore_duplicates_keeps_existing_values() -> None:
    c, pg, _ = client()
    c.upsert("settings", [{"user_id": OWNER, "sex": "female"}], on_conflict=("user_id",))
    c.upsert("settings", [{"user_id": OWNER, "sex": "male"}], on_conflict=("user_id",), ignore_duplicates=True)
    assert pg.rows("settings")[0]["sex"] == "female"
    assert pg.headers_seen[-1]["Prefer"] == "resolution=ignore-duplicates,return=minimal"


def test_upsert_batches_and_returns_count() -> None:
    c, pg, _ = client()
    rows = [drow(DAY - timedelta(days=i), steps=i) for i in range(1200)]
    assert c.upsert("daily_metrics", rows) == 1200
    assert [len(b) for b in pg.posts("daily_metrics")] == [500, 500, 200]
    assert len(pg.rows("daily_metrics")) == 1200
    assert c.upsert("daily_metrics", []) == 0 and len(pg.posts("daily_metrics")) == 3        # leer: kein Request


def test_upsert_uses_table_conflict_keys_by_default() -> None:
    c, pg, _ = client()
    c.upsert("intraday_series", [{"user_id": OWNER, "date": DAY, "metric": "hr", "start_at": "2026-11-27T23:00:00Z",
                                  "step_sec": 120, "values": [60, None, 61]}])
    assert ("on_conflict", "user_id,date,metric") in pg.calls[-1][2]
    c.upsert("raw_payloads", [{"user_id": OWNER, "endpoint": "sleep", "date": DAY, "payload": {"a": 1}}])
    assert ("on_conflict", "user_id,endpoint,date") in pg.calls[-1][2]


def test_schema_violations_are_rejected_by_the_fake_like_by_postgres() -> None:
    """Die Test-Fake erzwingt Schema-Regeln; der Client muss sie vorab einhalten (Garantie fuer Pipeline-Tests)."""
    c, pg, _ = client()
    with pytest.raises(SupabaseError) as exc:
        c.upsert("daily_metrics", [drow(recovery=150)])
    assert exc.value.status == 400 or exc.value.status is not None
    with pytest.raises(SupabaseError):
        c.upsert("daily_metrics", [{"user_id": OWNER, "steps": 1}])                  # NOT NULL date


def test_insert_returns_representation_and_patch_delete() -> None:
    c, pg, _ = client()
    row = c.insert("sync_runs", {"user_id": OWNER, "mode": "sync", "status": "running"})
    assert row is not None and row["status"] == "running" and isinstance(row["id"], int)
    c.patch("sync_runs", {"id": f"eq.{row['id']}"}, {"status": "success", "days_fetched": 3})
    assert pg.rows("sync_runs")[0]["status"] == "success" and pg.rows("sync_runs")[0]["days_fetched"] == 3
    assert c.insert("sync_runs", {"user_id": OWNER, "mode": "sync", "status": "running"}, returning=False) is None
    c.delete("sync_runs", {"id": f"eq.{row['id']}"})
    assert len(pg.rows("sync_runs")) == 1


def test_delete_without_filter_is_refused() -> None:
    c, pg, _ = client()
    with pytest.raises(ValueError):
        c.delete("daily_metrics", {})
    assert not pg.calls


# -------------------------------------------------------------------------------------- Lesen
def test_select_filters_order_limit_offset() -> None:
    c, pg, _ = client()
    c.upsert("daily_metrics", [drow(DAY - timedelta(days=i), steps=i) for i in range(10)])
    got = c.select("daily_metrics", columns="date,steps", filters=date_between(DAY - timedelta(days=4), DAY),
                   order="date.desc", limit=3, offset=1)
    assert [r["steps"] for r in got] == [1, 2, 3]
    params = dict(pg.calls[-1][2])
    assert params["select"] == "date,steps" and params["order"] == "date.desc" and params["limit"] == 3 and params["offset"] == 1


def test_select_all_paginates() -> None:
    c, pg, _ = client()
    c.upsert("daily_metrics", [drow(DAY - timedelta(days=i), steps=i) for i in range(25)])
    pg.calls.clear()
    rows = c.select_all("daily_metrics", order="date.asc", page=10)
    assert len(rows) == 25 and rows[0]["date"] < rows[-1]["date"]
    assert len([x for x in pg.calls if x[0] == "GET"]) == 3                       # 10 + 10 + 5
    pg.calls.clear()
    assert len(c.select_all("daily_metrics", page=25)) == 25
    assert len([x for x in pg.calls if x[0] == "GET"]) == 2                       # volle Seite: eine leere Folgeseite


def test_select_with_non_list_response_is_an_error() -> None:
    c, pg, _ = client()
    pg.fail("GET", "daily_metrics", 200, body={"unexpected": "object"})
    with pytest.raises(SupabaseError):
        c.select("daily_metrics")


# -------------------------------------------------------------------------------------- Wiederholung
def test_transient_5xx_is_retried_with_2s_and_5s() -> None:
    c, pg, slept = client()
    pg.fail("POST", "daily_metrics", 503, times=2, body={"message": "unavailable"})
    c.upsert("daily_metrics", [drow(steps=1)])
    assert slept == [2.0, 5.0] and len(pg.rows("daily_metrics")) == 1


def test_persistent_5xx_fails_after_two_retries() -> None:
    c, pg, slept = client()
    pg.fail("POST", "daily_metrics", 500, times=10, body={"code": "XX000", "message": "internal"})
    with pytest.raises(SupabaseError) as exc:
        c.upsert("daily_metrics", [drow(steps=1)])
    assert slept == [2.0, 5.0] and len([x for x in pg.calls if x[0] == "POST"]) == 3
    assert "HTTP 500" in str(exc.value) and "XX000" in str(exc.value)


def test_429_is_retried_but_4xx_is_not() -> None:
    c, pg, slept = client()
    pg.fail("POST", "daily_metrics", 429, times=1, body={"message": "slow"})
    c.upsert("daily_metrics", [drow(steps=1)])
    assert slept == [2.0]
    c2, pg2, slept2 = client()
    pg2.fail("POST", "daily_metrics", 400, times=5, body={"code": "22003", "message": "out of range"})
    with pytest.raises(SupabaseError) as exc:
        c2.upsert("daily_metrics", [drow(steps=1)])
    assert slept2 == [] and exc.value.status == 400 and len([x for x in pg2.calls if x[0] == "POST"]) == 1


def test_network_errors_are_retried_and_reported_by_type() -> None:
    class Flaky:
        def __init__(self) -> None:
            self.n = 0

        def request(self, *a: Any, **k: Any):
            self.n += 1
            raise requests.ConnectionError(f"host={SUPA_URL} key={SERVICE_KEY}")

    flaky = Flaky()
    slept: list[float] = []
    c = SupaClient(SUPA_URL, SERVICE_KEY, OWNER, session=flaky, sleep=slept.append)
    with pytest.raises(SupabaseError) as exc:
        c.upsert("daily_metrics", [drow(steps=1)])
    assert flaky.n == 3 and slept == [2.0, 5.0]
    assert "ConnectionError" in str(exc.value) and SERVICE_KEY not in str(exc.value) and "abcdefgh" not in str(exc.value)


def test_retry_log_lines_contain_no_secrets(caplog: pytest.LogCaptureFixture) -> None:
    c, pg, _ = client()
    caplog.set_level(logging.INFO)
    pg.fail("POST", "daily_metrics", 502, times=1, body={"message": f"bad gateway {SERVICE_KEY}"})
    c.upsert("daily_metrics", [drow(steps=1)])
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "Wiederholung" in text and SERVICE_KEY not in text


# -------------------------------------------------------------------------------------- bereinigte Fehler
LEAKY = {
    "code": "23502",
    "message": "null value in column \"date\" violates not-null constraint: Failing row contains (11873, 66.37, a@b.de)",
    "details": "Failing row contains (11873, 66.37, a@b.de)",
    "hint": "Key (user_id)=(11111111-2222-3333-4444-555555555555) already exists",
}


def test_error_text_has_status_code_and_message_head_but_never_values() -> None:
    c, pg, _ = client()
    pg.fail("POST", "daily_metrics", 400, body=LEAKY)
    with pytest.raises(SupabaseError) as exc:
        c.upsert("daily_metrics", [drow(steps=11873, hrv_ms=66.37)])
    text = str(exc.value)
    assert "HTTP 400" in text and "23502" in text and "null value in column" in text
    for forbidden in ("11873", "66.37", "a@b.de", "Failing row", "11111111-2222", "already exists"):
        assert forbidden not in text, forbidden
    assert exc.value.status == 400


def test_error_message_is_redacted_and_survives_non_json_bodies() -> None:
    c, pg, _ = client()
    pg.fail("POST", "daily_metrics", 400, body={"message": f"jwt {SERVICE_KEY} for a@b.de rejected"})
    with pytest.raises(SupabaseError) as exc:
        c.upsert("daily_metrics", [drow(steps=1)])
    assert SERVICE_KEY not in str(exc.value) and "a@b.de" not in str(exc.value)

    class Html:
        def request(self, *a: Any, **k: Any):
            r = requests.Response()
            r.status_code = 400
            r._content = b"<html>bad request 66.37</html>"
            return r

    c2 = SupaClient(SUPA_URL, SERVICE_KEY, OWNER, session=Html(), sleep=lambda s: None)
    with pytest.raises(SupabaseError) as exc2:
        c2.upsert("daily_metrics", [drow(steps=1)])
    assert str(exc2.value) == "Supabase POST daily_metrics: HTTP 400" and "66.37" not in str(exc2.value)


def test_error_mentions_table_but_not_query_values() -> None:
    c, pg, _ = client()
    pg.fail("GET", "daily_metrics", 400, body={"message": "bad filter"})
    with pytest.raises(SupabaseError) as exc:
        c.select("daily_metrics", filters=[("date", "gte.2026-11-28")])
    assert "daily_metrics" in str(exc.value) and "2026-11-28" not in str(exc.value)


# -------------------------------------------------------------------------------------- Sonstiges
def test_table_exists_and_auth_user_exists() -> None:
    c, pg, _ = client()
    assert c.table_exists("daily_metrics") == (True, "ok")
    pg.fail("GET", "events", 404, body={"code": "42P01", "message": "relation \"public.events\" does not exist"})
    ok, why = c.table_exists("events")
    assert ok is False and "HTTP 404" in why and "42P01" in why
    assert c.auth_user_exists(OWNER) == (True, "ok")
    ok, why = c.auth_user_exists("99999999-0000-0000-0000-000000000000")
    assert ok is False and "404" in why and "99999999" not in why.replace("Supabase GET", "")


def test_ensure_owner_rows_is_idempotent_and_respects_user_changes() -> None:
    c, pg, _ = client()
    c.ensure_owner_rows()
    assert len(pg.rows("settings")) == 1 and len(pg.rows("sync_state")) == 1
    assert len(pg.rows("journal_questions")) == len(models.DEFAULT_JOURNAL_QUESTIONS) == 8
    pg.rows("settings")[0]["sex"] = "female"                                  # Nutzer aendert in der App
    pg.rows("journal_questions")[0]["text"] = "Eigene Frage"
    pg.rows("journal_questions")[0]["active"] = False
    c.ensure_owner_rows()
    assert len(pg.rows("settings")) == 1 and pg.rows("settings")[0]["sex"] == "female"
    assert len(pg.rows("journal_questions")) == 8
    assert pg.rows("journal_questions")[0]["text"] == "Eigene Frage" and pg.rows("journal_questions")[0]["active"] is False


def test_request_counter_counts_successful_calls() -> None:
    c, pg, _ = client()
    c.upsert("daily_metrics", [drow(steps=1)])
    c.select("daily_metrics")
    assert c.requests_made == 2
