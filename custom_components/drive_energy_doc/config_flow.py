"""Geführte Einrichtung: erst globale Einstellungen (Kanäle, Preisquelle, KI), dann je Fahrzeug.

Gefragt wird nur, was zur gewählten Kommunikation passt (Telegram, WhatsApp, Companion-App).
Erkennungsschwellen stehen nur in den Optionen, Standardwerte passen für die meisten Fahrzeuge.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector as sel

from .const import *  # noqa: F403
from aiohttp import ClientError, ClientTimeout

from homeassistant.helpers.aiohttp_client import async_get_clientsession

import re

from homeassistant.data_entry_flow import section

from . import channels as chan
from . import check, discover, homecharge, plate, receipt, whatsapp
from .vehicle import default_ai_entity, get_settings

CHANNELS = ["companion", "telegram", "whatsapp"]   # Reihenfolge der Empfehlung: Companion-App, Telegram, WhatsApp
WA_FIELDS = ["wa_token", "wa_phone_id", "wa_verify", "wa_secret", "wa_template", "wa_lang"]


def _num(unit=None, mn=0, mx=100000, step="any"):
    return sel.NumberSelector(sel.NumberSelectorConfig(min=mn, max=mx, step=step, mode="box", unit_of_measurement=unit))


def _text(key, d, **kw):
    return vol.Optional(key, description={"suggested_value": d.get(key, kw.get("default"))})


def _ent(domains):
    return sel.EntitySelector(sel.EntitySelectorConfig(domain=domains))


def _clean(d: dict) -> dict:
    return {k: v for k, v in d.items() if v not in ("", None)}


def _merge(current: dict, user_input: dict, schema: vol.Schema) -> dict:
    """Optionen zusammenführen; ein im Formular geleertes Feld wird entfernt."""
    out = {k: v for k, v in current.items() if k not in {str(m) for m in schema.schema}}
    out.update(_clean(user_input))
    return out


def device_candidates(hass: HomeAssistant, device_id: str) -> list[dict]:
    """Entitäten eines Geräts in der Form, die ``discover`` erwartet."""
    from homeassistant.helpers import entity_registry as er

    ereg = er.async_get(hass)
    cands = []
    for ent in er.async_entries_for_device(ereg, device_id, include_disabled_entities=True):
        st = hass.states.get(ent.entity_id)
        cands.append({"entity_id": ent.entity_id, "domain": ent.domain, "unit": (st.attributes.get("unit_of_measurement") if st else None) or ent.unit_of_measurement, "device_class": ent.device_class or ent.original_device_class, "state_class": st.attributes.get("state_class") if st else None, "translation_key": ent.translation_key, "original_name": ent.original_name, "name": ent.name, "enabled": ent.disabled_by is None})
    return cands


def notify_options(hass: HomeAssistant) -> list[str]:
    svcs = hass.services.async_services().get("notify", {})
    return [f"notify.{n}" for n in sorted(n for n in svcs if n.startswith("mobile_app_"))]


# ---------------------------------------------------------------- Schemas
def s_settings(d: dict, hass: HomeAssistant) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_CHANNELS, default=d.get(CONF_CHANNELS, ["companion"])): sel.SelectSelector(sel.SelectSelectorConfig(options=CHANNELS, multiple=True, translation_key="channels")),
            vol.Required(CONF_PRICE_PROVIDER, default=d.get(CONF_PRICE_PROVIDER, "auto")): sel.SelectSelector(sel.SelectSelectorConfig(options=["auto", "none", "tankerkoenig", "econtrol_at", "prix_fr", "minetur_es", "mimit_it"], translation_key="provider")),
            _text(CONF_EL_PRICE, d): str,
            _text(CONF_AI_TASK, d, default=default_ai_entity(hass)): _ent(["ai_task"]),
        }
    )


def s_price_key(d: dict) -> vol.Schema:
    return vol.Schema({_text(CONF_TK_KEY, d): str})


def s_whatsapp(d: dict) -> vol.Schema:
    return vol.Schema({_text(k, d, default="de" if k == "wa_lang" else None): str for k in WA_FIELDS})


BASIC_SECTIONS = {
    "vehicle": [CONF_NAME, CONF_ENERGY, CONF_PHEV, CONF_CAPACITY],
    "sensors": [CONF_LEVEL, CONF_ODOMETER, CONF_TRACKER, CONF_POWER, CONF_CHARGE_TYPE, CONF_AC_MAX],
    "look": [CONF_PLATE, CONF_PLATE_COUNTRY, CONF_VEHICLE_TYPE, CONF_LANGUAGE, CONF_IMAGE, "image_upload", "image_remove"],
}


def s_basic(d: dict, hass_country: str | None = None, photo: bool = False) -> vol.Schema:
    """Fahrzeugdaten in drei Gruppen (Fahrzeug, Sensoren, Aussehen); „Aussehen“ ist eingeklappt, damit die Seite kurz bleibt."""
    flat = {str(k): (k, v) for k, v in s_basic_fields(d, hass_country).schema.items()}
    f = {}
    for name, keys in BASIC_SECTIONS.items():
        inner = {flat[k][0]: flat[k][1] for k in keys if k in flat}
        f[vol.Required(name)] = section(vol.Schema(inner), {"collapsed": (name == "look" and bool(d.get(CONF_NAME))) or (name == "sensors" and photo)})   # Fotomodus: Sensoren eingeklappt
    return vol.Schema(f)


def flat_basic(user_input: dict) -> dict:
    """Gruppen des Fahrzeugformulars wieder zu einer flachen Liste von Werten machen."""
    out = {}
    for k, v in user_input.items():
        if k in BASIC_SECTIONS and isinstance(v, dict):
            out.update(v)
        else:
            out[k] = v
    return out


def s_basic_fields(d: dict, hass_country: str | None = None) -> vol.Schema:
    default_cc = (hass_country or "DE").upper()
    default_cc = default_cc if default_cc in PLATE_COUNTRIES else "DE"
    return vol.Schema(
        {
            # Pflicht: nur Name, Antriebsart und Tank-/Akkugröße. Die Sensoren sind optional:
            # ohne sie wird nichts automatisch erkannt, Einträge kommen dann nur per Foto/Text/Panel.
            vol.Required(CONF_NAME, default=d.get(CONF_NAME, "")): str,
            vol.Required(CONF_ENERGY, default=d.get(CONF_ENERGY, "diesel")): sel.SelectSelector(sel.SelectSelectorConfig(options=["diesel", "e5", "e10", "lpg", "electric"], translation_key="energy")),
            vol.Optional(CONF_PHEV, default=d.get(CONF_PHEV, False)): bool,
            vol.Required(CONF_CAPACITY, default=d.get(CONF_CAPACITY, 50)): _num("l / kWh", 1, 500),
            _text(CONF_LEVEL, d): _ent(["sensor", "number"]),
            _text(CONF_ODOMETER, d): _ent(["sensor", "number"]),
            _text(CONF_TRACKER, d): _ent(["device_tracker"]),
            _text(CONF_POWER, d): _ent(["sensor", "number"]),
            _text(CONF_CHARGE_TYPE, d): _ent(["sensor", "select"]),
            _text(CONF_AC_MAX, d): _num("kW", 1, 50),
            # Optional (nur Aussehen): Kennzeichen, Land, Typ, Bild
            _text(CONF_PLATE, d): str,
            vol.Optional(CONF_PLATE_COUNTRY, description={"suggested_value": d.get(CONF_PLATE_COUNTRY, default_cc)}): _country_selector(),
            _text(CONF_VEHICLE_TYPE, d): str,
            _text(CONF_LANGUAGE, d): _language_selector(),
            _text(CONF_IMAGE, d): _ent(["image", "camera"]),
            vol.Optional("image_upload"): sel.FileSelector(sel.FileSelectorConfig(accept="image/*")),
            **({vol.Optional("image_remove", default=False): bool} if d.get(CONF_IMAGE_FILE) else {}),
        }
    )


def s_phev(d: dict) -> vol.Schema:
    """Eigener Schritt, nur wenn „Plug-in-Hybrid“ angekreuzt ist (ein Formular kann Felder nicht nachträglich ausgrauen)."""
    return vol.Schema(
        {
            _text(CONF_LEVEL_EL, d): _ent(["sensor", "number"]),
            vol.Optional(CONF_CAPACITY_EL, default=d.get(CONF_CAPACITY_EL, 10)): _num("kWh", 1, 200),
        }
    )


def _phev_fix(out: dict, ui: dict) -> dict:
    """Akku-Einstellungen nur behalten, wenn Plug-in-Hybrid gewählt ist; ein geleertes Feld wird entfernt."""
    for k in (CONF_LEVEL_EL, CONF_CAPACITY_EL):
        out.pop(k, None)
        if ui.get(CONF_PHEV) and ui.get(k) not in ("", None):
            out[k] = ui[k]
    return out


SECTION_FIELDS = {
    "companion": [CONF_CH_ON["companion"], CONF_NOTIFY, CONF_PUSH_DETECT, CONF_PUSH_TIMING, CONF_QUICK_LINK],
    "telegram": [CONF_CH_ON["telegram"], CONF_TG_TOKEN, CONF_TG_CHAT, CONF_DETECT_ON["telegram"], CONF_TIMING_ON["telegram"]],
    "whatsapp": [CONF_CH_ON["whatsapp"], CONF_WA_PHONE, CONF_DETECT_ON["whatsapp"], CONF_TIMING_ON["whatsapp"]],
}


def _timing(d: dict, channel: str):
    return vol.Optional(CONF_TIMING_ON[channel], default=d.get(CONF_TIMING_ON[channel], "auto"))


def s_channel(d: dict, channel: str, hass: HomeAssistant) -> vol.Schema:
    """Ein Kanal = ein eigenes Untermenü mit eigenen Feldern und dem Schalter „Testnachricht senden“."""
    on = vol.Optional(CONF_CH_ON[channel], default=d.get(CONF_CH_ON[channel], True))
    test = vol.Optional("test", default=False)
    toggle = sel.BooleanSelector()
    timing = sel.SelectSelector(sel.SelectSelectorConfig(options=["auto", "start", "end", "none"], translation_key="push_timing", mode=sel.SelectSelectorMode.DROPDOWN))
    if channel == "companion":
        notify = sel.SelectSelector(sel.SelectSelectorConfig(options=notify_options(hass), custom_value=True, mode=sel.SelectSelectorMode.DROPDOWN))
        return vol.Schema({on: toggle, _text(CONF_NOTIFY, d): notify, vol.Optional(CONF_PUSH_DETECT, default=d.get(CONF_PUSH_DETECT, True)): toggle, _timing(d, "companion"): timing, vol.Optional(CONF_QUICK_LINK, default=d.get(CONF_QUICK_LINK, True)): toggle, test: toggle})
    if channel == "telegram":
        return vol.Schema({on: toggle, _text(CONF_TG_TOKEN, d): str, _text(CONF_TG_CHAT, d): str, vol.Optional(CONF_DETECT_ON["telegram"], default=d.get(CONF_DETECT_ON["telegram"], True)): toggle, _timing(d, "telegram"): timing, test: toggle})
    return vol.Schema({on: toggle, _text(CONF_WA_PHONE, d): str, vol.Optional(CONF_DETECT_ON["whatsapp"], default=d.get(CONF_DETECT_ON["whatsapp"], True)): toggle, _timing(d, "whatsapp"): timing, test: toggle})


def _notify_result(hass: HomeAssistant, name: str, text: str) -> None:
    from homeassistant.components import persistent_notification

    persistent_notification.async_create(hass, text, title=f"Drive Energy Doc: Testergebnis ({name})", notification_id="drive_energy_doc_test")


async def run_tests(hass: HomeAssistant, name: str, o: dict, tests: list[str], cfg: dict | None = None) -> str:
    """Testnachrichten mit den eingegebenen (noch nicht gespeicherten) Werten senden; Ergebnis als Markdown."""
    cfg = cfg if cfg is not None else get_settings(hass)
    lines = []
    for ch in tests:
        ok, detail = await chan.send(hass, name, "", o, cfg, ch, chan.test_text(name, ch))
        lines.append(f"{'✅' if ok else '❌'} **{chan.LABELS[ch]}**: " + ("Testnachricht gesendet. Ist sie angekommen?" if ok else detail))
        if ch == "whatsapp" and ok:
            last = whatsapp.hub(hass)["last_in"].get(whatsapp.norm_phone(o.get(CONF_WA_PHONE)))
            when = datetime.fromtimestamp(last).strftime("%d.%m.%Y %H:%M") if last else "noch nie"
            lines.append(f"WhatsApp-Eingang zuletzt empfangen: {when}. Antworte kurz auf die Testnachricht, dann siehst du beim nächsten Test, ob der Webhook ankommt.")
    result = "\n\n".join(lines)
    _notify_result(hass, name, result)
    return result


class _MessagingMixin:
    """Gemeinsamer Ablauf für Einrichtung und Optionen: je Kanal ein eigenes Formular, optional Test, Ergebnis, Speichern."""

    _draft: dict | None = None
    _result: str = ""
    _channel: str = "companion"

    def _msg_base(self) -> dict:
        raise NotImplementedError

    def _cfg(self) -> dict:
        """Globale Einstellungen für Testnachrichten (in der ersten Einrichtung noch nicht gespeichert)."""
        return get_settings(self.hass)

    def _msg_name(self) -> str:
        raise NotImplementedError

    async def _msg_done(self, channel: str, flat: dict):
        raise NotImplementedError

    async def _msg_step(self, user_input, channel: str):
        self._channel = channel
        d = {**self._msg_base(), **(self._draft or {})}
        errors, detail = {}, ""
        if user_input is not None:
            flat = {k: v for k, v in user_input.items() if k != "test"}
            ok, detail = await check_telegram(self.hass, flat.get(CONF_TG_TOKEN)) if channel == "telegram" else (True, "")
            if ok:
                self._draft = flat
                if user_input.get("test"):
                    self._result = await run_tests(self.hass, self._msg_name(), {**self._msg_base(), **flat}, [channel], self._cfg())
                    return await self.async_step_messaging_result()
                return await self._msg_done(channel, flat)
            errors = {"base": "tg_invalid"}
            d = {**d, **flat}
        return self.async_show_form(step_id=f"messaging_{channel}", data_schema=s_channel(d, channel, self.hass), errors=errors, description_placeholders={"detail": detail})

    async def async_step_messaging_companion(self, user_input=None):
        return await self._msg_step(user_input, "companion")

    async def async_step_messaging_telegram(self, user_input=None):
        return await self._msg_step(user_input, "telegram")

    async def async_step_messaging_whatsapp(self, user_input=None):
        return await self._msg_step(user_input, "whatsapp")

    async def async_step_messaging_result(self, user_input=None):
        """Ergebnis der Testnachricht mit Buttons: Speichern, nochmal senden, zurück zum Formular."""
        return self.async_show_menu(step_id="messaging_result", menu_options=["msg_save", "msg_again", "msg_back"], description_placeholders={"result": self._result})

    async def async_step_msg_save(self, user_input=None):
        return await self._msg_done(self._channel, self._draft or {})

    async def async_step_msg_again(self, user_input=None):
        self._result = await run_tests(self.hass, self._msg_name(), {**self._msg_base(), **(self._draft or {})}, [self._channel], self._cfg())
        return await self.async_step_messaging_result()

    async def async_step_msg_back(self, user_input=None):
        return await self._msg_step(None, self._channel)  # Eingaben bleiben stehen


def s_wallbox(d: dict) -> vol.Schema:
    """Eigenes Untermenü „Heim-Wallbox“: getrennt von den Sensoren des Autos, alles optional."""
    fields: dict = {}
    if any(d.get(k) for k in (CONF_WB_ENERGY, CONF_WB_POWER, CONF_WB_PRICE, CONF_WB_SOLAR)):
        # Altbestand: Wallbox-Werte direkt hier. Neu eingerichtet übernimmt das EV Home Charging (Ereignis ev_home_charging_session_finished), die Felder erscheinen dann nicht mehr.
        fields.update({
            _text(CONF_WB_ENERGY, d): _ent(["sensor", "number"]),
            _text(CONF_WB_POWER, d): _ent(["sensor", "number"]),
            _text(CONF_WB_PRICE, d): _ent(["sensor", "input_number", "number"]),
            _text(CONF_WB_SOLAR, d): _ent(["sensor", "number"]),
        })
    fields[_text(CONF_PLUG, d)] = _ent(["binary_sensor", "sensor"])   # Stecker-Sensor des Autos (beschreibt das Fahrzeug)
    return vol.Schema(fields)


def s_thresholds(d: dict) -> vol.Schema:
    electric = d.get(CONF_ENERGY) == "electric"
    return vol.Schema(
        {
            vol.Optional(CONF_MIN_INCREASE, default=d.get(CONF_MIN_INCREASE, DEFAULT_MIN_INCREASE)): _num("%", 1, 50),
            vol.Optional(CONF_SETTLE, default=d.get(CONF_SETTLE, DEFAULT_SETTLE_ELECTRIC if electric else DEFAULT_SETTLE_FUEL)): _num("s", 10, 7200, 1),
            vol.Optional(CONF_MIN_DISTANCE, default=d.get(CONF_MIN_DISTANCE, DEFAULT_MIN_DISTANCE)): _num("m", 20, 5000, 1),
            vol.Optional(CONF_REQUIRE_DISTANCE, default=d.get(CONF_REQUIRE_DISTANCE, not electric)): bool,
            **({vol.Optional(CONF_GRID_CO2, default=d.get(CONF_GRID_CO2, 380)): _num("g/kWh", 0, 1500, 1)} if electric or d.get(CONF_PHEV) else {}),   # nur wo Strom getankt wird
        }
    )


def s_trips(d: dict) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(CONF_TRIPS_ON, default=d.get(CONF_TRIPS_ON, False)): bool,
            vol.Optional(CONF_TRIP_DRIVERS, description={"suggested_value": d.get(CONF_TRIP_DRIVERS)}): str,
            vol.Optional(CONF_TRIP_GAP, default=d.get(CONF_TRIP_GAP, 10)): _num("min", 2, 120, 1),
            vol.Optional(CONF_TRIP_SIGNALS, description={"suggested_value": d.get(CONF_TRIP_SIGNALS)}): str,
            vol.Optional(CONF_TRIP_ASK_DRIVER, default=d.get(CONF_TRIP_ASK_DRIVER, False)): bool,
            vol.Optional(CONF_TRIP_ASK_PURPOSE, default=d.get(CONF_TRIP_ASK_PURPOSE, False)): bool,
            vol.Optional(CONF_TRIP_DEFAULT_PURPOSE, default=d.get(CONF_TRIP_DEFAULT_PURPOSE) or "none"): sel.SelectSelector(sel.SelectSelectorConfig(options=["none", "private", "business"], translation_key="trip_purpose")),
            vol.Optional(CONF_TRIP_NOTIFY["companion"], default=d.get(CONF_TRIP_NOTIFY["companion"], True)): bool,
            vol.Optional(CONF_TRIP_NOTIFY["telegram"], default=d.get(CONF_TRIP_NOTIFY["telegram"], True)): bool,
            vol.Optional(CONF_TRIP_ALERTS, description={"suggested_value": d.get(CONF_TRIP_ALERTS) or []}): sel.EntitySelector(sel.EntitySelectorConfig(domain=["binary_sensor", "sensor"], multiple=True)),
            vol.Optional("trip_test", default=False): bool,   # nur ein Auslöser, wird nicht gespeichert
        }
    )


async def check_telegram(hass: HomeAssistant, token: str | None) -> tuple[bool, str]:
    if not token:
        return True, ""
    try:
        async with async_get_clientsession(hass).get(f"https://api.telegram.org/bot{token}/getMe", timeout=ClientTimeout(total=15)) as r:
            data = await r.json(content_type=None)
        return (True, "") if data.get("ok") else (False, str(data.get("description") or "Token ungültig"))
    except (ClientError, TimeoutError, ValueError) as e:
        return False, str(e) or "Telegram nicht erreichbar"


async def image_md(hass: HomeAssistant, d: dict) -> str:
    """Markdown-Vorschau des Fahrzeugbilds für die Dialoge: hochgeladene Datei (Vorrang) oder gewählte Bild-Entität. Leer, wenn keins da ist.

    Die hochgeladene Datei wird als kleines JPEG direkt eingebettet (data-URI): die Bildansicht verlangt eine Anmeldung, die ein Bild im Dialog nicht mitsenden kann."""
    f = d.get(CONF_IMAGE_FILE)
    if f and re.fullmatch(r"[0-9a-f]{32}\.(jpg|png)", str(f)):
        def _thumb() -> str:
            import base64
            import io
            from pathlib import Path

            from PIL import Image

            im = Image.open(Path(hass.config.path(DOMAIN, "images", f)))
            im.thumbnail((420, 300))
            if im.mode != "RGB":   # Transparenz auf Weiß, damit das JPEG sauber aussieht
                bg = Image.new("RGB", im.size, (255, 255, 255))
                bg.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[-1])
                im = bg
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=80)
            return base64.b64encode(buf.getvalue()).decode()

        try:
            return f"![Fahrzeugbild](data:image/jpeg;base64,{await hass.async_add_executor_job(_thumb)})"
        except Exception:  # noqa: BLE001 - Vorschau ist nur Beiwerk
            return ""
    state = hass.states.get(d.get(CONF_IMAGE)) if d.get(CONF_IMAGE) else None
    pic = state.attributes.get("entity_picture") if state else None
    return f"![Fahrzeugbild]({pic})" if pic else ""


async def store_upload(hass: HomeAssistant, file_id: str) -> str:
    """Hochgeladenes Bild verkleinern und speichern (nur einmal je Upload möglich); Rückgabe: Dateiname."""
    from pathlib import Path

    from homeassistant.components.file_upload import process_uploaded_file

    folder = Path(hass.config.path(DOMAIN, "images"))

    def _store() -> str:
        with process_uploaded_file(hass, file_id) as path:
            return receipt.save_vehicle_image(Path(path).read_bytes(), folder)

    return await hass.async_add_executor_job(_store)


async def drop_image_file(hass: HomeAssistant, name: str | None) -> None:
    from pathlib import Path

    if name and re.fullmatch(r"[0-9a-f]{32}\.(jpg|png)", name):
        await hass.async_add_executor_job(lambda: (Path(hass.config.path(DOMAIN, "images")) / name).unlink(missing_ok=True))


async def preview_image(hass: HomeAssistant, flow, ui: dict) -> dict:
    """Für die Vorschau: ein gewähltes Bild sofort speichern (Dateiname in flow._pv), damit es im Dialog erscheint; ein anderes Bild ersetzt das vorige."""
    fid = ui.get("image_upload")
    pv = getattr(flow, "_pv", None)
    if fid and (not pv or pv[0] != fid):
        if pv:
            await drop_image_file(hass, pv[1])
        flow._pv = (fid, await store_upload(hass, fid))
    pv = getattr(flow, "_pv", None)
    return {**ui, CONF_IMAGE_FILE: pv[1]} if fid and pv else ui


async def process_image(hass: HomeAssistant, user_input: dict, old_file: str | None, stored: str | None = None) -> tuple[dict, bool]:
    """Upload-Feld auswerten: neues Bild speichern (altes löschen) bzw. entfernen. Rückgabe (bereinigte Eingabe, Bild entfernt). ``stored``: für die Vorschau schon gespeichertes Bild."""
    from pathlib import Path

    from homeassistant.components.file_upload import process_uploaded_file

    data = dict(user_input)
    file_id = data.pop("image_upload", None)
    remove = bool(data.pop("image_remove", False))
    folder = Path(hass.config.path(DOMAIN, "images"))

    def _drop(name: str | None) -> None:
        if name and re.fullmatch(r"[0-9a-f]{32}\.(jpg|png)", name):
            (folder / name).unlink(missing_ok=True)

    if file_id:
        def _store() -> str:
            with process_uploaded_file(hass, file_id) as path:
                return receipt.save_vehicle_image(Path(path).read_bytes(), folder)

        data[CONF_IMAGE_FILE] = stored or await hass.async_add_executor_job(_store)
        await hass.async_add_executor_job(_drop, old_file)
        return data, False
    if remove:
        await hass.async_add_executor_job(_drop, old_file)
    return data, remove


def _country_selector() -> sel.SelectSelector:
    # Optionen mit eigenen Namen (keine Übersetzungsschlüssel: Großbuchstaben-Kürzel sind dort nicht erlaubt)
    opts = [{"value": c, "label": PLATE_NAMES.get(c, c)} for c in PLATE_COUNTRIES]
    return sel.SelectSelector(sel.SelectSelectorConfig(options=opts, mode=sel.SelectSelectorMode.DROPDOWN, sort=True))


def _language_selector() -> sel.SelectSelector:
    """Sprache der Bot-Antworten dieses Fahrzeugs (leer = Sprache von Home Assistant); Namen in der jeweiligen Sprache."""
    from . import messages

    opts = [{"value": c, "label": LANG_NAMES.get(c, c)} for c in messages.languages()]
    return sel.SelectSelector(sel.SelectSelectorConfig(options=opts, mode=sel.SelectSelectorMode.DROPDOWN, sort=True))


def plate_md(d: dict, hass_country: str | None) -> str:
    """Markdown-Bild mit dem Kennzeichen, wie es im Panel aussehen wird."""
    from urllib.parse import quote

    cc = str(d.get(CONF_PLATE_COUNTRY) or hass_country or "DE").upper()
    cc = cc if cc in PLATE_CODES else "DE"
    text = d.get(CONF_PLATE) or plate.EXAMPLES.get(cc, "")
    return f"![Kennzeichen](/api/drive_energy_doc/plate.svg?cc={cc}&t={quote(str(text))})"


def needs_key(hass: HomeAssistant, provider: str) -> bool:
    return provider == "tankerkoenig" or (provider == "auto" and (hass.config.country or "").upper() == "DE")


# ---------------------------------------------------------------- Einrichtung
class DriveEnergyDocConfigFlow(_MessagingMixin, ConfigFlow, domain=DOMAIN):  # noqa: F405
    VERSION = 1

    def __init__(self) -> None:
        self._data: dict = {}
        self._pending: dict | None = None   # erste Einrichtung: globale Einstellungen, werden erst mit dem Fahrzeug angelegt
        self._photo = False                 # Assistent: Fahrzeug ohne Sensoren (nur Foto und Beleg)

    def _cfg(self) -> dict:
        return self._pending if self._pending is not None else get_settings(self.hass)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return DriveEnergyDocOptionsFlow()

    def _has_settings(self) -> bool:
        return any(e.data.get(CONF_KIND) == KIND_SETTINGS for e in self._async_current_entries())

    async def _read_seed(self) -> list | None:
        path = Path(self.hass.config.path(DOMAIN, "seed.json"))

        def _load():
            if not path.is_file():
                return None
            data = json.loads(path.read_text(encoding="utf-8"))
            path.unlink()  # enthält Schlüssel: nach dem Lesen löschen
            return data

        return await self.hass.async_add_executor_job(_load)

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        seed = await self._read_seed()
        if seed:  # vorbereitete Einrichtung (Migration): ohne Eingabe anlegen
            settings = next((i for i in seed if i.get(CONF_KIND) == KIND_SETTINGS), None)
            for item in (i for i in seed if i.get(CONF_KIND) == KIND_VEHICLE):
                self.hass.async_create_task(self.hass.config_entries.flow.async_init(DOMAIN, context={"source": "import"}, data=item))
            if settings and not self._has_settings():
                await self.async_set_unique_id("drive_energy_doc_settings")
                return self.async_create_entry(title="Drive Energy Doc Einstellungen", data=settings)
            return self.async_abort(reason="seed_done")
        return await self.async_step_welcome()

    async def async_step_welcome(self, user_input=None) -> ConfigFlowResult:
        """Einrichtungsassistent, erste Frage: kommen die Daten von den Sensoren des Autos oder nur per Foto und Beleg?"""
        return self.async_show_menu(step_id="welcome", menu_options=["mode_sensors", "mode_photo"])

    async def async_step_mode_sensors(self, user_input=None) -> ConfigFlowResult:
        self._photo = False
        return await self._after_mode()

    async def async_step_mode_photo(self, user_input=None) -> ConfigFlowResult:
        self._photo = True
        return await self._after_mode()

    async def _after_mode(self) -> ConfigFlowResult:
        if not self._has_settings():
            return await self.async_step_settings()
        return await self._to_vehicle()

    async def _to_vehicle(self) -> ConfigFlowResult:
        return await (self.async_step_vehicle() if self._photo else self.async_step_device())

    async def async_step_device(self, user_input=None) -> ConfigFlowResult:
        """Optional: das Gerät des Autos (aus dessen Integration) wählen, Sensoren und Antrieb werden dann vorgeschlagen."""
        if user_input is not None:
            dev_id = user_input.get("device_id")
            if dev_id:
                self._vehicle_ui = {**(getattr(self, "_vehicle_ui", None) or {}), **self._suggest_from_device(dev_id)}
            return await self.async_step_vehicle()
        return self.async_show_form(step_id="device", data_schema=vol.Schema({vol.Optional("device_id"): sel.DeviceSelector(sel.DeviceSelectorConfig(multiple=False))}))

    def _suggest_from_device(self, device_id: str) -> dict:
        """Vorschläge fürs Fahrzeugformular aus den Entitäten des Geräts (nur Vorschläge, der Nutzer prüft sie)."""
        from homeassistant.helpers import device_registry as dr

        cands = device_candidates(self.hass, device_id)
        found = discover.detect(cands)
        self._alerts = discover.detect_alerts(cands)   # Meldesensoren für das Fahrtenbuch (werden beim Anlegen übernommen)
        dev = dr.async_get(self.hass).async_get(device_id)
        if dev and (dev.name_by_user or dev.name):
            found[CONF_NAME] = dev.name_by_user or dev.name
        return found

    async def async_step_import(self, data) -> ConfigFlowResult:
        if data.get(CONF_KIND) == KIND_SETTINGS:   # globale Einstellungen aus dem Assistenten (laufen neben dem Fahrzeug)
            await self.async_set_unique_id("drive_energy_doc_settings")
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="Drive Energy Doc Einstellungen", data=data)
        self._async_abort_entries_match({CONF_NAME: data[CONF_NAME]})
        return self.async_create_entry(title=data[CONF_NAME], data=data)

    # --- Globale Einstellungen
    async def async_step_settings(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self._data = {CONF_KIND: KIND_SETTINGS, **_clean(user_input)}
            if needs_key(self.hass, user_input[CONF_PRICE_PROVIDER]):
                return await self.async_step_price_key()
            return await self._after_price()
        ai = default_ai_entity(self.hass)
        hint = (f"✅ KI zum Belegelesen gefunden: `{ai}`" if ai else "⚠️ Keine KI-Aufgabe (ai_task) gefunden: Belege und Fotos werden ohne sie nicht gelesen. Richte z. B. Google Gemini ein (siehe README), Sensoren und Texteingaben gehen auch so.") if str(self.hass.config.language).startswith("de") else (f"✅ AI for reading receipts found: `{ai}`" if ai else "⚠️ No AI task (ai_task) found: receipts and photos are not read without it. Set up e.g. Google Gemini (see README); sensors and text entries work anyway.")
        return self.async_show_form(step_id="settings", data_schema=s_settings({}, self.hass), description_placeholders={"ai_hint": hint})

    async def async_step_price_key(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self._data.update(_clean(user_input))
            return await self._after_price()
        return self.async_show_form(step_id="price_key", data_schema=s_price_key({}))

    async def _after_price(self) -> ConfigFlowResult:
        if "whatsapp" in self._data.get(CONF_CHANNELS, []):
            return await self.async_step_whatsapp()
        return await self._stash_settings()

    async def async_step_whatsapp(self, user_input=None) -> ConfigFlowResult:
        errors, detail = {}, ""
        if user_input is not None:
            ok, detail = await whatsapp.check(self.hass, user_input)
            if ok:
                self._data.update(_clean(user_input))
                return await self._stash_settings()
            errors = {"base": "wa_invalid"}
        return self.async_show_form(step_id="whatsapp", data_schema=self.add_suggested_values_to_schema(s_whatsapp({}), user_input or {}), errors=errors, description_placeholders={"detail": detail})

    async def _stash_settings(self) -> ConfigFlowResult:
        """Globale Einstellungen merken und gleich mit dem ersten Fahrzeug weitermachen; angelegt werden beide am Ende."""
        self._pending = dict(self._data)
        self._data = {}
        return await self._to_vehicle()

    # --- Fahrzeug
    async def async_step_vehicle(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            user_input = flat_basic(user_input)
            self._async_abort_entries_match({CONF_NAME: user_input[CONF_NAME]})
            self._vehicle_ui = user_input
            if user_input.get(CONF_PHEV):
                return await self.async_step_phev()
            return await self.async_step_plate_preview()
        prefill = getattr(self, "_vehicle_ui", None) or {}
        schema = s_basic(prefill, self.hass.config.country, self._photo)   # zurück aus der Vorschau: Eingaben bleiben stehen
        return self.async_show_form(step_id="vehicle", data_schema=schema, description_placeholders={"plate_preview": plate_md(prefill, self.hass.config.country), "image_preview": await image_md(self.hass, await preview_image(self.hass, self, prefill))})

    async def async_step_phev(self, user_input=None) -> ConfigFlowResult:
        """Nur beim Plug-in-Hybrid: Akku-Ladestand und Akkugröße."""
        if user_input is not None:
            self._vehicle_ui = _phev_fix({**self._vehicle_ui}, {**self._vehicle_ui, **user_input})
            return await self.async_step_plate_preview()
        schema = self.add_suggested_values_to_schema(s_phev(self._vehicle_ui), self._vehicle_ui)
        return self.async_show_form(step_id="phev", data_schema=schema)

    async def async_step_plate_preview(self, user_input=None) -> ConfigFlowResult:
        """Das gezeichnete Kennzeichen mit dem gewählten Land zeigen, bevor das Fahrzeug angelegt wird."""
        ui = self._vehicle_ui
        if user_input is not None:
            if not user_input.get("ok"):
                return await self.async_step_vehicle()
            pv = getattr(self, "_pv", None)
            ui, _ = await process_image(self.hass, ui, None, pv[1] if pv and pv[0] == ui.get("image_upload") else None)
            self._data = {CONF_KIND: KIND_VEHICLE, **_clean(_phev_fix(dict(ui), ui))}
            if getattr(self, "_alerts", None):
                self._data[CONF_TRIP_ALERTS] = list(self._alerts)
            return await self._after_vehicle()
        shown = await preview_image(self.hass, self, ui)
        return self.async_show_form(step_id="plate_preview", data_schema=vol.Schema({vol.Required("ok", default=True): bool}), description_placeholders={"plate_preview": plate_md(ui, self.hass.config.country), "image_preview": await image_md(self.hass, shown)})

    async def _after_vehicle(self) -> ConfigFlowResult:
        """Nach dem Fahrzeugformular: Elektro und Hybrid fragen nach dem Stecker-Sensor, dann Nachrichtenkanäle, dann der Prüfbericht."""
        if self._data.get(CONF_ENERGY) == "electric" or self._data.get(CONF_PHEV):
            return await self.async_step_wallbox()
        return await self._after_wallbox()

    async def async_step_wallbox(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            self._data.update(_clean(user_input))
            return await self._after_wallbox()
        return self.async_show_form(step_id="wallbox", data_schema=s_wallbox({}), description_placeholders={"home_charging": self._home_charging_note()})

    def _home_charging_note(self) -> str:
        de = str(self.hass.config.language).startswith("de")
        if self.hass.config_entries.async_entries(homecharge.HOME_DOMAIN):
            return "✅ EV Home Charging ist installiert: Zähler, Leistung und Preis der Wallbox werden von dort übernommen." if de else "✅ EV Home Charging is installed: the wallbox counter, power and price are taken from there."
        return ""

    async def _after_wallbox(self) -> ConfigFlowResult:
        if self._cfg().get(CONF_CHANNELS):
            return await self.async_step_messaging()
        return await self.async_step_summary()

    async def async_step_summary(self, user_input=None) -> ConfigFlowResult:
        """Prüfbericht: was funktioniert, was fehlt. Mit „OK“ wird das Fahrzeug angelegt."""
        if user_input is not None:
            if not user_input.get("ok"):
                return await self.async_step_vehicle()
            if self._pending is not None:   # erste Einrichtung: die globalen Einstellungen laufen als eigener Eintrag mit
                self.hass.async_create_task(self.hass.config_entries.flow.async_init(DOMAIN, context={"source": "import"}, data={CONF_KIND: KIND_SETTINGS, **self._pending}))
                self._pending = None
            return self.async_create_entry(title=self._data[CONF_NAME], data=self._data)
        report = check.build(self.hass, self.hass.config.language, self._data, self._cfg(), home_charging=bool(self.hass.config_entries.async_entries(homecharge.HOME_DOMAIN)), ai_entity=default_ai_entity(self.hass))
        return self.async_show_form(step_id="summary", data_schema=vol.Schema({vol.Required("ok", default=True): bool}), description_placeholders={"report": report})

    def _msg_base(self) -> dict:
        return self._data

    def _msg_name(self) -> str:
        return self._data.get(CONF_NAME, "")

    async def _msg_done(self, channel: str, flat: dict) -> ConfigFlowResult:
        self._data.update(_clean(flat))
        self._draft = None
        self._chs = [c for c in self._chs if c != channel]
        return await self._msg_next()

    async def _msg_next(self) -> ConfigFlowResult:
        """Nächster gewählter Kanal, danach Fahrzeug anlegen."""
        if self._chs:
            return await self._msg_step(None, self._chs[0])
        return await self.async_step_summary()

    async def async_step_messaging(self, user_input=None) -> ConfigFlowResult:
        enabled = self._cfg().get(CONF_CHANNELS) or CHANNELS
        self._chs = [c for c in CHANNELS if c in enabled]
        return await self._msg_next()


# ---------------------------------------------------------------- Optionen
class DriveEnergyDocOptionsFlow(_MessagingMixin, OptionsFlow):
    def _cur(self) -> dict:
        return {**self.config_entry.data, **self.config_entry.options}

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        if self._cur().get(CONF_KIND) == KIND_SETTINGS:
            return self.async_show_menu(step_id="init", menu_options=["whatsapp", "general", "price_key"])
        enabled = get_settings(self.hass).get(CONF_CHANNELS) or CHANNELS
        cur = self._cur()
        home = ["wallbox"] if (cur.get(CONF_ENERGY) == "electric" or cur.get(CONF_PHEV)) else []   # nur für Fahrzeuge, die laden
        return self.async_show_menu(step_id="init", menu_options=["basic", *[f"messaging_{c}" for c in CHANNELS if c in enabled], "thresholds", "trips", "service", "import", *home])

    async def _form(self, step: str, schema: vol.Schema, user_input, check=None) -> ConfigFlowResult:
        errors, detail = {}, ""
        if user_input is not None:
            drop_image = False
            if step == "basic":
                user_input = flat_basic(user_input)
                self._basic_ui = user_input          # erst die Vorschau des Schilds, gespeichert wird danach
                if user_input.get(CONF_PHEV):
                    return await self.async_step_phev()
                return await self.async_step_plate_preview()
            ok, detail = await check(user_input) if check else (True, "")
            if ok:
                out = _merge(dict(self.config_entry.options), user_input, schema)
                if drop_image:
                    out.pop(CONF_IMAGE_FILE, None)
                return self.async_create_entry(data=out)
            errors = {"base": "wa_invalid" if step == "whatsapp" else "tg_invalid"}
            schema = self.add_suggested_values_to_schema(schema, user_input)
        placeholders = {"detail": detail}
        if step == "basic":
            cur = {**self._cur(), **(getattr(self, "_basic_ui", None) or {})}
            placeholders["plate_preview"] = plate_md(cur, self.hass.config.country)
            placeholders["image_preview"] = await image_md(self.hass, await preview_image(self.hass, self, cur) if cur.get("image_upload") else cur)
        return self.async_show_form(step_id=step, data_schema=schema, errors=errors, description_placeholders=placeholders)

    async def async_step_general(self, user_input=None) -> ConfigFlowResult:
        return await self._form("general", s_settings(self._cur(), self.hass), user_input)

    async def async_step_price_key(self, user_input=None) -> ConfigFlowResult:
        return await self._form("price_key", s_price_key(self._cur()), user_input)

    async def async_step_whatsapp(self, user_input=None) -> ConfigFlowResult:
        return await self._form("whatsapp", s_whatsapp(self._cur()), user_input, lambda d: whatsapp.check(self.hass, d))

    async def async_step_basic(self, user_input=None) -> ConfigFlowResult:
        schema = s_basic({**self._cur(), **(getattr(self, "_basic_ui", None) or {})}, self.hass.config.country)   # zurück aus der Vorschau: Eingaben bleiben stehen
        return await self._form("basic", schema, user_input)

    async def async_step_phev(self, user_input=None) -> ConfigFlowResult:
        """Nur beim Plug-in-Hybrid: Akku-Ladestand und Akkugröße."""
        cur = {**self._cur(), **self._basic_ui}
        if user_input is not None:
            self._basic_ui = {**self._basic_ui, **user_input}
            return await self.async_step_plate_preview()
        return self.async_show_form(step_id="phev", data_schema=self.add_suggested_values_to_schema(s_phev(cur), cur))

    async def async_step_plate_preview(self, user_input=None) -> ConfigFlowResult:
        """Das gezeichnete Kennzeichen mit dem gewählten Land zeigen, bevor die Fahrzeugdaten gespeichert werden."""
        ui = self._basic_ui
        if user_input is not None:
            if not user_input.get("ok"):
                return await self.async_step_basic()
            pv = getattr(self, "_pv", None)
            ui, drop_image = await process_image(self.hass, ui, self._cur().get(CONF_IMAGE_FILE), pv[1] if pv and pv[0] == ui.get("image_upload") else None)
            out = _phev_fix(_merge(dict(self.config_entry.options), ui, s_basic_fields(self._cur(), self.hass.config.country)), ui)
            if drop_image:
                out.pop(CONF_IMAGE_FILE, None)
            return self.async_create_entry(data=out)
        shown = await preview_image(self.hass, self, {**self._cur(), **ui})
        return self.async_show_form(step_id="plate_preview", data_schema=vol.Schema({vol.Required("ok", default=True): bool}), description_placeholders={"plate_preview": plate_md({**self._cur(), **ui}, self.hass.config.country), "image_preview": await image_md(self.hass, shown if not ui.get("image_remove") else {**shown, CONF_IMAGE_FILE: None})})

    def _msg_base(self) -> dict:
        return self._cur()

    def _msg_name(self) -> str:
        return self._cur().get(CONF_NAME, "")

    async def _msg_done(self, channel: str, flat: dict) -> ConfigFlowResult:
        keys = set(SECTION_FIELDS[channel])
        out = {k: v for k, v in dict(self.config_entry.options).items() if k not in keys}
        out.update(_clean(flat))
        return self.async_create_entry(data=out)

    async def async_step_wallbox(self, user_input=None) -> ConfigFlowResult:
        return await self._form("wallbox", s_wallbox(self._cur()), user_input)

    async def async_step_service(self, user_input=None) -> ConfigFlowResult:
        """Wartungs-Erinnerung: Intervall und Stand der letzten Wartung (die Werte liegen im Fahrzeug, nicht in den Optionen)."""
        from . import _vehicles   # erst hier: __init__ importiert diese Datei

        v = _vehicles(self.hass).get(self.config_entry.entry_id)
        if v is None:
            return self.async_abort(reason="not_ready")
        mi = v.units["dist"] == "mi"
        f = 1.609344 if mi else 1.0   # Anzeige in Meilen, wenn Home Assistant imperial rechnet
        old = v.data.get("service") or {}
        errors: dict[str, str] = {}
        if user_input is not None:
            now_done = bool(user_input.get("service_now"))
            iv = float(user_input.get("service_interval") or 0) * f
            last = None if now_done else (float(user_input["service_odometer"]) * f if user_input.get("service_odometer") is not None else old.get("odometer"))
            had = bool(old)
            try:
                v.log_service(last, iv)
            except ValueError:
                errors["base"] = "no_odometer"
            else:
                if not had and v.data.get("service"):
                    self.hass.async_create_task(self.hass.config_entries.async_reload(self.config_entry.entry_id))   # der Sensor entsteht erst mit der ersten Erinnerung
                return self.async_create_entry(data=dict(self.config_entry.options))
        schema = vol.Schema({
            vol.Optional("service_interval", default=round(float(old.get("interval") or 0) / f)): _num("mi" if mi else "km", 0, 200000, 1),
            vol.Optional("service_odometer", description={"suggested_value": None if old.get("odometer") is None else round(float(old["odometer"]) / f)}): _num("mi" if mi else "km", 0, 2000000, 1),
            vol.Optional("service_now", default=False): bool,
        })
        return self.async_show_form(step_id="service", data_schema=schema, errors=errors)

    def _alert_suggestion(self) -> list[str]:
        """Meldesensoren aus dem Gerät, zu dem die Sensoren dieses Fahrzeugs gehören (nur wenn noch keine gewählt sind)."""
        dev = self._car_device()
        return discover.detect_alerts(device_candidates(self.hass, dev)) if dev else []

    def _car_device(self) -> str | None:
        from homeassistant.helpers import entity_registry as er

        cur, ereg = self._cur(), er.async_get(self.hass)
        for key in (CONF_ODOMETER, CONF_LEVEL, CONF_TRACKER, CONF_LEVEL_EL):
            ent = ereg.async_get(cur.get(key) or "")
            if ent and ent.device_id:
                return ent.device_id
        return None

    async def async_step_import(self, user_input=None) -> ConfigFlowResult:
        """Sensoren des Autos aus dem Gerät der Fahrzeug-Integration übernehmen: leere Felder füllen (oder alle ersetzen) und die Meldesensoren fürs Fahrtenbuch."""
        de = str(self.hass.config.language).startswith("de")
        if user_input is not None and user_input.get("device_id"):
            cands = device_candidates(self.hass, user_input["device_id"])
            found, alerts = discover.detect(cands), discover.detect_alerts(cands)
            cur, out, lines = self._cur(), dict(self.config_entry.options), []
            over = bool(user_input.get("overwrite"))
            names = {CONF_ODOMETER: "Kilometerstand" if de else "Odometer", CONF_TRACKER: "Position" if de else "Position", CONF_LEVEL: "Füllstand/Ladestand" if de else "Fuel/charge level", CONF_POWER: "Ladeleistung" if de else "Charging power", CONF_CHARGE_TYPE: "Ladeart" if de else "Charge type"}
            if cur.get(CONF_PHEV):
                names[CONF_LEVEL_EL] = "Akku-Ladestand" if de else "Battery level"
            for key, label in names.items():
                if found.get(key) and (over or not cur.get(key)) and found[key] != cur.get(key):
                    out[key] = found[key]
                    lines.append(f"- {label}: `{found[key]}`")
            if alerts and (over or not cur.get(CONF_TRIP_ALERTS)):
                out[CONF_TRIP_ALERTS] = alerts
                lines.append(("- Meldesensoren fürs Fahrtenbuch: " if de else "- Logbook alert sensors: ") + ", ".join(f"`{a}`" for a in alerts))
            self._import_out = out
            result = "\n".join(lines) or ("Nichts Neues gefunden: alle Felder sind schon belegt (zum Ersetzen „Vorhandene ersetzen“ ankreuzen)." if de else "Nothing new found: all fields are already set (tick “Replace existing” to overwrite).")
            return self.async_show_form(step_id="import_result", data_schema=vol.Schema({}), description_placeholders={"result": result})
        dev = self._car_device()
        schema = vol.Schema({vol.Required("device_id", description={"suggested_value": dev}): sel.DeviceSelector(sel.DeviceSelectorConfig(multiple=False)), vol.Optional("overwrite", default=False): bool})
        return self.async_show_form(step_id="import", data_schema=schema)

    async def async_step_import_result(self, user_input=None) -> ConfigFlowResult:
        return self.async_create_entry(data=getattr(self, "_import_out", None) or dict(self.config_entry.options))

    async def async_step_trips(self, user_input=None) -> ConfigFlowResult:
        if user_input is None:
            cur = self._cur()
            if not cur.get(CONF_TRIP_ALERTS):
                cur = {**cur, CONF_TRIP_ALERTS: self._alert_suggestion()}   # Vorschlag; der Nutzer prüft ihn im Formular
            return await self._form("trips", s_trips(cur), None)
        test = bool(user_input.pop("trip_test", False))
        if test:   # Testfahrt mit den neuen Einstellungen: erst nach dem Neuladen des Eintrags
            import asyncio

            from . import _vehicles
            eid = self.config_entry.entry_id
            hass = self.hass

            async def _run() -> None:
                await asyncio.sleep(8)
                if (v := _vehicles(hass).get(eid)) is not None:
                    await v.simulate_trip()

            hass.async_create_task(_run())
        return await self._form("trips", s_trips(self._cur()), user_input)

    async def async_step_thresholds(self, user_input=None) -> ConfigFlowResult:
        return await self._form("thresholds", s_thresholds(self._cur()), user_input)
