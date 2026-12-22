"""Sensoren eines Fahrzeug-Geräts erkennen (reine Funktionen, ohne Home-Assistant-Abhängigkeit, daher testbar).

Die Fahrzeug-Integrationen benennen ihre Sensoren sehr unterschiedlich (``mileage``, ``odometer``, ``tank_level``,
``fuel_level``, ``state_of_charge`` …). Erkannt wird deshalb über Namensbestandteile, Einheit und Geräteklasse; Treffer
sind nur ein Vorschlag, der Nutzer prüft ihn im Formular. Was unklar ist, bleibt leer.
"""

from __future__ import annotations

import re
from typing import Any

_BAD = ("range", "reichweite", "consumption", "verbrauch", "trip", "fahrt", "last_", "average", "durchschnitt", "voltage", "spannung", "temperature", "temperatur", "capacity", "kapazit", "health", "time", "zeit", "remaining_time", "until", "target", "limit", "to_empty", "distance_to", "next_", "service", "inspection", "oil", "adblue", "warning", "alert", "pressure", "tire", "tyre", "since")

_ODO = ("odometer", "mileage", "kilometerstand", "kilometer_stand", "km_stand", "total_distance", "distance_total", "kilometre_reading", "kilometers_driven", "km_total", "tripmeter_total", "driven_distance_total")
_FUEL = ("fuel_level", "fuel_remaining", "remaining_fuel", "fuel_amount", "fuel_quantity", "fuel_percent", "tank_level", "tankinhalt", "tank_fuel", "fuel_tank", "fueltank", "level_fuel", "fuel_left")
_BATT = ("battery_level", "battery_percent", "state_of_charge", "stateofcharge", "soc", "battery_charge", "charge_level", "remaining_battery", "battery_remaining", "battery_state", "ladestand", "batterie")
_POWER = ("charging_power", "charge_power", "charger_power", "ladeleistung")
_CTYPE = ("charging_type", "charge_type", "charging_method", "charger_type", "ladeart")


def _text(c: dict[str, Any]) -> str:
    own = " ".join(str(c.get(k) or "") for k in ("translation_key", "original_name", "name"))
    if not own.strip():   # ohne eigenen Namen bleibt nur die Entitäts-ID, die aber den Gerätenamen enthält (kann Suchwörter enthalten)
        own = str(c.get("entity_id") or "").split(".", 1)[-1]
    return own.lower().replace(" ", "_").replace("-", "_")


def _unit(c: dict[str, Any]) -> str:
    return str(c.get("unit") or "").strip().lower()


def _has(text: str, words: tuple[str, ...]) -> bool:
    return any(w in text for w in words)


def _pick(cands: list[dict[str, Any]], want, words: tuple[str, ...], units: tuple[str, ...] | None = None) -> str | None:
    """Besten Treffer wählen: Kandidaten ohne Ausschlusswort, passende Einheit, Reihenfolge der Suchwörter = Wichtigkeit."""
    best, best_rank = None, 99
    for c in cands:
        if c.get("domain") not in want:
            continue
        t = _text(c)
        if _has(t, _BAD):
            continue
        if units is not None and _unit(c) not in units:
            continue
        rank = next((i for i, w in enumerate(words) if w in t), None)
        if rank is None:
            continue
        rank += 0 if c.get("enabled", True) else 50   # deaktivierte Entitäten nur im Notfall (der Nutzer müsste sie erst aktivieren)
        if rank < best_rank:
            best, best_rank = c["entity_id"], rank
    return best


def detect(cands: list[dict[str, Any]]) -> dict[str, Any]:
    """Aus den Entitäten eines Geräts die Felder des Fahrzeugformulars ableiten.

    ``cands``: Liste von ``{"entity_id", "domain", "unit", "device_class", "translation_key", "original_name", "name", "enabled"}``.
    Ergebnis: Felder des Formulars (nur die gefundenen) plus ``energy`` (``electric`` oder ``diesel`` als Vorschlag) und ``phev``.
    """
    sens = ("sensor", "number")
    out: dict[str, Any] = {}
    odo = _pick(cands, sens, _ODO, ("km", "mi", "m", ""))
    if odo is None:   # Entität mit Geräteklasse „Entfernung“ und „gesamt“-Zustandsklasse, falls der Name nichts sagt
        odo = next((c["entity_id"] for c in cands if c.get("domain") == "sensor" and c.get("device_class") == "distance" and c.get("state_class") == "total_increasing" and not _has(_text(c), _BAD)), None)
    fuel = _pick(cands, sens, _FUEL, ("%", ""))
    batt = _pick(cands, sens, _BATT, ("%", ""))
    track = next((c["entity_id"] for c in cands if c.get("domain") == "device_tracker"), None)
    power = _pick(cands, sens, _POWER, ("kw", "w"))
    ctype = _pick(cands, ("sensor", "select"), _CTYPE)
    if odo:
        out["odometer_entity"] = odo
    if track:
        out["tracker_entity"] = track
    if power:
        out["power_entity"] = power
    if ctype:
        out["charge_type_entity"] = ctype
    if fuel and batt:   # beides vorhanden: Plug-in-Hybrid (Kraftstoff zuerst, Akku im zweiten Schritt)
        out.update(level_entity=fuel, level_entity_electric=batt, phev=True, energy="diesel")
    elif batt:
        out.update(level_entity=batt, energy="electric")
    elif fuel:
        out.update(level_entity=fuel, energy="diesel")
    return out
