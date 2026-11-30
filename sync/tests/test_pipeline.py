"""Pipeline Ende-zu-Ende gegen Garmin- und PostgREST-Fakes (SPEC 4.3, 4.6): Fenster, Merge, Fehlerpfade, Idempotenz."""

from __future__ import annotations

import copy
from datetime import date, timedelta
from typing import Any

import pytest

from sync import scoring as S
from sync.config import SyncConfig
from sync.garmin import AUTH_MESSAGE, ENDPOINTS
from sync.pipeline import AUTH_ERROR, FAILED, PARTIAL, RATE_LIMITED, SUCCESS
from sync.tests.conftest import NOW, TODAY
from sync.tests.fakes import GARMIN_KEY, OWNER, FakeGarmin, FakePostgrest, Resp
from sync.tests.garmin_data import SENTINEL_HRV, SENTINEL_STEPS, World

E1 = "/usersummary-service/v2/dailysummaries"
E5 = "/sleep-service/sleep/dailySleep"
E6 = "/hrv-service/hrv/daily/"
E8 = "/wellness-service/wellness/dailyHeartRate"
E17 = "/wellness-service/wellness/dailyStress/"
CFG = SyncConfig(pause_s=0.0)
VOLATILE = {"scored_at", "raw_updated_at"}


def world(days: int = 90, **kw: Any) -> World:
    return World(TODAY - timedelta(days=days - 1), TODAY, **kw)


def by_date(pg: FakePostgrest, table: str = "daily_metrics") -> dict[str, dict[str, Any]]:
    """Kopien der Zeilen (die Fake-DB veraendert ihre Zeilen beim Upsert an Ort und Stelle)."""
    return {r["date"]: copy.deepcopy(r) for r in pg.rows(table)}


def stable(pg: FakePostgrest, table: str) -> list[dict[str, Any]]:
    rows = [{k: v for k, v in r.items() if k not in VOLATILE and k != "computed_at"} for r in pg.rows(table)]
    return sorted(rows, key=lambda r: tuple(str(r.get(k)) for k in sorted(r)))


def gets(fake: FakeGarmin, prefix: str, *, exact: bool = False) -> list[tuple[str, dict]]:
    return [(p, q) for m, p, q in fake.calls if m == "GET" and (p == prefix if exact else p.startswith(prefix))]


def last_run(pg: FakePostgrest) -> dict[str, Any]:
    return pg.rows("sync_runs")[-1]


@pytest.fixture
def first_run(make_pipeline):
    pipe, fake, pg = make_pipeline(world(), cfg=CFG)
    result = pipe.run("sync")
    return result, fake, pg


# ------------------------------------------------------------------------------ Erster Lauf (Backfill)
def test_first_run_backfills_in_31_day_blocks_and_stops_after_two_empty_blocks(first_run) -> None:
    result, fake, pg = first_run
    assert result.status == SUCCESS and result.exit_code == 0
    blocks = [(date.fromisoformat(q["startDate"]), date.fromisoformat(q["endDate"])) for _, q in gets(fake, E1)]
    assert blocks[0][1] == TODAY
    for (s, e), (s_next, e_next) in zip(blocks, blocks[1:]):
        assert (e - s).days <= 30                                   # hoechstens 31 Tage je Aufruf
        assert e_next == s - timedelta(days=1)                       # lueckenlos rueckwaerts
    data_first = TODAY - timedelta(days=89)
    empty = [b for b in blocks if b[1] < data_first]
    assert len(empty) == 2 and blocks[-2:] == empty                  # zwei leere Bloecke, dann Schluss
    assert len(blocks) == 5
    st = pg.rows("sync_state")[0]
    assert st["backfill_complete"] is True and st["backfill_oldest_date"] == blocks[-1][0].isoformat()


def test_first_run_writes_all_tables(first_run) -> None:
    result, fake, pg = first_run
    daily = by_date(pg)
    assert len(daily) == 90 and min(daily) == (TODAY - timedelta(days=89)).isoformat()
    assert result.days_scored == 90 and result.days_fetched >= 45
    assert len(pg.rows("journal_questions")) == 8 and len(pg.rows("settings")) == 1
    metrics = {(r["date"], r["metric"]): r for r in pg.rows("intraday_series")}
    hr_days = {d for d, m in metrics if m == "hr"}
    assert len(hr_days) == 45                                         # Tages-Endpunkte: detail_initial_days
    some = metrics[(TODAY.isoformat(), "hr")]
    assert len(some["values"]) == 720 and some["step_sec"] == 120 and some["start_at"].endswith("Z")
    assert len(metrics[(TODAY.isoformat(), "stress")]["values"]) == 480
    assert len(metrics[(TODAY.isoformat(), "body_battery")]["values"]) == 480
    assert pg.rows("activities") and all(a["garmin_activity_id"] > 0 for a in pg.rows("activities"))
    assert {r["endpoint"] for r in pg.rows("raw_payloads")} >= {"daily_summaries", "sleep", "heart_rate", "hrv_summaries"}


def test_first_run_values_and_scores_of_today(first_run) -> None:
    _, _, pg = first_run
    row = by_date(pg)[TODAY.isoformat()]
    assert row["hrv_ms"] == SENTINEL_HRV and row["steps"] == SENTINEL_STEPS
    assert 1 <= row["recovery"] <= 99 and row["recovery_zone"] in ("red", "yellow", "green")
    assert row["scoring_version"] == "1.0.0" and row["scored_at"] and row["raw_updated_at"]
    assert row["sleep_need_min"] and row["recommended_bedtime"] and row["strain_target_low"] is not None
    assert set(row["data_flags"]) <= set(S.ALL_FLAGS)
    assert row["user_id"] == OWNER


def test_first_run_state_run_row_and_request_accounting(first_run) -> None:
    result, fake, pg = first_run
    run = last_run(pg)
    assert run["status"] == SUCCESS and run["mode"] == "sync" and run["finished_at"] and run["error_text"] is None
    assert run["garmin_requests"] == result.requests == len([c for c in fake.calls if c[0] == "GET"])
    assert run["days_scored"] == 90 and run["endpoints_failed"] == {}
    assert len(pg.rows("sync_runs")) == 1
    st = pg.rows("sync_state")[0]
    assert st["detail_cursor_date"] == (TODAY - timedelta(days=44)).isoformat() and st["last_success_at"]


def test_only_known_read_endpoints_are_called(first_run) -> None:
    _, fake, _ = first_run
    known = {s.path.split("{")[0] for s in ENDPOINTS.values() if not s.eid.startswith("X")}
    for m, path, _ in fake.calls:
        if m == "GET":
            assert any(path.startswith(k) for k in known), path
    assert all(m in ("GET", "POST") for m, _, _ in fake.calls)
    assert [p for m, p, _ in fake.calls if m == "POST"] == [p for m, p, _ in fake.calls if "token" in p.lower() and m == "POST"]


def test_activities_are_scored_from_the_hr_series(first_run) -> None:
    _, _, pg = first_run
    acts = pg.rows("activities")
    with_hr_days = {r["date"] for r in pg.rows("intraday_series") if r["metric"] == "hr"}
    scored = [a for a in acts if a["date"] in with_hr_days]
    assert scored and all(a["zone_source"] == "hr_series" and a["strain_activity"] is not None for a in scored)
    assert all(0 < a["strain_share_pct"] <= 100 for a in scored)
    older = [a for a in acts if a["date"] not in with_hr_days]
    assert older and all(a["zone_source"] in ("garmin_zones", "none") for a in older)      # ohne HF-Reihe: Fallback


# ------------------------------------------------------------------------------ Folgelaeufe
def test_normal_run_loads_three_days_and_continues_detail_catch_up(make_pipeline) -> None:
    w = world()
    pipe, fake, pg = make_pipeline(w, cfg=CFG)
    pipe.run("sync")
    pipe2, fake2, _ = make_pipeline(w, pg=pg, cfg=CFG)
    r2 = pipe2.run("sync")
    assert r2.status == SUCCESS
    e1 = gets(fake2, E1)
    assert len(e1) == 1 and e1[0][1] == {"startDate": (TODAY - timedelta(days=2)).isoformat(), "endDate": TODAY.isoformat()}
    days = sorted({q["date"] for p, q in gets(fake2, E5, exact=True)})
    assert len(days) == 33                                              # 3 Tage neu + 30 Tage weiter rueckwaerts
    assert TODAY.isoformat() in days and (TODAY - timedelta(days=74)).isoformat() in days
    assert pg.rows("sync_state")[0]["detail_cursor_date"] == (TODAY - timedelta(days=74)).isoformat()
    assert len(pg.rows("sync_runs")) == 2


def test_rerun_is_idempotent(make_pipeline) -> None:
    w = world(25)
    pipe, _, pg = make_pipeline(w, cfg=CFG)
    pipe.run("sync")
    data_tables = ("daily_metrics", "intraday_series", "activities", "journal_questions", "journal_impacts", "settings")
    first = {t: stable(pg, t) for t in data_tables}
    pipe2, _, _ = make_pipeline(w, pg=pg, cfg=CFG)
    assert pipe2.run("sync").status == SUCCESS
    steady = {t: stable(pg, t) for t in (*data_tables, "raw_payloads")}
    counts = {t: len(pg.rows(t)) for t in steady}
    pipe3, _, _ = make_pipeline(w, pg=pg, cfg=CFG)
    assert pipe3.run("sync").status == SUCCESS
    for t, rows in steady.items():                                         # ab dem zweiten Lauf bitgleich
        assert stable(pg, t) == rows, f"{t} hat sich beim Wiederholungslauf veraendert"
        assert len(pg.rows(t)) == counts[t]
    for t in data_tables:                                                  # Ergebnistabellen schon nach Lauf 1 identisch
        assert stable(pg, t) == first[t], t


def test_rerun_upsert_payloads_for_the_same_days_are_identical(make_pipeline) -> None:
    """Zwei aufeinanderfolgende Normallaeufe schicken fuer dieselben Tage identische Zeilen (ohne Zeitstempel)."""
    w = world(25)
    make_pipeline(w, cfg=CFG)[0].run("sync")
    pipe, _, pg = make_pipeline(w, cfg=CFG)
    pipe.run("sync")                                                     # frische DB: Lauf A (Backfill)
    start2 = len(pg.calls)
    make_pipeline(w, pg=pg, cfg=CFG)[0].run("sync")                      # Lauf B
    start3 = len(pg.calls)
    make_pipeline(w, pg=pg, cfg=CFG)[0].run("sync")                      # Lauf C

    def posted(calls: list, table: str) -> list[dict]:
        rows = []
        for method, path, _params, body in calls:
            if method == "POST" and path.endswith(f"/{table}"):
                rows.extend({k: v for k, v in r.items() if k not in VOLATILE} for r in body)
        return sorted(rows, key=lambda r: str(sorted((k, str(v)) for k, v in r.items())))

    b, c = pg.calls[start2:start3], pg.calls[start3:]
    for table in ("daily_metrics", "intraday_series", "activities", "raw_payloads"):
        assert posted(b, table) == posted(c, table), table
    assert posted(c, "daily_metrics"), "Lauf C hat keine Tageszeilen geschrieben"


def test_unchanged_data_keeps_raw_updated_at(make_pipeline) -> None:
    w = world(25)
    pipe, _, pg = make_pipeline(w, cfg=CFG, now=NOW)
    pipe.run("sync")
    before = {d: r["raw_updated_at"] for d, r in by_date(pg).items()}
    later = NOW + timedelta(hours=3)
    pipe2, _, _ = make_pipeline(w, pg=pg, cfg=CFG, now=later)
    pipe2.run("sync")
    after = by_date(pg)
    assert {d: r["raw_updated_at"] for d, r in after.items()} == before          # Rohdaten unveraendert
    assert all(r["scored_at"] == "2026-11-29T11:00:00Z" for d, r in after.items() if d >= (TODAY - timedelta(days=2)).isoformat())


def test_sync_state_cursor_never_moves_forward_again(make_pipeline) -> None:
    w = world()
    pipe, _, pg = make_pipeline(w, cfg=CFG)
    pipe.run("sync")
    cursors = [pg.rows("sync_state")[0]["detail_cursor_date"]]
    for _ in range(3):
        make_pipeline(w, pg=pg, cfg=CFG)[0].run("sync")
        cursors.append(pg.rows("sync_state")[0]["detail_cursor_date"])
    assert cursors == sorted(cursors, reverse=True) and len(set(cursors)) == len(cursors)


# ------------------------------------------------------------------------------ Merge bei Teilausfall
def test_failed_endpoints_never_overwrite_existing_values(make_pipeline) -> None:
    w = world(25)
    pipe, _, pg = make_pipeline(w, cfg=CFG)
    pipe.run("sync")
    before = by_date(pg)[TODAY.isoformat()]
    assert before["hrv_ms"] == SENTINEL_HRV and before["resting_hr"] is not None
    hr_before = [r for r in pg.rows("intraday_series") if r["date"] == TODAY.isoformat() and r["metric"] == "hr"][0]["values"]

    fake = FakeGarmin(now=NOW.timestamp())
    w.install(fake)
    for route in ("/hrv-service/hrv/*", "/hrv-service/hrv/daily/*", E8, E1):    # E7/E6 (HRV), E8 (HF), E1 (Tageswerte)
        fake.route(route, Resp(500, "boom"))
    pipe2, _, _ = make_pipeline(None, pg=pg, fake=fake, cfg=CFG)
    r2 = pipe2.run("sync")
    assert r2.status == PARTIAL and r2.exit_code == 0
    assert {"daily_summaries", "hrv_summaries", "heart_rate"} <= set(r2.endpoints_failed)
    assert set(r2.endpoints_failed.values()) == {"HTTP 500"}
    after = by_date(pg)[TODAY.isoformat()]
    for col in ("hrv_ms", "resting_hr", "steps", "sleep_asleep_min", "spo2_avg"):     # nur Spalten ohne Zweitquelle
        assert after[col] == before[col], col
    hr_after = [r for r in pg.rows("intraday_series") if r["date"] == TODAY.isoformat() and r["metric"] == "hr"][0]["values"]
    assert hr_after == hr_before
    assert last_run(pg)["status"] == PARTIAL and last_run(pg)["endpoints_failed"]["heart_rate"] == "HTTP 500"


def test_known_limitation_lower_priority_source_can_replace_a_stored_value(make_pipeline) -> None:
    """Bekannte Einschraenkung (im Bericht genannt): gespeichert wird keine Herkunft je Spalte. Faellt die
    hoeher priorisierte Quelle (E1) in einem Lauf aus, ersetzt der Wert der niedrigeren (E9) den gespeicherten.
    Das betrifft nur Spalten mit mehreren Quellen (FIELD_PRIORITY) und nur bei Teilausfall."""
    w = world(25)
    pipe, _, pg = make_pipeline(w, cfg=CFG)
    pipe.run("sync")
    before = by_date(pg)[TODAY.isoformat()]["body_battery_min"]
    fake = FakeGarmin(now=NOW.timestamp())
    w.install(fake)
    fake.route(E1, Resp(500, "boom"))
    make_pipeline(None, pg=pg, fake=fake, cfg=CFG)[0].run("sync")
    after = by_date(pg)[TODAY.isoformat()]["body_battery_min"]
    assert before != after and after is not None            # beide Werte plausibel, nur die Quelle wechselt


def test_partial_garmin_outage_still_writes_what_exists(make_pipeline) -> None:
    w = world(10)
    fake = FakeGarmin(now=NOW.timestamp())
    w.install(fake)
    fake.route(E5, Resp(503, "unavailable"))
    pipe, _, pg = make_pipeline(None, fake=fake, cfg=CFG)
    result = pipe.run("sync")
    assert result.status == PARTIAL and result.exit_code == 0 and result.endpoints_failed == {"sleep": "HTTP 503"}
    row = by_date(pg)[TODAY.isoformat()]
    assert row["sleep_asleep_min"] is not None                       # kommt aus der Schlaf-Zusammenfassung (E4)
    assert row["steps"] == SENTINEL_STEPS


def test_new_value_wins_over_old(make_pipeline) -> None:
    w = world(15)
    pipe, _, pg = make_pipeline(w, cfg=CFG)
    pipe.run("sync")
    by_date(pg)  # Zeilen existieren
    fake = FakeGarmin(now=NOW.timestamp())
    w.install(fake)
    fake.route("/usersummary-service/stats/steps/daily/*", lambda p, q: [{"calendarDate": TODAY.isoformat(), "totalSteps": 5}])
    fake.route(E1, lambda p, q: {"data": [{"calendarDate": TODAY.isoformat(), "movement": {"steps": 4242}}]})
    make_pipeline(None, pg=pg, fake=fake, cfg=CFG)[0].run("sync")
    assert by_date(pg)[TODAY.isoformat()]["steps"] == 4242
    assert by_date(pg)[TODAY.isoformat()]["hrv_ms"] == SENTINEL_HRV    # nicht gelieferte Spalten bleiben


# ------------------------------------------------------------------------------ Authentifizierung
def test_expired_token_is_refreshed_once_and_run_succeeds(make_pipeline) -> None:
    w = world(10)
    fake = FakeGarmin(now=NOW.timestamp())
    w.install(fake)
    inner = fake.routes[E1]
    state = {"n": 0}

    def flaky(path: str, params: dict) -> Any:
        state["n"] += 1
        return Resp(401, "expired") if state["n"] == 1 else inner(path, params)

    fake.route(E1, flaky)
    pipe, _, pg = make_pipeline(None, fake=fake, cfg=CFG)
    result = pipe.run("sync")
    assert result.status == SUCCESS and fake.token_calls == 2


def test_rejected_key_is_auth_error_and_exit_1(make_pipeline) -> None:
    fake = FakeGarmin(token_status=401, token_text=f"invalid {GARMIN_KEY}")
    pipe, _, pg = make_pipeline(None, fake=fake, cfg=CFG)
    result = pipe.run("sync")
    assert result.status == AUTH_ERROR and result.exit_code == 1 and result.error_text == AUTH_MESSAGE
    assert last_run(pg)["status"] == AUTH_ERROR and last_run(pg)["error_text"] == AUTH_MESSAGE
    assert pg.rows("daily_metrics") == [] and GARMIN_KEY not in str(pg.rows("sync_runs"))


def test_persistent_401_on_data_is_auth_error_without_writing_garbage(make_pipeline) -> None:
    fake = FakeGarmin(now=NOW.timestamp())
    world(10).install(fake)
    fake.route(E1, Resp(401, "expired"))
    pipe, _, pg = make_pipeline(None, fake=fake, cfg=CFG)
    result = pipe.run("sync")
    assert result.status == AUTH_ERROR and result.exit_code == 1
    assert fake.token_calls == 2 and len(gets(fake, E1)) == 2         # genau eine Erneuerung, dann Schluss
    assert len(gets(fake, "/")) == 2
    assert last_run(pg)["status"] == AUTH_ERROR


# ------------------------------------------------------------------------------ Rate-Limit
def test_429_on_first_call_stops_immediately_with_exit_0(make_pipeline) -> None:
    fake = FakeGarmin(now=NOW.timestamp())
    world(10).install(fake)
    fake.route(E1, Resp(429, "too many"))
    pipe, _, pg = make_pipeline(None, fake=fake, cfg=CFG)
    result = pipe.run("sync")
    assert result.status == RATE_LIMITED and result.exit_code == 0
    assert len(gets(fake, "/")) == 1                                    # keine Wiederholung, keine weiteren Aufrufe
    assert result.endpoints_failed == {"daily_summaries": "HTTP 429"}
    assert last_run(pg)["status"] == RATE_LIMITED and last_run(pg)["finished_at"]


def test_429_midway_writes_what_was_collected(make_pipeline) -> None:
    w = world(60)
    fake = FakeGarmin(now=NOW.timestamp())
    w.install(fake)
    inner = fake.routes[E8]
    state = {"n": 0}

    def limited(path: str, params: dict) -> Any:
        state["n"] += 1
        return inner(path, params) if state["n"] <= 3 else Resp(429, "slow down")

    fake.route(E8, limited)
    pipe, _, pg = make_pipeline(None, fake=fake, cfg=CFG)
    result = pipe.run("sync")
    assert result.status == RATE_LIMITED and result.exit_code == 0
    assert gets(fake, E8)[-1:] != [] and len(gets(fake, E8)) == 4
    assert fake.calls[-1][1].startswith(E8)                              # nach dem 429 kommt nichts mehr
    daily = by_date(pg)
    assert len(daily) >= 30 and daily[TODAY.isoformat()]["steps"] == SENTINEL_STEPS
    assert len([r for r in pg.rows("intraday_series") if r["metric"] == "hr"]) == 3
    assert pg.rows("sync_state")[0]["backfill_oldest_date"]             # Fortschritt gesichert


# ------------------------------------------------------------------------------ Budget
def test_request_budget_ends_run_as_partial_and_next_run_continues(make_pipeline) -> None:
    """Budget knapp ueber der Reserve fuer die Tages-Endpunkte: erster Lauf unvollstaendig, spaetere setzen fort."""
    w = world()
    cfg = SyncConfig(pause_s=0.0, request_budget=230)
    pipe, fake, pg = make_pipeline(w, cfg=cfg)
    r1 = pipe.run("sync")
    assert r1.status == PARTIAL and r1.exit_code == 0 and r1.requests <= 230
    assert len([c for c in fake.calls if c[0] == "GET"]) == r1.requests
    st1 = pg.rows("sync_state")[0]
    assert st1["backfill_complete"] is False and st1["backfill_oldest_date"] is not None
    assert last_run(pg)["status"] == PARTIAL
    for _ in range(5):
        if pg.rows("sync_state")[0]["backfill_complete"]:
            break
        r = make_pipeline(w, pg=pg, cfg=cfg)[0].run("sync")
        assert r.requests <= 230 and r.status in (SUCCESS, PARTIAL)
    st = pg.rows("sync_state")[0]
    assert st["backfill_complete"] is True and st["backfill_oldest_date"] <= st1["backfill_oldest_date"]
    assert len(by_date(pg)) == 90


def test_budget_below_reserve_makes_no_backfill_progress_but_does_not_crash(make_pipeline) -> None:
    pipe, fake, pg = make_pipeline(world(), cfg=SyncConfig(pause_s=0.0, request_budget=60))
    r = pipe.run("sync")
    assert r.status == PARTIAL and r.requests <= 60
    assert pg.rows("sync_state")[0]["backfill_complete"] is False


# ------------------------------------------------------------------------------ E17 (Stressverlauf)
def test_e17_is_disabled_after_three_consecutive_404s(make_pipeline) -> None:
    w = world(60, with_stress=False)
    pipe, fake, pg = make_pipeline(w, cfg=CFG)
    result = pipe.run("sync")
    assert result.status == SUCCESS and "daily_stress" not in result.endpoints_failed       # 404 = nicht verfuegbar
    assert len(gets(fake, E17)) == 3
    disabled = pg.rows("sync_state")[0]["disabled_endpoints"]
    assert list(disabled) == ["daily_stress"] and "404" in disabled["daily_stress"]
    pipe2, fake2, _ = make_pipeline(w, pg=pg, cfg=CFG)
    pipe2.run("sync")
    assert gets(fake2, E17) == []                                        # bleibt abgeschaltet


def test_stress_score_falls_back_to_heart_rate_when_e17_is_unavailable(make_pipeline) -> None:
    pipe, _, pg = make_pipeline(world(60, with_stress=False), cfg=CFG)
    pipe.run("sync")
    rows = by_date(pg)
    assert rows[TODAY.isoformat()]["stress_score"] is not None
    assert any(r["metric"] == "stress" for r in pg.rows("intraday_series"))      # Quelle B (HF - RHR_14)


def test_e17_data_resets_the_failure_streak(make_pipeline) -> None:
    w = world(60)
    fake = FakeGarmin(now=NOW.timestamp())
    w.install(fake)
    inner = fake.routes["/wellness-service/wellness/dailyStress/*"]
    fake.route("/wellness-service/wellness/dailyStress/*",
               lambda p, q: Resp(404) if (TODAY - date.fromisoformat(p.rsplit("/", 1)[-1])).days in (0, 1, 3, 4) else inner(p, q))
    pipe, _, pg = make_pipeline(None, fake=fake, cfg=CFG)
    pipe.run("sync")
    assert pg.rows("sync_state")[0]["disabled_endpoints"] == {}


def test_e17_data_beats_heart_rate_source(make_pipeline) -> None:
    pipe, _, pg = make_pipeline(world(30), cfg=CFG)
    pipe.run("sync")
    stress = [r for r in pg.rows("intraday_series") if r["metric"] == "stress" and r["date"] == TODAY.isoformat()]
    assert len(stress) == 1 and all(v is None or 0 <= v <= 300 for v in stress[0]["values"])
    assert by_date(pg)[TODAY.isoformat()]["stress_score"] is not None


# ------------------------------------------------------------------------------ Schlaf noch nicht da
def test_today_without_sleep_awaits_sleep_and_is_completed_later(make_pipeline) -> None:
    early = world(40, sleep_today=False)
    pipe, _, pg = make_pipeline(early, cfg=CFG)
    r1 = pipe.run("sync")
    assert r1.status == SUCCESS and "sleep" not in r1.endpoints_failed       # 404 ist kein Fehler
    today = by_date(pg)[TODAY.isoformat()]
    assert S.F_AWAITING_SLEEP in today["data_flags"] and today["recovery"] is None
    assert today["strain_target_low"] is not None and today["sleep_need_tonight_min"] is not None
    assert by_date(pg)[(TODAY - timedelta(days=1)).isoformat()]["recovery"] is not None

    later = NOW + timedelta(hours=2)
    pipe2, _, _ = make_pipeline(world(40, sleep_today=True), pg=pg, cfg=CFG, now=later)
    assert pipe2.run("sync").status == SUCCESS
    done = by_date(pg)[TODAY.isoformat()]
    assert S.F_AWAITING_SLEEP not in done["data_flags"] and 1 <= done["recovery"] <= 99
    assert done["sleep_performance"] is not None and done["sleep_asleep_min"] is not None


# ------------------------------------------------------------------------------ rescore / reparse
def test_rescore_recomputes_without_garmin_and_respects_new_settings(make_pipeline) -> None:
    w = world(40)
    pipe, _, pg = make_pipeline(w, cfg=CFG)
    pipe.run("sync")
    before = by_date(pg)
    raw_cols = ("hrv_ms", "steps", "resting_hr", "sleep_asleep_min", "body_battery_max")
    pg.rows("settings")[0].update(sex="female", max_hr=170, base_sleep_need_min=540)
    pipe2, fake2, _ = make_pipeline(None, pg=pg, cfg=CFG, now=NOW + timedelta(hours=1))
    r = pipe2.run("rescore")
    assert r.status == SUCCESS and fake2.calls == [] and r.requests == 0
    after = by_date(pg)
    assert set(after) == set(before) and r.days_scored == len(before)
    for d in before:
        for c in raw_cols:
            assert after[d][c] == before[d][c], (d, c)
    active = [d for d in before if before[d]["strain"] and before[d]["strain"] > 5]
    assert active and any(after[d]["strain"] != before[d]["strain"] for d in active)
    assert after[TODAY.isoformat()]["sleep_need_min"] > before[TODAY.isoformat()]["sleep_need_min"] + 30    # Basis 540
    assert last_run(pg)["mode"] == "rescore" and last_run(pg)["garmin_requests"] == 0


def test_rescore_is_deterministic(make_pipeline) -> None:
    pipe, _, pg = make_pipeline(world(30), cfg=CFG)
    pipe.run("sync")
    make_pipeline(None, pg=pg, cfg=CFG)[0].run("rescore")
    first = stable(pg, "daily_metrics")
    make_pipeline(None, pg=pg, cfg=CFG)[0].run("rescore")
    assert stable(pg, "daily_metrics") == first


def test_reparse_rebuilds_columns_from_raw_payloads(make_pipeline) -> None:
    w = world(30)
    pipe, _, pg = make_pipeline(w, cfg=CFG)
    pipe.run("sync")
    day = TODAY.isoformat()
    assert by_date(pg)[day]["sleep_asleep_min"] != 401
    raw = next(r for r in pg.rows("raw_payloads") if r["endpoint"] == "sleep" and r["date"] == day)
    raw["payload"]["dailySleepDTO"]["sleepTimeSeconds"] = 401 * 60       # Parser-Korrektur simulieren
    live = next(r for r in pg.rows("daily_metrics") if r["date"] == day)
    live["sleep_asleep_min"] = 1                                          # kaputter Altwert
    pipe2, fake2, _ = make_pipeline(None, pg=pg, cfg=CFG)
    r = pipe2.run("reparse")
    assert r.status == SUCCESS and fake2.calls == [] and r.requests == 0
    row = by_date(pg)[day]
    assert row["sleep_asleep_min"] == 401 and row["hrv_ms"] == SENTINEL_HRV and row["steps"] == SENTINEL_STEPS
    assert last_run(pg)["mode"] == "reparse"


def test_reparse_with_empty_database_is_harmless(make_pipeline) -> None:
    pipe, fake, pg = make_pipeline(None, cfg=CFG)
    r = pipe.run("reparse")
    assert r.status == SUCCESS and r.days_scored == 0 and fake.calls == []
    assert pg.rows("daily_metrics") == []


def test_unknown_mode_fails_cleanly(make_pipeline) -> None:
    pipe, _, pg = make_pipeline(None, cfg=CFG)
    r = pipe.run("nonsense")
    assert r.status == FAILED and r.exit_code == 1 and "ValueError" in (r.error_text or "")
    assert "nonsense" not in (r.error_text or "")                        # Meldungstexte fremder Ausnahmen werden nie uebernommen
    assert last_run(pg)["status"] == FAILED


# ------------------------------------------------------------------------------ Nutzereingaben bleiben unberuehrt
def test_sync_never_touches_user_input_tables(make_pipeline) -> None:
    w = world(40)
    pipe, _, pg = make_pipeline(w, cfg=CFG)
    pipe.run("sync")
    pg.rows("settings")[0].update(sex="female", age=18, max_hr=185, garmin_key_expires_on="2027-01-31")
    qid = pg.rows("journal_questions")[0]["id"]
    pg.tables["journal_entries"].append({"user_id": OWNER, "date": (TODAY - timedelta(days=3)).isoformat(),
                                         "question_id": qid, "answer": True, "updated_at": "2026-11-26T20:00:00Z"})
    pg.tables["events"].append({"id": "e1", "user_id": OWNER, "start_date": "2026-11-20", "end_date": None,
                                "type": "exam", "label": "Klausur", "note": None, "created_at": "2026-11-01T00:00:00Z"})
    snap = {t: [dict(r) for r in pg.rows(t)] for t in ("settings", "journal_entries", "events")}
    for mode in ("sync", "rescore", "reparse"):
        make_pipeline(w, pg=pg, cfg=CFG)[0].run(mode)
    for t, rows in snap.items():
        assert pg.rows(t) == rows, f"{t} wurde vom Sync veraendert"
    questions = pg.rows("journal_questions")
    assert len(questions) == 8


def test_journal_impacts_pair_answers_with_next_day_recovery(make_pipeline) -> None:
    w = world(60)
    pipe, _, pg = make_pipeline(w, cfg=CFG)
    pipe.run("sync")
    qid = pg.rows("journal_questions")[0]["id"]
    for k in range(2, 30):
        pg.tables["journal_entries"].append({
            "user_id": OWNER, "date": (TODAY - timedelta(days=k)).isoformat(), "question_id": qid,
            "answer": k % 2 == 0, "updated_at": "2026-11-26T20:00:00Z"})
    inactive = pg.rows("journal_questions")[1]
    inactive["active"] = False
    later = NOW + timedelta(hours=1)
    make_pipeline(w, pg=pg, cfg=CFG, now=later)[0].run("rescore")
    impacts = {r["question_id"]: r for r in pg.rows("journal_impacts")}
    assert len(impacts) == 8
    assert impacts[inactive["id"]]["computed_at"] == "2026-11-29T08:00:00Z"           # inaktive Frage wird nicht mehr berechnet
    assert impacts[qid]["computed_at"] == "2026-11-29T09:00:00Z"
    row = impacts[qid]
    assert row["n_yes"] + row["n_no"] == 28 and row["n_yes"] == 14 and row["window_days"] == 90
    assert row["category"] in ("none", "slight_pos", "slight_neg", "strong_pos", "strong_neg")
    assert row["diff"] == pytest.approx(row["mean_yes"] - row["mean_no"], abs=0.11)
    others = [r for q, r in impacts.items() if q not in (qid, inactive["id"])]
    assert others and all(r["category"] == "insufficient" for r in others)


# ------------------------------------------------------------------------------ Aufraeumen
def test_cleanup_removes_only_old_big_raw_payloads(make_pipeline) -> None:
    pipe, _, pg = make_pipeline(world(10), cfg=CFG)
    old = (TODAY - timedelta(days=200)).isoformat()
    for ep in ("heart_rate", "daily_stress", "body_battery", "sleep"):
        pg.tables["raw_payloads"].append({"user_id": OWNER, "endpoint": ep, "date": old,
                                          "fetched_at": "2026-01-01T00:00:00Z", "payload": {}})
    for i in range(8):
        pg.tables["probe_dumps"].append({"id": 100 + i, "user_id": OWNER, "for_date": old,
                                         "created_at": "2026-01-01T00:00:00Z", "payload": {}})
    pipe.run("sync")
    left = {(r["endpoint"], r["date"]) for r in pg.rows("raw_payloads")}
    assert [("sleep", old)] == [x for x in left if x[1] == old]
    assert sorted(r["id"] for r in pg.rows("probe_dumps")) == [103, 104, 105, 106, 107]       # letzte 5 bleiben


# ------------------------------------------------------------------------------ Supabase-Ausfall
def test_supabase_outage_fails_with_exit_1_and_retries(make_pipeline) -> None:
    pipe, fake, pg = make_pipeline(world(10), cfg=CFG)
    pg.fail("POST", "daily_metrics", 503, times=50, body={"message": "service unavailable"})
    r = pipe.run("sync")
    assert r.status == FAILED and r.exit_code == 1 and "503" in (r.error_text or "")
    assert len([c for c in pg.calls if c[0] == "POST" and c[1].endswith("daily_metrics")]) == 3      # 1 + 2 Wiederholungen
    assert last_run(pg)["status"] == FAILED


def test_invalid_timezone_in_settings_falls_back_to_berlin(make_pipeline) -> None:
    pipe, _, pg = make_pipeline(world(10), cfg=CFG)
    pg.tables["settings"].append({"user_id": OWNER, "sex": "male", "base_sleep_need_min": 480,
                                  "wake_time_weekday": "06:30:00", "wake_time_weekend": "08:30:00",
                                  "sleep_goal_pct": 100, "baseline_window_days": 14,
                                  "timezone": "Mars/Olympus", "updated_at": "2026-01-01T00:00:00Z"})
    assert pipe.run("sync").status == SUCCESS
    assert by_date(pg)[TODAY.isoformat()]["steps"] == SENTINEL_STEPS


def test_parse_warnings_are_stored_as_endpoint_field_counts(make_pipeline) -> None:
    w = world(10)
    fake = FakeGarmin(now=NOW.timestamp())
    w.install(fake)
    fake.route(E5, {"voellig": {"anderes": SENTINEL_HRV}, "steps": SENTINEL_STEPS})
    pipe, _, pg = make_pipeline(None, fake=fake, cfg=CFG)
    r = pipe.run("sync")
    warnings = last_run(pg)["parse_warnings"]
    assert warnings == r.parse_warnings and any(w_["endpoint"] == "sleep" for w_ in warnings)
    assert all(set(w_) == {"endpoint", "field", "count"} for w_ in warnings)
    assert str(SENTINEL_HRV) not in str(warnings) and str(SENTINEL_STEPS) not in str(warnings)


# ------------------------------------------------------------------------------ Zeitumstellung (SPEC 10, Risiko 8)
@pytest.mark.parametrize("day,start_utc,valid_slots", [
    (date(2026, 3, 29), "2026-03-28T23:00:00Z", 690),     # 23-h-Tag: die letzten 30 Slots gehoeren schon zum 30.03.
    (date(2026, 10, 25), "2026-10-24T22:00:00Z", 720),    # 25-h-Tag: das 24-h-Raster endet vor Tagesende
])
def test_run_on_a_dst_day(make_pipeline, day: date, start_utc: str, valid_slots: int) -> None:
    from datetime import datetime, timezone
    now = datetime(day.year, day.month, day.day, 20, 0, tzinfo=timezone.utc)
    w = World(day - timedelta(days=20), day, today=day)
    pipe, _, pg = make_pipeline(w, cfg=CFG, now=now)
    result = pipe.run("sync")
    assert result.status == SUCCESS
    hr = next(r for r in pg.rows("intraday_series") if r["date"] == day.isoformat() and r["metric"] == "hr")
    assert hr["start_at"] == start_utc and len(hr["values"]) == 720
    assert sum(v is not None for v in hr["values"]) == valid_slots
    assert hr["values"][valid_slots - 1] is not None
    if valid_slots < 720:
        assert hr["values"][valid_slots] is None
    row = by_date(pg)[day.isoformat()]
    assert row["strain"] is not None and row["sleep_asleep_min"] is not None and row["recovery"] is not None
    nxt = by_date(pg).get((day + timedelta(days=1)).isoformat())
    assert nxt is None                                                       # nichts aus der Zukunft erfunden
