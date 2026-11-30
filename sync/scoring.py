"""Scoring: Recovery, Strain, Schlaf, Stress, Health Monitor, Coaching, Healthspan, Journal-Impacts.

Ehrlichkeitshinweis [FEST, SPEC 5]: WHOOP veroeffentlicht keine Formeln. ALLE Gleichungen und
Konstanten hier sind eigene Annahmen (Banister-TRIMP ist Literatur, nicht WHOOP). Skalen, Eingangs-
groessen und Zonengrenzen sind nur an WHOOPs oeffentliche Angaben angelehnt. Konstanten stehen in
`ScoringConfig`; `SCORING_VERSION` wird an jede Zeile geschrieben.

Alle Funktionen sind rein (keine I/O, keine Uhr, kein Zufall) und deterministisch.
Eingaben: einfache Dataclasses; Tageszeilen (`daily_metrics`) sind `dict` mit den Spaltennamen aus
`models.DAILY_METRICS_COLUMNS` und nativen Typen (date, aware datetime, time, list).

Abweichungen von SPEC 5 (sofern noetig fuer P1-P15) stehen im Text als `ABWEICHUNG`. Stand: keine.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Iterable, Mapping, Sequence
from zoneinfo import ZoneInfo

SCORING_VERSION = "1.0.0"
UTC = timezone.utc

# Flags (entsprechen `DataFlag` in web/src/types/db.ts)
F_BASELINE_INSUFFICIENT = "baseline_insufficient"
F_BASELINE_PROVISIONAL = "baseline_provisional"
F_NO_HRV = "no_hrv"
F_NO_RHR = "no_rhr"
F_NO_SLEEP = "no_sleep"
F_AWAITING_SLEEP = "awaiting_sleep"
F_NO_HR_SERIES = "no_hr_series"
F_HR_SERIES_SPARSE = "hr_series_sparse"
F_NO_STRESS_SERIES = "no_stress_series"
F_SLEEP_STAGES_MISSING = "sleep_stages_missing"
F_MAX_HR_ESTIMATED = "max_hr_estimated"
ALL_FLAGS = (
    F_BASELINE_INSUFFICIENT, F_BASELINE_PROVISIONAL, F_NO_HRV, F_NO_RHR, F_NO_SLEEP,
    F_AWAITING_SLEEP, F_NO_HR_SERIES, F_HR_SERIES_SPARSE, F_NO_STRESS_SERIES,
    F_SLEEP_STAGES_MISSING, F_MAX_HR_ESTIMATED,
)

HR_STEP_S = 120
STRESS_STEP_S = 180
HR_SLOTS = 86400 // HR_STEP_S
STRESS_SLOTS = 86400 // STRESS_STEP_S


@dataclass(frozen=True)
class ScoringConfig:
    # Baseline
    baseline_min_days: int = 4          # darunter: kein Score
    baseline_full_days: int = 7         # darunter: Flag baseline_provisional
    sd_floor_ln_hrv: float = 0.05
    sd_floor_rhr: float = 1.5
    sd_floor_resp: float = 0.3
    z_clamp: float = 3.0
    # Recovery
    w_hrv: float = 0.55
    w_rhr: float = 0.25
    w_resp: float = 0.05
    w_sleep: float = 0.15
    sleep_neutral_pct: float = 85.0
    sleep_scale_pct: float = 15.0
    rec_slope: float = 1.2
    rec_offset: float = 0.2
    # Strain
    trimp_y_male: float = 1.92
    trimp_y_female: float = 1.67
    trimp_a: float = 0.64
    hrr_floor: float = 0.25             # Minuten unter 25 % HRR zaehlen nicht
    max_gap_s: int = 600                # reserviert (SPEC: Luecken werden nie interpoliert, null-Slots zaehlen nicht)
    strain_a: float = 5.2
    strain_b: float = 10.0
    fallback_base_trimp: float = 15.0
    zone_bounds_hrr: tuple = (0.50, 0.60, 0.70, 0.80, 0.90)
    zone_mid_hrr: tuple = (0.55, 0.65, 0.75, 0.85, 0.95)
    default_rhr: float = 60.0
    default_max_hr: float = 190.0
    tanaka_a: float = 208.0
    tanaka_b: float = 0.7
    rhr_window_days: int = 14           # RHR_14 = Mittel D-13 .. D
    sparse_slots: int = 240             # < 8 h gueltige 120-s-Slots -> hr_series_sparse
    # Schlaf
    strain_need_threshold: float = 10.0
    need_min_per_strain_point: float = 4.0
    strain_need_cap_min: float = 45.0
    debt_weights: tuple = (0.5, 0.3, 0.2)
    debt_cap_min: float = 90.0
    nap_credit_cap_min: float = 60.0
    consistency_nights: int = 4
    consistency_min_nights: int = 3
    consistency_zero_sd_min: float = 90.0
    efficiency_default: float = 0.90
    efficiency_clamp: tuple = (0.80, 0.98)
    efficiency_nights: int = 14
    bedtime_round_min: int = 5
    # Stress
    stress_sd_floor: float = 3.0
    stress_high_threshold: float = 2.0
    stress_baseline_days: int = 14
    # Health Monitor
    health_window_days: int = 30
    health_min_days: int = 7
    health_k_sd: float = 2.0
    health_alert_z: float = 3.0
    health_sd_floor: dict = field(default_factory=lambda: {
        "hrv_ln": 0.08, "resting_hr": 2.0, "respiration": 0.5, "spo2": 1.0})
    spo2_absolute_alert: float = 90.0
    # Coaching
    target_base: float = 6.0
    target_per_rec: float = 0.12
    target_half_band: float = 1.5
    target_default_recovery: float = 50.0
    target_recovery_lookback_days: int = 2
    # Healthspan
    hs_window_days: int = 30
    hs_min_days: int = 14
    hs_min_parts: int = 3
    hs_neutral: float = 0.6
    hs_best_delta: float = -6.0
    hs_worst_delta: float = 10.0
    hs_sleep_range_min: tuple = (420, 540)
    hs_consistency_floor: float = 50.0
    hs_consistency_span: float = 40.0
    hs_steps_floor: float = 2000.0
    hs_steps_span: float = 6000.0
    hs_zone13_target_min_week: float = 150.0
    hs_zone45_target_min_week: float = 75.0
    hs_zone_min_days: int = 7
    hs_rhr_ref: float = 75.0
    hs_rhr_span: float = 25.0
    hs_vo2_floor_male: float = 35.0
    hs_vo2_floor_female: float = 30.0
    hs_vo2_span: float = 20.0
    # Journal
    impact_window_days: int = 90
    impact_min_per_group: int = 5
    impact_slight: float = 3.0
    impact_strong: float = 8.0


DEFAULT = ScoringConfig()


# --------------------------------------------------------------------------------------
# Hilfsfunktionen
# --------------------------------------------------------------------------------------
def clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def rhu(x: float) -> int:
    """Kaufmaennisch runden (0,5 -> 1), deterministisch und identisch zu JS Math.round fuer x >= 0."""
    return int(math.floor(x + 0.5))


def round1(x: float) -> float:
    return math.floor(x * 10 + 0.5) / 10


def _round_n(x: float, n: int) -> float:
    f = 10 ** n
    return math.floor(x * f + 0.5) / f


def _finite(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def sample_sd(values: Sequence[float]) -> float | None:
    n = len(values)
    if n < 2:
        return None
    m = sum(values) / n
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


def pop_sd(values: Sequence[float]) -> float | None:
    n = len(values)
    if n < 1:
        return None
    m = sum(values) / n
    return math.sqrt(sum((v - m) ** 2 for v in values) / n)


def day_range(first: date, last: date) -> list[date]:
    n = (last - first).days
    return [first + timedelta(days=i) for i in range(n + 1)] if n >= 0 else []


# --------------------------------------------------------------------------------------
# 5.1 Baseline
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class BaselineStat:
    n: int
    mean: float | None
    sd: float | None  # Stichproben-SD (n-1); None bei n < 2

    def sd_eff(self, floor: float) -> float:
        return max(self.sd if self.sd is not None else 0.0, floor)


def baseline_stat(values: Iterable[float | None], *, log: bool = False) -> BaselineStat:
    """Mittel und Stichproben-SD der Nicht-Null-Werte (optional ln-transformiert)."""
    vals: list[float] = []
    for v in values:
        if not _finite(v):
            continue
        if log:
            if v <= 0:  # type: ignore[operator]
                continue
            vals.append(math.log(v))  # type: ignore[arg-type]
        else:
            vals.append(float(v))  # type: ignore[arg-type]
    return BaselineStat(len(vals), mean(vals), sample_sd(vals))


# --------------------------------------------------------------------------------------
# 5.2 Recovery
# --------------------------------------------------------------------------------------
def recovery_zone(value: int | None) -> str | None:
    if value is None:
        return None
    return "red" if value <= 33 else "yellow" if value <= 66 else "green"


def recovery_from_composite(c: float, cfg: ScoringConfig = DEFAULT) -> int:
    raw = 1.0 + 98.0 / (1.0 + math.exp(-cfg.rec_slope * (c + cfg.rec_offset)))
    return int(clamp(rhu(raw), 1, 99))


@dataclass(frozen=True)
class RecoveryResult:
    recovery: int | None
    zone: str | None
    composite: float | None
    z: dict[str, float]
    flags: tuple[str, ...]


def compute_recovery(
    *,
    hrv_ms: float | None,
    resting_hr: float | None,
    respiration: float | None,
    sleep_performance: float | None,
    base_hrv: BaselineStat,
    base_rhr: BaselineStat,
    base_resp: BaselineStat,
    cfg: ScoringConfig = DEFAULT,
) -> RecoveryResult:
    """Recovery 1..99 aus z-Werten gegen die persoenliche Baseline.

    Mindestdaten: HRV **oder** Ruhepuls von D plus Baseline dafuer. Nur verfuegbare Terme zaehlen,
    Gewichte werden renormiert (C = Σ w z / Σ w).
    """
    flags: list[str] = []
    if not _finite(hrv_ms) or hrv_ms <= 0:  # type: ignore[operator]
        hrv_ms = None
        flags.append(F_NO_HRV)
    if not _finite(resting_hr):
        resting_hr = None
        flags.append(F_NO_RHR)

    z: dict[str, float] = {}
    weights: dict[str, float] = {}
    provisional = False
    insufficient_primary = False

    def usable(base: BaselineStat) -> bool:
        return base.n >= cfg.baseline_min_days and base.mean is not None

    if hrv_ms is not None:
        if usable(base_hrv):
            sd = base_hrv.sd_eff(cfg.sd_floor_ln_hrv)
            z["hrv"] = clamp((math.log(hrv_ms) - base_hrv.mean) / sd, -cfg.z_clamp, cfg.z_clamp)  # type: ignore[operator]
            weights["hrv"] = cfg.w_hrv
            provisional |= base_hrv.n < cfg.baseline_full_days
        else:
            insufficient_primary = True
    if resting_hr is not None:
        if usable(base_rhr):
            sd = base_rhr.sd_eff(cfg.sd_floor_rhr)
            z["rhr"] = clamp(-(resting_hr - base_rhr.mean) / sd, -cfg.z_clamp, cfg.z_clamp)  # type: ignore[operator]
            weights["rhr"] = cfg.w_rhr
            provisional |= base_rhr.n < cfg.baseline_full_days
        else:
            insufficient_primary = True

    if "hrv" not in z and "rhr" not in z:
        if insufficient_primary:
            flags.append(F_BASELINE_INSUFFICIENT)
        return RecoveryResult(None, None, None, {}, tuple(flags))
    if insufficient_primary:
        provisional = True  # ein Eingang konnte wegen zu kurzer Baseline nicht genutzt werden

    if _finite(respiration) and usable(base_resp):
        sd = base_resp.sd_eff(cfg.sd_floor_resp)
        z["resp"] = clamp(-(respiration - base_resp.mean) / sd, -cfg.z_clamp, cfg.z_clamp)  # type: ignore[operator]
        weights["resp"] = cfg.w_resp
    if _finite(sleep_performance):
        z["sleep"] = clamp((sleep_performance - cfg.sleep_neutral_pct) / cfg.sleep_scale_pct,  # type: ignore[operator]
                           -cfg.z_clamp, cfg.z_clamp)
        weights["sleep"] = cfg.w_sleep

    total_w = sum(weights.values())
    c = sum(weights[k] * z[k] for k in weights) / total_w
    if provisional:
        flags.append(F_BASELINE_PROVISIONAL)
    rec = recovery_from_composite(c, cfg)
    return RecoveryResult(rec, recovery_zone(rec), c, z, tuple(flags))


# --------------------------------------------------------------------------------------
# 5.3 Strain
# --------------------------------------------------------------------------------------
def trimp_y(sex: str, cfg: ScoringConfig = DEFAULT) -> float:
    return cfg.trimp_y_female if sex == "female" else cfg.trimp_y_male


def hrr_fraction(hr: float, rhr: float, hrmax: float) -> float:
    denom = hrmax - rhr
    if denom <= 0:
        return 0.0
    return clamp((hr - rhr) / denom, 0.0, 1.0)


def resolve_max_hr(
    settings_max_hr: float | None, garmin_max_hr: float | None, age: float | None,
    cfg: ScoringConfig = DEFAULT,
) -> tuple[float, bool]:
    """HRmax: Einstellung -> Garmin (E15) -> Tanaka 208 - 0,7*Alter -> 190. (Wert, geschaetzt?)."""
    if _finite(settings_max_hr) and settings_max_hr > 0:  # type: ignore[operator]
        return float(settings_max_hr), False  # type: ignore[arg-type]
    if _finite(garmin_max_hr) and garmin_max_hr > 0:  # type: ignore[operator]
        return float(garmin_max_hr), False  # type: ignore[arg-type]
    if _finite(age) and age > 0:  # type: ignore[operator]
        return cfg.tanaka_a - cfg.tanaka_b * float(age), True  # type: ignore[arg-type]
    return cfg.default_max_hr, True


def trimp_slot(hrr: float, step_s: int, sex: str, cfg: ScoringConfig = DEFAULT) -> float:
    if hrr < cfg.hrr_floor:
        return 0.0
    return (step_s / 60.0) * hrr * cfg.trimp_a * math.exp(trimp_y(sex, cfg) * hrr)


def trimp_for_slots(
    hr_slots: Sequence[float | None], *, rhr: float, hrmax: float, sex: str = "male",
    step_s: int = HR_STEP_S, start: int = 0, stop: int | None = None, cfg: ScoringConfig = DEFAULT,
) -> float:
    """Banister-TRIMP ueber Slots [start, stop): Σ [HRr >= 0,25] * dt[min] * HRr * 0,64 * e^(y*HRr).

    Null-Slots zaehlen nicht und werden nicht interpoliert (SPEC 5.3).
    """
    total = 0.0
    end = len(hr_slots) if stop is None else min(stop, len(hr_slots))
    for i in range(max(0, start), end):
        hr = hr_slots[i]
        if hr is None:
            continue
        total += trimp_slot(hrr_fraction(hr, rhr, hrmax), step_s, sex, cfg)
    return total


def strain_from_trimp(trimp: float, cfg: ScoringConfig = DEFAULT) -> float:
    """strain = min(21, 5,2 * ln(1 + TRIMP/10)), auf 1 Nachkommastelle."""
    if trimp <= 0:
        return 0.0
    return round1(min(21.0, cfg.strain_a * math.log(1.0 + trimp / cfg.strain_b)))


def zone_index(hrr: float, cfg: ScoringConfig = DEFAULT) -> int:
    z = 0
    for bound in cfg.zone_bounds_hrr:
        if hrr >= bound:
            z += 1
    return z


def zone_seconds_for_slots(
    hr_slots: Sequence[float | None], *, rhr: float, hrmax: float, step_s: int = HR_STEP_S,
    start: int = 0, stop: int | None = None, asleep_mask: Sequence[bool] | None = None,
    cfg: ScoringConfig = DEFAULT,
) -> list[int]:
    """Sekunden je Zone 0..5. Zone 0 zaehlt nur Wachzeit (ausserhalb des Schlaffensters)."""
    zones = [0] * 6
    end = len(hr_slots) if stop is None else min(stop, len(hr_slots))
    for i in range(max(0, start), end):
        hr = hr_slots[i]
        if hr is None:
            continue
        z = zone_index(hrr_fraction(hr, rhr, hrmax), cfg)
        if z == 0 and asleep_mask is not None and i < len(asleep_mask) and asleep_mask[i]:
            continue
        zones[z] += step_s
    return zones


def trimp_from_zone_seconds(zone_s: Sequence[float], sex: str, cfg: ScoringConfig = DEFAULT) -> float:
    """Fallback: Σ_z sek_z/60 * m_z * 0,64 * e^(y*m_z) mit Zonenmitten m (Zonen 1..5; Zone 0 zaehlt nicht)."""
    y = trimp_y(sex, cfg)
    total = 0.0
    for z in range(1, 6):
        if z >= len(zone_s) or not _finite(zone_s[z]):
            continue
        m = cfg.zone_mid_hrr[z - 1]
        total += (zone_s[z] / 60.0) * m * cfg.trimp_a * math.exp(y * m)
    return total


def trimp_from_avg_hr(
    avg_hr: float, duration_s: float, *, rhr: float, hrmax: float, sex: str, cfg: ScoringConfig = DEFAULT,
) -> float:
    hrr = hrr_fraction(avg_hr, rhr, hrmax)
    if hrr < cfg.hrr_floor or duration_s <= 0:
        return 0.0
    return (duration_s / 60.0) * hrr * cfg.trimp_a * math.exp(trimp_y(sex, cfg) * hrr)


def asleep_slot_mask(
    sleep_start: datetime | None, sleep_end: datetime | None, day_start: datetime, step_s: int,
    n_slots: int,
) -> list[bool] | None:
    """True fuer Slots, deren Mitte im Schlaffenster liegt. None, wenn das Fenster unbekannt ist."""
    if sleep_start is None or sleep_end is None or sleep_end <= sleep_start:
        return None
    s0 = (sleep_start - day_start).total_seconds()
    s1 = (sleep_end - day_start).total_seconds()
    return [s0 <= i * step_s + step_s / 2 < s1 for i in range(n_slots)]


@dataclass(frozen=True)
class ActivityInput:
    garmin_activity_id: int
    start_at: datetime
    duration_s: float | None
    avg_hr: float | None = None
    garmin_zone_s: tuple | None = None   # Garmin-Zonen 1..5 (Sekunden), Laenge 5 oder 6


@dataclass(frozen=True)
class ActivityResult:
    garmin_activity_id: int
    trimp: float | None
    strain_activity: float | None
    zone_seconds: list[int] | None
    zone_source: str            # 'hr_series' | 'garmin_zones' | 'none'
    strain_share_pct: float | None


@dataclass(frozen=True)
class StrainResult:
    trimp: float | None
    strain: float | None
    source: str | None          # 'hr_series' | 'activities_fallback' | None
    zone_seconds: list[int] | None
    flags: tuple[str, ...]
    activities: dict[int, ActivityResult]


def _garmin_zones6(zones: Sequence[float] | None) -> list[int] | None:
    if zones is None:
        return None
    z = [int(round(v)) if _finite(v) else 0 for v in zones]
    if len(z) == 5:
        z = [0] + z
    if len(z) != 6:
        return None
    return z


def compute_day_strain(
    *,
    hr_slots: Sequence[float | None] | None,
    activities: Sequence[ActivityInput],
    day_start: datetime,
    rhr14: float,
    hrmax: float,
    sex: str = "male",
    asleep_mask: Sequence[bool] | None = None,
    step_s: int = HR_STEP_S,
    cfg: ScoringConfig = DEFAULT,
) -> StrainResult:
    flags: list[str] = []
    valid = sum(1 for v in (hr_slots or ()) if v is not None)
    act_results: dict[int, ActivityResult] = {}

    def fallback_activity(act: ActivityInput) -> tuple[float | None, list[int] | None, str]:
        zones = _garmin_zones6(act.garmin_zone_s)
        if zones is not None and sum(zones[1:]) > 0:
            return trimp_from_zone_seconds(zones, sex, cfg), zones, "garmin_zones"
        if _finite(act.avg_hr) and _finite(act.duration_s):
            return trimp_from_avg_hr(act.avg_hr, act.duration_s, rhr=rhr14, hrmax=hrmax,  # type: ignore[arg-type]
                                     sex=sex, cfg=cfg), None, "none"
        return None, zones, "none"

    if valid > 0:
        assert hr_slots is not None
        day_trimp = trimp_for_slots(hr_slots, rhr=rhr14, hrmax=hrmax, sex=sex, step_s=step_s, cfg=cfg)
        zones_day = zone_seconds_for_slots(hr_slots, rhr=rhr14, hrmax=hrmax, step_s=step_s,
                                           asleep_mask=asleep_mask, cfg=cfg)
        if valid < cfg.sparse_slots:
            flags.append(F_HR_SERIES_SPARSE)
        for act in activities:
            dur = act.duration_s if _finite(act.duration_s) else 0
            off = (act.start_at - day_start).total_seconds()
            i0 = int(math.floor(off / step_s))
            i1 = int(math.ceil((off + dur) / step_s))
            window_valid = any(
                hr_slots[i] is not None for i in range(max(0, i0), min(i1, len(hr_slots)))
            ) if dur > 0 else False
            if window_valid:
                t = trimp_for_slots(hr_slots, rhr=rhr14, hrmax=hrmax, sex=sex, step_s=step_s,
                                    start=i0, stop=i1, cfg=cfg)
                z = zone_seconds_for_slots(hr_slots, rhr=rhr14, hrmax=hrmax, step_s=step_s,
                                           start=i0, stop=i1, asleep_mask=None, cfg=cfg)
                src = "hr_series"
            else:
                t, z, src = fallback_activity(act)
            share = None
            if t is not None and day_trimp > 0:
                share = round1(min(100.0, 100.0 * t / day_trimp))
            act_results[act.garmin_activity_id] = ActivityResult(
                act.garmin_activity_id, None if t is None else _round_n(t, 2),
                None if t is None else strain_from_trimp(t, cfg), z, src, share)
        return StrainResult(_round_n(day_trimp, 2), strain_from_trimp(day_trimp, cfg), "hr_series",
                            zones_day, tuple(flags), act_results)

    # keine HF-Reihe -> Fallback aus Aktivitaeten
    flags.append(F_NO_HR_SERIES)
    total = 0.0
    any_trimp = False
    zone_sum = [0] * 6
    any_zone = False
    for act in activities:
        t, z, src = fallback_activity(act)
        if t is not None:
            any_trimp = True
            total += t
        if z is not None and src == "garmin_zones":
            any_zone = True
            zone_sum = [a + b for a, b in zip(zone_sum, z)]
        act_results[act.garmin_activity_id] = ActivityResult(
            act.garmin_activity_id, None if t is None else _round_n(t, 2),
            None if t is None else strain_from_trimp(t, cfg), z if src == "garmin_zones" else None, src, None)
    if not any_trimp:
        return StrainResult(None, None, None, None, tuple(flags), act_results)
    day_trimp = cfg.fallback_base_trimp + total
    for aid, res in list(act_results.items()):
        if res.trimp is not None:
            act_results[aid] = ActivityResult(
                aid, res.trimp, res.strain_activity, res.zone_seconds, res.zone_source,
                round1(min(100.0, 100.0 * res.trimp / day_trimp)))
    return StrainResult(_round_n(day_trimp, 2), strain_from_trimp(day_trimp, cfg), "activities_fallback",
                        zone_sum if any_zone else None, tuple(flags), act_results)


# --------------------------------------------------------------------------------------
# 5.4 Schlaf
# --------------------------------------------------------------------------------------
def strain_add(prev_strain: float | None, cfg: ScoringConfig = DEFAULT) -> float:
    """Belastungszuschlag auf den Schlafbedarf (min): min(45, max(0, strain - 10) * 4)."""
    if not _finite(prev_strain):
        return 0.0
    return min(cfg.strain_need_cap_min,
               max(0.0, prev_strain - cfg.strain_need_threshold) * cfg.need_min_per_strain_point)  # type: ignore[operator]


def night_deficit(base_need: float, add: float, asleep: float | None) -> float:
    """Defizit einer Nacht; fehlende Naechte zaehlen 0."""
    if not _finite(asleep):
        return 0.0
    return max(0.0, base_need + add - asleep)  # type: ignore[operator]


def sleep_debt(deficits: Sequence[float | None], cfg: ScoringConfig = DEFAULT) -> float:
    """min(90, 0,5*def(D-1) + 0,3*def(D-2) + 0,2*def(D-3)); fehlende = 0."""
    total = 0.0
    for w, d in zip(cfg.debt_weights, deficits):
        total += w * (d if _finite(d) else 0.0)  # type: ignore[operator]
    return min(cfg.debt_cap_min, total)


def nap_credit(nap_min: float | None, cfg: ScoringConfig = DEFAULT) -> float:
    return min(cfg.nap_credit_cap_min, nap_min) if _finite(nap_min) and nap_min > 0 else 0.0  # type: ignore[operator]


def compute_sleep_need(base: float, add: float, debt: float, nap: float) -> float:
    return base + add + debt - nap


def sleep_performance_pct(asleep: float, need: float) -> int:
    if need <= 0:
        return 100
    return int(min(100, rhu(100.0 * asleep / need)))


def sleep_efficiency_pct(asleep: float, in_bed: float | None) -> int | None:
    if not _finite(in_bed) or in_bed <= 0:  # type: ignore[operator]
        return None
    return int(clamp(rhu(100.0 * asleep / in_bed), 0, 100))  # type: ignore[operator]


def restorative_pct(deep: float | None, rem: float | None, asleep: float | None) -> int | None:
    if not (_finite(deep) and _finite(rem) and _finite(asleep)) or asleep <= 0:  # type: ignore[operator]
        return None
    return int(clamp(rhu(100.0 * (deep + rem) / asleep), 0, 100))  # type: ignore[operator]


def sleep_consistency_score(
    nights: Sequence[tuple[float, float]], cfg: ScoringConfig = DEFAULT,
) -> int | None:
    """nights = [(bett_min, aufwach_min)] relativ zu 12:00 des Vortags; mind. 3 Naechte.

    100 - (sd_bett + sd_wach)/2 * 100/90 mit Populations-SD, auf 0..100 begrenzt.
    """
    if len(nights) < cfg.consistency_min_nights:
        return None
    sd_bed = pop_sd([b for b, _ in nights]) or 0.0
    sd_wake = pop_sd([w for _, w in nights]) or 0.0
    score = 100.0 - ((sd_bed + sd_wake) / 2.0) * 100.0 / cfg.consistency_zero_sd_min
    return int(clamp(rhu(score), 0, 100))


def night_minutes_rel_noon(
    wake_date: date, sleep_start: datetime, sleep_end: datetime, tz: ZoneInfo,
) -> tuple[float, float]:
    """(Bettzeit, Aufwachzeit) in Minuten relativ zu 12:00 lokal am Vortag von `wake_date`.

    Es zaehlt die lokale Wanduhrzeit (Sommerzeitwechsel verschiebt nicht um eine Stunde).
    """
    ref = datetime.combine(wake_date - timedelta(days=1), time(12, 0))
    bed = sleep_start.astimezone(tz).replace(tzinfo=None)
    wake = sleep_end.astimezone(tz).replace(tzinfo=None)
    return (bed - ref).total_seconds() / 60.0, (wake - ref).total_seconds() / 60.0


# --------------------------------------------------------------------------------------
# 5.5 Coaching
# --------------------------------------------------------------------------------------
def strain_target(recovery: float | None, cfg: ScoringConfig = DEFAULT) -> tuple[float, float]:
    rec = cfg.target_default_recovery if recovery is None else recovery
    mid = cfg.target_base + cfg.target_per_rec * rec
    return (round1(clamp(mid - cfg.target_half_band, 0.0, 21.0)),
            round1(clamp(mid + cfg.target_half_band, 0.0, 21.0)))


def _to_minutes(t: time | str | int | float) -> float:
    if isinstance(t, (int, float)):
        return float(t)
    if isinstance(t, str):
        parts = t.split(":")
        h, m = int(parts[0]), int(parts[1])
        s = int(parts[2]) if len(parts) > 2 else 0
        return h * 60 + m + s / 60.0
    return t.hour * 60 + t.minute + t.second / 60.0


def bedtime(
    wake_time: time | str | float, need_min: float, goal_pct: float, efficiency: float,
    round_min: int = DEFAULT.bedtime_round_min,
) -> time:
    """Bettzeit = Weckzeit - need*goal/100/eff, auf 5 min abgerundet (frueher).

    Identisch zu `web/src/lib/sleepPlanner.ts`; gemeinsame Vektoren: tests/vectors/bedtime.json.
    """
    time_in_bed = need_min * goal_pct / 100.0 / efficiency
    raw = _to_minutes(wake_time) - time_in_bed
    snapped = math.floor(raw / round_min) * round_min
    snapped %= 1440
    return time(int(snapped // 60), int(snapped % 60))


def mean_efficiency(efficiencies: Sequence[float | None], cfg: ScoringConfig = DEFAULT) -> float:
    vals = [e for e in efficiencies if _finite(e)]
    if not vals:
        return cfg.efficiency_default
    return clamp(sum(vals) / len(vals) / 100.0, cfg.efficiency_clamp[0], cfg.efficiency_clamp[1])


# --------------------------------------------------------------------------------------
# 5.6 Stress
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class StressAgg:
    """Aggregat der baseline-tauglichen Werte eines Tages (Quelle A = Garmin 0..100, B = HF - RHR_14)."""
    source: str
    n: int
    s1: float
    s2: float


def stress_agg(source: str, values: Iterable[float]) -> StressAgg:
    n = 0
    s1 = s2 = 0.0
    for v in values:
        n += 1
        s1 += v
        s2 += v * v
    return StressAgg(source, n, s1, s2)


def stress_baseline(
    aggs: Iterable[StressAgg | None], cfg: ScoringConfig = DEFAULT,
) -> tuple[float, float, int] | None:
    """(Mittel, SD_eff, Tage) ueber alle Slots der Tage; None bei < 4 Tagen mit Daten."""
    n = 0
    s1 = s2 = 0.0
    days = 0
    for a in aggs:
        if a is None or a.n <= 0:
            continue
        days += 1
        n += a.n
        s1 += a.s1
        s2 += a.s2
    if days < cfg.baseline_min_days or n < 2:
        return None
    mu = s1 / n
    var = max(0.0, (s2 - n * mu * mu) / (n - 1))
    return mu, max(math.sqrt(var), cfg.stress_sd_floor), days


def stress_slot_score(x: float, mu: float, sigma: float) -> float:
    return clamp(1.0 + (x - mu) / sigma, 0.0, 3.0)


def stress_from_daily_avg(avg: float, mu: float, sigma: float, cfg: ScoringConfig = DEFAULT) -> float:
    """Tagesmittel ohne Reihe: clamp(1 + (avg - mu)/max(sigma, 3), 0, 3)."""
    return round1(clamp(1.0 + (avg - mu) / max(sigma, cfg.stress_sd_floor), 0.0, 3.0))


def stress_day_summary(
    slot_scores: Sequence[float | None], step_s: int = STRESS_STEP_S, cfg: ScoringConfig = DEFAULT,
) -> tuple[float, int] | None:
    vals = [s for s in slot_scores if s is not None]
    if not vals:
        return None
    high = sum(1 for s in vals if s >= cfg.stress_high_threshold)
    return round1(sum(vals) / len(vals)), rhu(high * step_s / 60.0)


# --------------------------------------------------------------------------------------
# 5.7 Health Monitor
# --------------------------------------------------------------------------------------
HEALTH_METRICS = ("hrv", "resting_hr", "respiration", "spo2")


def health_metric(
    metric: str, value: float | None, window_values: Sequence[float | None],
    cfg: ScoringConfig = DEFAULT,
) -> dict[str, Any]:
    log = metric == "hrv"
    floor_key = "hrv_ln" if log else metric
    base = baseline_stat(window_values, log=log)
    out: dict[str, Any] = {"metric": metric, "value": None if not _finite(value) else value,
                           "low": None, "high": None, "status": "insufficient", "z": None}
    if base.n < cfg.health_min_days or base.mean is None:
        return out
    sd = base.sd_eff(cfg.health_sd_floor[floor_key])
    k = cfg.health_k_sd
    lo_x, hi_x = base.mean - k * sd, base.mean + k * sd
    if log:
        out["low"], out["high"] = _round_n(math.exp(lo_x), 1), _round_n(math.exp(hi_x), 1)
    else:
        out["low"], out["high"] = _round_n(lo_x, 2), _round_n(hi_x, 2)
    if not _finite(value) or (log and value <= 0):  # type: ignore[operator]
        return out
    x = math.log(value) if log else float(value)  # type: ignore[arg-type]
    z = (x - base.mean) / sd
    out["z"] = _round_n(z, 2)
    bad = z if metric in ("resting_hr", "respiration") else -z   # positive = in schlechte Richtung
    if bad > cfg.health_alert_z:
        status = "alert"
    elif bad > k:
        status = "warn"
    else:
        status = "ok"
    if metric == "spo2" and value < cfg.spo2_absolute_alert:  # type: ignore[operator]
        status = "alert"
    out["status"] = status
    return out


def health_monitor(
    values: Mapping[str, float | None], windows: Mapping[str, Sequence[float | None]],
    cfg: ScoringConfig = DEFAULT,
) -> tuple[str, list[dict[str, Any]]]:
    flags = [health_metric(m, values.get(m), windows.get(m, ()), cfg) for m in HEALTH_METRICS]
    statuses = [f["status"] for f in flags if f["status"] != "insufficient"]
    if not statuses:
        return "insufficient", flags
    n_alert = statuses.count("alert")
    n_warn = statuses.count("warn")
    if n_alert >= 1 or n_warn >= 2:
        return "alert", flags
    if n_warn == 1:
        return "warn", flags
    return "ok", flags


# --------------------------------------------------------------------------------------
# 5.8 Healthspan-Light
# --------------------------------------------------------------------------------------
def healthspan(
    rows: Sequence[Mapping[str, Any]], *, sex: str, age: float | None, cfg: ScoringConfig = DEFAULT,
) -> tuple[float | None, float | None, dict[str, float]]:
    """(Score 0..1, Healthspan-Alter, Teilwerte) aus den Zeilen des 30-Tage-Fensters."""
    if len(rows) < cfg.hs_min_days:
        return None, None, {}
    parts: dict[str, float] = {}

    asleep = [r["sleep_asleep_min"] for r in rows if _finite(r.get("sleep_asleep_min"))]
    if asleep:
        lo, hi = cfg.hs_sleep_range_min
        parts["sleep_duration"] = sum(1 for a in asleep if lo <= a <= hi) / len(asleep)
    cons = [r["sleep_consistency"] for r in rows if _finite(r.get("sleep_consistency"))]
    if cons:
        parts["consistency"] = clamp((sum(cons) / len(cons) - cfg.hs_consistency_floor) / cfg.hs_consistency_span, 0, 1)
    steps = [r["steps"] for r in rows if _finite(r.get("steps"))]
    if steps:
        parts["steps"] = clamp((sum(steps) / len(steps) - cfg.hs_steps_floor) / cfg.hs_steps_span, 0, 1)
    zone_rows = [r["zone_seconds"] for r in rows
                 if isinstance(r.get("zone_seconds"), (list, tuple)) and len(r["zone_seconds"]) == 6]
    if len(zone_rows) >= cfg.hs_zone_min_days:
        weeks = len(zone_rows) / 7.0
        z13 = sum(z[1] + z[2] + z[3] for z in zone_rows) / 60.0 / weeks
        z45 = sum(z[4] + z[5] for z in zone_rows) / 60.0 / weeks
        parts["zones_1_3"] = min(1.0, z13 / cfg.hs_zone13_target_min_week)
        parts["zones_4_5"] = min(1.0, z45 / cfg.hs_zone45_target_min_week)
    rhr = [r["resting_hr"] for r in rows if _finite(r.get("resting_hr"))]
    if rhr:
        parts["resting_hr"] = clamp((cfg.hs_rhr_ref - sum(rhr) / len(rhr)) / cfg.hs_rhr_span, 0, 1)
    vo2 = [r["vo2max"] for r in rows if _finite(r.get("vo2max"))]
    if vo2:
        floor = cfg.hs_vo2_floor_female if sex == "female" else cfg.hs_vo2_floor_male
        parts["vo2max"] = clamp((vo2[-1] - floor) / cfg.hs_vo2_span, 0, 1)

    if len(parts) < cfg.hs_min_parts:
        return None, None, parts
    s = sum(parts.values()) / len(parts)
    if s >= cfg.hs_neutral:
        delta = cfg.hs_best_delta * (s - cfg.hs_neutral) / (1.0 - cfg.hs_neutral)
    else:
        delta = cfg.hs_worst_delta * (cfg.hs_neutral - s) / cfg.hs_neutral
    h_age = round1(age + delta) if _finite(age) else None  # type: ignore[operator]
    return _round_n(s, 3), h_age, {k: _round_n(v, 3) for k, v in parts.items()}


# --------------------------------------------------------------------------------------
# 5.9 Journal-Impacts
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ImpactResult:
    n_yes: int
    n_no: int
    mean_yes: float | None
    mean_no: float | None
    diff: float | None
    category: str


def journal_impact(
    recovery_after_yes: Sequence[float], recovery_after_no: Sequence[float], cfg: ScoringConfig = DEFAULT,
) -> ImpactResult:
    n_yes, n_no = len(recovery_after_yes), len(recovery_after_no)
    m_yes = _round_n(sum(recovery_after_yes) / n_yes, 1) if n_yes else None
    m_no = _round_n(sum(recovery_after_no) / n_no, 1) if n_no else None
    diff = _round_n(m_yes - m_no, 1) if (m_yes is not None and m_no is not None) else None
    if n_yes < cfg.impact_min_per_group or n_no < cfg.impact_min_per_group or diff is None:
        category = "insufficient"
    else:
        a = abs(diff)
        if a < cfg.impact_slight:
            category = "none"
        elif a < cfg.impact_strong:
            category = "slight_pos" if diff > 0 else "slight_neg"
        else:
            category = "strong_pos" if diff > 0 else "strong_neg"
    return ImpactResult(n_yes, n_no, m_yes, m_no, diff, category)


# --------------------------------------------------------------------------------------
# Tagesbewertung (Orchestrierung der reinen Funktionen)
# --------------------------------------------------------------------------------------
@dataclass
class SettingsRecord:
    age: float | None = None
    sex: str = "male"
    max_hr: float | None = None
    base_sleep_need_min: float = 480
    wake_time_weekday: time = time(6, 30)
    wake_time_weekend: time = time(8, 30)
    sleep_goal_pct: int = 100
    baseline_window_days: int = 14
    timezone: str = "Europe/Berlin"


@dataclass
class DayData:
    """Alles, was fuer einen Tag bekannt ist (Zeile + Reihen + Aktivitaeten)."""
    day: date
    row: dict[str, Any]
    hr: list[int | None] | None = None            # 720 Slots a 120 s
    stress_raw: list[int | None] | None = None    # 480 Slots a 180 s, Garmin 0..100 (E17)
    activities: list[ActivityInput] = field(default_factory=list)


@dataclass
class DayScore:
    day: date
    columns: dict[str, Any]                       # abgeleitete daily_metrics-Spalten
    stress_series: list[int | None] | None        # round(s*100) je 180-s-Slot
    activities: dict[int, ActivityResult]
    stress_agg: StressAgg | None


_DERIVED_NULL = {
    "sleep_need_min": None, "sleep_debt_min": None, "sleep_performance": None,
    "sleep_efficiency": None, "sleep_consistency": None, "restorative_pct": None,
    "recovery": None, "recovery_zone": None, "trimp": None, "strain": None, "strain_source": None,
    "zone_seconds": None, "stress_score": None, "stress_high_min": None, "health_status": None,
    "health_flags": None, "strain_target_low": None, "strain_target_high": None,
    "sleep_need_tonight_min": None, "recommended_bedtime": None, "healthspan_score": None,
    "healthspan_age": None, "baseline": None,
}


class DayScorer:
    """Bewertet Tage chronologisch. `days` enthaelt Ziel- und Historientage."""

    def __init__(
        self,
        days: Mapping[date, DayData],
        settings: SettingsRecord,
        *,
        today: date,
        garmin_max_hr: float | None = None,
        cfg: ScoringConfig = DEFAULT,
    ) -> None:
        self.days = days
        self.settings = settings
        self.today = today
        self.garmin_max_hr = garmin_max_hr
        self.cfg = cfg
        self.tz = ZoneInfo(settings.timezone)
        self.rows: dict[date, dict[str, Any]] = {d: dict(dd.row) for d, dd in days.items()}
        self._agg_memo: dict[tuple[date, str], StressAgg | None] = {}
        self._last_stress_stat: tuple[float, float] | None = None
        self._hrmax, self._hrmax_estimated = resolve_max_hr(
            settings.max_hr, garmin_max_hr, settings.age, cfg)

    # ---- Zugriff auf Historie -------------------------------------------------------
    def _vals(self, day: date, key: str, first_offset: int, last_offset: int) -> list[float]:
        out: list[float] = []
        for off in range(first_offset, last_offset + 1):
            r = self.rows.get(day + timedelta(days=off))
            if r is not None and _finite(r.get(key)):
                out.append(float(r[key]))
        return out

    def rhr14(self, day: date) -> float:
        vals = self._vals(day, "resting_hr", -(self.cfg.rhr_window_days - 1), 0)
        if vals:
            return sum(vals) / len(vals)
        return self.cfg.default_rhr

    def _day_start(self, day: date) -> datetime:
        return datetime(day.year, day.month, day.day, tzinfo=self.tz).astimezone(UTC)

    def _asleep(self, row: Mapping[str, Any]) -> float | None:
        a = row.get("sleep_asleep_min")
        if _finite(a) and a > 0:
            return float(a)
        parts = [row.get(k) for k in ("sleep_light_min", "sleep_deep_min", "sleep_rem_min")]
        if all(_finite(p) for p in parts) and sum(parts) > 0:  # type: ignore[arg-type]
            return float(sum(parts))  # type: ignore[arg-type]
        return None

    def _row_strain(self, day: date) -> float | None:
        r = self.rows.get(day)
        v = None if r is None else r.get("strain")
        return float(v) if _finite(v) else None

    def _asleep_of(self, day: date) -> float | None:
        r = self.rows.get(day)
        return None if r is None else self._asleep(r)

    def _deficit(self, night: date) -> float:
        """Defizit der Nacht, die am Morgen `night` endet (Belastung = Strain des Vortags)."""
        add = strain_add(self._row_strain(night - timedelta(days=1)), self.cfg)
        return night_deficit(self.settings.base_sleep_need_min, add, self._asleep_of(night))

    # ---- Stress-Aggregate -----------------------------------------------------------
    def _awake_mask(self, day: date, n_slots: int, step_s: int) -> list[bool] | None:
        r = self.rows.get(day) or {}
        return asleep_slot_mask(r.get("sleep_start"), r.get("sleep_end"), self._day_start(day), step_s, n_slots)

    def _activity_mask(self, data: DayData, n_slots: int, step_s: int) -> list[bool]:
        mask = [False] * n_slots
        start = self._day_start(data.day)
        for act in data.activities:
            if not _finite(act.duration_s):
                continue
            s0 = (act.start_at - start).total_seconds()
            for i in range(n_slots):
                c = i * step_s + step_s / 2
                if s0 <= c < s0 + act.duration_s:  # type: ignore[operator]
                    mask[i] = True
        return mask

    def _stress_values(self, day: date, source: str) -> list[tuple[int, float]] | None:
        """(Slot, Wert) der baseline-tauglichen Wach-Slots; None, wenn die Quelle fehlt."""
        data = self.days.get(day)
        if data is None:
            return None
        asleep = self._awake_mask(day, STRESS_SLOTS, STRESS_STEP_S)
        if source == "A":
            if data.stress_raw is None:
                return None
            return [(i, float(v)) for i, v in enumerate(data.stress_raw)
                    if v is not None and not (asleep and asleep[i])]
        if data.hr is None or all(v is None for v in data.hr):
            return None
        rhr = self.rhr14(day)
        act = self._activity_mask(data, STRESS_SLOTS, STRESS_STEP_S)
        out: list[tuple[int, float]] = []
        for i in range(STRESS_SLOTS):
            if (asleep and asleep[i]) or act[i]:
                continue
            j = int((i * STRESS_STEP_S + STRESS_STEP_S / 2) // HR_STEP_S)
            hr = data.hr[j] if j < len(data.hr) else None
            if hr is not None:
                out.append((i, float(hr) - rhr))
        return out

    def stress_agg_for(self, day: date, source: str) -> StressAgg | None:
        key = (day, source)
        if key not in self._agg_memo:
            vals = self._stress_values(day, source)
            self._agg_memo[key] = None if vals is None else stress_agg(source, (v for _, v in vals))
        return self._agg_memo[key]

    # ---- Hauptfunktion --------------------------------------------------------------
    def score(self, day: date) -> DayScore:
        cfg, st = self.cfg, self.settings
        data = self.days[day]
        row = self.rows[day]
        flags: set[str] = set()
        out: dict[str, Any] = dict(_DERIVED_NULL)
        for key in _DERIVED_NULL:   # alte Ergebnisse duerfen die Neuberechnung nicht beeinflussen
            row[key] = None
        day_start = self._day_start(day)

        # --- Schlaf-Grunddaten
        asleep = self._asleep(row)
        sleep_start, sleep_end = row.get("sleep_start"), row.get("sleep_end")
        in_bed = row.get("sleep_in_bed_min")
        if sleep_start is not None and sleep_end is not None and sleep_end > sleep_start:
            in_bed = rhu((sleep_end - sleep_start).total_seconds() / 60.0)
            out["sleep_in_bed_min"] = in_bed
        if asleep is not None:
            stages = [row.get(k) for k in ("sleep_light_min", "sleep_deep_min", "sleep_rem_min")]
            if not all(_finite(s) for s in stages):
                flags.add(F_SLEEP_STAGES_MISSING)
        elif day >= self.today:
            flags.add(F_AWAITING_SLEEP)
        else:
            flags.add(F_NO_SLEEP)

        # --- Strain
        rhr14 = self.rhr14(day)
        n_hr = HR_SLOTS
        asleep_mask = asleep_slot_mask(sleep_start, sleep_end, day_start, HR_STEP_S, n_hr)
        strain = compute_day_strain(
            hr_slots=data.hr, activities=data.activities, day_start=day_start, rhr14=rhr14,
            hrmax=self._hrmax, sex=st.sex, asleep_mask=asleep_mask, cfg=cfg)
        flags.update(strain.flags)
        if self._hrmax_estimated and strain.strain is not None:
            flags.add(F_MAX_HR_ESTIMATED)
        out["trimp"], out["strain"], out["strain_source"] = strain.trimp, strain.strain, strain.source
        out["zone_seconds"] = strain.zone_seconds
        # Strain des Tages sofort fuer Folgetage sichtbar machen
        row["strain"] = strain.strain
        row["zone_seconds"] = strain.zone_seconds

        # --- Schlafbedarf und -leistung (Nacht, die am Morgen `day` endet)
        base = float(st.base_sleep_need_min)
        add_d = strain_add(self._row_strain(day - timedelta(days=1)), cfg)
        sleep_perf: int | None = None
        if asleep is not None:
            deficits = [self._deficit(day - timedelta(days=k)) for k in (1, 2, 3)]
            debt = sleep_debt(deficits, cfg)
            nap = nap_credit(self.rows.get(day - timedelta(days=1), {}).get("nap_min"), cfg)
            need = compute_sleep_need(base, add_d, debt, nap)
            sleep_perf = sleep_performance_pct(asleep, need)
            out["sleep_need_min"] = rhu(need)
            out["sleep_debt_min"] = rhu(debt)
            out["sleep_performance"] = sleep_perf
            in_bed_val = in_bed if _finite(in_bed) else None
            if in_bed_val is None and _finite(row.get("sleep_awake_min")):
                in_bed_val = asleep + row["sleep_awake_min"]
            out["sleep_efficiency"] = sleep_efficiency_pct(asleep, in_bed_val)
            out["restorative_pct"] = restorative_pct(row.get("sleep_deep_min"), row.get("sleep_rem_min"), asleep)
            # Konsistenz: Naechte D-3 .. D
            nights = []
            for k in range(cfg.consistency_nights):
                d = day - timedelta(days=k)
                r = self.rows.get(d)
                if r and r.get("sleep_start") is not None and r.get("sleep_end") is not None:
                    nights.append(night_minutes_rel_noon(d, r["sleep_start"], r["sleep_end"], self.tz))
            out["sleep_consistency"] = sleep_consistency_score(nights, cfg)
            row["sleep_efficiency"] = out["sleep_efficiency"]
            row["sleep_consistency"] = out["sleep_consistency"]
        # sonst: Schlafwerte bleiben null (Flag no_sleep bzw. awaiting_sleep)

        # --- Recovery
        w = st.baseline_window_days
        base_hrv = baseline_stat(self._vals(day, "hrv_ms", -w, -1), log=True)
        base_rhr = baseline_stat(self._vals(day, "resting_hr", -w, -1))
        base_resp = baseline_stat(self._vals(day, "respiration_rate", -w, -1))
        rec = None
        if asleep is None and day >= self.today:
            # Schlaf von heute noch nicht eingetroffen: keine Recovery (wird spaeter nachberechnet)
            if not _finite(row.get("hrv_ms")):
                flags.add(F_NO_HRV)
            if not _finite(row.get("resting_hr")):
                flags.add(F_NO_RHR)
        else:
            rec = compute_recovery(
                hrv_ms=row.get("hrv_ms"), resting_hr=row.get("resting_hr"),
                respiration=row.get("respiration_rate"), sleep_performance=sleep_perf,
                base_hrv=base_hrv, base_rhr=base_rhr, base_resp=base_resp, cfg=cfg)
            flags.update(rec.flags)
            out["recovery"], out["recovery_zone"] = rec.recovery, rec.zone
        row["recovery"] = out["recovery"]

        # --- Coaching
        recovery_for_target: float | None = out["recovery"]
        if recovery_for_target is None:
            for k in range(1, cfg.target_recovery_lookback_days + 1):
                prev = self.rows.get(day - timedelta(days=k), {}).get("recovery")
                if _finite(prev):
                    recovery_for_target = float(prev)
                    break
        out["strain_target_low"], out["strain_target_high"] = strain_target(recovery_for_target, cfg)

        # Bedarf der kommenden Nacht D -> D+1
        add_t = strain_add(strain.strain, cfg)
        deficits_t = [self._deficit(day - timedelta(days=k)) for k in (0, 1, 2)]
        debt_t = sleep_debt(deficits_t, cfg)
        nap_t = nap_credit(row.get("nap_min"), cfg)
        need_t = compute_sleep_need(base, add_t, debt_t, nap_t)
        need_tonight = rhu(need_t)
        out["sleep_need_tonight_min"] = need_tonight
        effs = self._vals(day, "sleep_efficiency", -(cfg.efficiency_nights - 1), 0)
        eff = mean_efficiency(effs, cfg)
        wake_day = day + timedelta(days=1)
        wake_t = st.wake_time_weekday if wake_day.weekday() < 5 else st.wake_time_weekend
        out["recommended_bedtime"] = bedtime(wake_t, need_tonight, st.sleep_goal_pct, eff, cfg.bedtime_round_min)

        # --- Stress
        stress_series, agg_today = self._score_stress(day, data, row, flags, out)

        # --- Health Monitor
        hw = cfg.health_window_days
        windows = {
            "hrv": self._vals(day, "hrv_ms", -hw, -1),
            "resting_hr": self._vals(day, "resting_hr", -hw, -1),
            "respiration": self._vals(day, "respiration_rate", -hw, -1),
            "spo2": self._vals(day, "spo2_avg", -hw, -1),
        }
        values = {"hrv": row.get("hrv_ms"), "resting_hr": row.get("resting_hr"),
                  "respiration": row.get("respiration_rate"), "spo2": row.get("spo2_avg")}
        out["health_status"], out["health_flags"] = health_monitor(values, windows, cfg)

        # --- Healthspan-Light
        window_rows = []
        for k in range(cfg.hs_window_days - 1, -1, -1):
            r = self.rows.get(day - timedelta(days=k))
            if r is not None and _has_raw_data(r):
                window_rows.append(r)
        hs_score, hs_age, _parts = healthspan(window_rows, sex=st.sex, age=st.age, cfg=cfg)
        out["healthspan_score"], out["healthspan_age"] = hs_score, hs_age

        # --- Baseline-Dokumentation
        stress_stat = self._last_stress_stat
        out["baseline"] = {
            "days": max(base_hrv.n, base_rhr.n),
            "hrv_ln_mean": _opt_round(base_hrv.mean, 4),
            "hrv_ln_sd": _opt_round(base_hrv.sd_eff(cfg.sd_floor_ln_hrv) if base_hrv.n else None, 4),
            "rhr_mean": _opt_round(base_rhr.mean, 2),
            "rhr_sd": _opt_round(base_rhr.sd_eff(cfg.sd_floor_rhr) if base_rhr.n else None, 2),
            "resp_mean": _opt_round(base_resp.mean, 2),
            "resp_sd": _opt_round(base_resp.sd_eff(cfg.sd_floor_resp) if base_resp.n else None, 2),
            "stress_mean": _opt_round(stress_stat[0], 2) if stress_stat else None,
            "stress_sd": _opt_round(stress_stat[1], 2) if stress_stat else None,
        }
        out["data_flags"] = sorted(flags)
        out["scoring_version"] = SCORING_VERSION
        # abgeleitete Spalten in die Arbeitszeile uebernehmen (Folgetage lesen sie)
        for k in ("sleep_need_min", "sleep_debt_min", "sleep_performance", "restorative_pct"):
            row[k] = out.get(k)
        self._last_stress_stat = None
        return DayScore(day, out, stress_series, strain.activities, agg_today)

    def _score_stress(
        self, day: date, data: DayData, row: dict[str, Any], flags: set[str], out: dict[str, Any],
    ) -> tuple[list[int | None] | None, StressAgg | None]:
        cfg = self.cfg
        days_back = [day - timedelta(days=k) for k in range(1, cfg.stress_baseline_days + 1)]
        self._last_stress_stat = None
        agg_today: StressAgg | None = None
        for source in ("A", "B"):
            vals = self._stress_values(day, source)
            if vals is None:
                continue
            agg_today = self.stress_agg_for(day, source)
            base = stress_baseline((self.stress_agg_for(d, source) for d in days_back), cfg)
            if base is None or not vals:
                continue
            mu, sigma, _n = base
            scores: list[float | None] = [None] * STRESS_SLOTS
            for i, x in vals:
                scores[i] = stress_slot_score(x, mu, sigma)
            summary = stress_day_summary(scores, STRESS_STEP_S, cfg)
            if summary is None:
                continue
            out["stress_score"], out["stress_high_min"] = summary
            self._last_stress_stat = (mu, sigma)
            series = [None if s is None else rhu(s * 100.0) for s in scores]
            return series, agg_today
        # keine Reihe nutzbar
        flags.add(F_NO_STRESS_SERIES)
        avg = row.get("garmin_stress_avg")
        if _finite(avg):
            hist = self._vals(day, "garmin_stress_avg", -cfg.stress_baseline_days, -1)
            if len(hist) >= cfg.baseline_min_days:
                mu = sum(hist) / len(hist)
                sd = sample_sd(hist) or 0.0
                out["stress_score"] = stress_from_daily_avg(float(avg), mu, sd, cfg)
                self._last_stress_stat = (mu, max(sd, cfg.stress_sd_floor))
        return None, agg_today


def _opt_round(x: float | None, n: int) -> float | None:
    return None if x is None else _round_n(x, n)


_RAW_KEYS = ("resting_hr", "hrv_ms", "steps", "sleep_asleep_min", "respiration_rate", "strain")


def _has_raw_data(row: Mapping[str, Any]) -> bool:
    return any(_finite(row.get(k)) for k in _RAW_KEYS)


def score_days(
    days: Mapping[date, DayData],
    targets: Sequence[date],
    settings: SettingsRecord,
    *,
    today: date,
    garmin_max_hr: float | None = None,
    cfg: ScoringConfig = DEFAULT,
) -> dict[date, DayScore]:
    """Bewertet `targets` chronologisch; `days` liefert zusaetzlich die Historie."""
    scorer = DayScorer(days, settings, today=today, garmin_max_hr=garmin_max_hr, cfg=cfg)
    result: dict[date, DayScore] = {}
    for d in sorted(set(targets)):
        if d in days:
            result[d] = scorer.score(d)
    return result


# --------------------------------------------------------------------------------------
# Journal-Impacts ueber Tage hinweg
# --------------------------------------------------------------------------------------
def compute_journal_impacts(
    entries: Iterable[tuple[date, str, bool]],      # (Tag des Verhaltens, question_id, Antwort)
    recovery_by_day: Mapping[date, float | None],
    active_questions: Iterable[str],
    *,
    today: date,
    cfg: ScoringConfig = DEFAULT,
) -> dict[str, ImpactResult]:
    """Paare (Antwort an Tag d, Recovery an d+1) der letzten `impact_window_days` Tage."""
    earliest = today - timedelta(days=cfg.impact_window_days)
    groups: dict[str, dict[bool, list[float]]] = defaultdict(lambda: {True: [], False: []})
    active = set(active_questions)
    for d, qid, answer in entries:
        if qid not in active or d < earliest or d > today:
            continue
        rec = recovery_by_day.get(d + timedelta(days=1))
        if _finite(rec):
            groups[qid][bool(answer)].append(float(rec))  # type: ignore[arg-type]
    return {
        qid: journal_impact(groups[qid][True], groups[qid][False], cfg)
        for qid in sorted(active)
    }
