"""Einrichtungsassistent: Ablauf der Schritte (mit Platzhaltern für Home Assistant)."""
import asyncio
import importlib
import types

import sys

from test_vehicle_flow import _no_errors, _StubModule, const  # noqa: F401  (Stubs laden)

for _n in ("homeassistant.data_entry_flow", "homeassistant.helpers.selector", "homeassistant.helpers.device_registry"):
    sys.modules.setdefault(_n, _StubModule(_n))
sys.modules["homeassistant.data_entry_flow"].section = lambda schema, opts=None: ("section", schema, opts)
_vol = sys.modules["voluptuous"]
if isinstance(_vol, _StubModule):   # voluptuous nicht installiert: kleiner Ersatz, der die Schlüssel und Felder behält
    class _Key(str):
        def __new__(cls, key, **kw):
            o = str.__new__(cls, key)
            o.kw = kw
            return o
    _vol.Schema = lambda d: types.SimpleNamespace(schema=d)
    _vol.Optional = lambda key, **kw: _Key(key, **kw)
    _vol.Required = lambda key, **kw: _Key(key, **kw)
    _vol.All = lambda *a, **k: None
    _vol.In = lambda *a, **k: None



class _ConfigFlow:
    def __init_subclass__(cls, **kw):
        pass


sys.modules["homeassistant.config_entries"].ConfigFlow = _ConfigFlow
sys.modules["homeassistant.config_entries"].OptionsFlow = type("OptionsFlow", (), {})
cf = importlib.import_module("ded_flow.config_flow")


class _Reg:
    def async_get_entity_id(self, *a):
        return None


class _Hass:
    def __init__(self, settings=False, home_charging=False):
        self.created, self.entries = [], []
        self.config = types.SimpleNamespace(country="DE", language="de", units=None)
        self.states = types.SimpleNamespace(get=lambda eid: None)
        self._settings, self._hc = settings, home_charging
        self.flows = []
        self.services = types.SimpleNamespace(async_services=lambda: {})
        self.config_entries = types.SimpleNamespace(
            async_entries=lambda domain=None: ([types.SimpleNamespace(entry_id="h", data={}, options={})] if domain == "ev_home_charging" and home_charging else []),
            flow=types.SimpleNamespace(async_init=self._init),
        )

    def async_create_task(self, coro):
        self.created.append(coro)
        return coro

    async def _init(self, domain, context=None, data=None):
        self.flows.append((context, data))

    async def async_add_executor_job(self, fn, *a):
        return fn(*a)


def _flow(hass, has_settings=False, photo=False):
    f = cf.DriveEnergyDocConfigFlow()
    f.hass = hass
    f._async_current_entries = lambda: ([types.SimpleNamespace(data={cf.CONF_KIND: cf.KIND_SETTINGS})] if has_settings else [])
    f.async_show_menu = lambda **kw: {"type": "menu", **kw}
    f.async_show_form = lambda **kw: {"type": "form", **kw}
    f.async_create_entry = lambda **kw: {"type": "create_entry", **kw}
    f.async_abort = lambda **kw: {"type": "abort", **kw}
    f._abort_if_unique_id_configured = lambda: None

    async def _uid(uid):
        f.uid = uid

    f.async_set_unique_id = _uid

    async def _seed():
        return None

    f._read_seed = _seed
    return f


def run(coro):
    return asyncio.run(coro)


def test_first_run_goes_straight_from_settings_to_the_vehicle(monkeypatch):
    monkeypatch.setattr(cf, "default_ai_entity", lambda hass: None)
    h = _Hass()
    f = _flow(h)
    r = run(f.async_step_user())
    assert r["step_id"] == "welcome" and r["menu_options"] == ["mode_sensors", "mode_photo"]
    r = run(f.async_step_mode_sensors())
    assert r["step_id"] == "settings" and "Keine KI-Aufgabe" in r["description_placeholders"]["ai_hint"]
    r = run(f.async_step_settings({"channels": ["companion"], "price_provider": "none"}))
    assert r["step_id"] == "device"                       # kein zweiter „Integration hinzufügen“-Durchlauf nötig
    assert f._pending == {cf.CONF_KIND: cf.KIND_SETTINGS, "channels": ["companion"], "price_provider": "none"} and not h.flows


def test_photo_mode_skips_the_device_step_and_collapses_sensors(monkeypatch):
    monkeypatch.setattr(cf, "default_ai_entity", lambda hass: "ai_task.gemini")
    f = _flow(_Hass(settings=True), has_settings=True)
    r = run(f.async_step_welcome())
    r = run(f.async_step_mode_photo())
    assert r["step_id"] == "vehicle" and f._photo


def test_whole_run_creates_vehicle_and_settings(monkeypatch):
    monkeypatch.setattr(cf, "default_ai_entity", lambda hass: None)
    h = _Hass(home_charging=True)
    f = _flow(h)
    run(f.async_step_mode_sensors())
    run(f.async_step_settings({"channels": ["companion"], "price_provider": "none"}))
    f._vehicle_ui = {cf.CONF_NAME: "Audi", cf.CONF_ENERGY: "electric"}
    f._data = {cf.CONF_KIND: cf.KIND_VEHICLE, cf.CONF_NAME: "Audi", cf.CONF_ENERGY: "electric", cf.CONF_CAPACITY: 55}
    r = run(f._after_vehicle())
    assert r["step_id"] == "wallbox" and "EV Home Charging ist installiert" in r["description_placeholders"]["home_charging"]
    r = run(f.async_step_wallbox({}))
    assert r["step_id"] == "messaging_companion"           # Kanal aus den (noch nicht gespeicherten) Einstellungen
    r = run(f._msg_done("companion", {}))
    assert r["step_id"] == "summary" and "Audi" in r["description_placeholders"]["report"]
    r = run(f.async_step_summary({"ok": False}))
    assert r["step_id"] == "vehicle"                       # zurück zum Formular
    r = run(f.async_step_summary({"ok": True}))
    assert r["type"] == "create_entry" and r["title"] == "Audi" and f._pending is None
    for c in h.created:
        run(c)
    (ctx, data), = h.flows
    assert ctx == {"source": "import"} and data[cf.CONF_KIND] == cf.KIND_SETTINGS and data["channels"] == ["companion"]


def test_import_of_settings_creates_the_settings_entry():
    f = _flow(_Hass())
    r = run(f.async_step_import({cf.CONF_KIND: cf.KIND_SETTINGS, "channels": []}))
    assert r["type"] == "create_entry" and f.uid == "drive_energy_doc_settings"


def test_fuel_car_has_no_wallbox_step(monkeypatch):
    monkeypatch.setattr(cf, "default_ai_entity", lambda hass: None)
    f = _flow(_Hass(settings=True), has_settings=True)
    f._data = {cf.CONF_KIND: cf.KIND_VEHICLE, cf.CONF_NAME: "BMW", cf.CONF_ENERGY: "diesel", cf.CONF_CAPACITY: 50}
    f._pending = None
    r = run(f._after_vehicle())
    assert r["step_id"] in ("summary", "messaging_companion")
