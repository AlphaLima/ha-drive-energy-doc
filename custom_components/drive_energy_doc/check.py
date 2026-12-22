"""Prüfbericht am Ende des Einrichtungsassistenten: was funktioniert, was fehlt, was man tun kann.

Reine Auswertung des Formulars und der aktuellen Zustände, es wird nichts gesendet oder gespeichert.
"""

from __future__ import annotations

from typing import Any

from .const import (
    CONF_AI_TASK, CONF_CAPACITY, CONF_CHANNELS, CONF_CHARGE_TYPE, CONF_ENERGY, CONF_EL_PRICE, CONF_LEVEL, CONF_LEVEL_EL,
    CONF_NAME, CONF_ODOMETER, CONF_PHEV, CONF_PLUG, CONF_POWER, CONF_PRICE_PROVIDER, CONF_TG_CHAT, CONF_TG_TOKEN,
    CONF_TK_KEY, CONF_TRACKER, CONF_WA_PHONE,
)
from .price import resolve_provider

_BAD = ("unknown", "unavailable", "", None)

TEXT = {
    "de": {
        "vehicle": "Fahrzeug", "drive": {"diesel": "Diesel", "e5": "Benzin E5", "e10": "Benzin E10", "lpg": "Autogas", "electric": "Elektro"}, "hybrid": "Plug-in-Hybrid",
        "sensors": "Sensoren des Autos", "none": "keiner angegeben", "value": "liefert {v}", "no_value": "liefert gerade keinen Wert ({s}). Das ist bei Fahrzeug-Integrationen oft nur eine Weile nach dem Neustart so; sonst Sensor prüfen",
        "missing": "existiert nicht", "level_unit": "hat die Einheit „{u}“, erwartet wird %. Nimm den Füllstand in Prozent (nicht Reichweite oder Menge)", "odo_unit": "hat die Einheit „{u}“, erwartet wird km oder mi",
        "tracker_pos": "hat keine Koordinaten (latitude/longitude). Ohne Position gibt es keine Tankstellenzuordnung und keinen Preis vom Preisportal",
        "no_level": "Ohne Füllstand-Sensor wird nicht automatisch erkannt. Einträge entstehen dann per Foto, Text oder im Panel",
        "no_odo": "Ohne Kilometerstand-Sensor musst du den Stand per Foto oder Text nennen, sonst gibt es keinen Verbrauch",
        "ai": "KI zum Belegelesen", "ai_ok": "{e}", "ai_none": "keine KI-Aufgabe (ai_task) gefunden. Belege und Fotos werden dann nicht gelesen. Richte z. B. Google Gemini ein (siehe README)",
        "price": "Kraftstoffpreis", "price_ok": "Preisportal „{p}“", "price_none": "kein Preisportal für dein Land oder kein Schlüssel. Der Preis kommt dann vom Beleg",
        "el_price": "Strompreis", "el_ok": "{p}", "el_none": "nicht gesetzt. Heimladungen übernehmen den Preis von EV Home Charging oder der Wallbox, sonst bleibt er leer",
        "ev_hc": "EV Home Charging gefunden: Heimladungen werden automatisch übernommen",
        "channels": "Nachrichten", "tg_missing": "Telegram: Bot-Token oder Chat-ID fehlt", "tg_ok": "Telegram: Token und Chat-ID gesetzt", "wa_missing": "WhatsApp: Nummer des Fahrers fehlt", "wa_ok": "WhatsApp: Nummer gesetzt",
        "companion": "Companion-App: Push-Nachricht aufs Handy", "no_channel": "kein Kanal gewählt. Du siehst Einträge nur im Panel",
    },
    "en": {
        "vehicle": "Vehicle", "drive": {"diesel": "Diesel", "e5": "Petrol E5", "e10": "Petrol E10", "lpg": "LPG", "electric": "Electric"}, "hybrid": "plug-in hybrid",
        "sensors": "Car sensors", "none": "none given", "value": "reports {v}", "no_value": "reports no value right now ({s}). With vehicle integrations this is often only so for a while after a restart; otherwise check the sensor",
        "missing": "does not exist", "level_unit": "has the unit “{u}”, % is expected. Use the level in percent (not range or amount)", "odo_unit": "has the unit “{u}”, km or mi is expected",
        "tracker_pos": "has no coordinates (latitude/longitude). Without a position there is no station match and no price from the price portal",
        "no_level": "Without a level sensor nothing is detected automatically. Entries then come from photo, text or the panel",
        "no_odo": "Without an odometer sensor you have to give the reading by photo or text, otherwise there is no consumption",
        "ai": "AI for reading receipts", "ai_ok": "{e}", "ai_none": "no AI task (ai_task) found. Receipts and photos will not be read. Set up e.g. Google Gemini (see README)",
        "price": "Fuel price", "price_ok": "price portal “{p}”", "price_none": "no price portal for your country or no key. The price then comes from the receipt",
        "el_price": "Electricity price", "el_ok": "{p}", "el_none": "not set. Home charges take the price from EV Home Charging or the wallbox, otherwise it stays empty",
        "ev_hc": "EV Home Charging found: home charges are taken over automatically",
        "channels": "Messages", "tg_missing": "Telegram: bot token or chat ID missing", "tg_ok": "Telegram: token and chat ID set", "wa_missing": "WhatsApp: driver's number missing", "wa_ok": "WhatsApp: number set",
        "companion": "Companion app: push message to your phone", "no_channel": "no channel chosen. You only see entries in the panel",
    },
}


def _sensor(hass, t: dict, label: str, eid: str | None, kind: str) -> tuple[str, bool]:
    """Eine Zeile für einen konfigurierten Sensor; zweiter Wert: Warnung (True) oder in Ordnung."""
    if not eid:
        return "", False
    st = hass.states.get(eid)
    if st is None:
        return f"⚠️ **{label}** `{eid}`: {t['missing']}", True
    if st.state in _BAD:
        return f"⚠️ **{label}** `{eid}`: {t['no_value'].format(s=st.state)}", True
    unit = st.attributes.get("unit_of_measurement")
    if kind == "level" and unit != "%":
        return f"⚠️ **{label}** `{eid}`: {t['level_unit'].format(u=unit or '–')}", True
    if kind == "odometer" and str(unit or "").lower() not in ("km", "mi", "m", ""):
        return f"⚠️ **{label}** `{eid}`: {t['odo_unit'].format(u=unit)}", True
    if kind == "tracker" and (st.attributes.get("latitude") is None or st.attributes.get("longitude") is None):
        return f"⚠️ **{label}** `{eid}`: {t['tracker_pos']}", True
    return f"✅ **{label}** `{eid}`: " + t["value"].format(v=st.state if kind == "tracker" else f"{st.state} {unit or ''}".strip()), False


def build(hass, lang: str, vehicle: dict[str, Any], cfg: dict[str, Any], *, home_charging: bool = False, ai_entity: str | None = None) -> str:
    """Markdown-Bericht für das Fahrzeugformular ``vehicle`` mit den globalen Einstellungen ``cfg``."""
    t = TEXT["de" if str(lang).startswith("de") else "en"]
    lab = {"de": {"level": "Füllstand", "odo": "Kilometerstand", "trk": "Position", "pw": "Ladeleistung", "ct": "Ladeart", "el": "Akku-Ladestand", "plug": "Stecker"},
           "en": {"level": "Level", "odo": "Odometer", "trk": "Position", "pw": "Charging power", "ct": "Charging type", "el": "Battery level", "plug": "Plug"}}["de" if str(lang).startswith("de") else "en"]
    energy = vehicle.get(CONF_ENERGY) or "diesel"
    electric = energy == "electric"
    phev = bool(vehicle.get(CONF_PHEV)) and not electric
    out = [f"**{t['vehicle']}:** {vehicle.get(CONF_NAME, '')}, {t['drive'].get(energy, energy)}{' (' + t['hybrid'] + ')' if phev else ''}, {float(vehicle.get(CONF_CAPACITY) or 0):g} {'kWh' if electric else 'l'}", ""]
    rows = [_sensor(hass, t, lab["level"], vehicle.get(CONF_LEVEL), "level"), _sensor(hass, t, lab["odo"], vehicle.get(CONF_ODOMETER), "odometer"), _sensor(hass, t, lab["trk"], vehicle.get(CONF_TRACKER), "tracker")]
    if phev:
        rows.append(_sensor(hass, t, lab["el"], vehicle.get(CONF_LEVEL_EL), "level"))
    for key, name in ((CONF_POWER, "pw"), (CONF_CHARGE_TYPE, "ct"), (CONF_PLUG, "plug")):
        rows.append(_sensor(hass, t, lab[name], vehicle.get(key), "plain"))
    out += [r for r, _w in rows if r]
    if not vehicle.get(CONF_LEVEL):
        out.append(f"ℹ️ {t['no_level']}")
    if not vehicle.get(CONF_ODOMETER):
        out.append(f"ℹ️ {t['no_odo']}")
    out.append("")
    ai = cfg.get(CONF_AI_TASK) or ai_entity
    out.append(f"✅ **{t['ai']}:** {ai}" if ai else f"⚠️ **{t['ai']}:** {t['ai_none']}")
    if not electric:
        prov = resolve_provider(cfg.get(CONF_PRICE_PROVIDER), getattr(hass.config, "country", None), cfg.get(CONF_TK_KEY))
        out.append(f"✅ **{t['price']}:** {t['price_ok'].format(p=prov)}" if prov else f"ℹ️ **{t['price']}:** {t['price_none']}")
    if electric or phev:
        el = cfg.get(CONF_EL_PRICE)
        out.append(f"✅ **{t['el_price']}:** {el}" if el else f"ℹ️ **{t['el_price']}:** {t['el_none']}")
        if home_charging:
            out.append(f"✅ {t['ev_hc']}")
    out += ["", f"**{t['channels']}**"]
    chans = list(cfg.get(CONF_CHANNELS) or [])
    for ch in chans:
        if ch == "telegram":
            out.append(f"✅ {t['tg_ok']}" if vehicle.get(CONF_TG_TOKEN) and vehicle.get(CONF_TG_CHAT) else f"⚠️ {t['tg_missing']}")
        elif ch == "whatsapp":
            out.append(f"✅ {t['wa_ok']}" if vehicle.get(CONF_WA_PHONE) else f"⚠️ {t['wa_missing']}")
        else:
            out.append(f"✅ {t['companion']}")
    if not chans:
        out.append(f"ℹ️ {t['no_channel']}")
    return "\n".join(out)
