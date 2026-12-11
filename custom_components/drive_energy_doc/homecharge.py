"""Heimladungen aus EV Home Charging übernehmen, als reine Funktionen ohne Home-Assistant-Abhängigkeit.

EV Home Charging meldet jede abgeschlossene Sitzung als Ereignis ``ev_home_charging_session_finished`` (Zählerenergie, Mischpreis, Sonnenanteil,
erkanntes Fahrzeug). Das Drive Energy Doc bucht daraus den Ladeeintrag des Autos, damit Wallbox-Zähler, -Leistung und -Preis nicht noch einmal
je Fahrzeug eingerichtet werden müssen.
"""
from __future__ import annotations

from typing import Any

HOME_DOMAIN = "ev_home_charging"
EVENT = "ev_home_charging_session_finished"
SOURCE = "ev_home_charging"
WINDOW_S = 900.0      # Eintrag der Ladestand-Erkennung und Sitzung gelten als dieselbe Ladung, wenn sie sich bis auf diese Zeit überlappen
MIN_KWH = 0.01


def valid(ev: dict[str, Any]) -> bool:
    try:
        return bool(ev.get("id")) and float(ev["energy_kwh"]) >= MIN_KWH and float(ev["start"]) > 0
    except (KeyError, TypeError, ValueError):
        return False


def choose(names: dict[str, str], wanted: str | None) -> str | None:
    """Fahrzeug (Schlüssel aus ``names``: Schlüssel -> Anzeigename) für die Sitzung. Ohne Namen im Ereignis nur, wenn es genau ein Elektrofahrzeug gibt."""
    if wanted:
        w = wanted.strip().casefold()
        return next((k for k, n in names.items() if n.strip().casefold() == w), None)
    return next(iter(names)) if len(names) == 1 else None


def _end(ev: dict[str, Any]) -> float:
    return float(ev.get("end") or ev["start"])


def _overlap(entries: list[dict[str, Any]], start: float, end: float, phev: bool) -> dict[str, Any] | None:
    for e in reversed(entries):
        if e.get("kind") == "extra" or (phev and e.get("energy") != "electric"):   # Plug-in-Hybrid: nur Stromeinträge, Kraftstoff nicht anfassen
            continue
        if e.get("quantity_source") == "manuell" and not e.get("ext_source"):
            continue
        s, t = float(e.get("ts_start") or e["ts"]), float(e["ts"])
        if s - WINDOW_S <= end and t + WINDOW_S >= start:
            return e
    return None


def apply(entries: list[dict[str, Any]], ev: dict[str, Any], phev: bool = False) -> tuple[dict[str, Any] | None, str]:
    """Sitzung in die Einträge einarbeiten. Ergebnis (Eintrag, Aktion):
    ``dup`` schon gebucht, ``kept`` mit einer erkannten Ladung zusammengeführt, deren Wallbox-Werte oder Beleg bleiben,
    ``merged`` Werte einer erkannten Ladung ersetzt, ``added`` zu einer früheren Sitzung derselben Ladung addiert (EV Home Charging teilt
    lange Pausen in zwei Sitzungen), ``new`` (None): es gibt keinen Eintrag, der Aufrufer legt einen aus ``fields`` an."""
    f = fields(ev)
    eid = f["ext_ids"][0]
    for e in entries:
        if eid in (e.get("ext_ids") or []):
            return e, "dup"
    hit = _overlap(entries, f["ts_start"], f["ts"], phev)
    if hit is None:
        return None, "new"
    ids = hit.setdefault("ext_ids", [])
    if hit.get("ext_source") == SOURCE and not hit.get("ext_keep"):
        old = float(hit.get("quantity") or 0)
        kwh = f["quantity"]
        tot = round(float(hit.get("total") or 0) + float(f.get("total") or 0), 2)
        hit["quantity"] = hit["wb_kwh"] = round(old + kwh, 3)
        hit["total"] = tot or None
        if tot and hit["quantity"]:
            hit["unit_price"] = round(tot / hit["quantity"], 4)
        if "solar_pct" in f and hit.get("solar_pct") is not None and hit["quantity"]:
            hit["solar_pct"] = round((hit["solar_pct"] * old + f["solar_pct"] * kwh) / hit["quantity"])
        hit["ts"], hit["ts_start"] = max(hit["ts"], f["ts"]), min(hit["ts_start"], f["ts_start"])
        if f.get("peak_kw"):
            hit["peak_kw"] = max(hit.get("peak_kw") or 0, f["peak_kw"])
        hit.pop("avg_kw", None)
        ids.append(eid)
        return hit, "added"
    if hit.get("ext_keep") or hit.get("quantity_source") == "wallbox" or hit.get("receipt"):
        hit["ext_source"], hit["ext_keep"] = SOURCE, True
        ids.append(eid)
        return hit, "kept"
    skip = {"ts", "ts_start", "ext_ids"} | ({"station"} if hit.get("station") else set())
    hit.update({k: v for k, v in f.items() if k not in skip})
    ids.append(eid)
    return hit, "merged"


ODO_FRESH_S = 900.0   # so kurz nach Ladeende darf der aktuelle Kilometerstand für einen neuen Eintrag gelten


def adopt_odometer(entry: dict[str, Any], km: float | None) -> bool:
    """Kilometerstand (Quelle „sensor“) eintragen, wenn der Eintrag noch keinen hat; ein vorhandener Stand bleibt."""
    if km is None or entry.get("odometer") is not None:
        return False
    entry["odometer"], entry["odometer_source"] = float(km), "sensor"
    return True


def find_external(entries: list[dict[str, Any]], start: float, end: float) -> dict[str, Any] | None:
    """Schon aus EV Home Charging gebuchter Eintrag, der zu einer erst jetzt abgeschlossenen Ladestand-Erkennung gehört."""
    for e in reversed(entries):
        if e.get("ext_source") != SOURCE:
            continue
        s, t = float(e.get("ts_start") or e["ts"]), float(e["ts"])
        if s - WINDOW_S <= end and t + WINDOW_S >= start:
            return e
    return None


def fields(ev: dict[str, Any]) -> dict[str, Any]:
    """Werte des Eintrags aus der Sitzung."""
    kwh = round(float(ev["energy_kwh"]), 3)
    out: dict[str, Any] = {
        "ts": _end(ev), "ts_start": float(ev["start"]), "station": "Zuhause", "energy": "electric",
        "quantity": kwh, "quantity_source": "wallbox", "wb_kwh": kwh, "charge_type": "ac", "charge_src": "wallbox",
        "ext_ids": [str(ev["id"])], "ext_source": SOURCE,
    }
    price = ev.get("avg_price_eur_kwh")
    if price:
        out["unit_price"], out["price_source"] = round(float(price), 4), "Wallbox"
        out["total"] = round(kwh * out["unit_price"], 2)
    elif ev.get("cost_eur") is not None and kwh:
        out["total"] = round(float(ev["cost_eur"]), 2)
        out["unit_price"], out["price_source"] = round(out["total"] / kwh, 4), "Wallbox"
    if ev.get("sun_share_incl_battery") is not None:
        out["solar_pct"] = round(max(0.0, min(1.0, float(ev["sun_share_incl_battery"]))) * 100)
    elif ev.get("sun_share") is not None:
        out["solar_pct"] = round(max(0.0, min(1.0, float(ev["sun_share"]))) * 100)
    if ev.get("max_power_w"):
        out["peak_kw"] = round(float(ev["max_power_w"]) / 1000, 1)
    ch = float(ev.get("charging_s") or 0)
    if ch >= 600:
        out["avg_kw"] = round(kwh / (ch / 3600), 1)
    return out
