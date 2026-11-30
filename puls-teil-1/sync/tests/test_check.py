"""Verbindungstest `--mode check` (SPEC 4.9): nur Haekchen-Zeilen, Exit 0 nur wenn alles gruen, nie Werte."""

from __future__ import annotations

import io
from datetime import timedelta
from pathlib import Path
from typing import Any


from sync.check import BAD, HINT, OK, run_check
from sync.config import SyncConfig
from sync.garmin import AUTH_MESSAGE, GarminSession
from sync.supa import SupaClient
from sync.tests.conftest import NOW, TODAY
from sync.tests.fakes import (
    GARMIN_KEY, OWNER, SERVICE_KEY, SUPA_URL, FakeGarmin, FakePostgrest, Resp,
)
from sync.tests.garmin_data import World

EMAIL = "nutzer.beispiel@example.org"
ENV = {"GARMIN_PERSONAL_API_KEY": GARMIN_KEY, "SUPABASE_URL": SUPA_URL,
       "SUPABASE_SERVICE_ROLE_KEY": SERVICE_KEY, "OWNER_USER_ID": OWNER}


def setup(tmp_path: Path, *, fake: FakeGarmin | None = None, pg: FakePostgrest | None = None, expires: str | None = "2027-06-01"):
    fake = fake or FakeGarmin(now=NOW.timestamp())
    if fake.routes == {}:
        World(TODAY - timedelta(days=5), TODAY).install(fake)
    pg = pg or FakePostgrest()
    if expires is not None and not pg.rows("settings"):
        pg.tables["settings"].append({"user_id": OWNER, "sex": "male", "garmin_key_expires_on": expires,
                                      "base_sleep_need_min": 480, "wake_time_weekday": "06:30:00",
                                      "wake_time_weekend": "08:30:00", "sleep_goal_pct": 100,
                                      "baseline_window_days": 14, "timezone": "Europe/Berlin",
                                      "updated_at": "2026-01-01T00:00:00Z"})
    cfg = SyncConfig(pause_s=0.0)
    garmin = GarminSession(GARMIN_KEY, cfg, session=fake, token_cache=tmp_path / "t.json", sleep=lambda s: None)
    supa = SupaClient(SUPA_URL, SERVICE_KEY, OWNER, session=pg, sleep=lambda s: None, retry_delays=(0, 0))
    return fake, pg, garmin, supa


def run(tmp_path: Path, environ: dict[str, str] | None = None, **kw: Any) -> tuple[int, str, FakeGarmin, FakePostgrest]:
    fake, pg, garmin, supa = setup(tmp_path, **kw)
    out = io.StringIO()
    code = run_check(ENV if environ is None else environ, out, cfg=SyncConfig(pause_s=0.0), garmin=garmin, supa=supa,
                     now=lambda: NOW)
    return code, out.getvalue(), fake, pg


def lines(text: str) -> list[str]:
    return [l for l in text.splitlines() if l.strip()]


def test_all_green_exit_0_and_only_marker_lines(tmp_path: Path) -> None:
    code, out, fake, _ = run(tmp_path)
    assert code == 0
    ls = lines(out)
    assert all(l.startswith((OK, BAD, HINT)) for l in ls), ls
    assert [l[0] for l in ls] == [OK] * len(ls) and len(ls) == 7                                    # die sieben Pruefungen aus SPEC 4.9
    assert "Umgebungsvariablen: alle 4 vorhanden" in ls[0]
    assert "Garmin-Token erhalten, gültig bis 2026-11-30" in ls[1]
    assert "get_user_profile_settings antwortet (2 Schlüssel)" in ls[2]
    assert "get_daily_summaries(heute) antwortet" in ls[3] and "\"data\"" in ls[3]
    assert "Supabase REST erreichbar" in ls[4] and "Tabellen vorhanden: 12 von 12" in ls[5]
    assert "OWNER_USER_ID existiert" in ls[6]


def test_check_reads_only_and_calls_the_documented_endpoints(tmp_path: Path) -> None:
    code, _, fake, pg = run(tmp_path)
    assert fake.paths() == ["/userprofile-service/userprofile/settings", "/usersummary-service/v2/dailysummaries"]
    assert all(m == "GET" for m, *_ in pg.calls)
    assert [q for m, p, q in fake.calls if m == "GET"][1] == {"startDate": "2026-11-29", "endDate": "2026-11-29"}
    assert len([c for c in pg.calls if c[1].startswith("/rest/v1/") and ("limit", 0) in c[2]]) == 12      # je Tabelle limit=0
    assert any(c[1] == f"/auth/v1/admin/users/{OWNER}" for c in pg.calls)


def test_output_never_contains_values(tmp_path: Path) -> None:
    fake = FakeGarmin(now=NOW.timestamp())
    World(TODAY - timedelta(days=5), TODAY).install(fake)
    fake.route("/userprofile-service/userprofile/settings", {"userData": {"email": EMAIL}, "userSleep": {}})
    code, out, fake, _ = run(tmp_path, fake=fake)
    for needle in (GARMIN_KEY, SERVICE_KEY, OWNER, EMAIL, *fake.issued, "66.37", "11873", "eyJ", SUPA_URL):
        assert needle not in out, needle


def test_missing_env_vars_exit_2_and_name_them_only(tmp_path: Path) -> None:
    code, out, fake, _ = run(tmp_path, environ={"GARMIN_PERSONAL_API_KEY": GARMIN_KEY, "SUPABASE_URL": SUPA_URL})
    assert code == 2 and out.startswith(BAD)
    assert "SUPABASE_SERVICE_ROLE_KEY" in out and "OWNER_USER_ID" in out
    assert GARMIN_KEY not in out and SUPA_URL not in out
    assert fake.calls == []                                                   # ohne Konfiguration keine Netzaufrufe


def test_empty_env_value_counts_as_missing(tmp_path: Path) -> None:
    code, out, _, _ = run(tmp_path, environ={**ENV, "OWNER_USER_ID": "   "})
    assert code == 2 and "OWNER_USER_ID" in out


def test_rejected_garmin_key_is_red_with_fixed_message(tmp_path: Path) -> None:
    code, out, _, _ = run(tmp_path, fake=FakeGarmin(token_status=401, token_text=f"bad {GARMIN_KEY}"))
    assert code == 1
    assert f"{BAD} {AUTH_MESSAGE}" in out
    assert "übersprungen (kein Token)" in out
    assert GARMIN_KEY not in out
    assert out.count(BAD) >= 3 and "Supabase REST erreichbar" in out                 # Supabase wird trotzdem geprueft


def test_garmin_rate_limit_at_token_exchange_is_red(tmp_path: Path) -> None:
    code, out, _, _ = run(tmp_path, fake=FakeGarmin(token_status=429))
    assert code == 1 and "429" in out and "Rate-Limit" in out


def test_daily_summaries_without_data_container_is_red_with_key_names(tmp_path: Path) -> None:
    fake = FakeGarmin(now=NOW.timestamp())
    World(TODAY - timedelta(days=5), TODAY).install(fake)
    fake.route("/usersummary-service/v2/dailysummaries", {"summaries": [{"steps": 11873}], "meta": {}})
    code, out, _, _ = run(tmp_path, fake=fake)
    assert code == 1
    assert "Container \"data\" fehlt" in out and "summaries" in out and "meta" in out
    assert "11873" not in out


def test_garmin_endpoint_errors_are_red_with_status_only(tmp_path: Path) -> None:
    fake = FakeGarmin(now=NOW.timestamp())
    World(TODAY - timedelta(days=5), TODAY).install(fake)
    fake.route("/userprofile-service/userprofile/settings", Resp(500, f"oops {EMAIL}"))
    code, out, _, _ = run(tmp_path, fake=fake)
    assert code == 1 and "get_user_profile_settings: HTTP 500" in out and EMAIL not in out


def test_supabase_unreachable_or_tables_missing_is_red(tmp_path: Path) -> None:
    pg = FakePostgrest()
    pg.fail("GET", "settings", 401, times=1, body={"message": f"Invalid API key {SERVICE_KEY}", "code": "PGRST301"})
    code, out, _, _ = run(tmp_path, pg=pg)
    assert code == 1 and "Supabase REST: " in out and "HTTP 401" in out and SERVICE_KEY not in out

    pg2 = FakePostgrest()
    pg2.fail("GET", "events", 404, times=99, body={"code": "42P01", "message": "relation does not exist"})
    pg2.fail("GET", "sync_state", 404, times=99, body={"code": "42P01", "message": "relation does not exist"})
    code2, out2, _, _ = run(tmp_path, pg=pg2)
    assert code2 == 1 and "Tabellen fehlen oder sind nicht lesbar: sync_state, events" in out2 or \
        "Tabellen fehlen oder sind nicht lesbar: events, sync_state" in out2
    assert "schema.sql" in out2


def test_unknown_owner_is_red_without_printing_the_id(tmp_path: Path) -> None:
    pg = FakePostgrest()
    pg.users.clear()
    code, out, _, _ = run(tmp_path, pg=pg)
    assert code == 1 and "OWNER_USER_ID nicht prüfbar" in out and OWNER not in out and "404" in out


def test_missing_or_near_expiry_key_date_is_a_hint_not_a_failure(tmp_path: Path) -> None:
    code, out, _, _ = run(tmp_path, expires=None)
    assert code == 0 and f"{HINT} Hinweis: Ablaufdatum des Garmin-Keys fehlt" in out
    code, out, _, _ = run(tmp_path, expires="2026-12-05")                          # 6 Tage
    assert code == 0 and "läuft in 6 Tagen ab" in out and out.count(HINT) == 1
    code, out, _, _ = run(tmp_path, expires="2026-12-12")                          # 13 Tage: noch Hinweis
    assert code == 0 and "läuft in 13 Tagen ab" in out
    code, out, _, _ = run(tmp_path, expires="2026-12-13")                          # genau 14 Tage: kein Hinweis
    assert code == 0 and HINT not in out
    code, out, _, _ = run(tmp_path, expires="2026-11-01")
    assert code == 0 and "Garmin-Key abgelaufen" in out


def test_hint_does_not_turn_the_exit_code_red(tmp_path: Path) -> None:
    code, out, _, _ = run(tmp_path, expires="2026-11-30")
    assert code == 0 and BAD not in out and "läuft in 1 Tagen ab" in out
