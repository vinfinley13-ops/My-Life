"""Probe-Modus (SPEC 4.8): Struktur, Datenschutz-Redaktion, Kuerzung, Ablage."""

from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from sync import probe as pr
from sync.config import SyncConfig
from sync.garmin import GarminSession
from sync.supa import SupaClient
from sync.tests.conftest import NOW, TODAY
from sync.tests.fakes import (
    GARMIN_KEY, OWNER, SERVICE_KEY, SUPA_URL, FakeGarmin, FakePostgrest, Resp,
)
from sync.tests.garmin_data import SENTINEL_HRV, World

EMAIL = "nutzer.beispiel@example.org"
DAY_WITH_ACTIVITY = date(2026, 11, 27)          # n_of % 3 == 0 -> die Test-Welt hat dort eine Aktivitaet
DAY_WITHOUT = date(2026, 11, 28)


# ------------------------------------------------------------------------------ Schluessel und Redaktion
@pytest.mark.parametrize("key", [
    "email", "userEmail", "EMAIL_ADDRESS", "userName", "displayName", "fullName", "profileImageUrlLarge",
    "latitude", "longitude", "startLatitude", "endLongitude", "polyline", "locationName", "gpsData", "GPS",
    "lat", "lon", "startLat", "end_lon", "start_lat", "LAT",
])
def test_sensitive_keys_are_detected(key: str) -> None:
    assert pr.is_sensitive_key(key), key


@pytest.mark.parametrize("key", [
    "calendarDate", "latest", "platform", "plan", "calories", "colon", "lonely", "dailySleepDTO", "vo2MaxValue",
    "averageHR", "sleepTimeSeconds", "slat", "flat", "steps",
])
def test_harmless_keys_are_not_flagged(key: str) -> None:
    assert not pr.is_sensitive_key(key), key


def test_redact_payload_masks_keys_patterns_and_registered_secrets() -> None:
    from sync import config
    config.register_secret(GARMIN_KEY)
    payload = {
        "userData": {"email": EMAIL, "displayName": "Max M.", "gender": "MALE", "weightInKg": 71.5},
        "activities": [{"activityId": 1, "startLatitude": 52.5, "endLongitude": 13.4, "name": f"Lauf {EMAIL}",
                        "polyline": "abc", "avgHR": 150}],
        "note": f"key {GARMIN_KEY} tok eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2ln",
        7: {"location": "Berlin"},
    }
    out = pr.redact_payload(payload)
    text = json.dumps(out)
    assert out["userData"]["email"] == "***" and out["userData"]["displayName"] == "***"
    assert out["userData"]["gender"] == "MALE" and out["userData"]["weightInKg"] == 71.5
    act = out["activities"][0]
    assert act["startLatitude"] == "***" and act["endLongitude"] == "***" and act["polyline"] == "***"
    assert act["avgHR"] == 150 and act["activityId"] == 1                      # Gesundheits-/Trainingswerte bleiben
    for needle in (EMAIL, GARMIN_KEY, "eyJhbGci", "Max M.", "Berlin", "52.5"):
        assert needle not in text, needle
    assert payload["userData"]["email"] == EMAIL                                 # Eingabe unveraendert


def test_redact_payload_handles_scalars_and_none() -> None:
    assert pr.redact_payload(None) is None and pr.redact_payload(5) == 5 and pr.redact_payload([]) == []
    assert pr.redact_payload({"a": [None, {"email": None}]}) == {"a": [None, {"email": "***"}]}


# ------------------------------------------------------------------------------ Kuerzen
def test_shorten_cuts_long_arrays_and_marks_them() -> None:
    resp = {"values": list(range(1000)), "keep": [1, 2, 3], "nested": {"deep": list(range(500))}}
    out = pr.shorten(resp)
    assert len(out["values"]) == 200 and out["_truncated"] == {"values": 800}
    assert out["keep"] == [1, 2, 3]
    assert len(out["nested"]["deep"]) == 200 and out["nested"]["_truncated"] == {"deep": 300}


def test_shorten_top_level_list_is_wrapped() -> None:
    out = pr.shorten(list(range(500)))
    assert out == {"_truncated": 300, "items": list(range(200))}
    assert pr.shorten([1, 2]) == [1, 2] and pr.shorten({"a": 1}) == {"a": 1} and pr.shorten(None) is None


def test_shorten_enforces_the_byte_limit() -> None:
    big = {"rows": [{"text": "x" * 2000} for _ in range(190)]}                  # ~380 KB bei 190 Elementen
    out = pr.shorten(big, max_bytes=300_000)
    assert len(json.dumps(out)) <= 300_000
    huge = {"blob": "y" * 400_000}
    out2 = pr.shorten(huge, max_bytes=300_000)
    assert out2 == {"_truncated_bytes": len(json.dumps(huge))}


def test_top_level_keys() -> None:
    assert pr.top_level_keys({"b": 1, "a": 2}) == ["b", "a"]
    assert pr.top_level_keys([{"x": 1, "y": 2}, {"z": 3}]) == ["<Liste:2>", "x", "y"]
    assert pr.top_level_keys([1, 2, 3]) == ["<Liste:3>"] and pr.top_level_keys("text") == [] and pr.top_level_keys(None) == []
    assert len(pr.top_level_keys({f"k{i}": i for i in range(100)})) == 60


# ------------------------------------------------------------------------------ build_probe
@pytest.fixture
def probe_env(tmp_path: Path):
    fake = FakeGarmin(now=NOW.timestamp())
    World(TODAY - timedelta(days=60), TODAY).install(fake)
    fake.route("/userprofile-service/userprofile/settings",
               {"userData": {"email": EMAIL, "displayName": "Max M.", "gender": "MALE"}, "userSleep": {"sleepTime": 82800}})
    session = GarminSession(GARMIN_KEY, SyncConfig(pause_s=0.0), session=fake, token_cache=tmp_path / "t.json",
                            sleep=lambda s: None)
    session.authenticate()
    return session, fake, tmp_path


def test_probe_structure_and_endpoint_coverage(probe_env) -> None:
    session, fake, _ = probe_env
    probe = pr.build_probe(session, DAY_WITH_ACTIVITY)
    assert probe["probe_version"] == 1 and probe["for_date"] == "2026-11-27" and probe["client_version"]
    eps = probe["endpoints"]
    assert list(eps) == [f"E{i}" for i in range(1, 18)] + ["X1", "X2"]
    for eid, entry in eps.items():
        assert set(entry) == {"path", "params", "status", "elapsed_ms", "top_level_keys", "response"}, eid
        assert entry["path"].startswith("/") and "{" not in entry["path"]
    assert eps["E5"]["status"] == 200 and eps["E5"]["top_level_keys"] == ["dailySleepDTO"]
    assert eps["E1"]["params"] == {"startDate": "2026-11-27", "endDate": "2026-11-27"}
    assert eps["E12"]["path"].startswith("/activity-service/activity/") and eps["E12"]["status"] == 200
    assert eps["X2"]["response"] is None or set(eps["X2"]["response"]) == {"count"}


def test_probe_range_endpoints_use_start_equals_end_and_e12_follows_e11(probe_env) -> None:
    session, fake, _ = probe_env
    pr.build_probe(session, DAY_WITH_ACTIVITY)
    paths = fake.paths()
    assert paths.index("/activitylist-service/activities/search/activities") + 1 == next(
        i for i, p in enumerate(paths) if p.startswith("/activity-service/activity/1"))
    assert any(p.endswith("/2026-11-27/2026-11-27") for p in paths)
    assert len(paths) == 19                                                    # E1-E17 (inkl. E12) + X1 + X2


def test_probe_without_activity_skips_e12(probe_env) -> None:
    session, fake, _ = probe_env
    probe = pr.build_probe(session, DAY_WITHOUT)
    e12 = probe["endpoints"]["E12"]
    assert str(e12["status"]).startswith("uebersprungen") and e12["response"] is None
    assert not any(p.startswith("/activity-service/activity/1") for p in fake.paths())


def test_probe_redacts_personal_fields_and_secrets(probe_env) -> None:
    session, fake, _ = probe_env
    text = json.dumps(pr.build_probe(session, DAY_WITH_ACTIVITY), ensure_ascii=False)
    for needle in (EMAIL, "Max M.", GARMIN_KEY, SERVICE_KEY, *fake.issued, "eyJ"):
        assert needle not in text, needle
    assert '"email": "***"' in text and '"displayName": "***"' in text
    assert '"gender": "MALE"' in text                                           # Feldnamen/Struktur bleiben lesbar


def test_probe_keeps_values_needed_for_field_name_checks(probe_env) -> None:
    session, _, _ = probe_env
    probe = pr.build_probe(session, DAY_WITH_ACTIVITY)
    sleep = probe["endpoints"]["E5"]["response"]["dailySleepDTO"]
    assert "sleepTimeSeconds" in sleep and isinstance(sleep["sleepTimeSeconds"], int)


def test_probe_truncates_long_series(probe_env) -> None:
    session, _, _ = probe_env
    hr = pr.build_probe(session, DAY_WITH_ACTIVITY)["endpoints"]["E8"]["response"]
    assert len(hr["heartRateValues"]) == 200 and hr["_truncated"] == {"heartRateValues": 520}


def test_probe_records_failures_without_stopping(probe_env) -> None:
    session, fake, _ = probe_env
    fake.route("/sleep-service/sleep/dailySleep", Resp(500, f"boom {EMAIL}"))
    fake.route("/wellness-service/wellness/dailyStress/*", Resp(404, "nope"))
    probe = pr.build_probe(session, DAY_WITH_ACTIVITY)
    assert probe["endpoints"]["E5"]["status"] == 500 and probe["endpoints"]["E5"]["response"] is None
    assert probe["endpoints"]["E17"]["status"] == 404
    assert probe["endpoints"]["E7"]["status"] == 200                           # weiter mit dem naechsten Endpunkt
    assert EMAIL not in json.dumps(probe)


def test_probe_stops_cleanly_on_rate_limit(probe_env) -> None:
    session, fake, _ = probe_env
    fake.route("/usersummary-service/stats/steps/daily/*", Resp(429, "slow"))
    probe = pr.build_probe(session, DAY_WITH_ACTIVITY)
    assert probe["endpoints"]["E2"]["status"] == 429
    assert probe["endpoints"]["E3"]["status"] == "Rate-Limit" and probe["endpoints"]["X2"]["status"] == "Rate-Limit"
    assert probe["endpoints"]["E1"]["status"] == 200
    assert len([p for p in fake.paths() if p.startswith("/usersummary-service/stats/steps")]) == 1


def test_probe_uses_the_candidate_list_for_activity_ids(probe_env) -> None:
    session, fake, _ = probe_env
    fake.route("/activitylist-service/activities/search/activities", [{"activityId": "777", "x": 1}])
    pr.build_probe(session, DAY_WITH_ACTIVITY)
    assert "/activity-service/activity/777" in fake.paths()


# ------------------------------------------------------------------------------ run_probe
def run(env, tmp_path: Path, **kw: Any):
    fake = kw.pop("fake", None) or FakeGarmin(now=NOW.timestamp())
    if kw.pop("install", True):
        World(TODAY - timedelta(days=60), TODAY).install(fake)
    session = GarminSession(GARMIN_KEY, SyncConfig(pause_s=0.0), session=fake, token_cache=tmp_path / "t.json",
                            sleep=lambda s: None)
    return pr.run_probe(env, kw.pop("day", DAY_WITH_ACTIVITY), garmin=session, **kw), fake


def test_run_probe_writes_a_local_file(env, tmp_path: Path) -> None:
    target = tmp_path / "probe.json"
    code, _ = run(env, tmp_path, out=target, upload=False)
    assert code == 0
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["for_date"] == "2026-11-27" and set(data["endpoints"]) >= {"E1", "E17", "X1", "X2"}
    assert GARMIN_KEY not in target.read_text(encoding="utf-8")


def test_run_probe_upload_goes_to_probe_dumps_and_keeps_the_last_five(env, tmp_path: Path) -> None:
    pg = FakePostgrest()
    supa = SupaClient(SUPA_URL, SERVICE_KEY, OWNER, session=pg, sleep=lambda s: None, retry_delays=(0, 0))
    for _ in range(7):
        code, _ = run(env, tmp_path, upload=True, supa=supa)
        assert code == 0
    rows = pg.rows("probe_dumps")
    assert len(rows) == 5 and [r["id"] for r in rows] == [3, 4, 5, 6, 7]
    assert rows[-1]["for_date"] == "2026-11-27" and rows[-1]["payload"]["probe_version"] == 1
    assert rows[-1]["user_id"] == OWNER


def test_run_probe_nothing_is_written_without_out_or_upload(env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    code, _ = run(env, tmp_path, upload=False)
    assert code == 0 and not list(tmp_path.glob("probe*.json"))                 # weder Datei noch Upload


def test_run_probe_auth_failure_returns_1_with_fixed_message(env, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    fake = FakeGarmin(token_status=401, token_text=f"bad {GARMIN_KEY}")
    code, _ = run(env, tmp_path, fake=fake, install=False, upload=False)
    assert code == 1
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "Garmin-Key ungültig" in text and GARMIN_KEY not in text


def test_run_probe_upload_failure_returns_1_without_values(env, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    pg = FakePostgrest()
    pg.fail("POST", "probe_dumps", 400, times=10, body={"code": "22P02", "message": "invalid input", "details": f"{SENTINEL_HRV} {EMAIL}"})
    supa = SupaClient(SUPA_URL, SERVICE_KEY, OWNER, session=pg, sleep=lambda s: None, retry_delays=(0, 0))
    code, _ = run(env, tmp_path, upload=True, supa=supa)
    assert code == 1
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "22P02" in text and str(SENTINEL_HRV) not in text and EMAIL not in text


def test_probe_log_lines_contain_only_endpoint_and_status(env, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    run(env, tmp_path, upload=False)
    lines = [r.getMessage() for r in caplog.records if r.name == "sync.probe"]
    assert any(l == "probe E5 sleep: ok" for l in lines)
    for needle in (str(SENTINEL_HRV), "sleepTimeSeconds", EMAIL):
        assert not any(needle in l for l in lines)
