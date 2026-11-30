"""Keine Geheimnisse und keine Gesundheitswerte in Logs, `error_text`, `endpoints_failed` und Ausgaben (SPEC 4.7).

Das Repo ist oeffentlich, die Actions-Logs auch. Getestet wird mit auffaelligen Werten (Sentinels), die nur ueber
Garmin-Antworten ins System kommen und deshalb nirgends ausser in den Datenbanktabellen vorkommen duerfen.
"""

from __future__ import annotations

import json
import logging
from datetime import timedelta
from typing import Any

import pytest

from sync import config, garmin, supa
from sync import parse as P
from sync.config import SyncConfig
from sync.pipeline import FAILED, PARTIAL, SUCCESS
from sync.tests.conftest import NOW, TODAY
from sync.tests.fakes import (
    GARMIN_KEY, LEGACY_SERVICE_KEY, OWNER, SERVICE_KEY, SUPA_URL, FakeGarmin, FakePostgrest, Resp,
)
from sync.tests.garmin_data import SENTINEL_HRV, SENTINEL_STEPS, World

CFG = SyncConfig(pause_s=0.0)
EMAIL = "nutzer.beispiel@example.org"
HEALTH_VALUES = (str(SENTINEL_HRV), str(SENTINEL_STEPS), "66.37", "11873")


def world(days: int = 30, **kw: Any) -> World:
    return World(TODAY - timedelta(days=days - 1), TODAY, **kw)


def all_log_text(caplog: pytest.LogCaptureFixture) -> str:
    parts = []
    for r in caplog.records:
        parts.append(r.getMessage())
        parts.append(r.exc_text or "")
        parts.append(str(r.exc_info or ""))
    return "\n".join(parts)


def run_text(pg: FakePostgrest) -> str:
    """Freitextspalten der Lauf-Zeilen (in der Datenbank, nicht im Log): error_text, endpoints_failed, parse_warnings."""
    return json.dumps([{k: r.get(k) for k in ("error_text", "endpoints_failed", "parse_warnings")}
                       for r in pg.rows("sync_runs")])


def assert_clean(text: str, *, extra: tuple[str, ...] = (), allow_health: bool = False) -> None:
    forbidden = [GARMIN_KEY, SERVICE_KEY, LEGACY_SERVICE_KEY, OWNER, EMAIL, "sb_secret_", "eyJ", "Bearer ", *extra]
    if not allow_health:
        forbidden += list(HEALTH_VALUES)
    for needle in forbidden:
        assert needle not in text, f"{needle[:14]!r} im Text gefunden"


# ------------------------------------------------------------------------------ redact()
@pytest.mark.parametrize("raw", [
    f"key={GARMIN_KEY}", f"Authorization: Bearer {'a' * 40}", "token eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2ln",
    "sb_secret_ABC123def456", "sb_publishable_ABC-123_def", f"mail {EMAIL}", "apikey abcdefabcdefabcdefabcdef",
])
def test_redact_patterns(raw: str) -> None:
    config.register_secret(GARMIN_KEY)
    out = config.redact(raw)
    assert "***" in out
    for needle in (GARMIN_KEY, EMAIL, "sb_secret_ABC", "sb_publishable_ABC", "eyJhbGci", "a" * 40, "abcdefabcdefabcdef"):
        assert needle not in out


def test_redact_registered_values_longest_first_and_ignores_short_ones() -> None:
    config.register_secret("abcdef")
    config.register_secret("abcdefghij")
    config.register_secret("xy")                                   # zu kurz: wuerde Alltagswoerter zerstoeren
    assert config.redact("abcdefghij and xy") == "*** and xy"
    config.register_secret(None)
    config.register_secret("")
    assert config.redact(12345) == "12345"


def test_load_env_registers_all_secrets_and_reports_names_only(monkeypatch: pytest.MonkeyPatch) -> None:
    env = config.load_env({"GARMIN_PERSONAL_API_KEY": GARMIN_KEY, "SUPABASE_URL": SUPA_URL + "/",
                           "SUPABASE_SERVICE_ROLE_KEY": SERVICE_KEY, "OWNER_USER_ID": OWNER})
    assert env.supabase_url == SUPA_URL and "geheim" in repr(env) and GARMIN_KEY not in repr(env)
    for secret in (GARMIN_KEY, SERVICE_KEY, OWNER):
        assert config.redact(f"x {secret} y") == "x *** y"
    with pytest.raises(config.ConfigError) as exc:
        config.load_env({"GARMIN_PERSONAL_API_KEY": GARMIN_KEY, "SUPABASE_URL": "ftp://x"})
    text = str(exc.value)
    assert "SUPABASE_SERVICE_ROLE_KEY" in text and "OWNER_USER_ID" in text and GARMIN_KEY not in text
    with pytest.raises(config.ConfigError) as exc2:
        config.load_env({"GARMIN_PERSONAL_API_KEY": GARMIN_KEY, "SUPABASE_URL": "ftp://x",
                         "SUPABASE_SERVICE_ROLE_KEY": SERVICE_KEY, "OWNER_USER_ID": OWNER})
    assert "https://" in str(exc2.value) and "ftp" not in str(exc2.value)


def test_safe_error_never_returns_messages_of_unknown_exceptions() -> None:
    try:
        int(str(SENTINEL_HRV))                                    # ValueError: invalid literal ... '66.37'
    except ValueError as exc:
        text = config.safe_error(exc)
    assert text.startswith("ValueError: unerwarteter Fehler in test_redaction.py:") and "66.37" not in text
    assert config.safe_error(KeyError(EMAIL)) .startswith("KeyError:") and EMAIL not in config.safe_error(KeyError(EMAIL))
    config.register_secret(GARMIN_KEY)
    assert config.safe_error(config.ConfigError(f"falsch {GARMIN_KEY}")) == "ConfigError: falsch ***"


def test_safe_error_keeps_http_status_and_redacted_short_body() -> None:
    class HttpErr(Exception):
        status_code = 500
        response_text = f"upstream {EMAIL} " + "q" * 2000

    config.register_secret(GARMIN_KEY)
    text = config.safe_error(HttpErr())
    assert text.startswith("HttpErr: HTTP 500: upstream ***") and len(text) < 420 and EMAIL not in text


def test_own_exceptions_carry_public_messages() -> None:
    for cls in (config.ConfigError, supa.SupabaseError, garmin.AuthFailed, garmin.GarminUnavailable):
        assert cls.public_message is True


# ------------------------------------------------------------------------------ Log-Records
def test_log_records_are_redacted_at_creation_including_args_and_tracebacks(caplog: pytest.LogCaptureFixture) -> None:
    config.install_redaction()
    config.register_secret(GARMIN_KEY)
    log = logging.getLogger("sync.test")
    caplog.set_level(logging.DEBUG)
    log.info("key %s und %s", GARMIN_KEY, EMAIL)
    log.warning("Bearer %s", "x" * 30)
    try:
        raise RuntimeError(f"geheim {GARMIN_KEY} {SENTINEL_HRV}")
    except RuntimeError:
        log.error("fehlgeschlagen", exc_info=True)
    text = all_log_text(caplog)
    assert GARMIN_KEY not in text and EMAIL not in text and "x" * 30 not in text
    assert "66.37" not in text and all(r.exc_info is None for r in caplog.records)      # keine Tracebacks


def test_install_redaction_is_idempotent() -> None:
    config.install_redaction()
    factory = logging.getLogRecordFactory()
    config.install_redaction()
    assert logging.getLogRecordFactory() is factory


# ------------------------------------------------------------------------------ Lauf: Erfolg
def test_successful_run_logs_contain_no_secrets_and_no_health_values(make_pipeline, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    pipe, fake, pg = make_pipeline(world(), cfg=CFG)
    result = pipe.run("sync")
    assert result.status == SUCCESS
    text = all_log_text(caplog)
    assert len(text) > 500                                          # es wurde wirklich etwas geloggt
    assert_clean(text, extra=tuple(fake.issued))
    assert_clean(run_text(pg), extra=tuple(fake.issued))
    assert_clean(json.dumps(pg.rows("sync_state")[0]["disabled_endpoints"]), extra=tuple(fake.issued))


def test_logged_values_are_only_names_counts_and_status(make_pipeline, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    pipe, fake, pg = make_pipeline(world(10), cfg=CFG)
    pipe.run("sync")
    lines = [r.getMessage() for r in caplog.records if r.name.startswith("sync")]
    assert any(l.startswith("Lauf beendet: mode=sync status=success") for l in lines)
    assert any("E1 daily_summaries: ok" in l for l in lines)
    assert any("geschrieben: daily_metrics=" in l for l in lines)


# ------------------------------------------------------------------------------ Lauf: Garmin-Fehler
def test_garmin_error_bodies_with_secrets_and_values_never_reach_logs_or_tables(make_pipeline, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    fake = FakeGarmin(now=NOW.timestamp())
    world().install(fake)
    # Fehlertexte werden laut SPEC 4.7 gekuerzt und geschwaerzt (Key, Token, E-Mail) geloggt. Gesundheitswerte kann
    # die Schwaerzung nicht erkennen; ein Fehlertext, der sie zurueckspiegelt, waere eine (unwahrscheinliche) Restgefahr.
    leaky = f"fail for {EMAIL} key {GARMIN_KEY} service {SERVICE_KEY} token {LEGACY_SERVICE_KEY}"
    fake.route("/sleep-service/sleep/dailySleep", Resp(500, leaky))
    fake.route("/wellness-service/wellness/dailyHeartRate", Resp(400, leaky))
    pipe, _, pg = make_pipeline(None, fake=fake, cfg=CFG)
    result = pipe.run("sync")
    assert result.status == PARTIAL
    assert result.endpoints_failed == {"sleep": "HTTP 500", "heart_rate": "HTTP 400"}        # nur Statuscodes
    text = all_log_text(caplog)
    assert "HTTP 500" in text
    assert_clean(text, extra=tuple(fake.issued))
    assert_clean(run_text(pg), extra=tuple(fake.issued))


def test_rejected_key_error_text_is_fixed_and_clean(make_pipeline, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    fake = FakeGarmin(token_status=403, token_text=f"forbidden {GARMIN_KEY} {EMAIL}")
    pipe, _, pg = make_pipeline(None, fake=fake, cfg=CFG)
    result = pipe.run("sync")
    assert result.error_text == garmin.AUTH_MESSAGE
    assert_clean(all_log_text(caplog) + run_text(pg))


def test_parse_warnings_in_logs_and_run_row_contain_only_key_names(make_pipeline, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    fake = FakeGarmin(now=NOW.timestamp())
    world(10).install(fake)
    odd = {"unbekannterSchluessel": {"hrv": SENTINEL_HRV, "steps": SENTINEL_STEPS, "mail": EMAIL}}
    for route in ("/sleep-service/sleep/dailySleep", "/wellness-service/wellness/dailyHeartRate",
                  "/wellness-service/wellness/daily/spo2acclimation/*"):
        fake.route(route, odd)
    pipe, _, pg = make_pipeline(None, fake=fake, cfg=CFG)
    result = pipe.run("sync")
    warns = [r.getMessage() for r in caplog.records if r.getMessage().startswith("WARN parse")]
    assert warns and any("unbekannterSchluessel" in w for w in warns)                       # Schluesselnamen sind erlaubt
    assert_clean("\n".join(warns) + json.dumps(result.parse_warnings))
    assert_clean(json.dumps(pg.rows("sync_runs")[-1]["parse_warnings"]))


# ------------------------------------------------------------------------------ Lauf: Supabase-Fehler
LEAKY = {
    "code": "23502",
    "message": f"null value in column \"hrv_ms\" violates not-null constraint: Failing row contains ({SENTINEL_HRV}, {SENTINEL_STEPS}, {EMAIL})",
    "details": f"Failing row contains ({SENTINEL_HRV}, {SENTINEL_STEPS}, {EMAIL})",
    "hint": f"Key (user_id)=({OWNER}) already exists. {SERVICE_KEY}",
}


def test_supabase_error_details_with_row_values_do_not_leak(make_pipeline, caplog: pytest.LogCaptureFixture, capsys) -> None:
    caplog.set_level(logging.DEBUG)
    pipe, fake, pg = make_pipeline(world(10), cfg=CFG)
    pg.fail("POST", "daily_metrics", 400, times=50, body=LEAKY)
    result = pipe.run("sync")
    assert result.status == FAILED and result.exit_code == 1
    assert "HTTP 400" in result.error_text and "23502" in result.error_text
    assert_clean(result.error_text, extra=("Failing row", "already exists"))
    assert_clean(all_log_text(caplog), extra=("Failing row", "already exists") + tuple(fake.issued))
    assert_clean(run_text(pg), extra=("Failing row",) + tuple(fake.issued))


def test_supabase_5xx_retry_messages_are_clean(make_pipeline, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    pipe, fake, pg = make_pipeline(world(10), cfg=CFG)
    pg.fail("POST", "intraday_series", 502, times=1, body={"message": f"bad gateway {SERVICE_KEY} {EMAIL}"})
    assert pipe.run("sync").status == SUCCESS
    text = all_log_text(caplog)
    assert "Wiederholung" in text
    assert_clean(text, extra=tuple(fake.issued))


def test_run_row_update_failure_is_logged_without_values(make_pipeline, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    pipe, fake, pg = make_pipeline(world(10), cfg=CFG)
    pg.fail("PATCH", "sync_runs", 400, times=50, body=LEAKY)
    result = pipe.run("sync")
    assert result.exit_code == 1 and result.status == FAILED
    assert_clean(all_log_text(caplog), extra=("Failing row",) + tuple(fake.issued))


# ------------------------------------------------------------------------------ unerwartete Ausnahmen
def test_unexpected_exception_in_scoring_is_reported_by_type_and_place_only(
    make_pipeline, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    from sync import pipeline as pl

    def boom(*a: Any, **k: Any) -> Any:
        raise ValueError(f"invalid literal for int() with base 10: '{SENTINEL_HRV}' {GARMIN_KEY} {EMAIL}")

    monkeypatch.setattr(pl.S, "score_days", boom)
    caplog.set_level(logging.DEBUG)
    pipe, fake, pg = make_pipeline(world(10), cfg=CFG)
    result = pipe.run("sync")
    assert result.status == FAILED and result.exit_code == 1
    assert result.error_text.startswith("ValueError: unerwarteter Fehler in ")
    assert_clean(result.error_text + all_log_text(caplog) + run_text(pg), extra=tuple(fake.issued))


def test_parser_crash_does_not_leak_through_warnings(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*a: Any, **k: Any) -> Any:
        raise RuntimeError(f"{SENTINEL_HRV} {EMAIL}")

    monkeypatch.setattr(P, "pick", boom)
    ctx = P.ParseCtx()
    P.parse_sleep({"dailySleepDTO": {"sleepTimeSeconds": 1}}, ctx, TODAY)
    assert_clean(json.dumps(ctx.warnings()) + "\n".join(ctx.log_lines()))
    assert any("error_RuntimeError" in w["field"] for w in ctx.warnings())


# ------------------------------------------------------------------------------ main / check / probe: Ausgaben
def test_main_prints_no_values_on_config_and_unexpected_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    from sync import main as m

    for name in config.REQUIRED_ENV:
        monkeypatch.delenv(name, raising=False)
    assert m.main(["--mode", "sync"]) == 2
    err = capsys.readouterr().err
    assert "GARMIN_PERSONAL_API_KEY" in err and "Traceback" not in err

    monkeypatch.setenv("GARMIN_PERSONAL_API_KEY", GARMIN_KEY)
    monkeypatch.setenv("SUPABASE_URL", SUPA_URL)
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", SERVICE_KEY)
    monkeypatch.setenv("OWNER_USER_ID", OWNER)

    class Boom:
        def __init__(self, *a: Any, **k: Any) -> None:
            raise RuntimeError(f"{GARMIN_KEY} {SENTINEL_HRV} {EMAIL}")

    monkeypatch.setattr("sync.pipeline.Pipeline", Boom)
    assert m.main(["--mode", "sync"]) == 1
    captured = capsys.readouterr()
    assert_clean(captured.out + captured.err)
    assert "RuntimeError" in captured.err and "Traceback" not in captured.err
