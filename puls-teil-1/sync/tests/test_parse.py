"""Defensiver Parser (SPEC 4.5): Fixtures shape_a/shape_b, Muell, echte Probe-Dateien (falls vorhanden)."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from sync import parse as P
from sync.pipeline import route_parse

FIX = Path(__file__).parent / "fixtures"
EXPECTED = json.loads((FIX / "expected.json").read_text(encoding="utf-8"))
DAY = date.fromisoformat(EXPECTED["day"])
BERLIN = ZoneInfo("Europe/Berlin")
# SPEC 4.5: Plausibilitaetsgrenzen je Spalte (ausserhalb -> None)
COLUMN_RANGES: dict[str, tuple[float, float]] = {
    "resting_hr": (25, 120), "hrv_ms": (5, 300), "hrv_weekly_avg_ms": (5, 300), "respiration_rate": (5, 40),
    "spo2_avg": (70, 100), "spo2_min": (70, 100), "steps": (0, 150_000),
    "sleep_asleep_min": (0, 1200), "sleep_light_min": (0, 1200), "sleep_deep_min": (0, 1200),
    "sleep_rem_min": (0, 1200), "sleep_awake_min": (0, 1200), "sleep_in_bed_min": (0, 1200), "nap_min": (0, 1200),
    "body_battery_min": (0, 100), "body_battery_max": (0, 100),
    "garmin_stress_avg": (0, 100), "garmin_stress_max": (0, 100), "garmin_sleep_score": (0, 100),
}
ENDPOINT_FILES = [
    P.EP_DAILY_SUMMARIES, P.EP_STEPS, P.EP_STRESS_SUMMARY, P.EP_SLEEP_SUMMARIES, P.EP_SLEEP, P.EP_HRV_SUMMARIES,
    P.EP_HRV, P.EP_HEART_RATE, P.EP_BODY_BATTERY, P.EP_SPO2, P.EP_ACTIVITIES, P.EP_ACTIVITY_DETAIL,
    P.EP_VO2MAX, P.EP_FITNESS_AGE, P.EP_HR_ZONES, P.EP_DAILY_STRESS,
]


def load(shape: str, endpoint: str) -> Any:
    return json.loads((FIX / shape / f"{endpoint}.json").read_text(encoding="utf-8"))


def run(endpoint: str, payload: Any, ctx: P.ParseCtx | None = None, day: date = DAY) -> tuple[P.Parsed, P.ParseCtx]:
    ctx = ctx or P.ParseCtx("Europe/Berlin")
    if endpoint == P.EP_ACTIVITY_DETAIL:
        return P.parse_activity_zones(payload, ctx), ctx
    parsed = route_parse(endpoint, payload, day, ctx)
    assert parsed is not None, endpoint
    return parsed, ctx


def _eq(got: Any, want: Any) -> bool:
    if isinstance(want, float) or isinstance(got, float):
        return got is not None and abs(float(got) - float(want)) < 1e-6
    return got == want


def _norm(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    return value


def assert_cols(got: dict[str, Any], want: dict[str, Any], where: str) -> None:
    for key, expected in want.items():
        assert key in got, f"{where}: Spalte {key} fehlt (vorhanden: {sorted(got)})"
        actual = _norm(got[key])
        assert _eq(actual, expected), f"{where}.{key}: {actual!r} != {expected!r}"


def raster_equals(got: list[int | None] | None, want: dict[str, int], n_slots: int, where: str) -> None:
    assert got is not None, f"{where}: kein Raster"
    assert len(got) == n_slots
    for slot, value in enumerate(got):
        assert value == want.get(str(slot)), f"{where}: Slot {slot} {value!r} != {want.get(str(slot))!r}"


# -------------------------------------------------------------------------------------- Fixtures
@pytest.mark.parametrize("shape", ["shape_a", "shape_b"])
class TestShapes:
    def test_daily_like_endpoints(self, shape: str) -> None:
        for ep in (P.EP_DAILY_SUMMARIES, P.EP_STEPS, P.EP_STRESS_SUMMARY, P.EP_SLEEP_SUMMARIES, P.EP_HRV_SUMMARIES):
            parsed, _ = run(ep, load(shape, ep))
            for day_text, want in EXPECTED[ep].items():
                assert_cols(parsed.days.get(date.fromisoformat(day_text), {}), want, f"{shape}/{ep}/{day_text}")

    def test_sleep(self, shape: str) -> None:
        parsed, _ = run(P.EP_SLEEP, load(shape, P.EP_SLEEP))
        assert_cols(parsed.days[DAY], EXPECTED["sleep"], f"{shape}/sleep")

    def test_hrv(self, shape: str) -> None:
        parsed, _ = run(P.EP_HRV, load(shape, P.EP_HRV))
        assert_cols(parsed.days[DAY], EXPECTED["hrv"], f"{shape}/hrv")

    def test_heart_rate(self, shape: str) -> None:
        parsed, _ = run(P.EP_HEART_RATE, load(shape, P.EP_HEART_RATE))
        assert parsed.days[DAY]["resting_hr"] == EXPECTED["heart_rate"]["resting_hr"]
        raster_equals(parsed.series.get(("hr", DAY)), EXPECTED["heart_rate"]["raster"], P.HR_SLOTS, f"{shape}/hr")

    def test_stress_series_negative_values_become_gaps(self, shape: str) -> None:
        parsed, _ = run(P.EP_DAILY_STRESS, load(shape, P.EP_DAILY_STRESS))
        raster = parsed.series[("stress_raw", DAY)]
        raster_equals(raster, EXPECTED["daily_stress"]["raster"], P.STRESS_SLOTS, f"{shape}/stress")
        assert raster[230] is None and raster[231] is None          # negativ = nicht messbar

    def test_body_battery(self, shape: str) -> None:
        parsed, _ = run(P.EP_BODY_BATTERY, load(shape, P.EP_BODY_BATTERY))
        want = dict(EXPECTED["body_battery"][EXPECTED["day"]])
        raster = want.pop("raster")
        assert_cols(parsed.days[DAY], want, f"{shape}/body_battery")
        raster_equals(parsed.series.get(("body_battery", DAY)), raster, P.BB_SLOTS, f"{shape}/bb")

    def test_spo2(self, shape: str) -> None:
        parsed, _ = run(P.EP_SPO2, load(shape, P.EP_SPO2))
        assert_cols(parsed.days[DAY], EXPECTED["spo2"], f"{shape}/spo2")

    def test_activities(self, shape: str) -> None:
        parsed, _ = run(P.EP_ACTIVITIES, load(shape, P.EP_ACTIVITIES))
        assert len(parsed.activities) == len(EXPECTED["activities"])
        for want in EXPECTED["activities"]:
            got = next(a for a in parsed.activities if a["garmin_activity_id"] == want["garmin_activity_id"])
            want = dict(want)
            zones = want.pop("garmin_zone_s_a", None)
            want["date"] = date.fromisoformat(want["date"])
            assert_cols(got, want, f"{shape}/activity")
            if zones is not None and shape == "shape_a":          # `_a`: Zonenfelder nur in shape_a
                assert got["garmin_zone_s"] == zones
            if shape == "shape_b":
                assert got["garmin_zone_s"] is None                # nicht vorhanden -> None, kein Raten

    def test_activity_detail_zones(self, shape: str) -> None:
        parsed, _ = run(P.EP_ACTIVITY_DETAIL, load(shape, P.EP_ACTIVITY_DETAIL))
        assert parsed.scalars["garmin_zone_s"] == EXPECTED["activity_detail"]["garmin_zone_s"]

    def test_scalars(self, shape: str) -> None:
        assert run(P.EP_VO2MAX, load(shape, P.EP_VO2MAX))[0].scalars["vo2max"] == pytest.approx(EXPECTED["vo2max"])
        assert run(P.EP_FITNESS_AGE, load(shape, P.EP_FITNESS_AGE))[0].scalars["garmin_fitness_age"] == \
            pytest.approx(EXPECTED["fitness_age"])
        assert run(P.EP_HR_ZONES, load(shape, P.EP_HR_ZONES))[0].scalars["max_hr"] == EXPECTED["heart_rate_zones"]["max_hr"]

    def test_all_values_within_plausible_ranges(self, shape: str) -> None:
        for ep in ENDPOINT_FILES:
            parsed, _ = run(ep, load(shape, ep))
            for d, cols in parsed.days.items():
                for name, val in cols.items():
                    if name in COLUMN_RANGES and val is not None:
                        lo, hi = COLUMN_RANGES[name]
                        assert lo <= val <= hi, f"{shape}/{ep}/{name}={val}"


def test_shape_b_exercises_defensive_paths() -> None:
    """shape_b nutzt ms-Werte, Zahlen als Text und lokale Zeitstempel: der Parser meldet das als Warnung ohne Wert."""
    _, ctx = run(P.EP_SLEEP, load("shape_b", P.EP_SLEEP))
    kinds = {w["field"].split(":")[-1] for w in ctx.warnings()}
    assert "unit_guess" in kinds


def test_shape_a_and_b_agree_on_every_endpoint() -> None:
    for ep in ENDPOINT_FILES:
        a, _ = run(ep, load("shape_a", ep))
        b, _ = run(ep, load("shape_b", ep))
        assert {d: {k: _norm(v) for k, v in c.items()} for d, c in a.days.items()} == \
               {d: {k: _norm(v) for k, v in c.items()} for d, c in b.days.items()}, ep
        assert a.series == b.series, ep
        assert a.scalars == b.scalars, ep


# -------------------------------------------------------------------------------------- Muell
GARBAGE = sorted((FIX / "garbage").glob("*.json"))


@pytest.mark.parametrize("path", [p for p in GARBAGE if p.stem != "outliers"], ids=lambda p: p.stem)
@pytest.mark.parametrize("endpoint", ENDPOINT_FILES)
def test_garbage_never_raises_and_yields_nothing(path: Path, endpoint: str) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    parsed, ctx = run(endpoint, payload)
    assert isinstance(parsed, P.Parsed)
    assert not any(cols for cols in parsed.days.values())
    assert not parsed.series and not parsed.activities and not parsed.scalars
    for line in ctx.log_lines():
        assert not re.search(r"\b42\b", line), line                   # keine Rohwerte in Logzeilen


def test_outliers_are_dropped_not_stored() -> None:
    outliers = json.loads((FIX / "garbage" / "outliers.json").read_text(encoding="utf-8"))
    for ep, payload in outliers.items():
        parsed, ctx = run(ep, payload)
        for d, cols in parsed.days.items():
            for name, val in cols.items():
                if name in COLUMN_RANGES and val is not None:
                    lo, hi = COLUMN_RANGES[name]
                    assert lo <= val <= hi, f"{ep}.{name}={val} ausserhalb {lo}..{hi}"
        for act in parsed.activities:
            assert act["garmin_activity_id"] > 0
        assert not parsed.scalars or all(v is not None for v in parsed.scalars.values())
    sleep, _ = run(P.EP_SLEEP, outliers["sleep"])
    cols = sleep.days.get(DAY, {})
    assert "sleep_asleep_min" not in cols and "sleep_deep_min" not in cols and "sleep_light_min" not in cols
    assert "garmin_sleep_score" not in cols and "respiration_rate" not in cols


def test_garbage_in_every_position_never_raises() -> None:
    junk = [None, [], {}, "", "x", 0, -1, 1e30, float("nan"), True, [None], {"a": {"b": [1, {"c": None}]}},
            {"data": [None, 1, "x"]}, {"dailySleepDTO": None}, {"dailySleepDTO": "x"}, [[]], [[1]], [["a", "b"]]]
    for ep in ENDPOINT_FILES:
        for payload in junk:
            parsed, _ = run(ep, payload)
            assert isinstance(parsed, P.Parsed)


def test_parser_exception_is_swallowed_and_logged_by_type_only(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("geheim-12345")

    monkeypatch.setattr(P, "pick", boom)
    parsed, ctx = run(P.EP_SPO2, {"averageSpO2": 96})
    assert isinstance(parsed, P.Parsed) and not parsed.days
    text = json.dumps(ctx.warnings()) + "\n".join(ctx.log_lines())
    assert "error_RuntimeError" in text and "geheim-12345" not in text


# -------------------------------------------------------------------------------------- Warnungen ohne Werte
def test_missing_fields_are_reported_with_key_names_only() -> None:
    secret_value = 7654321
    payload = {"unbekannterSchluessel": secret_value, "weiterer": {"tief": "geheimerText"}}
    parsed, ctx = run(P.EP_SLEEP, payload)
    lines = "\n".join(ctx.log_lines()) + json.dumps(ctx.warnings())
    assert "unbekannterSchluessel" in lines or "weiterer" in lines          # Schluesselnamen duerfen sein
    assert str(secret_value) not in lines and "geheimerText" not in lines
    for w in ctx.warnings():
        assert set(w) == {"endpoint", "field", "count"} and isinstance(w["count"], int)


def test_warning_counts_aggregate() -> None:
    ctx = P.ParseCtx("Europe/Berlin")
    for _ in range(3):
        run(P.EP_SPO2, {"x": 1}, ctx)
    spo2 = [w for w in ctx.warnings() if w["endpoint"] == P.EP_SPO2]
    assert spo2 and all(w["count"] == 3 for w in spo2)


def test_log_lines_never_contain_payload_values() -> None:
    payload = load("shape_a", P.EP_SLEEP)
    payload = {"unbekannt": payload}                    # alle Kandidaten verfehlen -> viele Misses
    _, ctx = run(P.EP_SLEEP, payload)
    text = "\n".join(ctx.log_lines()) + json.dumps(ctx.warnings())
    for forbidden in ("66.37", "25200", "82", "1795"):
        assert forbidden not in text


# -------------------------------------------------------------------------------------- Einheiten und Zeit
def test_seconds_vs_milliseconds_guess() -> None:
    ctx = P.ParseCtx()
    assert P.pick_seconds({"v": 3600}, ("v",), ctx=ctx) == 3600
    assert P.pick_seconds({"v": 3_600_000}, ("v",), ctx=ctx) == 3600          # > 172800 -> ms
    assert any(w["field"].endswith("unit_guess") for w in ctx.warnings())


def test_pick_minutes_rounds_half_up() -> None:
    ctx = P.ParseCtx()
    assert P.pick_minutes({"v": 90}, ("v",), ctx=ctx) == 2                    # 1,5 min -> 2
    assert P.pick_minutes({"v": 29}, ("v",), ctx=ctx) == 0


def test_round_half_up() -> None:
    assert [P.round_half_up(x) for x in (0.5, 1.5, 2.5, 2.4, 2.6)] == [1, 2, 3, 2, 3]


def test_timestamp_epoch_seconds_vs_ms() -> None:
    a = P.parse_timestamp(1795820400, tz=BERLIN)
    b = P.parse_timestamp(1795820400000, tz=BERLIN)
    assert a == b and a is not None and a.tzinfo is not None
    assert a.astimezone(timezone.utc).isoformat() == "2026-11-27T23:00:00+00:00"       # = 2026-11-28 00:00 MEZ


def test_timestamp_string_formats() -> None:
    iso = P.parse_timestamp("2026-11-28T16:03:21Z", tz=BERLIN)
    naive = P.parse_timestamp("2026-11-28 16:03:21", tz=BERLIN)
    local = P.parse_timestamp("2026-11-28 16:03:21", tz=BERLIN, local=True)
    assert iso == datetime(2026, 11, 28, 16, 3, 21, tzinfo=timezone.utc)
    assert naive == datetime(2026, 11, 28, 16, 3, 21, tzinfo=timezone.utc)          # ohne Offset: UTC
    assert local == datetime(2026, 11, 28, 15, 3, 21, tzinfo=timezone.utc)          # `...Local`: Ortszeit (MEZ)
    assert P.parse_timestamp("kein-datum", tz=BERLIN) is None
    assert P.parse_timestamp(None, tz=BERLIN) is None
    assert P.parse_timestamp(12, tz=BERLIN) is None                           # vor 2000: unplausibel
    assert P.parse_timestamp(True, tz=BERLIN) is None


def test_local_timestamp_is_wall_clock_not_utc() -> None:
    """`...Local` als Epoche = lokale Wanduhr (Garmin-Konvention): 2026-11-28 23:10 lokal -> 22:10Z (MEZ)."""
    wall = datetime(2026, 11, 28, 23, 10, tzinfo=timezone.utc).timestamp()
    ts = P.parse_timestamp(wall * 1000, tz=BERLIN, local=True)
    assert ts is not None and ts.astimezone(timezone.utc).isoformat() == "2026-11-28T22:10:00+00:00"


@pytest.mark.parametrize("day,utc", [
    (date(2026, 3, 29), "2026-03-28T23:00:00+00:00"),     # Tag der Umstellung auf Sommerzeit: 00:00 noch MEZ
    (date(2026, 10, 25), "2026-10-24T22:00:00+00:00"),    # Tag der Rueckstellung: 00:00 noch MESZ
    (date(2026, 7, 1), "2026-06-30T22:00:00+00:00"),
    (date(2026, 11, 28), "2026-11-27T23:00:00+00:00"),
])
def test_local_midnight_and_dst(day: date, utc: str) -> None:
    mid = P.local_midnight(day, BERLIN)
    assert mid.astimezone(timezone.utc).isoformat() == utc
    assert mid.astimezone(BERLIN).hour == 0 and mid.astimezone(BERLIN).date() == day


def test_raster_dst_days_keep_slot_counts() -> None:
    """Auch an 23/25-h-Tagen bleiben es 720 (HF) bzw. 480 (Stress) Slots; Slot 0 ist lokale Mitternacht."""
    for day in (date(2026, 3, 29), date(2026, 10, 25)):
        start = P.local_midnight(day, BERLIN)
        r = P.rasterize([(start, 80.0)], start, P.HR_STEP_S, P.HR_SLOTS)
        assert len(r) == 720 and r[0] == 80 and r[1] is None


def test_spring_forward_day_does_not_swallow_next_day_samples() -> None:
    """23-h-Tag: Samples ab lokaler Mitternacht des Folgetags gehoeren nicht in das Raster dieses Tages."""
    from datetime import timedelta
    day = date(2026, 3, 29)
    start = P.local_midnight(day, BERLIN)
    inside = start + timedelta(hours=22, minutes=58)       # 23:58 Ortszeit (nach Umstellung 22 h 58 min spaeter)
    next_day = start + timedelta(hours=23, minutes=30)     # 00:30 Ortszeit am 30.03.
    ms = lambda t: int(t.timestamp() * 1000)               # noqa: E731
    payload = {"restingHeartRate": 55, "heartRateValues": [[ms(inside), 61], [ms(next_day), 99]]}
    parsed, _ = run(P.EP_HEART_RATE, payload, day=day)
    raster = parsed.series[("hr", day)]
    assert 61 in raster and 99 not in raster


def test_rasterize_averages_and_ignores_out_of_day() -> None:
    start = datetime(2026, 11, 28, 0, 0, tzinfo=timezone.utc)
    from datetime import timedelta
    samples = [(start + timedelta(seconds=s), v) for s, v in [(0, 60), (60, 61), (119, 62), (120, 90), (-1, 5), (86400, 5)]]
    r = P.rasterize(samples, start, 120, 720)
    assert r[0] == 61 and r[1] == 90 and r[2] is None and len(r) == 720
    assert sum(v is not None for v in r) == 2


def test_body_battery_takes_first_numeric_after_timestamp() -> None:
    ts = int(datetime(2026, 11, 28, 6, tzinfo=BERLIN).timestamp() * 1000)
    for entry in ([ts, 55], [ts, 55, 1.0], [ts, "MEASURED", 55, 1.0]):
        parsed, _ = run(P.EP_BODY_BATTERY, {"calendarDate": "2026-11-28", "bodyBatteryValuesArray": [entry]})
        assert parsed.series[("body_battery", DAY)][P.BB_SLOTS // 4] == 55, entry


@pytest.mark.parametrize("date_key", ["calendarDate", "date", "summaryDate", "startDate"])
def test_calendar_date_key_variants(date_key: str) -> None:
    for container in ({"data": [{date_key: "2026-11-28", "totalSteps": 100}]}, [{date_key: "2026-11-28", "steps": 100}],
                      {date_key: "2026-11-28", "totalSteps": 100}):
        parsed, _ = run(P.EP_STEPS, container)
        assert parsed.days.get(DAY, {}).get("steps") == 100, container


# -------------------------------------------------------------------------------------- combine_partials
def test_combine_partials_priority() -> None:
    out = P.combine_partials({
        P.EP_DAILY_SUMMARIES: {"resting_hr": 55, "garmin_stress_avg": 20, "body_battery_min": 10},
        P.EP_HEART_RATE: {"resting_hr": 51},
        P.EP_SLEEP: {"resting_hr": 53, "hrv_ms": 60.0},
        P.EP_HRV: {"hrv_ms": 66.4},
        P.EP_STRESS_SUMMARY: {"garmin_stress_avg": 33},
        P.EP_BODY_BATTERY: {"body_battery_min": 40},
    })
    assert out["resting_hr"] == 51                       # E8 > E1 > E5 > E4
    assert out["hrv_ms"] == 66.4                         # E6 > E7 > E5 > E4 -> hier E7 vor E5
    assert out["garmin_stress_avg"] == 33                # E3 > E1
    assert out["body_battery_min"] == 10                 # E1 > E9


def test_combine_partials_skips_none_and_keeps_lower_priority() -> None:
    out = P.combine_partials({P.EP_HEART_RATE: {"resting_hr": None}, P.EP_DAILY_SUMMARIES: {"resting_hr": 55}})
    assert out["resting_hr"] == 55
    assert P.combine_partials({}) == {}


# -------------------------------------------------------------------------------------- Echte Probe-Dateien
REAL = sorted(p for p in (FIX / "real").glob("*.json"))


@pytest.mark.skipif(not REAL, reason="sync/tests/fixtures/real/ ist leer - echte Probe-Datei des Nutzers fehlt, "
                                     "Test wird uebersprungen (SPEC 9.1)")
@pytest.mark.parametrize("path", REAL, ids=lambda p: p.name)
def test_real_probe_files_parse_without_error(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    endpoints = data.get("endpoints", data) if isinstance(data, dict) else {}
    seen = 0
    for name, entry in endpoints.items():
        payload = entry.get("payload", entry.get("sample", entry)) if isinstance(entry, dict) else entry
        if name in ENDPOINT_FILES:
            parsed, ctx = run(name, payload)
            assert isinstance(parsed, P.Parsed)
            seen += 1
    assert seen >= 1, "keine bekannten Endpunkte in der Probe-Datei"
