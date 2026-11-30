"""Verbindungstest (SPEC 4.9): nur Haekchen-Zeilen, Exit 0 nur wenn alles gruen.

Ausgegeben werden nie Werte von Schluesseln, Tokens oder Nutzerdaten - nur ok/nicht ok, Anzahlen,
Schluesselnamen und die Ablaufzeit des Garmin-Tokens.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Mapping, TextIO
from zoneinfo import ZoneInfo

from . import models
from .config import (
    DEFAULT_SYNC_CONFIG, REQUIRED_ENV, SyncConfig, load_env, redact, token_cache_path,
)
from .garmin import AuthFailed, GarminSession, GarminUnavailable
from .supa import SupabaseError, SupaClient, decode_row

OK, BAD, HINT = "✓", "✗", "!"
KEY_WARN_DAYS = 14


class Report:
    def __init__(self, out: TextIO) -> None:
        self.out = out
        self.failures = 0

    def ok(self, text: str) -> None:
        print(f"{OK} {redact(text)}", file=self.out)

    def bad(self, text: str) -> None:
        self.failures += 1
        print(f"{BAD} {redact(text)}", file=self.out)

    def hint(self, text: str) -> None:
        print(f"{HINT} Hinweis: {redact(text)}", file=self.out)


def run_check(
    environ: Mapping[str, str], out: TextIO, *, cfg: SyncConfig = DEFAULT_SYNC_CONFIG,
    garmin: GarminSession | None = None, supa: SupaClient | None = None,
    now: Callable[[], datetime] | None = None,
) -> int:
    rep = Report(out)
    clock = now or (lambda: datetime.now(timezone.utc))

    # 1. Umgebungsvariablen (nur Namen)
    missing = [n for n in REQUIRED_ENV if not (environ.get(n) or "").strip()]
    if missing:
        rep.bad("Umgebungsvariablen: es fehlen " + ", ".join(missing)
                + " (als GitHub-Secrets anlegen: Settings → Secrets and variables → Actions)")
        return 2
    rep.ok(f"Umgebungsvariablen: alle {len(REQUIRED_ENV)} vorhanden")
    env = load_env(environ)

    # 2. Garmin-Token
    g = garmin or GarminSession(env.garmin_key, cfg, token_cache=token_cache_path(environ))
    garmin_ok = False
    try:
        token = g.authenticate()
        until = datetime.fromtimestamp(token.expires_at, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        rep.ok(f"Garmin-Token erhalten, gültig bis {until}")
        garmin_ok = True
    except AuthFailed as exc:
        rep.bad(str(exc))
    except GarminUnavailable as exc:
        rep.bad(str(exc))

    tz = ZoneInfo("Europe/Berlin")
    # 3. Profil, 4. Tageszusammenfassung
    if garmin_ok:
        try:
            res = g.fetch("E16")
            if res.ok:
                n = len(res.data) if isinstance(res.data, dict) else 0
                rep.ok(f"Garmin get_user_profile_settings antwortet ({n} Schlüssel)")
            else:
                rep.bad(f"Garmin get_user_profile_settings: {res.error or res.kind}")
            today = clock().astimezone(tz).date()
            res = g.fetch("E1", start=today, end=today)
            if res.ok and isinstance(res.data, dict) and isinstance(res.data.get("data"), list):
                rep.ok("Garmin get_daily_summaries(heute) antwortet, Container \"data\" vorhanden")
            elif res.ok:
                keys = ", ".join(str(k) for k in list(res.data.keys())[:10]) if isinstance(res.data, dict) else "-"
                rep.bad(f"Garmin get_daily_summaries antwortet, aber Container \"data\" fehlt (Schlüssel: {keys})")
            else:
                rep.bad(f"Garmin get_daily_summaries: {res.error or res.kind}")
        except AuthFailed as exc:
            rep.bad(str(exc))
        finally:
            g.close()
    else:
        rep.bad("Garmin get_user_profile_settings: übersprungen (kein Token)")
        rep.bad("Garmin get_daily_summaries: übersprungen (kein Token)")

    # 5. Supabase
    client = supa or SupaClient(env.supabase_url, env.service_key, env.owner_id,
                                retry_delays=cfg.supabase_retry_delays_s)
    settings_row: dict[str, Any] | None = None
    try:
        rows = client.select("settings", columns="*", filters={"user_id": f"eq.{env.owner_id}"}, limit=1)
        settings_row = rows[0] if rows else None
        rep.ok("Supabase REST erreichbar")
    except SupabaseError as exc:
        rep.bad(f"Supabase REST: {exc}")
    else:
        bad_tables = [t for t in models.TABLE_TYPES if not client.table_exists(t)[0]]
        if bad_tables:
            rep.bad("Tabellen fehlen oder sind nicht lesbar: " + ", ".join(bad_tables)
                    + " (supabase/schema.sql im SQL Editor ausführen)")
        else:
            rep.ok(f"Tabellen vorhanden: {len(models.TABLE_TYPES)} von {len(models.TABLE_TYPES)}")

    # 6. OWNER_USER_ID
    exists, why = client.auth_user_exists(env.owner_id)
    if exists:
        rep.ok("OWNER_USER_ID existiert in Supabase Auth")
    else:
        rep.bad(f"OWNER_USER_ID nicht prüfbar: {why}")

    # 7. Hinweis zum Ablauf des Garmin-Keys (kein Fehler)
    expires: date | None = None
    if settings_row:
        expires = decode_row("settings", settings_row).get("garmin_key_expires_on")
    today = clock().astimezone(tz).date()
    if expires is None:
        rep.hint("Ablaufdatum des Garmin-Keys fehlt - in der App unter Einstellungen eintragen.")
    elif expires - today < timedelta(days=KEY_WARN_DAYS):
        days = (expires - today).days
        rep.hint("Garmin-Key abgelaufen - neuen Key erzeugen." if days < 0
                 else f"Garmin-Key läuft in {days} Tagen ab - neuen Key erzeugen.")
    return 0 if rep.failures == 0 else 1
