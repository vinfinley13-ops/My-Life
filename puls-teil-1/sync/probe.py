"""Probe: rohe Beispielantworten aller Endpunkte fuer einen Tag (SPEC 4.8).

Zweck: Der Nutzer schickt die Datei an Claude, damit die Feldnamen-Annahmen in parse.py geprueft werden.
Lokal wird eine Datei geschrieben; in GitHub Actions geht das Ergebnis in `probe_dumps` (nicht als
Artefakt, nicht ins Log - Repo und Logs sind oeffentlich). Antworten werden vor dem Speichern
geschwaerzt: Schluessel mit E-Mail-/Namens-/GPS-Bezug -> "***", String-Werte laufen durch `redact()`.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from garmin_personal_api import __version__ as CLIENT_VERSION

from . import parse as P
from .config import DEFAULT_SYNC_CONFIG, Env, SyncConfig, redact, token_cache_path
from .garmin import ENDPOINTS, AuthFailed, GarminSession, GarminUnavailable, describe
from .supa import SupaClient, SupabaseError

_LOGGER = logging.getLogger("sync.probe")

PROBE_VERSION = 1
MAX_RESPONSE_BYTES = 300_000
MAX_ARRAY_ITEMS = 200
MAX_TOTAL_BYTES = 4_000_000

# Teilstring-Treffer (case-insensitive), SPEC 4.8
_REDACT_SUBSTRINGS = ("email", "username", "displayname", "fullname", "profileimage", "latitude",
                      "longitude", "polyline", "location", "gps")
# `lat`/`lon` nur als eigenes Wort (camelCase/_-getrennt), damit z. B. "latest" oder "platform" nicht
# faelschlich geschwaerzt werden; echte Koordinatenfelder (lat, startLat, lon, end_lon) sind erfasst.
_WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")


def is_sensitive_key(key: str) -> bool:
    low = key.lower()
    if any(s in low for s in _REDACT_SUBSTRINGS):
        return True
    words = {w.lower() for w in _WORDS.findall(key)}
    return bool(words & {"lat", "lon"})


def redact_payload(obj: Any) -> Any:
    """Schwaerzt sensible Schluessel und Muster (E-Mail, JWT) in Zeichenketten, rekursiv."""
    if isinstance(obj, dict):
        return {k: ("***" if isinstance(k, str) and is_sensitive_key(k) else redact_payload(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_payload(v) for v in obj]
    if isinstance(obj, str):
        return redact(obj)
    return obj


def _truncate_arrays(obj: Any, limit: int) -> Any:
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        dropped: dict[str, int] = {}
        for k, v in obj.items():
            if isinstance(v, list) and len(v) > limit:
                dropped[k] = len(v) - limit
                out[k] = [_truncate_arrays(x, limit) for x in v[:limit]]
            else:
                out[k] = _truncate_arrays(v, limit)
        if dropped:
            out["_truncated"] = dropped
        return out
    if isinstance(obj, list):
        return [_truncate_arrays(x, limit) for x in obj[:limit]]
    return obj


def shorten(response: Any, *, max_bytes: int = MAX_RESPONSE_BYTES, max_items: int = MAX_ARRAY_ITEMS) -> Any:
    """Arrays > `max_items` auf die ersten Elemente kuerzen (Vermerk `_truncated`), Gesamtgroesse begrenzen."""
    if isinstance(response, list) and len(response) > max_items:
        response = {"_truncated": len(response) - max_items, "items": response[:max_items]}
    limit = max_items
    out = _truncate_arrays(response, limit)
    while len(json.dumps(out, ensure_ascii=False)) > max_bytes and limit > 5:
        limit = max(5, limit // 2)
        out = _truncate_arrays(response if not isinstance(response, dict) or "items" not in response
                               else response, limit)
    if len(json.dumps(out, ensure_ascii=False)) > max_bytes:
        out = {"_truncated_bytes": len(json.dumps(response, ensure_ascii=False))}
    return out


def top_level_keys(response: Any) -> list[str]:
    if isinstance(response, dict):
        return [str(k)[:60] for k in list(response.keys())[:60]]
    if isinstance(response, list):
        first = next((x for x in response if isinstance(x, dict)), None)
        return [f"<Liste:{len(response)}>"] + ([str(k)[:60] for k in list(first.keys())[:60]] if first else [])
    return []


def _calls_for(day: date) -> list[tuple[str, dict[str, Any]]]:
    return [
        ("E1", {"start": day, "end": day}), ("E2", {"start": day, "end": day}),
        ("E3", {"start": day, "end": day}), ("E4", {"start": day, "end": day}),
        ("E5", {"date": day}), ("E6", {"start": day, "end": day}), ("E7", {"date": day}),
        ("E8", {"date": day}), ("E9", {"start": day, "end": day}), ("E10", {"date": day}),
        ("E11", {"offset": 0, "limit": 100, "start": day, "end": day}),
        # E12 folgt nach E11 (braucht eine Aktivitaets-ID)
        ("E13", {"start": day - timedelta(days=30), "end": day}), ("E14", {"date": day}),
        ("E15", {}), ("E16", {}), ("E17", {"date": day}),
        ("X1", {"start": day, "end": day}), ("X2", {}),
    ]


def _first_activity_id(response: Any) -> int | None:
    recs: list[Any] = []
    if isinstance(response, list):
        recs = response
    elif isinstance(response, dict):
        for key in ("activities", "activityList"):
            if isinstance(response.get(key), list):
                recs = response[key]
                break
    ctx = P.ParseCtx()
    for rec in recs:
        if isinstance(rec, dict):
            aid = P.pick(rec, P.C_ACT_ID, kind=int, lo=1, ctx=ctx)     # gleiche Kandidaten wie der Parser
            if aid is not None:
                return int(aid)
    return None


def build_probe(g: GarminSession, day: date, *, max_bytes: int = MAX_RESPONSE_BYTES) -> dict[str, Any]:
    endpoints: dict[str, Any] = {}
    activity_id: int | None = None

    def run_one(eid: str, kwargs: dict[str, Any]) -> Any:
        path, params = describe(eid, **{k: (v.isoformat() if isinstance(v, date) else v) for k, v in kwargs.items()})
        res = g.fetch(eid, **kwargs)
        entry: dict[str, Any] = {"path": path, "params": params}
        if res.kind in ("ok", "empty"):
            response = res.data
            if eid == "X2":
                response = {"count": len(response) if isinstance(response, list) else None}
            entry.update(status=200, elapsed_ms=res.elapsed_ms, top_level_keys=top_level_keys(response),
                         response=shorten(redact_payload(response), max_bytes=max_bytes))
        else:
            entry.update(status=res.status if res.status is not None else (res.error or res.kind),
                         elapsed_ms=res.elapsed_ms, top_level_keys=[], response=None)
        endpoints[eid] = entry
        _LOGGER.info("probe %s %s: %s", eid, ENDPOINTS[eid].name,
                     entry["status"] if res.kind not in ("ok", "empty") else "ok")
        return res.data if res.kind in ("ok", "empty") else None

    for eid, kwargs in _calls_for(day):
        data = run_one(eid, kwargs)
        if eid == "E11":
            activity_id = _first_activity_id(data)
            if activity_id is not None:
                run_one("E12", {"id": activity_id})
            else:
                endpoints["E12"] = {"path": describe("E12", id="<keine Aktivitaet>")[0], "params": {},
                                    "status": "uebersprungen (keine Aktivitaet am Tag)", "elapsed_ms": 0,
                                    "top_level_keys": [], "response": None}
    ordered = {k: endpoints[k] for k in sorted(endpoints, key=lambda x: (x[0], int(x[1:])))}
    return {"probe_version": PROBE_VERSION, "for_date": day.isoformat(), "client_version": CLIENT_VERSION,
            "endpoints": ordered}


def run_probe(
    env: Env, day: date, *, out: str | Path | None = None, upload: bool = False,
    cfg: SyncConfig = DEFAULT_SYNC_CONFIG, garmin: GarminSession | None = None,
    supa: SupaClient | None = None, now: Callable[[], datetime] | None = None,
) -> int:
    g = garmin or GarminSession(env.garmin_key, cfg, token_cache=token_cache_path())
    try:
        g.authenticate()
        probe = build_probe(g, day)
    except AuthFailed as exc:
        _LOGGER.error("%s", exc)
        return 1
    except GarminUnavailable as exc:
        _LOGGER.error("%s", redact(str(exc)))
        return 1
    finally:
        g.close()
    size = len(json.dumps(probe, ensure_ascii=False))
    if size > MAX_TOTAL_BYTES:   # Gesamtgroesse begrenzen (Supabase-Request-Limit)
        for ep in probe["endpoints"].values():
            if ep.get("response") is not None:
                ep["response"] = shorten(ep["response"], max_bytes=100_000, max_items=50)
    text = json.dumps(probe, ensure_ascii=False, indent=2)
    if out is not None:
        Path(out).write_text(text, encoding="utf-8")
        _LOGGER.info("Probe-Datei geschrieben: %s (%d Bytes)", out, len(text.encode("utf-8")))
    if upload:
        client = supa or SupaClient(env.supabase_url, env.service_key, env.owner_id)
        try:
            client.insert("probe_dumps", {"user_id": env.owner_id, "for_date": day, "payload": probe},
                          returning=False)
            ids = [r["id"] for r in client.select(
                "probe_dumps", columns="id", filters={"user_id": f"eq.{env.owner_id}"}, order="id.desc",
                limit=1000)]
            stale = ids[DEFAULT_SYNC_CONFIG.probe_keep:]
            if stale:
                client.delete("probe_dumps", [("id", "in.(" + ",".join(str(i) for i in stale) + ")")])
            _LOGGER.info("Probe in probe_dumps gespeichert (Einstellungen -> Probe-Datei herunterladen).")
        except SupabaseError as exc:
            _LOGGER.error("Probe konnte nicht gespeichert werden: %s", redact(str(exc)))
            return 1
    return 0
