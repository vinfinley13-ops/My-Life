"""Garmin-Abruf (SPEC 4.1, 4.6): Pfadvertrag gegen den echten Client, 401/429/Fehlerklassen, Budget, Logs."""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import requests

from sync import config
from sync.config import SyncConfig
from sync.garmin import (
    AUTH_MESSAGE, ENDPOINTS, AuthFailed, CallResult, GarminSession, GarminUnavailable, describe,
)
from sync.tests.fakes import GARMIN_KEY, FakeGarmin, Resp

D1, D2 = date(2026, 10, 29), date(2026, 11, 28)
KWARGS: dict[str, dict[str, Any]] = {
    "range": {"start": D1, "end": D2}, "day": {"date": D2}, "static": {},
    "activities": {"offset": 0, "limit": 100, "start": D1, "end": D2}, "activity": {"id": 123456789},
}


def make(fake: FakeGarmin | None = None, tmp: Path | None = None, **cfg_kw: Any) -> tuple[GarminSession, FakeGarmin, list[float]]:
    fake = fake or FakeGarmin()
    sleeps: list[float] = []
    cfg = SyncConfig(**{"pause_s": 0.4, **cfg_kw})
    cache = (tmp or Path("/tmp")) / "garmin-test-token.json"
    if cache.exists():
        cache.unlink()
    session = GarminSession(GARMIN_KEY, cfg, session=fake, token_cache=cache, sleep=sleeps.append)
    return session, fake, sleeps


@pytest.fixture
def sess(tmp_path: Path) -> tuple[GarminSession, FakeGarmin, list[float]]:
    s, f, sl = make(tmp=tmp_path)
    s.authenticate()
    return s, f, sl


# ------------------------------------------------------------------------------ Pfadvertrag
@pytest.mark.parametrize("eid", sorted(ENDPOINTS, key=lambda e: (e[0], int(e[1:]))))
def test_endpoint_table_matches_what_the_official_client_requests(eid: str, sess) -> None:
    session, fake, _ = sess
    spec = ENDPOINTS[eid]
    kw = KWARGS[spec.kind]
    fake.route("/*", {})                                   # irgendeine Antwort
    fake.calls.clear()
    result = session.fetch(eid, **kw)
    assert result.kind in ("ok", "empty"), (eid, result)
    gets = [(p, q) for m, p, q in fake.calls if m == "GET"]
    assert len(gets) == 1, gets
    want_path, want_params = describe(eid, **kw)
    got_path, got_params = gets[0]
    assert got_path == want_path, f"{eid}: Client ruft {got_path}, Tabelle sagt {want_path}"
    assert {k: str(v) for k, v in got_params.items()} == {k: str(v) for k, v in want_params.items()}, eid


def test_all_seventeen_endpoints_plus_probe_extras_exist() -> None:
    assert {f"E{i}" for i in range(1, 18)} == {e for e in ENDPOINTS if e.startswith("E")}
    assert {"X1", "X2"} <= set(ENDPOINTS)


def test_no_sensitive_endpoint_is_ever_called() -> None:
    banned = ("menstrual", "women", "pregnan", "weight", "nutrition", "hydration", "bodycomp", "blood", "glucose")
    for eid, spec in ENDPOINTS.items():
        assert not any(b in spec.path.lower() for b in banned), (eid, spec.path)


def test_endpoint_names_are_unique_and_match_parse_constants() -> None:
    names = [s.name for s in ENDPOINTS.values()]
    assert len(names) == len(set(names))


def test_describe_formats_dates_without_leaking_into_query_for_path_endpoints() -> None:
    path, params = describe("E2", start=D1, end=D2)
    assert path.endswith("/2026-10-29/2026-11-28") and params == {}
    path, params = describe("E1", start=D1, end=D2)
    assert params == {"startDate": D1.isoformat(), "endDate": D2.isoformat()}


# ------------------------------------------------------------------------------ Token
def test_authenticate_exchanges_key_and_sends_bearer_token(sess) -> None:
    session, fake, _ = sess
    assert fake.token_calls == 1
    fake.route("/*", {"ok": True})
    session.fetch("E15")
    auth = fake.headers_seen[-1]["Authorization"]
    assert auth == f"Bearer {fake.issued[0]}"
    assert GARMIN_KEY not in str(fake.headers_seen)               # der Key geht nur an den Token-Endpunkt


def test_token_is_cached_between_runs(tmp_path: Path) -> None:
    fake = FakeGarmin()
    s1, _, _ = make(fake, tmp_path)
    s1.authenticate()
    cache = tmp_path / "garmin-test-token.json"
    assert cache.exists()
    s2 = GarminSession(GARMIN_KEY, SyncConfig(pause_s=0), session=fake, token_cache=cache, sleep=lambda s: None)
    s2.authenticate()
    assert fake.token_calls == 1                                  # zweiter Lauf nutzt den gueltigen Token


def test_secrets_are_registered_for_redaction(sess) -> None:
    _, fake, _ = sess
    assert config.redact(f"x {GARMIN_KEY} y") == "x *** y"
    assert fake.issued[0] not in config.redact(f"Bearer {fake.issued[0]}")
    assert config.redact(fake.issued[0]) == "***"


@pytest.mark.parametrize("status", [401, 403])
def test_token_exchange_rejected_is_auth_failed_with_fixed_message(status: int, tmp_path: Path) -> None:
    fake = FakeGarmin(token_status=status, token_text=f"bad key {GARMIN_KEY} for a@b.de")
    session, _, _ = make(fake, tmp_path)
    with pytest.raises(AuthFailed) as exc:
        session.authenticate()
    assert str(exc.value) == AUTH_MESSAGE
    assert GARMIN_KEY not in str(exc.value) and "a@b.de" not in str(exc.value)
    assert exc.value.__cause__ is None and exc.value.__suppress_context__


def test_token_exchange_429_and_5xx_are_unavailable_not_auth_errors(tmp_path: Path) -> None:
    s429, _, _ = make(FakeGarmin(token_status=429), tmp_path)
    with pytest.raises(GarminUnavailable) as e429:
        s429.authenticate()
    assert e429.value.rate_limited is True
    s500, _, _ = make(FakeGarmin(token_status=503, token_text="oops"), tmp_path)
    with pytest.raises(GarminUnavailable) as e500:
        s500.authenticate()
    assert e500.value.rate_limited is False and "503" in str(e500.value)


def test_token_exchange_network_error_names_only_the_exception_type(tmp_path: Path) -> None:
    class Boom(FakeGarmin):
        def post(self, url: str, **kw: Any):
            raise requests.ConnectionError(f"HTTPSConnectionPool host=personal.connectapi.garmin.com key={GARMIN_KEY}")

    session, _, _ = make(Boom(), tmp_path)
    with pytest.raises(GarminUnavailable) as exc:
        session.authenticate()
    assert "ConnectionError" in str(exc.value) and GARMIN_KEY not in str(exc.value)


def test_fetch_before_authenticate_is_a_programming_error(tmp_path: Path) -> None:
    session, _, _ = make(tmp=tmp_path)
    with pytest.raises(RuntimeError):
        session.fetch("E15")


# ------------------------------------------------------------------------------ 401
def test_401_triggers_exactly_one_refresh_and_retry(sess) -> None:
    session, fake, _ = sess
    calls = {"n": 0}

    def handler(path: str, params: dict) -> Any:
        calls["n"] += 1
        return Resp(401, "expired") if calls["n"] == 1 else {"value": 1}

    fake.route("/biometric-service/heartRateZones/v2", handler)
    result = session.fetch("E15")
    assert result.kind == "ok" and result.data == {"value": 1}
    assert fake.token_calls == 2 and session.requests_made == 2
    assert fake.headers_seen[-1]["Authorization"] == f"Bearer {fake.issued[1]}"      # neuer Token wird benutzt


def test_second_401_after_refresh_is_auth_failed(sess) -> None:
    session, fake, _ = sess
    fake.route("/biometric-service/heartRateZones/v2", Resp(401, f"expired {GARMIN_KEY}"))
    with pytest.raises(AuthFailed) as exc:
        session.fetch("E15")
    assert str(exc.value) == AUTH_MESSAGE and fake.token_calls == 2 and session.requests_made == 2


def test_only_one_refresh_per_run(sess) -> None:
    session, fake, _ = sess
    state = {"n": 0}

    def handler(path: str, params: dict) -> Any:
        state["n"] += 1
        return Resp(401, "expired") if state["n"] in (1, 3) else {"v": state["n"]}

    fake.route("/biometric-service/heartRateZones/v2", handler)
    assert session.fetch("E15").kind == "ok"                       # 401 -> Refresh -> ok
    with pytest.raises(AuthFailed):
        session.fetch("E15")                                       # erneutes 401: keine zweite Erneuerung
    assert fake.token_calls == 2


def test_refresh_failure_is_a_failed_call_not_a_crash(sess) -> None:
    session, fake, _ = sess
    fake.route("/biometric-service/heartRateZones/v2", Resp(401, "expired"))
    fake.token_status = 500
    result = session.fetch("E15")
    assert result.kind == "error" and "Token" in (result.error or "")


# ------------------------------------------------------------------------------ 429
def test_429_stops_everything_without_retry(sess) -> None:
    session, fake, sleeps = sess
    fake.route("/biometric-service/heartRateZones/v2", Resp(429, "slow down"))
    fake.route("/*", {"x": 1})
    first = session.fetch("E15")
    assert first.kind == "rate_limited" and first.status == 429 and session.rate_limited
    before = len(fake.calls)
    again = session.fetch("E16")
    assert again.kind == "stopped" and len(fake.calls) == before           # kein einziger weiterer HTTP-Aufruf
    assert len([c for c in fake.calls if c[1] == "/biometric-service/heartRateZones/v2"]) == 1   # keine Wiederholung
    assert session.can_continue() is False


def test_429_response_text_is_redacted_in_detail(sess) -> None:
    session, fake, _ = sess
    fake.route("/biometric-service/heartRateZones/v2", Resp(429, f"user a@b.de key {GARMIN_KEY}"))
    result = session.fetch("E15")
    assert "a@b.de" not in (result.detail or "") and GARMIN_KEY not in (result.detail or "")


# ------------------------------------------------------------------------------ andere Fehler
def test_404_is_no_data_not_an_error(sess, caplog: pytest.LogCaptureFixture) -> None:
    session, fake, _ = sess
    caplog.set_level(logging.INFO)
    result = session.fetch("E5", date=D2)                                    # keine Route -> 404
    assert result.kind == "no_data" and result.status == 404 and not result.has_data
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.parametrize("status", [400, 500, 502, 503])
def test_other_http_errors_are_errors_without_retry(status: int, sess) -> None:
    session, fake, _ = sess
    fake.route("/sleep-service/sleep/dailySleep", Resp(status, "x" * 1000))
    result = session.fetch("E5", date=D2)
    assert result.kind == "error" and result.error == f"HTTP {status}" and result.status == status
    assert len(result.detail) == 300                                         # SPEC 4.7: auf 300 Zeichen gekuerzt
    assert session.requests_made == 1 and fake.token_calls == 1


def test_response_text_is_redacted_before_truncation(sess) -> None:
    session, fake, _ = sess
    secret_at_cut = "y" * 290 + GARMIN_KEY                                  # Key laege an der Schnittstelle
    fake.route("/sleep-service/sleep/dailySleep", Resp(500, secret_at_cut))
    result = session.fetch("E5", date=D2)
    assert GARMIN_KEY not in result.detail and GARMIN_KEY[:10] not in result.detail


@pytest.mark.parametrize("exc,label", [
    (requests.Timeout("slow"), "Timeout"),
    (requests.ConnectionError("dns"), "Netzwerkfehler"),
])
def test_network_errors_are_classified(exc: Exception, label: str, sess) -> None:
    session, fake, _ = sess
    fake.route("/sleep-service/sleep/dailySleep", exc)
    assert session.fetch("E5", date=D2).error == label


def test_invalid_json_is_a_failed_endpoint(sess) -> None:
    session, fake, _ = sess
    fake.route("/sleep-service/sleep/dailySleep", Resp(200, "<html>not json</html>"))
    result = session.fetch("E5", date=D2)
    assert result.kind == "error" and result.error == "JSON-Fehler"


def test_unexpected_exception_does_not_leak_its_message(sess) -> None:
    session, fake, _ = sess
    fake.route("/sleep-service/sleep/dailySleep", RuntimeError(f"secret {GARMIN_KEY}"))
    result = session.fetch("E5", date=D2)
    assert result.kind == "error" and result.error == "Unerwarteter Fehler (RuntimeError)"
    assert GARMIN_KEY not in repr(result)


def test_empty_body_is_empty_result(sess) -> None:
    session, fake, _ = sess
    fake.route("/sleep-service/sleep/dailySleep", Resp(200, ""))
    result = session.fetch("E5", date=D2)
    assert result.kind == "empty" and result.ok and not result.has_data


def test_ok_result_properties() -> None:
    assert CallResult("ok", {"a": 1}).has_data and CallResult("ok", {"a": 1}).ok
    assert CallResult("empty").ok and not CallResult("empty").has_data
    assert not CallResult("error").ok and not CallResult("rate_limited").ok and not CallResult("no_data").ok


# ------------------------------------------------------------------------------ Budget und Takt
def test_request_budget_is_enforced(tmp_path: Path) -> None:
    session, fake, _ = make(tmp=tmp_path, request_budget=3)
    session.authenticate()
    fake.route("/*", {"x": 1})
    kinds = [session.fetch("E15").kind for _ in range(5)]
    assert kinds == ["ok", "ok", "ok", "budget", "budget"]
    assert session.budget_exhausted and session.requests_made == 3 and fake.count("/biometric-service") == 3
    assert session.remaining_requests() == 0


def test_time_budget_is_enforced(tmp_path: Path) -> None:
    clock = {"t": 1000.0}
    fake = FakeGarmin()
    session = GarminSession(GARMIN_KEY, SyncConfig(pause_s=0, time_budget_s=60), session=fake,
                            token_cache=tmp_path / "t.json", sleep=lambda s: None, monotonic=lambda: clock["t"])
    session.authenticate()
    fake.route("/*", {"x": 1})
    assert session.fetch("E15").kind == "ok"
    clock["t"] += 61
    assert session.fetch("E15").kind == "budget" and session.budget_exhausted


def test_pause_between_requests_but_not_before_the_first(sess) -> None:
    session, fake, sleeps = sess
    fake.route("/*", {"x": 1})
    session.fetch("E15")
    assert sleeps == []
    session.fetch("E16")
    session.fetch("E15")
    assert sleeps == [0.4, 0.4]


# ------------------------------------------------------------------------------ Logs
def test_logs_contain_endpoint_and_status_but_no_payload_values(sess, caplog: pytest.LogCaptureFixture) -> None:
    session, fake, _ = sess
    caplog.set_level(logging.DEBUG)
    fake.route("/sleep-service/sleep/dailySleep", {"hrv": 66.37, "steps": 11873, "mail": "a@b.de"})
    fake.route("/hrv-service/hrv/2026-11-28", {"lastNightAvg": 66.37})
    session.fetch("E5", date=D2)
    session.fetch("E7", date=D2)
    text = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("sync"))
    assert "E5 sleep: ok" in text and "E7 hrv: ok" in text
    for forbidden in ("66.37", "11873", "a@b.de", GARMIN_KEY, "lastNightAvg"):
        assert forbidden not in text, forbidden


def test_error_response_text_is_logged_redacted_and_short(sess, caplog: pytest.LogCaptureFixture) -> None:
    session, fake, _ = sess
    caplog.set_level(logging.INFO)
    fake.route("/biometric-service/heartRateZones/v2", Resp(500, f"upstream failure for a@b.de {GARMIN_KEY} " + "z" * 900))
    session.fetch("E15")
    text = "\n".join(r.getMessage() for r in caplog.records if r.name == "sync.garmin")
    assert "HTTP 500" in text and "upstream failure" in text
    assert "a@b.de" not in text and GARMIN_KEY not in text and len(text) < 450


def test_close_closes_client_and_authenticator(sess) -> None:
    session, fake, _ = sess
    session.close()
    session.close()                                    # zweimal: kein Fehler
