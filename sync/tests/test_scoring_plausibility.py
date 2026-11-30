"""Plausibilitaetsfaelle P1-P15 (SPEC 5.10). Strain-Faelle: RHR_14 = 50, HRmax = 200, male."""

from __future__ import annotations

import json
import math
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from sync import scoring as S

DAY = date(2026, 11, 20)
TZ = ZoneInfo("Europe/Berlin")
DAY_START = datetime(2026, 11, 20, tzinfo=TZ).astimezone(timezone.utc)
RHR, HRMAX = 50.0, 200.0


def hr_at(frac: float) -> int:
    return round(RHR + frac * (HRMAX - RHR))


def day_hr(blocks: list[tuple[int, int, int]], rest: int = 55) -> list[int]:
    """720 Slots; `blocks` = (Start-Slot, Anzahl Slots, HF). Rest des Tages unter 25 % HRR."""
    slots = [rest] * 720
    for start, n, hr in blocks:
        for i in range(start, start + n):
            slots[i] = hr
    return slots


def strain_of(slots: list[int], sex: str = "male") -> S.StrainResult:
    return S.compute_day_strain(hr_slots=slots, activities=[], day_start=DAY_START, rhr14=RHR, hrmax=HRMAX, sex=sex)


# ---------------------------------------------------------------- P1 - P4 (Strain)
@pytest.mark.parametrize("slots_n", [30, 45, 60])   # 60, 90, 120 min Gehen bei 30 % HRR
def test_p1_day_without_sport_is_light(slots_n: int) -> None:
    res = strain_of(day_hr([(300, slots_n, hr_at(0.30))]))
    assert 20.0 <= res.trimp <= 41.5
    assert 4.0 <= res.strain <= 9.0
    assert res.source == "hr_series"


@pytest.mark.parametrize("frac", [0.75, 0.80, 0.85])
def test_p2_hard_hour_plus_base_load_is_high(frac: float) -> None:
    res = strain_of(day_hr([(200, 45, hr_at(0.30)), (400, 30, hr_at(frac))]))   # Grundlast TRIMP ~30
    assert 150 <= res.trimp <= 200
    assert 14.0 <= res.strain <= 17.0


def test_p3_long_hard_session_is_all_out() -> None:
    res = strain_of(day_hr([(200, 45, hr_at(0.30)), (400, 75, hr_at(0.80))]))
    assert 370 <= res.trimp <= 400
    assert 18.0 <= res.strain <= 21.0


def test_p4_female_is_lower_than_male() -> None:
    slots = day_hr([(200, 45, hr_at(0.30)), (400, 30, hr_at(0.80))])
    male, female = strain_of(slots, "male"), strain_of(slots, "female")
    assert 13.5 <= female.strain <= 15.5
    assert female.strain < male.strain


# ---------------------------------------------------------------- P5 - P7 (Recovery)
MU_LN, SD_LN = math.log(70.0), 0.10
BASE_HRV = S.BaselineStat(14, MU_LN, SD_LN)
BASE_RHR = S.BaselineStat(14, 52.0, 3.0)
BASE_RESP = S.BaselineStat(14, 14.5, 0.5)


def rec(hrv_z: float, rhr_z_good: float, resp_z_high: float, sleep: float) -> S.RecoveryResult:
    return S.compute_recovery(
        hrv_ms=math.exp(MU_LN + hrv_z * SD_LN), resting_hr=52.0 - rhr_z_good * 3.0,
        respiration=14.5 + resp_z_high * 0.5, sleep_performance=sleep,
        base_hrv=BASE_HRV, base_rhr=BASE_RHR, base_resp=BASE_RESP)


def test_p5_average_day_is_yellow_56() -> None:
    r = rec(0, 0, 0, 85)
    assert r.composite == pytest.approx(0.0, abs=1e-9)
    assert 50 <= r.recovery <= 60 and r.recovery == 56
    assert r.zone == "yellow"


def test_p6_good_day_is_green() -> None:
    r = rec(+1, +1, 0, 100)                       # HRV +1 SD, RHR 1 SD unter Mittel, Schlaf 100 %
    assert r.composite == pytest.approx(0.95, abs=1e-9)
    assert 72 <= r.recovery <= 85 and r.recovery == 79
    assert r.zone == "green"


def test_p7_bad_day_is_red() -> None:
    r = S.compute_recovery(
        hrv_ms=math.exp(MU_LN - 2 * SD_LN), resting_hr=52.0 + 1.5 * 3.0, respiration=14.5 + 2 * 0.5,
        sleep_performance=60, base_hrv=BASE_HRV, base_rhr=BASE_RHR, base_resp=BASE_RESP)
    assert r.composite == pytest.approx(-1.825, abs=1e-9)
    assert 5 <= r.recovery <= 20 and r.recovery == 13
    assert r.zone == "red"


@pytest.mark.parametrize("value,zone", [(1, "red"), (33, "red"), (34, "yellow"), (66, "yellow"), (67, "green"), (99, "green")])
def test_recovery_zone_boundaries(value: int, zone: str) -> None:
    assert S.recovery_zone(value) == zone


# ---------------------------------------------------------------- P8 (Schlafbedarf)
def test_p8_sleep_need_formula() -> None:
    add = S.strain_add(16)
    debt = S.sleep_debt([60, 0, 30])
    nap = S.nap_credit(20)
    need = S.compute_sleep_need(480, add, debt, nap)
    assert (add, debt, nap) == (24.0, 36.0, 20.0)
    assert need == 520
    assert S.sleep_performance_pct(442, need) == 85


def test_p8_through_day_scorer() -> None:
    """Dieselbe Rechnung ueber Tageszeilen: Defizite 60/0/30, Strain(D-1) = 16, Nickerchen 20."""
    d = DAY
    rows = {}
    for k in range(5, -1, -1):
        day = d - timedelta(days=k)
        rows[day] = S.DayData(day, {"resting_hr": 52, "hrv_ms": 70.0, "strain": 5.0, "sleep_asleep_min": 480, "nap_min": 0})
    rows[d - timedelta(days=1)].row.update(strain=16.0, sleep_asleep_min=420, nap_min=20)
    rows[d - timedelta(days=3)].row.update(sleep_asleep_min=450)
    rows[d].row.update(sleep_asleep_min=442)
    out = S.score_days(rows, [d], S.SettingsRecord(), today=d + timedelta(days=1))[d]
    assert out.columns["sleep_need_min"] == 520
    assert out.columns["sleep_performance"] == 85
    assert out.columns["sleep_debt_min"] == 36


# ---------------------------------------------------------------- P9 (Konsistenz)
def test_p9_sleep_consistency() -> None:
    nights = []
    for k, bed in enumerate(["23:00", "23:10", "22:50", "23:00"]):
        wake_day = DAY - timedelta(days=3 - k)
        h, m = map(int, bed.split(":"))
        start = datetime(wake_day.year, wake_day.month, wake_day.day, h, m, tzinfo=TZ) - timedelta(days=1)
        end = datetime(wake_day.year, wake_day.month, wake_day.day, 6, 30, tzinfo=TZ)
        nights.append(S.night_minutes_rel_noon(wake_day, start.astimezone(timezone.utc), end.astimezone(timezone.utc), TZ))
    assert [round(b) for b, _ in nights] == [660, 670, 650, 660]
    score = S.sleep_consistency_score(nights)
    assert 94 <= score <= 98


# ---------------------------------------------------------------- P10 (Stress)
@pytest.mark.parametrize("avg,expected", [(46, 3.0), (30, 1.0), (10, 0.0)])
def test_p10_stress_from_daily_average(avg: float, expected: float) -> None:
    assert S.stress_from_daily_avg(avg, 30.0, 8.0) == expected


# ---------------------------------------------------------------- P11 (Health)
WINDOW = [48.0, 52.0] * 7        # Mittel 50, SD ~2,08 (>= Floor 2,0)


def test_p11_resting_hr_alert_and_ok() -> None:
    bad = S.health_metric("resting_hr", 58, WINDOW)
    good = S.health_metric("resting_hr", 47, WINDOW)
    assert bad["status"] == "alert" and bad["z"] > 3
    assert good["status"] == "ok"
    status, flags = S.health_monitor({"resting_hr": 58}, {"resting_hr": WINDOW})
    assert status == "alert"
    assert [f["metric"] for f in flags] == ["hrv", "resting_hr", "respiration", "spo2"]


# ---------------------------------------------------------------- P12, P13 (Coaching)
def test_p12_strain_target_for_recovery_80() -> None:
    assert S.strain_target(80) == (14.1, 17.1)
    assert S.strain_target(20) == (6.9, 9.9)
    assert S.strain_target(50) == (10.5, 13.5)


def test_p13_bedtime() -> None:
    assert S.bedtime(time(6, 30), 480, 100, 0.92) == time(21, 45)
    assert S.bedtime("06:30", 480, 100, 0.92) == time(21, 45)


def test_bedtime_shared_vectors_with_typescript() -> None:
    path = Path(__file__).parent / "vectors" / "bedtime.json"
    vectors = json.loads(path.read_text(encoding="utf-8"))["vectors"]
    assert len(vectors) >= 3 and vectors[0]["name"] == "P13"
    for v in vectors:
        got = S.bedtime(v["wake"], v["need_min"], v["goal_pct"], v["efficiency"])
        assert got.strftime("%H:%M") == v["expected"], v["name"]


# ---------------------------------------------------------------- P14 (Monotonie)
def test_p14_strain_rises_strictly_with_heart_rate() -> None:
    values = [S.compute_day_strain(
        hr_slots=day_hr([(300, 60, hr)]), activities=[], day_start=DAY_START, rhr14=RHR, hrmax=HRMAX).strain
        for hr in (100, 120, 140, 160, 180)]
    assert values == sorted(values) and len(set(values)) == len(values)
    trimps = [S.trimp_for_slots(day_hr([(300, 60, hr)]), rhr=RHR, hrmax=HRMAX) for hr in (100, 120, 140, 160, 180)]
    assert all(a < b for a, b in zip(trimps, trimps[1:]))


def test_p14_recovery_falls_with_rising_resting_hr() -> None:
    recs = [S.compute_recovery(hrv_ms=70.0, resting_hr=rhr, respiration=14.5, sleep_performance=85,
                               base_hrv=BASE_HRV, base_rhr=BASE_RHR, base_resp=BASE_RESP).recovery
            for rhr in (46, 49, 52, 55, 58)]
    assert all(a > b for a, b in zip(recs, recs[1:])), recs


# ---------------------------------------------------------------- P15 (fehlende Eingaben)
def test_p15_only_resting_hr() -> None:
    r = S.compute_recovery(hrv_ms=None, resting_hr=50, respiration=None, sleep_performance=None,
                           base_hrv=S.BaselineStat(0, None, None), base_rhr=BASE_RHR, base_resp=S.BaselineStat(0, None, None))
    assert r.recovery is not None and 1 <= r.recovery <= 99
    assert S.F_NO_HRV in r.flags and set(r.z) == {"rhr"}


def test_p15_nothing_at_all() -> None:
    r = S.compute_recovery(hrv_ms=None, resting_hr=None, respiration=None, sleep_performance=None,
                           base_hrv=BASE_HRV, base_rhr=BASE_RHR, base_resp=BASE_RESP)
    assert r.recovery is None and r.zone is None
    assert {S.F_NO_HRV, S.F_NO_RHR} <= set(r.flags)


def test_p15_day_with_only_resting_hr_through_scorer() -> None:
    days = {}
    for k in range(10, -1, -1):
        d = DAY - timedelta(days=k)
        days[d] = S.DayData(d, {"resting_hr": 51 + k % 3})
    out = S.score_days(days, [DAY], S.SettingsRecord(), today=DAY + timedelta(days=3))[DAY]
    c = out.columns
    assert c["recovery"] is not None                       # nur Ruhepuls -> renormiert
    assert {S.F_NO_HRV, S.F_NO_SLEEP, S.F_NO_HR_SERIES} <= set(c["data_flags"])
    assert c["sleep_performance"] is None and c["strain"] is None and c["sleep_need_min"] is None
    assert c["sleep_need_tonight_min"] is not None         # Bedarf der kommenden Nacht bleibt berechenbar
