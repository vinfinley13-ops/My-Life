"""Kommandozeile `python -m sync.main` (SPEC 2.2, 4.3): Hilfe, Modi, Exit-Codes, Umgebungsanforderungen."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from sync import config
from sync import main as m
from sync.tests.fakes import GARMIN_KEY, OWNER, SERVICE_KEY, SUPA_URL

ROOT = Path(__file__).resolve().parents[2]


def clean_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in config.REQUIRED_ENV and k != "GITHUB_ACTIONS"}
    env["PYTHONPATH"] = str(ROOT)
    return env


def full_env(monkeypatch: pytest.MonkeyPatch, **extra: str) -> None:
    for name, value in (("GARMIN_PERSONAL_API_KEY", GARMIN_KEY), ("SUPABASE_URL", SUPA_URL),
                        ("SUPABASE_SERVICE_ROLE_KEY", SERVICE_KEY), ("OWNER_USER_ID", OWNER)):
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    for k, v in extra.items():
        monkeypatch.setenv(k, v)


# ------------------------------------------------------------------------------ Prozess
def test_help_works_without_any_environment() -> None:
    proc = subprocess.run([sys.executable, "-m", "sync.main", "--help"], cwd=ROOT, env=clean_env(),
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0 and proc.stderr == ""
    for word in ("--mode", "sync", "backfill", "rescore", "reparse", "probe", "check", "--date", "--out", "--no-upload"):
        assert word in proc.stdout, word


def test_unknown_mode_is_rejected_by_argparse() -> None:
    proc = subprocess.run([sys.executable, "-m", "sync.main", "--mode", "bogus"], cwd=ROOT, env=clean_env(),
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 2 and "invalid choice" in proc.stderr and "Traceback" not in proc.stderr


def test_missing_environment_exits_2_with_german_message_and_no_traceback() -> None:
    proc = subprocess.run([sys.executable, "-m", "sync.main", "--mode", "sync"], cwd=ROOT, env=clean_env(),
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 2 and "Traceback" not in proc.stderr
    assert "Fehlende Umgebungsvariablen" in proc.stderr
    for name in config.REQUIRED_ENV:
        assert name in proc.stderr


def test_check_mode_without_environment_exits_2_with_marker_lines() -> None:
    proc = subprocess.run([sys.executable, "-m", "sync.main", "--mode", "check"], cwd=ROOT, env=clean_env(),
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 2 and proc.stdout.startswith("✗ Umgebungsvariablen: es fehlen")


def test_module_runs_under_the_target_python_version() -> None:
    assert sys.version_info >= (3, 12)
    compile((ROOT / "sync" / "main.py").read_text(encoding="utf-8"), "main.py", "exec")


# ------------------------------------------------------------------------------ Exit-Codes
@pytest.mark.parametrize("status,exit_code", [("success", 0), ("partial", 0), ("rate_limited", 0),
                                              ("auth_error", 1), ("failed", 1)])
def test_exit_code_follows_the_run_result(status: str, exit_code: int, monkeypatch: pytest.MonkeyPatch,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    full_env(monkeypatch)
    seen: dict[str, Any] = {}

    class Fake:
        def __init__(self, env: Any) -> None:
            seen["env"] = env

        def run(self, mode: str) -> Any:
            seen["mode"] = mode
            return SimpleNamespace(exit_code=exit_code, error_text=None if exit_code == 0 else "Fehler-Text")

    monkeypatch.setattr("sync.pipeline.Pipeline", Fake)
    assert m.main(["--mode", "rescore"]) == exit_code
    assert seen["mode"] == "rescore" and seen["env"].owner_id == OWNER
    err = capsys.readouterr().err
    assert ("Fehler: Fehler-Text" in err) == (exit_code != 0)


def test_default_mode_is_sync(monkeypatch: pytest.MonkeyPatch) -> None:
    full_env(monkeypatch)
    modes: list[str] = []

    class Fake:
        def __init__(self, env: Any) -> None: ...

        def run(self, mode: str) -> Any:
            modes.append(mode)
            return SimpleNamespace(exit_code=0, error_text=None)

    monkeypatch.setattr("sync.pipeline.Pipeline", Fake)
    assert m.main([]) == 0 and modes == ["sync"]


def test_error_text_is_redacted_before_printing(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    full_env(monkeypatch)

    class Fake:
        def __init__(self, env: Any) -> None: ...

        def run(self, mode: str) -> Any:
            return SimpleNamespace(exit_code=1, error_text=f"kaputt {SERVICE_KEY}")

    monkeypatch.setattr("sync.pipeline.Pipeline", Fake)
    assert m.main(["--mode", "sync"]) == 1
    assert SERVICE_KEY not in capsys.readouterr().err


# ------------------------------------------------------------------------------ Modi und Umgebung
@pytest.mark.parametrize("mode,needs", [
    ("sync", set(config.REQUIRED_ENV)), ("backfill", set(config.REQUIRED_ENV)), ("check", set(config.REQUIRED_ENV)),
    ("rescore", {"SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "OWNER_USER_ID"}),
    ("reparse", {"SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "OWNER_USER_ID"}),
])
def test_required_env_per_mode(mode: str, needs: set[str]) -> None:
    assert set(config.required_env_for(mode)) == needs


def test_probe_needs_supabase_only_when_uploading() -> None:
    assert set(config.required_env_for("probe", upload=True)) == set(config.REQUIRED_ENV)
    assert config.required_env_for("probe", upload=False) == ("GARMIN_PERSONAL_API_KEY",)


def test_rescore_runs_without_a_garmin_key(monkeypatch: pytest.MonkeyPatch) -> None:
    full_env(monkeypatch)
    monkeypatch.delenv("GARMIN_PERSONAL_API_KEY")
    ran: list[str] = []

    class Fake:
        def __init__(self, env: Any) -> None: ...

        def run(self, mode: str) -> Any:
            ran.append(mode)
            return SimpleNamespace(exit_code=0, error_text=None)

    monkeypatch.setattr("sync.pipeline.Pipeline", Fake)
    assert m.main(["--mode", "rescore"]) == 0 and ran == ["rescore"]
    assert m.main(["--mode", "sync"]) == 2                                      # sync braucht den Key


def test_probe_dispatch_defaults(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    full_env(monkeypatch)
    calls: list[dict[str, Any]] = []

    def fake_probe(env: Any, day: date, *, out: Any = None, upload: bool = False, **kw: Any) -> int:
        calls.append({"day": day, "out": out, "upload": upload})
        return 0

    monkeypatch.setattr("sync.probe.run_probe", fake_probe)
    assert m.main(["--mode", "probe", "--date", "2026-11-20"]) == 0
    assert calls[-1] == {"day": date(2026, 11, 20), "out": "probe-2026-11-20.json", "upload": False}   # lokal: Datei
    assert m.main(["--mode", "probe", "--date", "2026-11-20", "--out", str(tmp_path / "x.json")]) == 0
    assert calls[-1]["out"] == str(tmp_path / "x.json")
    assert m.main(["--mode", "probe"]) == 0
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    yesterday = datetime.now(timezone.utc).astimezone(ZoneInfo("Europe/Berlin")).date() - timedelta(days=1)
    assert abs((calls[-1]["day"] - yesterday).days) <= 1                       # Standard: gestern (Berliner Datum)


def test_probe_in_actions_uploads_and_writes_no_file(monkeypatch: pytest.MonkeyPatch) -> None:
    full_env(monkeypatch, GITHUB_ACTIONS="true")
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr("sync.probe.run_probe", lambda env, day, *, out=None, upload=False, **kw:
                        calls.append({"out": out, "upload": upload}) or 0)
    assert m.main(["--mode", "probe", "--date", "2026-11-20"]) == 0
    assert calls[-1] == {"out": None, "upload": True}
    assert m.main(["--mode", "probe", "--date", "2026-11-20", "--no-upload", "--out", "p.json"]) == 0
    assert calls[-1] == {"out": "p.json", "upload": False}


def test_invalid_probe_date_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert m.main(["--mode", "probe", "--date", "28.11.2026"]) == 2
    assert "YYYY-MM-DD" in capsys.readouterr().err


def test_check_mode_dispatch(monkeypatch: pytest.MonkeyPatch) -> None:
    got: list[Any] = []
    monkeypatch.setattr("sync.check.run_check", lambda environ, out, **kw: got.append(out) or 0)
    assert m.main(["--mode", "check"]) == 0 and got and got[0] is sys.stdout


def test_token_cache_lives_in_runner_temp_never_in_the_repo(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    assert config.token_cache_path({"RUNNER_TEMP": str(tmp_path)}) == tmp_path / "garmin-bearer-token.json"
    assert config.token_cache_path({}) == Path("/tmp/garmin-bearer-token.json")
    assert ROOT not in config.token_cache_path({}).parents
