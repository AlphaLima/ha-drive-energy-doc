"""Ganze Ladungen durch den echten Fahrzeug-Code (vehicle.py) mit nachgestelltem Home Assistant und eigener Uhr."""

import asyncio
import importlib
import importlib.util
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "drive_energy_doc"


class _Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Stub

    def __getitem__(cls, key):
        return cls

    def __or__(cls, other):
        return cls

    def __ror__(cls, other):
        return cls


class _Stub(metaclass=_Meta):
    def __init__(self, *a, **k):
        pass

    def __call__(self, *a, **k):
        return _Stub()

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Stub()


class _StubModule(types.ModuleType):
    __path__: list = []

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Stub


def _stub_homeassistant():
    names = ["homeassistant", "homeassistant.core", "homeassistant.config_entries", "homeassistant.const", "homeassistant.exceptions",
             "homeassistant.helpers", "homeassistant.helpers.aiohttp_client", "homeassistant.helpers.dispatcher", "homeassistant.helpers.event",
             "homeassistant.helpers.storage", "homeassistant.helpers.entity_registry", "homeassistant.helpers.network", "homeassistant.util",
             "homeassistant.util.dt", "homeassistant.components", "homeassistant.components.http", "homeassistant.components.webhook"]
    names += [n for n in ("aiohttp", "aiohttp.web", "voluptuous") if importlib.util.find_spec(n.partition(".")[0]) is None]   # nicht installiert: ebenfalls Platzhalter
    for n in names:
        sys.modules.setdefault(n, _StubModule(n))
    for n in names:
        parent, _, child = n.rpartition(".")
        if parent:
            setattr(sys.modules[parent], child, sys.modules[n])
    sys.modules["homeassistant.core"].callback = lambda f: f
    sys.modules["homeassistant.helpers.dispatcher"].async_dispatcher_send = lambda *a: None
    dt = sys.modules["homeassistant.util.dt"]
    dt.utc_from_timestamp = lambda ts: datetime.fromtimestamp(ts, timezone.utc)
    dt.as_local = lambda d: d
    dt.utcnow = lambda: datetime.now(timezone.utc)
    dt.now = lambda: datetime.now(timezone.utc)


_stub_homeassistant()
pkg = types.ModuleType("ded_flow")
pkg.__path__ = [str(PKG)]
sys.modules["ded_flow"] = pkg
vehicle = importlib.import_module("ded_flow.vehicle")
const = importlib.import_module("ded_flow.const")


class _Done:
    def __init__(self, value):
        self.value = value

    def __await__(self):
        return self.value
        yield   # pragma: no cover


class _State:
    def __init__(self, state, unit=None):
        self.state, self.attributes = state, ({"unit_of_measurement": unit} if unit else {})


class _Hass:
    def __init__(self, tmp):
        self.values: dict[str, _State] = {}
        self.states = types.SimpleNamespace(get=self.values.get)
        self.data: dict = {}
        self.tasks: list = []
        self.bus = types.SimpleNamespace(async_fire=lambda *a: None)
        self.config = types.SimpleNamespace(path=lambda *p: str(Path(tmp, *p)), media_dirs={}, language="de", currency="EUR", country="DE", units=_Stub())
        self.config_entries = types.SimpleNamespace(async_entries=lambda *a: [])
        self.services = types.SimpleNamespace(async_services=lambda: {}, has_service=lambda *a: False)

    def async_create_task(self, coro):
        self.tasks.append(coro)

    def async_add_executor_job(self, fn, *a):
        return _Done(fn(*a))


@pytest.fixture(autouse=True)
def _no_errors(caplog):
    """Kein Test darf nur über den Notfall-Eintrag bestehen: jede Fehlermeldung im Protokoll ist ein Fehlschlag."""
    yield
    errors = [r.getMessage() for r in caplog.get_records("call") if r.levelname == "ERROR"]
    assert not errors, errors


class Sim:
    """Ein Elektroauto an der eigenen Wallbox. ``run`` lässt die Zeit in 15-Sekunden-Schritten laufen."""

    def __init__(self, tmp, monkeypatch, plug=True, min_increase=3, capacity=77, energy=None):
        self.t = 1_800_000_000.0
        monkeypatch.setattr(vehicle, "time", types.SimpleNamespace(time=lambda: self.t))
        self.hass = _Hass(tmp)
        opts = {const.CONF_NAME: "Explorer", const.CONF_ENERGY: energy or const.ENERGY_ELECTRIC, const.CONF_LEVEL: "sensor.soc", const.CONF_ODOMETER: "sensor.km",
                const.CONF_CAPACITY: capacity, const.CONF_MIN_INCREASE: min_increase, const.CONF_WB_ENERGY: "sensor.wb_kwh",
                const.CONF_WB_POWER: "sensor.wb_w", const.CONF_WB_PRICE: "0.28"}
        if plug:
            opts[const.CONF_PLUG] = "sensor.plug"
        self.kwh, self.w, self.soc, self.plug, self.km = 1000.0, 0.0, 69, "no car", 16648
        self._publish()
        entry = types.SimpleNamespace(data=opts, options={}, entry_id="e1")
        self.v = vehicle.Vehicle(self.hass, entry)
        self.v.store = types.SimpleNamespace(async_delay_save=lambda *a: None)
        self.v.detector.prev_level = self.soc
        self.run(5 * 60)

    def _publish(self):
        new = {"sensor.soc": _State(str(self.soc), "%"), "sensor.km": _State(str(self.km), "km"), "sensor.wb_kwh": _State(f"{self.kwh:.3f}", "kWh"),
               "sensor.wb_w": _State(f"{self.w:.0f}", "W"), "sensor.plug": _State(self.plug)}
        changed = [k for k, s in new.items() if k not in self.hass.values or self.hass.values[k].state != s.state]
        self.hass.values.update(new)
        return changed

    def _drain(self):
        async def go():
            while self.hass.tasks:
                await self.hass.tasks.pop(0)
        asyncio.run(go())

    def run(self, seconds, **values):
        for k, v in values.items():
            setattr(self, k, v)
        for _ in range(int(seconds // 15)):
            self.t += 15
            self.kwh += self.w / 1000 * 15 / 3600
            for entity in (x for x in self._publish() if x != "sensor.km"):   # der Kilometerstand löst im echten Fahrzeug kein Ereignis aus
                self.v._state_changed(types.SimpleNamespace(data={"entity_id": entity}))
            self.v._tick(None)
            self._drain()

    def charge(self, steps_min, power=3400):
        """Laden: je Eintrag in ``steps_min`` vergehen so viele Minuten, dann meldet das Auto 1 % mehr."""
        self.run(60, plug="charging", w=power)
        for minutes in steps_min:
            self.run(minutes * 60)
            self.run(60, soc=self.soc + 1)

    def unplug(self):
        self.run(5 * 60, w=0)
        self.run(60, plug="no car")

    @property
    def entries(self):
        return self.v.data["entries"]


REPORTED = [11, 16, 15, 14, 14]   # Forum 21.12.: 69 → 74 % zwischen 07:11 und 08:26, 3,4 kW


def test_slow_home_charge_is_saved_on_unplug(tmp_path, monkeypatch):
    sim = Sim(tmp_path, monkeypatch)
    start_kwh = sim.kwh
    sim.charge(REPORTED)
    assert sim.v.live() and not sim.v.live().get("provisional"), "die Ladung muss als echte Ladung gelten"
    sim.unplug()
    assert len(sim.entries) == 1
    e = sim.entries[0]
    assert (e["level_from"], e["level_to"]) == (69, 74)
    assert e["quantity_source"] == "wallbox" and abs(e["quantity"] - (sim.kwh - start_kwh)) < 0.1
    assert sim.v.live() is None


def test_saved_right_after_unplugging_shortly_after_last_step(tmp_path, monkeypatch):
    sim = Sim(tmp_path, monkeypatch)
    sim.charge(REPORTED)
    sim.run(60, w=0)
    sim.run(60, plug="no car")   # zwei Minuten nach dem letzten Prozentschritt
    assert len(sim.entries) == 1 and sim.v.live() is None


def test_very_slow_charge_with_default_threshold(tmp_path, monkeypatch):
    sim = Sim(tmp_path, monkeypatch, min_increase=5)
    sim.charge([45] * 6, power=1400)
    sim.unplug()
    assert len(sim.entries) == 1 and sim.entries[0]["level_to"] == 75


def test_without_plug_sensor_saved_when_driving_off(tmp_path, monkeypatch):
    sim = Sim(tmp_path, monkeypatch, plug=False)
    sim.charge(REPORTED)
    sim.run(20 * 60, w=0)
    assert not sim.entries
    sim.run(20 * 60, km=sim.km + 5, soc=sim.soc - 1)
    assert len(sim.entries) == 1 and sim.entries[0]["level_to"] == 74


def test_two_sessions_do_not_share_wallbox_energy(tmp_path, monkeypatch):
    sim = Sim(tmp_path, monkeypatch)
    sim.charge(REPORTED)
    sim.unplug()
    middle = sim.kwh
    sim.run(2 * 60)
    sim.charge(REPORTED)
    sim.unplug()
    assert len(sim.entries) == 2
    assert abs(sim.entries[1]["quantity"] - (sim.kwh - middle)) < 0.1


def test_tiny_charge_below_threshold_is_dropped(tmp_path, monkeypatch):
    sim = Sim(tmp_path, monkeypatch)
    sim.charge([14])
    sim.unplug()
    sim.run(4 * 3600)
    assert not sim.entries and sim.v.detector.pending is None


def test_fuel_stop_without_price_source_is_saved(tmp_path, monkeypatch):
    """Kein Preisanbieter, aber Kilometerstand-Sensor: der Abschluss darf nicht abstürzen."""
    sim = Sim(tmp_path, monkeypatch, energy="petrol")
    sim.run(60, soc=sim.soc + 20)
    sim.run(10 * 60)
    done = sim.v.detector.finish_now()
    sim.hass.tasks.append(sim.v._finish(done))
    sim._drain()
    assert len(sim.entries) == 1 and sim.entries[0]["odometer"] == 16648 and sim.entries[0]["unit_price"] is None


def test_flickering_plug_sensor_does_not_split_one_charge(tmp_path, monkeypatch):
    """Öffentliche Säule: der Stecker-Sensor meldet mitten in der Ladung kurz „abgesteckt“ (Issue 7): trotzdem ein Eintrag."""
    sim = Sim(tmp_path, monkeypatch)
    sim.run(60, plug="charging", w=3400)
    sim.run(5 * 60)
    sim.run(60, soc=sim.soc + 3)
    sim.run(3 * 60)
    sim.run(15, plug="no car")        # Flackern
    sim.run(60, plug="charging")
    assert len(sim.entries) == 1      # die erste Teilladung ist abgeschlossen
    sim.run(5 * 60)
    sim.run(60, soc=sim.soc + 3)
    sim.unplug()
    assert len(sim.entries) == 1, sim.entries
    e = sim.entries[0]
    assert (e["level_from"], e["level_to"]) == (69, 75)


def test_real_unplug_keeps_two_charges_apart(tmp_path, monkeypatch):
    sim = Sim(tmp_path, monkeypatch)
    sim.charge([6, 6, 6])
    sim.unplug()
    sim.run(3 * 60)
    sim.charge([6, 6, 6])
    sim.unplug()
    assert len(sim.entries) == 2
