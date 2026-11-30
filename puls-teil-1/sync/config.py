"""Umgebungsvariablen, Sync-Konstanten und Geheimnis-Schwaerzung (SPEC 4.2, 4.7).

Das Repo und die Actions-Logs sind oeffentlich. Deshalb:
* `redact()` schwaerzt alle bekannten Geheimnisse und Muster (Keys, JWTs, E-Mail-Adressen).
* `install_redaction()` erzwingt das fuer jeden Log-Record, auch fuer Bibliotheken.
* Fehlermeldungen enthalten nie Werte der Umgebungsvariablen.
"""

from __future__ import annotations

import logging
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

# --------------------------------------------------------------------------------------
# Konstanten
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SyncConfig:
    block_days: int = 31                 # Range-Abfragen pro Aufruf (Drittquelle: max. 31)
    recent_days: int = 3                 # Normallauf: heute + 2 Vortage neu laden
    rescore_lookback_days: int = 45      # Historie fuer Baselines beim Scoring
    max_backfill_days: int = 1095        # harte Grenze 3 Jahre
    empty_blocks_to_stop: int = 2        # zwei leere 31-Tage-Bloecke in Folge = Ende der Historie
    detail_initial_days: int = 45        # Tages-Endpunkte beim ersten Lauf
    detail_days_per_run: int = 30        # danach je Lauf weiter rueckwaerts
    request_budget: int = 600            # max. Garmin-Requests pro Lauf
    time_budget_s: int = 20 * 60
    pause_s: float = 0.4                 # Pause zwischen Requests [ANNAHME: Limits unbekannt]
    activities_page: int = 100
    # Ergaenzungen (nicht in SPEC 4.2, aber noetig; alle hier zentral):
    max_activity_pages: int = 30         # Schutz gegen Endlosschleife beim Blaettern
    max_zone_lookups: int = 20           # max. E12-Aufrufe (get_activity) pro Lauf
    detail_disable_after: int = 3        # E17: nach so vielen 403/404 in Folge deaktivieren
    stress_baseline_days: int = 14       # Fenster der Stress-Baseline (SPEC 5.6)
    raw_retention_days: int = 120        # Aufbewahrung Roh-Serien (SPEC 3.2)
    probe_keep: int = 5                  # probe_dumps: so viele neueste behalten
    supabase_batch: int = 500            # Zeilen je Upsert-Batch
    supabase_retry_delays_s: tuple = (2.0, 5.0)


DEFAULT_SYNC_CONFIG = SyncConfig()

ENV_GARMIN_KEY = "GARMIN_PERSONAL_API_KEY"
ENV_SUPABASE_URL = "SUPABASE_URL"
ENV_SERVICE_KEY = "SUPABASE_SERVICE_ROLE_KEY"
ENV_OWNER = "OWNER_USER_ID"
REQUIRED_ENV = (ENV_GARMIN_KEY, ENV_SUPABASE_URL, ENV_SERVICE_KEY, ENV_OWNER)

MODES = ("sync", "backfill", "rescore", "reparse", "probe", "check")


class ConfigError(Exception):
    """Fehlende/ungueltige Konfiguration. Die Meldung nennt nur Variablennamen, nie Werte."""

    public_message = True


@dataclass(frozen=True)
class Env:
    garmin_key: str
    supabase_url: str
    service_key: str
    owner_id: str

    def __repr__(self) -> str:  # nie Werte ausgeben
        return "Env(<geheim>)"


def required_env_for(mode: str, *, upload: bool = True) -> tuple[str, ...]:
    """Welche Variablen ein Modus braucht (SPEC 4.2: alle vier; Ausnahmen siehe Bericht)."""
    if mode in ("rescore", "reparse"):
        return (ENV_SUPABASE_URL, ENV_SERVICE_KEY, ENV_OWNER)
    if mode == "probe" and not upload:
        return (ENV_GARMIN_KEY,)
    return REQUIRED_ENV


def load_env(environ: Mapping[str, str] | None = None, *, required: tuple[str, ...] = REQUIRED_ENV) -> Env:
    """Liest die Umgebung. Fehlt eine Pflichtvariable -> ConfigError (deutsch, ohne Werte)."""
    env = os.environ if environ is None else environ
    missing = [name for name in required if not (env.get(name) or "").strip()]
    if missing:
        raise ConfigError(
            "Fehlende Umgebungsvariablen: " + ", ".join(missing)
            + ". Sie müssen als GitHub-Secrets (Actions) bzw. in der Shell gesetzt sein."
        )
    env_obj = Env(
        garmin_key=(env.get(ENV_GARMIN_KEY) or "").strip(),
        supabase_url=(env.get(ENV_SUPABASE_URL) or "").strip().rstrip("/"),
        service_key=(env.get(ENV_SERVICE_KEY) or "").strip(),
        owner_id=(env.get(ENV_OWNER) or "").strip(),
    )
    for value in (env_obj.garmin_key, env_obj.service_key, env_obj.owner_id):
        register_secret(value)
    if env_obj.supabase_url and not env_obj.supabase_url.startswith(("https://", "http://")):
        raise ConfigError("SUPABASE_URL muss mit https:// beginnen.")
    return env_obj


def token_cache_path(environ: Mapping[str, str] | None = None) -> Path:
    """`${RUNNER_TEMP:-/tmp}/garmin-bearer-token.json` (SPEC 2.4); nie im Repo."""
    env = os.environ if environ is None else environ
    base = env.get("RUNNER_TEMP") or ("/tmp" if os.name != "nt" else tempfile.gettempdir())
    return Path(base) / "garmin-bearer-token.json"


# --------------------------------------------------------------------------------------
# Schwaerzung (SPEC 4.7)
# --------------------------------------------------------------------------------------

_SECRETS: set[str] = set()
_MIN_SECRET_LEN = 6

_JWT_RE = re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+")
_SB_SECRET_RE = re.compile(r"sb_secret_\w+")
_SB_PUBLISHABLE_RE = re.compile(r"sb_publishable_[\w-]+")
_EMAIL_RE = re.compile(r"[\w.+%-]+@[\w-]+(?:\.[\w-]+)+")
_BEARER_RE = re.compile(r"(?i)\b(bearer|apikey)\s+[\w.~+/=-]{16,}")


def register_secret(value: str | None) -> None:
    """Merkt sich einen Wert, der in keinem Log und keiner Fehlermeldung vorkommen darf."""
    if value and len(value) >= _MIN_SECRET_LEN:
        _SECRETS.add(value)


def clear_secrets() -> None:  # fuer Tests
    _SECRETS.clear()


def redact(text: object) -> str:
    """Ersetzt bekannte Geheimnisse und Muster (JWT, sb_secret_, E-Mail) durch `***`."""
    out = text if isinstance(text, str) else str(text)
    # laengste zuerst, damit ein Teilstring-Geheimnis ein laengeres nicht zerstueckelt
    for secret in sorted(_SECRETS, key=len, reverse=True):
        out = out.replace(secret, "***")
    out = _JWT_RE.sub("***", out)
    out = _SB_SECRET_RE.sub("***", out)
    out = _SB_PUBLISHABLE_RE.sub("***", out)
    out = _BEARER_RE.sub(lambda m: f"{m.group(1)} ***", out)
    out = _EMAIL_RE.sub("***", out)
    return out


def _where(exc: BaseException) -> str:
    """Dateiname:Zeile der innersten Stelle (hilft beim Debuggen, enthaelt nie Werte)."""
    tb = exc.__traceback__
    if tb is None:
        return "?"
    while tb.tb_next is not None:
        tb = tb.tb_next
    return f"{Path(tb.tb_frame.f_code.co_filename).name}:{tb.tb_lineno}"


def safe_error(exc: BaseException, *, limit: int = 300) -> str:
    """Bereinigte, gekuerzte Fehlerbeschreibung fuer Logs und `error_text`.

    Meldungstexte fremder/unerwarteter Ausnahmen koennen Werte enthalten (z. B. `invalid literal ... '66.37'`)
    und werden deshalb **nicht** uebernommen: nur Typname und Fundstelle. Eigene Ausnahmen mit
    `public_message = True` (ConfigError, SupabaseError, ...) und HTTP-Fehler des Garmin-Clients
    (Status + gekuerzter, geschwaerzter Antworttext, SPEC 4.7) liefern ihre Meldung.
    """
    name = type(exc).__name__
    status = getattr(exc, "status_code", None)
    body = getattr(exc, "response_text", None)
    if status is not None:
        msg = f"HTTP {status}"
        if isinstance(body, str) and body.strip():
            msg += ": " + body.strip()[:limit]
    elif getattr(exc, "public_message", False):
        msg = str(exc)[:limit]
    else:
        msg = f"unerwarteter Fehler in {_where(exc)}"
    return redact(f"{name}: {msg}")[: limit + 80]


_installed = False


def install_redaction() -> None:
    """Schwaerzt jeden Log-Record bereits bei der Erzeugung (gilt fuer alle Handler/Bibliotheken)."""
    global _installed
    if _installed:
        return
    old_factory = logging.getLogRecordFactory()

    def factory(*args, **kwargs):  # type: ignore[no-untyped-def]
        record = old_factory(*args, **kwargs)
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - Logging darf nie abstuerzen
            message = str(record.msg)
        record.msg = redact(message)
        record.args = ()
        if record.exc_info:  # Tracebacks koennen Werte enthalten -> nie ausgeben
            record.exc_info = None
            record.exc_text = None
        return record

    logging.setLogRecordFactory(factory)
    _installed = True


def setup_logging(level: int = logging.INFO) -> None:
    install_redaction()
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s", force=True)
    # requests/urllib3 loggen nur Verbindungsinfos; auf WARNING begrenzen
    logging.getLogger("urllib3").setLevel(logging.WARNING)
