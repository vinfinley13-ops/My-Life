"""Deterministische Garmin-Antworten (Form "shape_a") fuer Pipeline-Tests ohne Netz."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sync.tests.fakes import FakeGarmin, Resp

TZ = ZoneInfo("Europe/Berlin")
UTC = timezone.utc
EPOCH_DAY = date(2026, 1, 1)

# Auffaellige Werte, die in keinem Log vorkommen duerfen (Gesundheitsdaten)
SENTINEL_HRV = 66.37
SENTINEL_STEPS = 11873


def n_of(d: date) -> int:
    return (d - EPOCH_DAY).days


def ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def local_mid(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=TZ).astimezone(UTC)


def rhr(d: date) -> int:
    return 50 + n_of(d) % 4


def hrv(d: date) -> float:
    return SENTINEL_HRV if d == date(2026, 11, 29) else round(58 + (n_of(d) % 9) * 1.7 + 0.37, 2)


def steps(d: date) -> int:
    return SENTINEL_STEPS if d == date(2026, 11, 29) else 7000 + (n_of(d) * 137) % 5000


def asleep_min(d: date) -> int:
    return 400 + (n_of(d) % 6) * 12


def has_activity(d: date) -> bool:
    return n_of(d) % 3 == 0


def sleep_window(d: date) -> tuple[datetime, datetime]:
    prev = d - timedelta(days=1)
    start = datetime(prev.year, prev.month, prev.day, 23, (n_of(d) % 3) * 10, tzinfo=TZ).astimezone(UTC)
    return start, start + timedelta(minutes=asleep_min(d) + 30)


def daily_record(d: date) -> dict[str, Any]:
    return {"calendarDate": d.isoformat(), "movement": {"steps": steps(d), "distance": steps(d) * 0.75},
            "heartRate": {"restingValue": rhr(d)}, "calories": {"active": 600 + n_of(d) % 50},
            "bodyBattery": {"lowest": 20 + n_of(d) % 5, "highest": 85 + n_of(d) % 5},
            "stress": {"average": 25 + n_of(d) % 9}}


def sleep_record(d: date) -> dict[str, Any]:
    total = asleep_min(d)
    start, end = sleep_window(d)
    return {"dailySleepDTO": {
        "calendarDate": d.isoformat(), "sleepTimeSeconds": total * 60, "deepSleepSeconds": 90 * 60,
        "lightSleepSeconds": (total - 180) * 60, "remSleepSeconds": 90 * 60, "awakeSleepSeconds": 30 * 60,
        "napTimeSeconds": 0, "sleepStartTimestampGMT": ms(start), "sleepEndTimestampGMT": ms(end),
        "sleepScores": {"overall": {"value": 70 + n_of(d) % 20}}, "averageRespirationValue": 14.0 + (n_of(d) % 5) * 0.2,
        "averageSpO2Value": 95.0 + n_of(d) % 3, "lowestSpO2Value": 90.0 + n_of(d) % 3}}


def hr_payload(d: date) -> dict[str, Any]:
    mid = local_mid(d)
    start, end = sleep_window(d)
    vals = []
    for slot in range(720):
        t = mid + timedelta(seconds=slot * 120 + 30)
        if has_activity(d) and 540 <= slot < 568:
            hr = 150
        elif start <= t < end:
            hr = 50
        else:
            hr = 58 + slot % 4
        vals.append([ms(t), hr])
    return {"restingHeartRate": rhr(d), "heartRateValues": vals}


def stress_payload(d: date) -> dict[str, Any]:
    mid = local_mid(d)
    return {"stressValuesArray": [[ms(mid + timedelta(seconds=j * 180 + 30)), 20 + (j + n_of(d)) % 11]
                                  for j in range(480)]}


def bb_record(d: date) -> dict[str, Any]:
    mid = local_mid(d)
    return {"date": d.isoformat(), "charged": 50 + n_of(d) % 10, "drained": 45 + n_of(d) % 10,
            "bodyBatteryValuesArray": [[ms(mid + timedelta(seconds=j * 180 + 20)), 30 + j % 60] for j in range(40)]}


def activity_record(d: date) -> dict[str, Any]:
    start = local_mid(d) + timedelta(hours=18)
    return {"activityId": 1000 + n_of(d), "startTimeGMT": start.strftime("%Y-%m-%d %H:%M:%S"),
            "activityName": "Laufen", "activityType": {"typeKey": "running"}, "duration": 3360.0,
            "averageHR": 150, "maxHR": 170, "calories": 500, "distance": 8000.0,
            "hrTimeInZone_1": 100.0, "hrTimeInZone_2": 300.0, "hrTimeInZone_3": 2000.0,
            "hrTimeInZone_4": 900.0, "hrTimeInZone_5": 60.0}


def _days(params: dict, first: date, last: date) -> list[date]:
    s = max(date.fromisoformat(params["startDate"]), first)
    e = min(date.fromisoformat(params["endDate"]), last)
    return [s + timedelta(days=i) for i in range((e - s).days + 1)] if e >= s else []


class World:
    """Installiert Routen fuer die Tage [first, last] in einem FakeGarmin."""

    def __init__(self, first: date, last: date, *, today: date = date(2026, 11, 29), sleep_today: bool = True,
                 with_stress: bool = True, with_hr: bool = True) -> None:
        self.first, self.last, self.today = first, last, today
        self.sleep_today = sleep_today
        self.with_stress = with_stress
        self.with_hr = with_hr

    def _in(self, d: date) -> bool:
        return self.first <= d <= self.last

    def _range(self, path: str) -> tuple[date, date]:
        parts = path.rstrip("/").split("/")
        return date.fromisoformat(parts[-2]), date.fromisoformat(parts[-1])

    def _rng_days(self, path: str) -> list[date]:
        s, e = self._range(path)
        s, e = max(s, self.first), min(e, self.last)
        return [s + timedelta(days=i) for i in range((e - s).days + 1)] if e >= s else []

    def install(self, g: FakeGarmin) -> FakeGarmin:
        w = self
        g.route("/usersummary-service/v2/dailysummaries",
                lambda p, q: {"data": [daily_record(d) for d in _days(q, w.first, w.last)]})
        g.route("/sleep-service/sleep/dailySleepSummariesByDate",
                lambda p, q: [dict(sleep_record(d)["dailySleepDTO"]) for d in _days(q, w.first, w.last)
                              if w.sleep_today or d < w.today])
        g.route("/hrv-service/hrv/daily/*", lambda p, q: {"hrvSummaries": [
            {"calendarDate": d.isoformat(), "lastNightAvg": hrv(d), "weeklyAvg": 62.0, "status": "BALANCED"}
            for d in w._rng_days(p)]})
        g.route("/usersummary-service/stats/stress/daily/*", lambda p, q: [
            {"calendarDate": d.isoformat(), "values": {"overallStressLevel": 25 + n_of(d) % 9, "maxStressLevel": 90}}
            for d in w._rng_days(p)])
        g.route("/wellness-service/wellness/bodyBattery/reports/daily",
                lambda p, q: [bb_record(d) for d in _days(q, w.first, w.last)])
        g.route("/usersummary-service/stats/steps/daily/*", lambda p, q: [
            {"calendarDate": d.isoformat(), "totalSteps": steps(d)} for d in w._rng_days(p)])

        def day_of(q: dict, p: str) -> date:
            return date.fromisoformat(q["date"]) if "date" in q else date.fromisoformat(p.rsplit("/", 1)[-1])

        def sleep(p: str, q: dict) -> Any:
            d = day_of(q, p)
            if not w._in(d) or (d >= w.today and not w.sleep_today):
                return Resp(404, "no data")
            return sleep_record(d)

        g.route("/sleep-service/sleep/dailySleep", sleep)
        g.route("/hrv-service/hrv/*", lambda p, q: (
            {"hrvSummary": {"calendarDate": day_of(q, p).isoformat(), "lastNightAvg": hrv(day_of(q, p)),
                            "weeklyAvg": 62.0, "status": "BALANCED"}} if w._in(day_of(q, p)) else Resp(404)))
        g.route("/wellness-service/wellness/dailyHeartRate", lambda p, q: (
            hr_payload(day_of(q, p)) if w.with_hr and w._in(day_of(q, p)) else Resp(404)))
        g.route("/wellness-service/wellness/daily/spo2acclimation/*", lambda p, q: (
            {"averageSpO2": 96.0, "lowestSpO2": 91} if w._in(day_of(q, p)) else Resp(404)))
        g.route("/wellness-service/wellness/dailyStress/*", lambda p, q: (
            stress_payload(day_of(q, p)) if w.with_stress and w._in(day_of(q, p)) else Resp(404)))

        def acts(p: str, q: dict) -> Any:
            days = [d for d in _days(q, w.first, w.last) if has_activity(d)]
            recs = sorted((activity_record(d) for d in days), key=lambda r: r["startTimeGMT"], reverse=True)
            start, limit = int(q.get("start", 0)), int(q.get("limit", 20))
            return recs[start:start + limit]

        g.route("/activitylist-service/activities/search/activities", acts)
        g.route("/activity-service/activity/*", lambda p, q: {"summaryDTO": {
            "hrTimeInZone_1": 100.0, "hrTimeInZone_2": 300.0, "hrTimeInZone_3": 2000.0,
            "hrTimeInZone_4": 900.0, "hrTimeInZone_5": 60.0}})
        g.route("/metrics-service/metrics/maxmet/daily/*",
                lambda p, q: [{"calendarDate": w.today.isoformat(), "generic": {"vo2MaxPreciseValue": 52.3}}])
        g.route("/fitnessage-service/fitnessage/v2/*", {"fitnessAge": 17.8})
        g.route("/biometric-service/heartRateZones/v2", [{"maxHeartRateUsed": 195}])
        g.route("/userprofile-service/userprofile/settings", {"userData": {"gender": "MALE"}, "userSleep": {}})
        return g
