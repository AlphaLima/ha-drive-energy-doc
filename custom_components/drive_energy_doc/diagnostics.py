"""Diagnose-Download (Einstellungen → Geräte & Dienste → Drive Energy Doc → ⋮ → Diagnose herunterladen).

Enthält, was bei der Fehlersuche gebraucht wird, aber keine persönlichen Daten: Kennzeichen, Positionen, Adressen,
Tankstellen, Zugangsdaten, Handynummern und Notizen werden durch ``**REDACTED**`` ersetzt.
"""

from __future__ import annotations

import re
from typing import Any

from homeassistant.core import HomeAssistant

from .const import CONF_KIND, DOMAIN, KIND_SETTINGS

REDACTED = "**REDACTED**"
_SECRET = re.compile(r"token|secret|password|key$|_key|verify|phone|chat|plate|lat$|lon$|latitude|longitude|address|station|email|vin$|note|receipt|image|notify|api", re.I)
_MAX_ENTRIES = 8


def redact(data: Any) -> Any:
    """Rekursiv alle Werte zu Schlüsseln ersetzen, die nach Zugangsdaten, Orten oder Personen klingen."""
    if isinstance(data, dict):
        return {k: (REDACTED if _SECRET.search(str(k)) and v not in (None, "", [], {}) else redact(v)) for k, v in data.items()}
    if isinstance(data, list):
        return [redact(x) for x in data]
    return data


def _source(hass: HomeAssistant, entity_id: Any) -> dict[str, Any] | None:
    """Aktueller Zustand eines konfigurierten Sensors ohne Attributwerte (nur deren Namen)."""
    if not entity_id or not isinstance(entity_id, str):
        return None
    st = hass.states.get(entity_id)
    if st is None:
        return {"entity_id": entity_id, "state": "missing"}
    return {
        "entity_id": entity_id,
        "state": REDACTED if entity_id.startswith("device_tracker.") else st.state,
        "unit": st.attributes.get("unit_of_measurement"),
        "device_class": st.attributes.get("device_class"),
        "state_class": st.attributes.get("state_class"),
        "attributes": sorted(st.attributes),
        "last_updated": st.last_updated.isoformat(),
    }


def _entry_summary(e: dict[str, Any]) -> dict[str, Any]:
    keep = ("ts", "kind", "energy", "quantity", "unit", "unit_price", "total", "odometer", "odometer_source", "level_from", "level_to", "increase", "quantity_source", "price_source", "consumption", "wb_kwh", "est_quantity", "solar_pct")
    return {k: e.get(k) for k in keep if e.get(k) is not None} | {"has_receipt": bool(e.get("receipt")), "has_position": e.get("lat") is not None}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry) -> dict[str, Any]:
    from homeassistant.const import __version__ as ha_version

    out: dict[str, Any] = {"ha_version": ha_version, "entry": {"title": REDACTED, "data": redact(dict(entry.data)), "options": redact(dict(entry.options))}}
    if entry.data.get(CONF_KIND) == KIND_SETTINGS:
        return out
    v = hass.data.get(DOMAIN, {}).get("vehicles", {}).get(entry.entry_id)
    if v is None:
        out["vehicle"] = "not loaded"
        return out
    o = v.o
    out["vehicle"] = {"energy": v.energy, "phev": v.phev, "electric": v.electric, "capacity": v.capacity, "capacity_electric": v.capacity_el, "units": v.units}
    out["detector"] = {"fuel": redact(v.detector.dump()), "electric": redact(v.detector_el.dump()) if v.detector_el else None}
    out["sources"] = {k: _source(hass, o.get(k)) for k in ("level_entity", "level_entity_electric", "odometer_entity", "tracker_entity", "power_entity", "charge_type_entity", "wb_energy_entity", "wb_power_entity", "wb_price_entity", "wb_solar_entity", "plug_entity") if o.get(k)}
    out["plugged"] = v._plugged()
    out["summary"] = redact({k: val for k, val in v.summary().items() if k not in ("last", "live")})
    out["live"] = redact(v.live())
    es = list(v.data.get("entries", []))
    out["entries"] = {"count": len(es), "latest": [_entry_summary(e) for e in es[-_MAX_ENTRIES:]]}
    out["service_reminder"] = v.data.get("service")
    return out
