"""Grenz- und Sonderfaelle des Scorings: leere Eingaben, Floors, Flags, Determinismus, Zeitumstellung."""

from __future__ import annotations

import copy
import dataclasses
import json
import math
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from sync import models
from sync import scoring as S

TZ = ZoneInfo("Europe/Berlin")
TODAY = date(2026, 11, 29)
YESTERDAY = TODAY - timedelta(days=1)
EMPTY = S.BaselineStat(0, None, None)


def stat(n: int, mean: float, sd: float | None) -> S.BaselineStat:
    return S.BaselineStat(n, mean, sd)


# ------------------------------------------------------------------------- Baseline
def test_baseline_empty_and_none_only() -> None:
    assert S.baseline_stat([]) == S.BaselineStat(0, None, None)
    assert S.baseline_stat([None, None]) == S.BaselineStat(0, None, None)
    assert S.baseline_stat([float("nan"), float("inf")]).n == 0


def test_baseline_single_value_has_no_sd_and_uses_floor() -> None:
    b = S.baseline_stat([52.0])
    assert (b.n, b.mean, b.sd) == (1, 52.0, None)
    assert b.sd_eff(1.5) == 1.5


def test_baseline_sample_sd_and_log_transform() -> None:
    b = S.baseline_stat([48, 52])
    assert b.sd == pytest.approx(math.sqrt(8.0))                       # Stichproben-SD (n-1)
    lb = S.baseline_stat([50, 60, 0, -3, None], log=True)               # <= 0 wird verworfen
    assert lb.n == 2 and lb.mean == pytest.approx((math.log(50) + math.log(60)) / 2)


def test_sd_floor_applies_when_variance_is_zero() -> None:
    flat = stat(14, 52.0, 0.0)
    assert flat.sd_eff(1.5) == 1.5
    r = S.compute_recovery(hrv_ms=None, resting_hr=49.0, respiration=None, sleep_performance=None,
                           base_hrv=EMPTY, base_rhr=flat, base_resp=EMPTY)
    assert r.z["rhr"] == pytest.approx(3.0 / 1.5) and r.recovery is not None   # Division durch Floor, nicht durch 0


# ------------------------------------------------------------------------- Recovery
def test_recovery_formula_bounds_and_monotonic() -> None:
    assert S.recovery_from_composite(100) == 99 and S.recovery_from_composite(-100) == 1
    values = [S.recovery_from_composite(c / 10) for c in range(-30, 31)]
    assert values == sorted(values) and all(1 <= v <= 99 for v in values)
    assert S.recovery_from_composite(0.0) == 56 and isinstance(S.recovery_from_composite(0.0), int)


def test_recovery_z_is_clamped_to_three() -> None:
    base = stat(14, math.log(70), 0.1)
    huge = S.compute_recovery(hrv_ms=70 * math.exp(5.0), resting_hr=None, respiration=None, sleep_performance=None,
                              base_hrv=base, base_rhr=EMPTY, base_resp=EMPTY)
    assert huge.z["hrv"] == 3.0
    tiny = S.compute_recovery(hrv_ms=70 * math.exp(-5.0), resting_hr=None, respiration=None, sleep_performance=None,
                              base_hrv=base, base_rhr=EMPTY, base_resp=EMPTY)
    assert tiny.z["hrv"] == -3.0
    assert 1 <= tiny.recovery < huge.recovery <= 99


def test_recovery_needs_baseline_of_four_days() -> None:
    short = S.compute_recovery(hrv_ms=70, resting_hr=50, respiration=None, sleep_performance=None,
                               base_hrv=stat(3, math.log(70), 0.1), base_rhr=stat(3, 52, 2), base_resp=EMPTY)
    assert short.recovery is None and S.F_BASELINE_INSUFFICIENT in short.flags
    four = S.compute_recovery(hrv_ms=70, resting_hr=50, respiration=None, sleep_performance=None,
                              base_hrv=stat(4, math.log(70), 0.1), base_rhr=stat(4, 52, 2), base_resp=EMPTY)
    assert four.recovery is not None and S.F_BASELINE_PROVISIONAL in four.flags
    seven = S.compute_recovery(hrv_ms=70, resting_hr=50, respiration=None, sleep_performance=None,
                               base_hrv=stat(7, math.log(70), 0.1), base_rhr=stat(7, 52, 2), base_resp=EMPTY)
    assert S.F_BASELINE_PROVISIONAL not in seven.flags


def test_recovery_renormalizes_weights() -> None:
    both = S.compute_recovery(hrv_ms=70, resting_hr=52, respiration=None, sleep_performance=None,
                              base_hrv=stat(14, math.log(70), 0.1), base_rhr=stat(14, 52, 2), base_resp=EMPTY)
    assert both.composite == pytest.approx(0.0, abs=1e-9)
    hrv_only = S.compute_recovery(hrv_ms=70 * math.exp(0.1), resting_hr=None, respiration=None, sleep_performance=None,
                                  base_hrv=stat(14, math.log(70), 0.1), base_rhr=EMPTY, base_resp=EMPTY)
    assert hrv_only.composite == pytest.approx(1.0)                        # Gewicht 0,55 -> renormiert auf 1


@pytest.mark.parametrize("bad", [0, -5, float("nan"), None])
def test_recovery_ignores_unusable_hrv(bad) -> None:
    r = S.compute_recovery(hrv_ms=bad, resting_hr=50, respiration=None, sleep_performance=None,
                           base_hrv=stat(14, math.log(70), 0.1), base_rhr=stat(14, 52, 2), base_resp=EMPTY)
    assert S.F_NO_HRV in r.flags and "hrv" not in r.z and r.recovery is not None


# ------------------------------------------------------------------------- Strain
DAY_START = datetime(2026, 11, 20, tzinfo=TZ).astimezone(timezone.utc)


def test_strain_without_any_data() -> None:
    res = S.compute_day_strain(hr_slots=None, activities=[], day_start=DAY_START, rhr14=50, hrmax=200)
    assert res.strain is None and res.trimp is None and res.source is None
    assert S.F_NO_HR_SERIES in res.flags
    res2 = S.compute_day_strain(hr_slots=[None] * 720, activities=[], day_start=DAY_START, rhr14=50, hrmax=200)
    assert res2.strain is None and S.F_NO_HR_SERIES in res2.flags


def test_strain_below_25_percent_hrr_counts_nothing() -> None:
    res = S.compute_day_strain(hr_slots=[62] * 720, activities=[], day_start=DAY_START, rhr14=50, hrmax=200)   # 8 % HRR
    assert res.trimp == 0.0 and res.strain == 0.0 and res.source == "hr_series"


def test_strain_is_capped_at_21_and_hrr_clamped() -> None:
    res = S.compute_day_strain(hr_slots=[260] * 720, activities=[], day_start=DAY_START, rhr14=50, hrmax=200)
    assert res.strain == 21.0
    assert S.hrr_fraction(300, 50, 200) == 1.0 and S.hrr_fraction(40, 50, 200) == 0.0
    assert S.hrr_fraction(120, 200, 200) == 0.0                                   # HRmax <= RHR: kein Absturz


def test_strain_sparse_series_flag_and_gaps_not_interpolated() -> None:
    slots = [None] * 720
    for i in range(100, 150):
        slots[i] = 150
    res = S.compute_day_strain(hr_slots=slots, activities=[], day_start=DAY_START, rhr14=50, hrmax=200)
    assert S.F_HR_SERIES_SPARSE in res.flags
    full = [150] * 720
    assert S.compute_day_strain(hr_slots=full, activities=[], day_start=DAY_START, rhr14=50, hrmax=200).trimp \
        == pytest.approx(res.trimp * 720 / 50, rel=0.01)


def test_strain_fallback_from_garmin_zones() -> None:
    act = S.ActivityInput(1, DAY_START + timedelta(hours=17), 3600, avg_hr=140, garmin_zone_s=(0, 600, 1200, 900, 900, 0))
    res = S.compute_day_strain(hr_slots=None, activities=[act], day_start=DAY_START, rhr14=50, hrmax=200)
    assert res.source == "activities_fallback" and res.strain is not None
    assert res.trimp == pytest.approx(S.DEFAULT.fallback_base_trimp + res.activities[1].trimp, abs=0.02)
    assert res.activities[1].zone_source == "garmin_zones" and res.activities[1].strain_share_pct is not None
    assert S.F_NO_HR_SERIES in res.flags


def test_strain_fallback_from_avg_hr_when_no_zones() -> None:
    act = S.ActivityInput(2, DAY_START + timedelta(hours=17), 3600, avg_hr=150)
    res = S.compute_day_strain(hr_slots=None, activities=[act], day_start=DAY_START, rhr14=50, hrmax=200)
    want = S.trimp_from_avg_hr(150, 3600, rhr=50, hrmax=200, sex="male")
    assert res.source == "activities_fallback" and res.activities[2].trimp == pytest.approx(want, abs=0.01)
    assert res.activities[2].zone_source == "none"


def test_strain_activity_without_any_info_gives_none() -> None:
    act = S.ActivityInput(3, DAY_START + timedelta(hours=17), None)
    res = S.compute_day_strain(hr_slots=None, activities=[act], day_start=DAY_START, rhr14=50, hrmax=200)
    assert res.strain is None and res.source is None


def test_strain_activity_uses_hr_series_inside_its_window() -> None:
    slots = [60] * 720
    for i in range(510, 540):
        slots[i] = 170
    act = S.ActivityInput(4, DAY_START + timedelta(seconds=510 * 120), 3600, avg_hr=100)
    res = S.compute_day_strain(hr_slots=slots, activities=[act], day_start=DAY_START, rhr14=50, hrmax=200)
    a = res.activities[4]
    assert a.zone_source == "hr_series" and a.strain_share_pct is not None and a.strain_share_pct > 90
    assert a.trimp == pytest.approx(res.trimp, rel=0.02)


def test_zone_zero_counts_only_waking_time() -> None:
    """SPEC 5.3: Zone 0 nur ausserhalb des Schlaffensters, Zonen 1-5 ganztaegig."""
    slots = [60] * 720
    for i in range(0, 60):
        slots[i] = 185                                  # 2 h hohe HF im Schlaffenster (z. B. Messartefakt)
    mask = [i < 60 for i in range(720)]
    with_mask = S.compute_day_strain(hr_slots=slots, activities=[], day_start=DAY_START, rhr14=50, hrmax=200,
                                     asleep_mask=mask)
    without = S.compute_day_strain(hr_slots=slots, activities=[], day_start=DAY_START, rhr14=50, hrmax=200)
    assert len(with_mask.zone_seconds) == 6 and with_mask.zone_seconds[5] == 7200      # Zone 5 ganztaegig
    slots2 = [60] * 720
    mask2 = [i < 240 for i in range(720)]                                               # 8 h Schlaf bei Ruhe-HF
    z = S.compute_day_strain(hr_slots=slots2, activities=[], day_start=DAY_START, rhr14=50, hrmax=200,
                             asleep_mask=mask2).zone_seconds
    z_all = S.compute_day_strain(hr_slots=slots2, activities=[], day_start=DAY_START, rhr14=50, hrmax=200).zone_seconds
    assert z_all[0] - z[0] == 240 * 120 and z[1:] == z_all[1:] == [0] * 5
    assert with_mask.trimp == without.trimp                                             # TRIMP unabhaengig von der Maske


def test_zone_boundaries() -> None:
    assert [S.zone_index(f) for f in (0.0, 0.49, 0.5, 0.59, 0.6, 0.7, 0.8, 0.9, 1.0)] == [0, 0, 1, 1, 2, 3, 4, 5, 5]


def test_resolve_max_hr_priority() -> None:
    assert S.resolve_max_hr(188, 195, 30) == (188.0, False)
    assert S.resolve_max_hr(None, 195, 30) == (195.0, False)
    assert S.resolve_max_hr(None, None, 30) == (pytest.approx(208 - 0.7 * 30), True)
    assert S.resolve_max_hr(None, None, None) == (190.0, True)
    assert S.resolve_max_hr(0, float("nan"), None) == (190.0, True)


def test_female_uses_lower_y() -> None:
    assert S.trimp_y("female") < S.trimp_y("male") and S.trimp_y("anything") == S.trimp_y("male")


# ------------------------------------------------------------------------- Schlaf
def test_sleep_helpers_edges() -> None:
    assert S.strain_add(None) == 0.0 and S.strain_add(9.9) == 0.0 and S.strain_add(10.0) == 0.0
    assert S.strain_add(11) == 4.0 and S.strain_add(21) == 44.0
    assert S.strain_add(40) == 45.0                                              # Deckel 45 (erst ab Strain 21,25 wirksam)
    assert S.night_deficit(480, 0, None) == 0.0 and S.night_deficit(480, 0, 500) == 0.0
    assert S.sleep_debt([None, None, None]) == 0.0
    assert S.sleep_debt([200, 200, 200]) == 90.0                                 # Deckel 90
    assert S.sleep_debt([100]) == 50.0                                           # fehlende Naechte = 0
    assert S.nap_credit(None) == 0 and S.nap_credit(-5) == 0 and S.nap_credit(200) == 60
    assert S.compute_sleep_need(480, 45, 90, 0) == 615


def test_sleep_performance_caps_at_100_and_rounds_half_up() -> None:
    assert S.sleep_performance_pct(600, 480) == 100
    assert S.sleep_performance_pct(0, 480) == 0
    assert S.sleep_performance_pct(240.0, 480) == 50
    assert S.sleep_performance_pct(431, 1000) == 43 and S.sleep_performance_pct(430.5, 1000) == 43
    assert S.sleep_performance_pct(100, 0) == 100                                # kein Bedarf: kein Absturz


def test_efficiency_and_restorative() -> None:
    assert S.sleep_efficiency_pct(420, None) is None and S.sleep_efficiency_pct(420, 0) is None
    assert S.sleep_efficiency_pct(420, 450) == 93 and S.sleep_efficiency_pct(500, 450) == 100
    assert S.restorative_pct(90, 90, 420) == 43 and S.restorative_pct(None, 90, 420) is None
    assert S.restorative_pct(90, 90, 0) is None


def test_consistency_edges() -> None:
    assert S.sleep_consistency_score([(660, 1110), (660, 1110)]) is None           # < 3 Naechte
    assert S.sleep_consistency_score([(660, 1110)] * 3) == 100
    spread = S.sleep_consistency_score([(600, 1000), (720, 1200), (660, 1100), (780, 1300)])
    assert spread is not None and 0 <= spread < 60
    assert S.sleep_consistency_score([(0, 0), (900, 900), (0, 0), (900, 900)]) == 0       # Untergrenze


def test_night_minutes_use_local_wall_clock_across_dst() -> None:
    """Nacht zum 29.03.2026 (Umstellung 02:00 -> 03:00): 23:00 Ortszeit -> 06:30 Ortszeit bleibt 660/1110."""
    start = datetime(2026, 3, 28, 23, 0, tzinfo=TZ).astimezone(timezone.utc)
    end = datetime(2026, 3, 29, 6, 30, tzinfo=TZ).astimezone(timezone.utc)
    assert S.night_minutes_rel_noon(date(2026, 3, 29), start, end, TZ) == (660.0, 1110.0)
    start2 = datetime(2026, 10, 24, 23, 0, tzinfo=TZ).astimezone(timezone.utc)
    end2 = datetime(2026, 10, 25, 6, 30, tzinfo=TZ).astimezone(timezone.utc)
    assert S.night_minutes_rel_noon(date(2026, 10, 25), start2, end2, TZ) == (660.0, 1110.0)


# ------------------------------------------------------------------------- Coaching
def test_strain_target_range() -> None:
    lo, hi = S.strain_target(99)
    assert hi - lo == pytest.approx(3.0) and lo >= 0 and hi <= 21
    assert S.strain_target(None) == S.strain_target(50)
    assert S.strain_target(0)[0] == 4.5 and S.strain_target(100)[1] <= 21.0
    assert all(0 <= v <= 21 for v in S.strain_target(1) + S.strain_target(99))


def test_bedtime_wraps_past_midnight_and_rounds_down() -> None:
    assert S.bedtime(time(2, 0), 480, 100, 0.9) == time(17, 5)                   # 02:00 - 8:53,3 h -> Vortag 17:05
    assert S.bedtime(time(6, 30), 540, 100, 0.9) == time(20, 30)                 # 6:30 - 10:00 -> Vortag 20:30
    t = S.bedtime(time(8, 0), 400, 70, 0.98)                                     # 480 - 285,7 = 194,3 -> 190 = 03:10
    assert t == time(3, 10)
    assert S.bedtime("08:00", 400, 70, 0.98) == t and S.bedtime(480, 400, 70, 0.98) == t


def test_mean_efficiency_clamps() -> None:
    assert S.mean_efficiency([]) == 0.90 and S.mean_efficiency([None]) == 0.90
    assert S.mean_efficiency([50, 60]) == 0.80 and S.mean_efficiency([100, 100]) == 0.98
    assert S.mean_efficiency([90, 94]) == pytest.approx(0.92)


# ------------------------------------------------------------------------- Stress
def test_stress_from_daily_avg_uses_floor_and_clamps() -> None:
    assert S.stress_from_daily_avg(30, 30, 0.0) == 1.0
    assert S.stress_from_daily_avg(60, 30, 1.0) == 3.0 and S.stress_from_daily_avg(0, 30, 8) == 0.0
    assert S.stress_from_daily_avg(36, 30, 1.0) == 3.0 and S.stress_from_daily_avg(33, 30, 0.1) == 2.0


def test_stress_baseline_needs_four_days_of_data() -> None:
    mk = lambda v: S.stress_agg("A", [v] * 10)                           # noqa: E731
    assert S.stress_baseline([mk(30)] * 3 + [None] * 5) is None
    mu, sigma, days = S.stress_baseline([mk(30), mk(32), mk(28), mk(30), None])
    assert days == 4 and mu == pytest.approx(30.0) and sigma >= S.DEFAULT.stress_sd_floor


def test_stress_slot_score_clamped_and_summary_counts_high_minutes() -> None:
    assert S.stress_slot_score(100, 30, 8) == 3.0 and S.stress_slot_score(0, 30, 8) == 0.0
    scores = [0.5, 2.0, 2.5, None, 3.0] + [1.0] * 5
    avg, high_min = S.stress_day_summary(scores)
    assert high_min == 9 and avg == S.round1(sum(s for s in scores if s is not None) / 9)   # 3 Slots a 3 min
    assert S.stress_day_summary([None, None]) is None


# ------------------------------------------------------------------------- Health
W = [48.0, 52.0] * 7


def test_health_insufficient_below_seven_days() -> None:
    assert S.health_metric("resting_hr", 70, [50.0] * 6)["status"] == "insufficient"
    status, flags = S.health_monitor({}, {})
    assert status == "insufficient" and len(flags) == 4


def test_health_alert_only_in_the_bad_direction() -> None:
    assert S.health_metric("resting_hr", 40, W)["status"] == "ok"             # sehr niedriger Ruhepuls: nicht schlecht
    assert S.health_metric("resting_hr", 58, W)["status"] == "alert"
    hrv_w = [60.0, 70.0] * 7
    assert S.health_metric("hrv", 200, hrv_w)["status"] == "ok"               # hohe HRV: nicht schlecht
    assert S.health_metric("hrv", 20, hrv_w)["status"] == "alert"
    assert S.health_metric("respiration", 20, [14.0, 15.0] * 7)["status"] == "alert"


def test_health_warn_band_between_2_and_3_sigma() -> None:
    sd = S.baseline_stat(W).sd
    value = 50.0 + 2.5 * sd
    m = S.health_metric("resting_hr", value, W)
    assert m["status"] == "warn" and 2.0 < m["z"] < 3.0


def test_health_spo2_absolute_alert() -> None:
    m = S.health_metric("spo2", 89.0, [96.0, 97.0] * 7)
    assert m["status"] == "alert"
    assert S.health_metric("spo2", 95.0, [96.0, 97.0] * 7)["status"] == "ok"


def test_health_floor_prevents_false_alarm_on_flat_baseline() -> None:
    m = S.health_metric("resting_hr", 53.5, [50.0] * 14)                      # SD 0 -> Floor 2,0: z = 1,75
    assert m["status"] == "ok" and m["z"] == pytest.approx(1.75)


def test_health_monitor_aggregation() -> None:
    windows = {"hrv": [60.0, 70.0] * 7, "resting_hr": W, "respiration": [14.0, 15.0] * 7, "spo2": [96.0, 97.0] * 7}
    ok = S.health_monitor({"hrv": 65, "resting_hr": 50, "respiration": 14.5, "spo2": 96}, windows)
    assert ok[0] == "ok"
    sd = S.baseline_stat(W).sd
    warn_one = S.health_monitor({"hrv": 65, "resting_hr": 50 + 2.5 * sd, "respiration": 14.5, "spo2": 96}, windows)
    assert warn_one[0] == "warn"
    warn_two = S.health_monitor({"hrv": 65, "resting_hr": 50 + 2.5 * sd, "respiration": 17.0, "spo2": 96}, windows)
    assert warn_two[0] == "alert"


# ------------------------------------------------------------------------- Healthspan
def _hs_rows(n: int, **over) -> list[dict]:
    base = {"sleep_asleep_min": 450, "sleep_consistency": 85, "steps": 9000, "resting_hr": 52, "vo2max": 50.0,
            "zone_seconds": [0, 1800, 1800, 1200, 600, 0]}
    base.update(over)
    return [dict(base) for _ in range(n)]


def test_healthspan_needs_14_days_and_three_parts() -> None:
    assert S.healthspan(_hs_rows(13), sex="male", age=35) == (None, None, {})
    score, age, parts = S.healthspan([{"steps": 9000} for _ in range(20)], sex="male", age=35)
    assert score is None and age is None and set(parts) == {"steps"}


def test_healthspan_direction_and_bounds() -> None:
    good, good_age, _ = S.healthspan(_hs_rows(30), sex="male", age=35)
    bad, bad_age, _ = S.healthspan(_hs_rows(30, sleep_asleep_min=300, sleep_consistency=40, steps=1000, resting_hr=80,
                                            vo2max=30.0, zone_seconds=[0] * 6), sex="male", age=35)
    assert 0 <= bad < 0.6 < good <= 1 and good_age < 35 < bad_age
    assert S.healthspan(_hs_rows(30), sex="male", age=None)[1] is None


# ------------------------------------------------------------------------- Journal
def test_journal_impact_thresholds_and_min_group_size() -> None:
    cat = lambda y, n: S.journal_impact(y, n).category                      # noqa: E731
    assert cat([60] * 4, [50] * 10) == "insufficient" and cat([60] * 10, [50] * 4) == "insufficient"
    assert cat([52] * 5, [50] * 5) == "none"
    assert cat([53] * 5, [50] * 5) == "slight_pos" and cat([47] * 5, [50] * 5) == "slight_neg"
    assert cat([58] * 5, [50] * 5) == "strong_pos" and cat([42] * 5, [50] * 5) == "strong_neg"
    res = S.journal_impact([60.0, 62.0], [])
    assert res.diff is None and res.mean_no is None and res.category == "insufficient"


def test_compute_journal_impacts_pairs_answer_with_next_day_recovery() -> None:
    today = date(2026, 11, 29)
    rec = {}
    entries = []
    for k in range(2, 24):
        d = today - timedelta(days=k)
        yes = k % 2 == 0
        entries.append((d, "alk", yes))
        rec[d + timedelta(days=1)] = 40.0 if yes else 60.0
    out = S.compute_journal_impacts(entries, rec, ["alk", "leer"], today=today)
    assert out["alk"].category == "strong_neg" and out["alk"].diff == -20.0
    assert out["leer"].category == "insufficient" and out["leer"].n_yes == 0
    entries.append((today - timedelta(days=200), "alk", True))               # ausserhalb des 90-Tage-Fensters
    rec[today - timedelta(days=199)] = 99.0
    out2 = S.compute_journal_impacts(entries, rec, ["alk"], today=today)
    assert out2["alk"].n_yes == out["alk"].n_yes
    assert "inaktiv" not in S.compute_journal_impacts(entries, rec, ["alk"], today=today)    # nur aktive Fragen


# ------------------------------------------------------------------------- DayScorer: Integration
def make_days(n: int, last: date, **row) -> dict[date, S.DayData]:
    days = {}
    for k in range(n - 1, -1, -1):
        d = last - timedelta(days=k)
        r = {"resting_hr": 52 + (k % 3), "hrv_ms": 62.0 + (k % 5), "respiration_rate": 14.5, "steps": 8000,
             "sleep_asleep_min": 450, "sleep_light_min": 250, "sleep_deep_min": 90, "sleep_rem_min": 110,
             "sleep_awake_min": 25}
        r.update(row)
        days[d] = S.DayData(d, r)
    return days


def score(days, day, **kw):
    return S.score_days(days, [day], kw.pop("settings", S.SettingsRecord()), today=kw.pop("today", TODAY), **kw)[day]


def test_today_without_sleep_is_awaiting_not_missing() -> None:
    days = make_days(10, TODAY)
    days[TODAY].row.update(sleep_asleep_min=None, sleep_light_min=None, sleep_deep_min=None, sleep_rem_min=None,
                           sleep_awake_min=None)
    c = score(days, TODAY).columns
    assert S.F_AWAITING_SLEEP in c["data_flags"] and S.F_NO_SLEEP not in c["data_flags"]
    assert c["recovery"] is None and c["sleep_performance"] is None
    assert c["strain_target_low"] is not None                                   # Ziel orientiert sich an Vortag(en)
    assert c["sleep_need_tonight_min"] is not None and c["recommended_bedtime"] is not None


def test_past_day_without_sleep_is_no_sleep() -> None:
    days = make_days(10, TODAY)
    days[YESTERDAY].row.update(sleep_asleep_min=None, sleep_light_min=None, sleep_deep_min=None, sleep_rem_min=None)
    c = score(days, YESTERDAY).columns
    assert S.F_NO_SLEEP in c["data_flags"] and S.F_AWAITING_SLEEP not in c["data_flags"]
    assert c["recovery"] is not None                                            # HRV/RHR genuegen (SPEC 5.2)


def test_sleep_stages_missing_flag() -> None:
    days = make_days(10, YESTERDAY)
    days[YESTERDAY].row.update(sleep_light_min=None, sleep_deep_min=None, sleep_rem_min=None)
    c = score(days, YESTERDAY).columns
    assert S.F_SLEEP_STAGES_MISSING in c["data_flags"] and c["restorative_pct"] is None


def test_baseline_flags_by_history_length() -> None:
    for n, expected in ((3, S.F_BASELINE_INSUFFICIENT), (6, S.F_BASELINE_PROVISIONAL)):
        c = score(make_days(n, YESTERDAY), YESTERDAY).columns
        assert expected in c["data_flags"], (n, c["data_flags"])
    assert c["recovery"] is not None                                            # provisorisch: Score vorhanden
    c0 = score(make_days(3, YESTERDAY), YESTERDAY).columns
    assert c0["recovery"] is None and c0["recovery_zone"] is None
    c8 = score(make_days(12, YESTERDAY), YESTERDAY).columns
    assert S.F_BASELINE_PROVISIONAL not in c8["data_flags"] and S.F_BASELINE_INSUFFICIENT not in c8["data_flags"]


def test_hr_series_flags_and_max_hr_estimate() -> None:
    days = make_days(10, YESTERDAY)
    days[YESTERDAY].hr = [None] * 720
    c = score(days, YESTERDAY).columns
    assert S.F_NO_HR_SERIES in c["data_flags"] and c["strain"] is None and c["trimp"] is None
    days[YESTERDAY].hr = [70] * 100 + [None] * 620
    c = score(days, YESTERDAY).columns
    assert S.F_HR_SERIES_SPARSE in c["data_flags"] and c["strain_source"] == "hr_series"
    assert S.F_MAX_HR_ESTIMATED in c["data_flags"]                              # weder Einstellung noch Garmin-HRmax
    c_known = score(days, YESTERDAY, settings=S.SettingsRecord(max_hr=190)).columns
    assert S.F_MAX_HR_ESTIMATED not in c_known["data_flags"]
    c_garmin = score(days, YESTERDAY, garmin_max_hr=195).columns
    assert S.F_MAX_HR_ESTIMATED not in c_garmin["data_flags"]


def test_all_flags_are_declared() -> None:
    scenarios = [make_days(3, YESTERDAY), make_days(6, YESTERDAY), make_days(20, TODAY)]
    scenarios[2][TODAY].row.update(sleep_asleep_min=None)
    for days in scenarios:
        for d in list(days)[-2:]:
            assert set(score(days, d).columns["data_flags"]) <= set(S.ALL_FLAGS)
    assert len(S.ALL_FLAGS) == len(set(S.ALL_FLAGS)) == 11


def test_yesterdays_strain_raises_sleep_need() -> None:
    """Strain von D-1 (aus der HF-Reihe berechnet) erhoeht den Schlafbedarf von D um (strain-10)*4 min."""
    d, prev = YESTERDAY, YESTERDAY - timedelta(days=1)
    calm = make_days(12, d)
    base = S.score_days(calm, [prev, d], S.SettingsRecord(), today=TODAY)
    hard = make_days(12, d)
    hard[prev].hr = [60] * 300 + [170] * 120 + [60] * 300
    res = S.score_days(hard, [prev, d], S.SettingsRecord(age=35, max_hr=190), today=TODAY)
    strain = res[prev].columns["strain"]
    assert strain is not None and strain > 10
    add = S.strain_add(strain)
    assert add > 0
    need_calm, need_hard = base[d].columns["sleep_need_min"], res[d].columns["sleep_need_min"]
    assert need_hard - need_calm == pytest.approx(add, abs=1.0)
    assert res[prev].columns["sleep_need_tonight_min"] - base[prev].columns["sleep_need_tonight_min"] == \
        pytest.approx(add, abs=1.0)                                  # derselbe Zuschlag fuer die kommende Nacht


def test_output_types_match_sql_types() -> None:
    days = make_days(20, YESTERDAY)
    for d, dd in days.items():
        dd.hr = [60 + (i % 40) for i in range(720)]
        dd.row["sleep_start"] = datetime.combine(d - timedelta(days=1), time(22, 30), tzinfo=timezone.utc)
        dd.row["sleep_end"] = datetime.combine(d, time(5, 30), tzinfo=timezone.utc)
    cols = score(days, YESTERDAY, settings=S.SettingsRecord(age=35, max_hr=190)).columns
    types = models.DAILY_METRICS_TYPES
    for name, value in cols.items():
        assert name in types, f"unbekannte Spalte {name}"
        if value is None:
            continue
        sql = types[name]
        if sql in ("smallint", "integer", "bigint"):
            assert isinstance(value, int) and not isinstance(value, bool), (name, value)
        elif sql == "real":
            assert isinstance(value, float), (name, value)
        elif sql == "text[]":
            assert isinstance(value, list) and all(isinstance(v, str) for v in value)
        elif sql == "time":
            assert isinstance(value, time)
    json.dumps({k: v for k, v in cols.items() if k != "recommended_bedtime"}, allow_nan=False)  # keine NaN/Inf


def test_scoring_is_deterministic_and_does_not_mutate_inputs() -> None:
    days = make_days(25, YESTERDAY)
    for dd in days.values():
        dd.hr = [60 + (i * 7) % 90 for i in range(720)]
    snapshot = copy.deepcopy(days)
    first = S.score_days(days, list(days), S.SettingsRecord(), today=TODAY)
    second = S.score_days(days, list(days), S.SettingsRecord(), today=TODAY)
    assert {d: s.columns for d, s in first.items()} == {d: s.columns for d, s in second.items()}
    assert days == snapshot                                                    # keine Seiteneffekte auf Eingaben
    shuffled = S.score_days(days, list(reversed(list(days))), S.SettingsRecord(), today=TODAY)
    assert {d: s.columns for d, s in shuffled.items()} == {d: s.columns for d, s in first.items()}


def test_old_derived_values_do_not_influence_rescoring() -> None:
    """`rescore`: bereits gespeicherte abgeleitete Spalten der Zieltage werden nie als Eingabe benutzt."""
    days = make_days(15, YESTERDAY)
    targets = list(days)
    clean = S.score_days(days, targets, S.SettingsRecord(), today=TODAY)
    for dd in days.values():
        dd.row.update(recovery=99, strain=20.0, sleep_need_min=700, sleep_performance=1, sleep_debt_min=90,
                      sleep_efficiency=50, sleep_consistency=1, restorative_pct=1)
    dirty = S.score_days(days, targets, S.SettingsRecord(), today=TODAY)
    assert {d: s.columns for d, s in dirty.items()} == {d: s.columns for d, s in clean.items()}


def test_scoring_config_is_frozen_and_drives_results() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        S.DEFAULT.rec_slope = 9.0                                              # type: ignore[misc]
    days = make_days(12, YESTERDAY)
    base = score(days, YESTERDAY).columns["recovery"]
    steeper = dataclasses.replace(S.DEFAULT, rec_slope=2.4)
    assert S.recovery_from_composite(0.5, steeper) > S.recovery_from_composite(0.5) > S.recovery_from_composite(0.0)
    assert score(days, YESTERDAY, cfg=steeper).columns["recovery"] is not None and base is not None
    no_add = dataclasses.replace(S.DEFAULT, strain_need_cap_min=0.0)
    assert S.strain_add(20, no_add) == 0.0 and S.strain_add(20) == 40.0
    two_nights = dataclasses.replace(S.DEFAULT, consistency_min_nights=9)
    assert score(make_days(10, YESTERDAY), YESTERDAY, cfg=two_nights).columns["sleep_consistency"] is None


def test_scoring_version_is_written() -> None:
    assert score(make_days(10, YESTERDAY), YESTERDAY).columns["scoring_version"] == S.SCORING_VERSION == "1.0.0"


def test_dst_day_scoring_runs_and_uses_local_midnight() -> None:
    spring, autumn = date(2026, 3, 29), date(2026, 10, 25)
    for day in (spring, autumn):
        days = make_days(20, day)
        mid = datetime(day.year, day.month, day.day, tzinfo=TZ).astimezone(timezone.utc)
        slots = [58] * 720
        for i in range(540, 600):                                              # 18:00-20:00 Ortszeit (absolut ab Mitternacht)
            slots[i] = 160
        days[day].hr = slots
        days[day].activities = [S.ActivityInput(7, mid + timedelta(seconds=540 * 120), 7200)]
        res = S.score_days(days, [day], S.SettingsRecord(), today=day + timedelta(days=2))[day]
        assert res.columns["strain_source"] == "hr_series" and res.columns["strain"] > 8
        assert res.activities[7].zone_source == "hr_series" and res.activities[7].strain_share_pct > 90


def test_weekend_wake_time_used_for_bedtime() -> None:
    days = make_days(10, date(2026, 11, 27))                                   # Freitag -> Wake am Samstag (Wochenende)
    st = S.SettingsRecord(wake_time_weekday=time(6, 0), wake_time_weekend=time(9, 0))
    fri = S.score_days(days, [date(2026, 11, 27)], st, today=TODAY)[date(2026, 11, 27)].columns["recommended_bedtime"]
    days2 = make_days(10, date(2026, 11, 26))                                  # Donnerstag -> Freitag (Werktag)
    thu = S.score_days(days2, [date(2026, 11, 26)], st, today=TODAY)[date(2026, 11, 26)].columns["recommended_bedtime"]
    diff = ((fri.hour * 60 + fri.minute) - (thu.hour * 60 + thu.minute)) % 1440
    assert 175 <= diff <= 185                                                    # Wochenende: 3 h spaeter (+- 5 min Rundung)


def test_empty_day_gives_only_nulls_and_flags() -> None:
    d = YESTERDAY
    days = {d: S.DayData(d, {})}
    c = S.score_days(days, [d], S.SettingsRecord(), today=TODAY)[d].columns
    assert c["recovery"] is None and c["strain"] is None and c["sleep_performance"] is None
    assert S.F_NO_SLEEP in c["data_flags"] and S.F_NO_HR_SERIES in c["data_flags"]
    assert c["health_status"] == "insufficient" and c["healthspan_score"] is None
