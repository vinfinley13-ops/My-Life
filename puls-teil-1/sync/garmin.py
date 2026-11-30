"""Garmin-Abruf: Endpunkt-Tabelle, Budget, Fehlerklassifikation (SPEC 4.1, 4.3, 4.6, 4.7).

Nutzt den offiziellen Client (`PersonalApiAuthenticator`, `GarminPersonalApiClient`).
* Der Client wiederholt nichts; Wiederholungen entscheidet nur dieses Modul (SPEC 4.6):
  - 401 auf Daten-GET: einmal Token erneuern (`force_refresh`) und den Aufruf wiederholen, danach `AuthFailed`.
  - 429: **keine** Wiederholung; alle weiteren Aufrufe dieses Laufs entfallen (`rate_limited`).
  - 5xx/Timeout/Netz/JSON: Endpunkt gilt fuer dieses Datum/diesen Block als fehlgeschlagen.
  - 404 bei Tages-Endpunkten: "keine Daten" [ANNAHME].
* Keine Geheimnisse in Logs: Fehlertexte laufen durch `config.redact`; Antworttexte max. 300 Zeichen.
* Nie aufgerufen werden Menstrual-/Women's-Health-, Gewichts-, Ernaehrungs- oder Hydrations-Endpunkte.
"""

from __future__ import annotations

import logging
import time as _time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable

import requests
from garmin_personal_api import GarminPersonalApiClient, GarminPersonalApiError, HttpError
from garmin_personal_api.auth import BearerToken, PersonalApiAuthenticator

from . import parse as P
from .config import SyncConfig, redact, register_secret

_LOGGER = logging.getLogger("sync.garmin")

AUTH_MESSAGE = (
    "Garmin-Key ungültig oder abgelaufen. Neuen Key erzeugen und Secret GARMIN_PERSONAL_API_KEY ersetzen."
)

STRESS_DAY_PATH = "/wellness-service/wellness/dailyStress/{date}"   # E17, nicht im offiziellen Client [ANNAHME]


class AuthFailed(Exception):
    """Token-Tausch oder Daten-GET endgueltig mit 401/403 (Token) bzw. 2x 401 (Daten) abgelehnt."""

    public_message = True


class GarminUnavailable(Exception):
    """Token-Tausch scheiterte aus anderem Grund (5xx, Netz, 429)."""

    public_message = True

    def __init__(self, message: str, *, rate_limited: bool = False) -> None:
        super().__init__(message)
        self.rate_limited = rate_limited


@dataclass(frozen=True)
class EndpointSpec:
    eid: str                  # E1 .. E17
    name: str                 # Schluessel in raw_payloads / endpoints_failed
    kind: str                 # 'range' | 'day' | 'static' | 'activities' | 'activity'
    path: str                 # Pfad mit {start} {end} {date} {id}
    query: tuple[tuple[str, str], ...] = ()   # (Query-Name, Argument-Name)


ENDPOINTS: dict[str, EndpointSpec] = {s.eid: s for s in (
    EndpointSpec("E1", P.EP_DAILY_SUMMARIES, "range", "/usersummary-service/v2/dailysummaries",
                 (("startDate", "start"), ("endDate", "end"))),
    EndpointSpec("E2", P.EP_STEPS, "range", "/usersummary-service/stats/steps/daily/{start}/{end}"),
    EndpointSpec("E3", P.EP_STRESS_SUMMARY, "range", "/usersummary-service/stats/stress/daily/{start}/{end}"),
    EndpointSpec("E4", P.EP_SLEEP_SUMMARIES, "range", "/sleep-service/sleep/dailySleepSummariesByDate",
                 (("startDate", "start"), ("endDate", "end"))),
    EndpointSpec("E5", P.EP_SLEEP, "day", "/sleep-service/sleep/dailySleep", (("date", "date"),)),
    EndpointSpec("E6", P.EP_HRV_SUMMARIES, "range", "/hrv-service/hrv/daily/{start}/{end}"),
    EndpointSpec("E7", P.EP_HRV, "day", "/hrv-service/hrv/{date}"),
    EndpointSpec("E8", P.EP_HEART_RATE, "day", "/wellness-service/wellness/dailyHeartRate", (("date", "date"),)),
    EndpointSpec("E9", P.EP_BODY_BATTERY, "range", "/wellness-service/wellness/bodyBattery/reports/daily",
                 (("startDate", "start"), ("endDate", "end"))),
    EndpointSpec("E10", P.EP_SPO2, "day", "/wellness-service/wellness/daily/spo2acclimation/{date}"),
    EndpointSpec("E11", P.EP_ACTIVITIES, "activities", "/activitylist-service/activities/search/activities",
                 (("start", "offset"), ("limit", "limit"), ("startDate", "start"), ("endDate", "end"))),
    EndpointSpec("E12", P.EP_ACTIVITY_DETAIL, "activity", "/activity-service/activity/{id}"),
    EndpointSpec("E13", P.EP_VO2MAX, "range", "/metrics-service/metrics/maxmet/daily/{start}/{end}"),
    EndpointSpec("E14", P.EP_FITNESS_AGE, "day", "/fitnessage-service/fitnessage/v2/{date}"),
    EndpointSpec("E15", P.EP_HR_ZONES, "static", "/biometric-service/heartRateZones/v2"),
    EndpointSpec("E16", P.EP_PROFILE, "static", "/userprofile-service/userprofile/settings"),
    EndpointSpec("E17", P.EP_DAILY_STRESS, "day", STRESS_DAY_PATH),
    # nur fuer probe:
    EndpointSpec("X1", "wellness_activity_summaries", "range",
                 "/wellnessactivity-service/activity/summary/range/{start}/{end}"),
    EndpointSpec("X2", "activity_types", "static", "/activity-service/activity/activityTypes/simple"),
)}


def describe(eid: str, **kw: Any) -> tuple[str, dict[str, Any]]:
    """Pfad (ohne Query-Werte) und Query-Parameter eines Aufrufs; fuer Probe und Vertragstest."""
    spec = ENDPOINTS[eid]
    fmt = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in kw.items()}
    path = spec.path.format(**fmt) if "{" in spec.path else spec.path
    params: dict[str, Any] = {}
    for qname, arg in spec.query:
        if arg in fmt:
            params[qname] = fmt[arg]
    return path, params


def _iso(d: date | str) -> str:
    return d.isoformat() if isinstance(d, date) else d


# Aufruf je Endpunkt (nur lesend). Alle ausser E17 gehen ueber die Wrapper des offiziellen Clients.
_CALLS: dict[str, Callable[[GarminPersonalApiClient, dict[str, Any]], Any]] = {
    "E1": lambda c, a: c.get_daily_summaries(a["start"], a["end"]),
    "E2": lambda c, a: c.get_daily_steps(a["start"], a["end"]),
    "E3": lambda c, a: c.get_daily_stress(a["start"], a["end"]),
    "E4": lambda c, a: c.get_daily_sleep_summaries(a["start"], a["end"]),
    "E5": lambda c, a: c.get_daily_sleep(a["date"]),
    "E6": lambda c, a: c.get_daily_hrv_summaries(a["start"], a["end"]),
    "E7": lambda c, a: c.get_daily_hrv(a["date"]),
    "E8": lambda c, a: c.get_daily_heart_rate(a["date"]),
    "E9": lambda c, a: c.get_daily_body_battery(a["start"], a["end"]),
    "E10": lambda c, a: c.get_daily_spo2(a["date"]),
    "E11": lambda c, a: c.search_activities(start=a["offset"], limit=a["limit"],
                                            start_date=a["start"], end_date=a["end"]),
    "E12": lambda c, a: c.get_activity(a["id"]),
    "E13": lambda c, a: c.get_daily_vo2_max(a["start"], a["end"]),
    "E14": lambda c, a: c.get_fitness_age(a["date"]),
    "E15": lambda c, a: c.get_heart_rate_zones(),
    "E16": lambda c, a: c.get_user_profile_settings(),
    "E17": lambda c, a: c.get(STRESS_DAY_PATH.format(date=_iso(a["date"]))),
    "X1": lambda c, a: c.get_wellness_activity_summaries(a["start"], a["end"]),
    "X2": lambda c, a: c.get_activity_types(),
}


@dataclass
class CallResult:
    kind: str                      # ok | empty | no_data | error | rate_limited | budget | stopped
    data: Any = None
    status: int | None = None
    error: str | None = None       # kurz, z. B. "HTTP 500" (landet in endpoints_failed)
    detail: str | None = None      # bereinigter Antworttext (nur Log)
    elapsed_ms: int = 0

    @property
    def ok(self) -> bool:
        return self.kind in ("ok", "empty")

    @property
    def has_data(self) -> bool:
        return self.kind == "ok" and self.data is not None


class GarminSession:
    """Ein Lauf gegen die Garmin Personal API mit Budget und Fehlerbehandlung."""

    def __init__(
        self,
        api_key: str,
        cfg: SyncConfig,
        *,
        session: Any = None,
        token_cache: str | Path | None = None,
        sleep: Callable[[float], None] = _time.sleep,
        monotonic: Callable[[], float] = _time.monotonic,
    ) -> None:
        self._key = api_key
        self.cfg = cfg
        self._session = session
        self._cache = token_cache
        self._sleep = sleep
        self._monotonic = monotonic
        self._t0 = monotonic()
        self.requests_made = 0
        self.rate_limited = False
        self.budget_exhausted = False
        self._refreshed = False
        self._first = True
        self.client: GarminPersonalApiClient | None = None
        self._auth: PersonalApiAuthenticator | None = None
        self.token_expires_at: float | None = None
        register_secret(api_key)

    # ---- Anmeldung ------------------------------------------------------------------
    def authenticate(self) -> BearerToken:
        kwargs: dict[str, Any] = {}
        if self._session is not None:
            kwargs["session"] = self._session
        if self._cache is not None:
            kwargs["bearer_token_cache_file"] = self._cache
        self._auth = PersonalApiAuthenticator(**kwargs)
        token = self._obtain(force=False)
        client_kwargs: dict[str, Any] = {}
        if self._session is not None:
            client_kwargs["session"] = self._session
        self.client = GarminPersonalApiClient(token.access_token, **client_kwargs)
        return token

    def _obtain(self, *, force: bool) -> BearerToken:
        assert self._auth is not None
        try:
            token = self._auth.obtain_token(self._key, force_refresh=force)
        except HttpError as exc:
            if exc.status_code in (401, 403):
                raise AuthFailed(AUTH_MESSAGE) from None
            if exc.status_code == 429:
                raise GarminUnavailable("Garmin: Rate-Limit beim Token-Tausch (HTTP 429).",
                                        rate_limited=True) from None
            raise GarminUnavailable(f"Garmin: Token-Tausch fehlgeschlagen (HTTP {exc.status_code}).") from None
        except (requests.RequestException, GarminPersonalApiError, OSError) as exc:
            raise GarminUnavailable(f"Garmin: Token-Tausch fehlgeschlagen ({type(exc).__name__}).") from None
        register_secret(token.access_token)
        self.token_expires_at = token.expires_at
        return token

    def close(self) -> None:
        for obj in (self.client, self._auth):
            try:
                if obj is not None:
                    obj.close()
            except Exception:  # noqa: BLE001
                pass

    # ---- Budget ---------------------------------------------------------------------
    def elapsed_s(self) -> float:
        return self._monotonic() - self._t0

    def remaining_requests(self) -> int:
        return max(0, self.cfg.request_budget - self.requests_made)

    def can_continue(self) -> bool:
        """Weder Rate-Limit noch Budget/Zeit erschoepft."""
        if self.rate_limited:
            return False
        if self.requests_made >= self.cfg.request_budget or self.elapsed_s() >= self.cfg.time_budget_s:
            self.budget_exhausted = True
            return False
        return True

    # ---- Aufruf ---------------------------------------------------------------------
    def fetch(self, eid: str, **kw: Any) -> CallResult:
        """Ein Endpunkt-Aufruf. Wirft nur `AuthFailed`; alles andere kommt als CallResult."""
        if self.client is None:
            raise RuntimeError("authenticate() fehlt")
        if self.rate_limited:
            return CallResult("stopped", error="Rate-Limit")
        if not self.can_continue():
            return CallResult("budget", error="Budget erschöpft")
        spec = ENDPOINTS[eid]
        for attempt in (1, 2):
            if not self._first:
                self._sleep(self.cfg.pause_s)
            self._first = False
            self.requests_made += 1
            t0 = self._monotonic()
            result = self._invoke(eid, kw)
            result.elapsed_ms = int((self._monotonic() - t0) * 1000)
            if result.status == 401:
                if self._refreshed:
                    raise AuthFailed(AUTH_MESSAGE)
                self._refreshed = True       # genau eine Erneuerung pro Lauf (SPEC 4.6)
                try:
                    token = self._obtain(force=True)
                except GarminUnavailable:
                    return CallResult("error", error="Token-Erneuerung fehlgeschlagen")
                assert self.client is not None
                self.client.update_bearer_token(token.access_token)
                continue
            if result.kind == "rate_limited":
                self.rate_limited = True
            self._log(spec, kw, result)
            return result
        raise AuthFailed(AUTH_MESSAGE)  # pragma: no cover

    def _invoke(self, eid: str, kw: dict[str, Any]) -> CallResult:
        assert self.client is not None
        try:
            data = _CALLS[eid](self.client, kw)
        except HttpError as exc:
            return self._http_error(exc)
        except requests.Timeout:
            return CallResult("error", error="Timeout")
        except requests.ConnectionError:
            return CallResult("error", error="Netzwerkfehler")
        except requests.exceptions.JSONDecodeError:
            return CallResult("error", error="JSON-Fehler")
        except ValueError:
            return CallResult("error", error="JSON-Fehler")
        except requests.RequestException as exc:
            return CallResult("error", error=f"Anfragefehler ({type(exc).__name__})")
        except GarminPersonalApiError as exc:
            return CallResult("error", error=f"Clientfehler ({type(exc).__name__})")
        except Exception as exc:  # noqa: BLE001 - nie den Lauf abbrechen
            return CallResult("error", error=f"Unerwarteter Fehler ({type(exc).__name__})")
        if data is None:
            return CallResult("empty", None, 200)
        return CallResult("ok", data, 200)

    @staticmethod
    def _http_error(exc: HttpError) -> CallResult:
        status = exc.status_code
        detail = redact(exc.response_text or "").strip()[:300] or None
        if status == 429:
            return CallResult("rate_limited", status=status, error="HTTP 429", detail=detail)
        if status == 404:
            return CallResult("no_data", status=status, error="HTTP 404", detail=detail)
        return CallResult("error", status=status, error=f"HTTP {status}", detail=detail)

    def _log(self, spec: EndpointSpec, kw: dict[str, Any], result: CallResult) -> None:
        if result.kind in ("ok", "empty"):
            _LOGGER.info("%s %s: %s", spec.eid, spec.name, result.kind)
        else:
            extra = f" ({result.detail})" if result.detail and result.status not in (404,) else ""
            level = logging.INFO if result.kind == "no_data" else logging.WARNING
            _LOGGER.log(level, "%s %s: %s%s", spec.eid, spec.name, result.error or result.kind, extra)
