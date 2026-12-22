"""CO₂-Sensoren, Wartungs-Erinnerung, Diagnose-Schwärzung und Sensor-Erkennung (neu in 0.1.92)."""
import importlib
import importlib.util
import pathlib
import sys

from test_vehicle_flow import Sim, _no_errors, const, vehicle  # noqa: F401  (Fixture)

base = pathlib.Path(__file__).parent.parent / "custom_components" / "drive_energy_doc"
spec = importlib.util.spec_from_file_location("discover", base / "discover.py")
discover = importlib.util.module_from_spec(spec)
sys.modules["discover"] = discover
spec.loader.exec_module(discover)
stats = importlib.import_module("ded_flow.stats")
diag = importlib.import_module("ded_flow.diagnostics")

NOW = 1_800_000_000.0


def _e(ts, km, q, **kw):
    return {"ts": ts, "odometer": km, "quantity": q, **kw}


# ---------------------------------------------------------------- CO₂
def test_co2_fuel_and_electric():
    es = [_e(NOW - 300 * 86400, 1000, 50), _e(NOW - 200 * 86400, 2000, 40), _e(NOW - 100 * 86400, 3000, 60)]
    assert stats.co2_12m(es, NOW - 365 * 86400, "diesel", 380, False) == round(150 * 2.65, 1)
    # km-Spanne 2000, ohne die erste Betankung: (40 + 60) l
    assert stats.co2_per_km(es, NOW - 365 * 86400, "diesel", 380, False) == round(100 * 2.65 * 1000 / 2000, 1)
    el = [_e(NOW - 100, 1000, 50, energy="electric"), _e(NOW - 50, 1300, 20, energy="electric", solar_pct=50)]
    assert stats.co2_12m(el, NOW - 365 * 86400, "diesel", 400, False) == round(50 * 0.4 + 20 * 0.4 * 0.5, 1)   # Solarstrom zählt 0
    assert stats.co2_12m([], 0, "diesel", 380, False) is None


def test_co2_ignores_accessories_and_old_entries():
    es = [_e(NOW - 10, 1000, 5, kind="extra", item="AdBlue"), _e(NOW - 400 * 86400, 100, 50)]
    assert stats.co2_12m(es, NOW - 365 * 86400, "e5", 380, False) is None


def test_ev_without_energy_key_counts_as_electric():
    assert stats.entry_co2(_e(1, 1, 10), "e5", 380, True) == 3.8


# ---------------------------------------------------------------- Wartungs-Erinnerung
def test_service_reminder_counts_down(tmp_path, monkeypatch):
    s = Sim(tmp_path, monkeypatch)
    v = s.v
    assert v.service_status() is None
    st = v.log_service(None, 15000)   # aktueller Stand = Kilometerstand-Sensor
    assert st["last_odometer"] == 16648 and st["due_at"] == 31648 and st["left"] == 15000
    s.run(60, km=17000)
    assert v.service_status()["left"] == 14648
    v.log_service(10000, None)   # Intervall bleibt
    assert v.service_status()["due_at"] == 25000
    s.run(60, km=26000)
    assert v.service_status()["left"] == -1000   # überfällig
    v.log_service(None, 0)   # 0 schaltet aus
    assert v.service_status() is None


def test_service_without_any_odometer_is_refused(tmp_path, monkeypatch):
    s = Sim(tmp_path, monkeypatch)
    s.v.o.pop(const.CONF_ODOMETER)
    try:
        s.v.log_service(None, 1000)
        raise AssertionError("no_odometer erwartet")
    except ValueError as err:
        assert str(err) == "no_odometer"


def test_co2_in_summary(tmp_path, monkeypatch):
    s = Sim(tmp_path, monkeypatch)
    s.v.o[const.CONF_GRID_CO2] = 100
    now = vehicle.time.time()
    s.v.data["entries"] += [{"id": "1", "ts": now - 50, "odometer": 1000, "quantity": 50, "energy": "electric"}, {"id": "2", "ts": now - 10, "odometer": 1500, "quantity": 100, "energy": "electric"}]
    sm = s.v.summary()
    assert sm["co2_12m"] == 15.0 and sm["co2_km_12m"] == 20.0   # 150 kWh * 0,1; 100 kWh * 100 g / 500 km


# ---------------------------------------------------------------- Diagnose
def test_diagnostics_redacts_personal_data():
    out = diag.redact({"license_plate": "M-AB 123", "telegram_token": "123:abc", "telegram_chat_id": "42", "tankerkoenig_key": "k", "lat": 1.0, "address": "Hauptstr. 1", "station": "Aral", "name": "Auto", "capacity": 50, "level_entity": "sensor.soc", "empty": "", "nested": [{"wa_phone": "+491"}]})
    assert out["license_plate"] == out["telegram_token"] == out["telegram_chat_id"] == out["tankerkoenig_key"] == out["lat"] == out["address"] == out["station"] == diag.REDACTED
    assert out["nested"][0]["wa_phone"] == diag.REDACTED
    assert out["name"] == "Auto" and out["capacity"] == 50 and out["level_entity"] == "sensor.soc" and out["empty"] == ""


# ---------------------------------------------------------------- Sensor-Erkennung
def _c(eid, name=None, unit=None, domain=None, **kw):
    return {"entity_id": eid, "domain": domain or eid.split(".")[0], "unit": unit, "original_name": name, "enabled": True, **kw}


def test_detect_fuel_car():
    d = discover.detect([_c("sensor.a4_mileage", "Mileage", "km"), _c("sensor.a4_tank_level", "Tank level", "%"), _c("sensor.a4_range", "Range", "km"), _c("sensor.a4_trip_distance", "Trip distance", "km"), _c("device_tracker.a4", "Position")])
    assert d == {"odometer_entity": "sensor.a4_mileage", "level_entity": "sensor.a4_tank_level", "tracker_entity": "device_tracker.a4", "energy": "diesel"}


def test_detect_electric_car():
    d = discover.detect([_c("sensor.id3_odometer", "Odometer", "km"), _c("sensor.id3_battery_level", "Battery level", "%"), _c("sensor.id3_charging_power", "Charging power", "kW"), _c("sensor.id3_battery_temperature", "Battery temperature", "°C"), _c("sensor.id3_charging_type", "Charging type")])
    assert d["energy"] == "electric" and d["level_entity"] == "sensor.id3_battery_level" and d["power_entity"] == "sensor.id3_charging_power" and d["charge_type_entity"] == "sensor.id3_charging_type" and "phev" not in d


def test_detect_plug_in_hybrid():
    d = discover.detect([_c("sensor.x_mileage", "Mileage", "km"), _c("sensor.x_fuel_level", "Fuel level", "%"), _c("sensor.x_state_of_charge", "State of charge", "%"), _c("sensor.x_electric_range", "Electric range", "km")])
    assert d["phev"] is True and d["level_entity"] == "sensor.x_fuel_level" and d["level_entity_electric"] == "sensor.x_state_of_charge"


def test_detect_ignores_misleading_names_and_prefers_enabled():
    cands = [_c("sensor.timo_car_battery_voltage", "Battery voltage", "V"), _c("sensor.timo_car_soc", "Soc", "%", enabled=False), _c("sensor.timo_car_battery_level", "Battery level", "%")]
    assert discover.detect(cands)["level_entity"] == "sensor.timo_car_battery_level"
    assert discover.detect([_c("sensor.timo_x", "Foo", "%")]) == {}   # nichts Erkennbares: nichts vorschlagen
    assert discover.detect([_c("sensor.car_a", None, "km", device_class="distance", state_class="total_increasing")])["odometer_entity"] == "sensor.car_a"


# ---------------------------------------------------------------- Einrichtungsassistent
check = importlib.import_module("ded_flow.check")


class _St:
    def __init__(self, state, unit=None, **attrs):
        self.state, self.attributes = state, {"unit_of_measurement": unit, **attrs}


class _Cfg:
    country, language = "DE", "de"


class _H:
    def __init__(self, states):
        self._s, self.config = states, _Cfg()

    @property
    def states(self):
        return self

    def get(self, eid):
        return self._s.get(eid)


def test_report_marks_problems():
    h = _H({"sensor.soc": _St("55", "%"), "sensor.km": _St("unavailable"), "sensor.fuel": _St("40", "km"), "device_tracker.car": _St("home", None)})
    v = {"name": "Auto", "energy": "diesel", "capacity": 50, "level_entity": "sensor.fuel", "odometer_entity": "sensor.km", "tracker_entity": "device_tracker.car", "power_entity": "sensor.gone"}
    r = check.build(h, "de", v, {"channels": ["telegram", "companion"], "price_provider": "auto"})
    assert "⚠️ **Füllstand** `sensor.fuel`" in r and "Einheit „km“" in r          # Reichweite statt Prozent
    assert "⚠️ **Kilometerstand** `sensor.km`" in r and "unavailable" in r
    assert "⚠️ **Position** `device_tracker.car`" in r and "Koordinaten" in r
    assert "existiert nicht" in r and "Telegram: Bot-Token oder Chat-ID fehlt" in r
    assert "keine KI-Aufgabe" in r and "Preisportal „tankerkoenig“" not in r      # DE ohne Schlüssel: kein Preisportal


def test_report_all_good_english():
    h = _H({"sensor.soc": _St("55", "%"), "sensor.km": _St("1200", "km"), "device_tracker.car": _St("home", None, latitude=1.0, longitude=2.0)})
    v = {"name": "Car", "energy": "electric", "capacity": 55, "level_entity": "sensor.soc", "odometer_entity": "sensor.km", "tracker_entity": "device_tracker.car"}
    r = check.build(h, "en", v, {"channels": [], "ai_task_entity": "ai_task.gemini", "electric_price": "0.30"}, home_charging=True)
    assert "⚠️" not in r and "EV Home Charging found" in r and "ai_task.gemini" in r and "no channel chosen" in r and "0.30" in r


def test_report_without_sensors_explains_photo_mode():
    r = check.build(_H({}), "de", {"name": "Firmenwagen", "energy": "e10", "capacity": 60}, {"channels": ["companion"]}, ai_entity="ai_task.x")
    assert "Ohne Füllstand-Sensor" in r and "Ohne Kilometerstand-Sensor" in r and "ai_task.x" in r and "⚠️" not in r
