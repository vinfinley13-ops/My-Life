"""Kommandozeile: `python -m sync.main --mode sync|backfill|rescore|reparse|probe|check` (SPEC 2.2, 4.3).

Exit-Codes: 0 = ok (auch `partial`/`rate_limited`), 1 = Fehler (auth_error, failed, check rot),
2 = Konfigurationsfehler (fehlende Umgebungsvariable). Meldungen sind deutsch und enthalten nie Werte.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .config import MODES, ConfigError, load_env, redact, required_env_for, setup_logging

_LOGGER = logging.getLogger("sync.main")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m sync.main",
        description="Puls-Sync: holt Garmin-Daten, berechnet Recovery/Strain/Schlaf und schreibt nach Supabase.",
        epilog="Modi: sync (Standard, setzt Backfill fort), backfill, rescore (alles neu berechnen, "
               "kein Garmin-Abruf), reparse (Rohdaten neu parsen und berechnen), probe (Beispielantworten "
               "eines Tages), check (Verbindungstest).")
    p.add_argument("--mode", choices=MODES, default="sync", help="Betriebsart (Standard: sync)")
    p.add_argument("--date", metavar="YYYY-MM-DD", help="nur probe: Datum (Standard: gestern)")
    p.add_argument("--out", metavar="DATEI", help="nur probe: Ergebnis in diese JSON-Datei schreiben")
    p.add_argument("--no-upload", action="store_true",
                   help="nur probe: nicht in probe_dumps speichern (in Actions sonst Standard)")
    return p


def _parse_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("Datum muss das Format YYYY-MM-DD haben.") from None


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:  # noqa: BLE001
            pass
    setup_logging()
    mode: str = args.mode
    probe_day: date | None = None
    if args.date:
        try:
            probe_day = _parse_date(args.date)
        except argparse.ArgumentTypeError as exc:
            print(f"Fehler: {exc}", file=sys.stderr)
            return 2
    in_actions = os.environ.get("GITHUB_ACTIONS") == "true"
    try:
        if mode == "check":
            from .check import run_check
            return run_check(os.environ, sys.stdout)
        upload = in_actions and not args.no_upload
        env = load_env(required=required_env_for(mode, upload=upload if mode == "probe" else True))
        if mode == "probe":
            from .probe import run_probe
            day = probe_day or (datetime.now(timezone.utc).astimezone(ZoneInfo("Europe/Berlin")).date()
                                - timedelta(days=1))
            out = args.out or (None if in_actions else f"probe-{day.isoformat()}.json")
            return run_probe(env, day, out=out, upload=upload)
        from .pipeline import Pipeline
        result = Pipeline(env).run(mode)
        if result.error_text:
            print(f"Fehler: {redact(result.error_text)}", file=sys.stderr)
        return result.exit_code
    except ConfigError as exc:
        print(f"Konfigurationsfehler: {redact(str(exc))}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - nie Tracebacks mit moeglichen Werten ausgeben
        print(f"Unerwarteter Fehler: {type(exc).__name__}", file=sys.stderr)
        _LOGGER.error("Unerwarteter Fehler: %s", type(exc).__name__)
        return 1


if __name__ == "__main__":
    sys.exit(main())
