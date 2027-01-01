"""Einzelfahrten: Erkennung, Fahrer, Tasten."""
import importlib

from test_vehicle_flow import _no_errors, const  # noqa: F401  (Stubs laden)

trips = importlib.import_module("ded_flow.trips")
HOME, WORK = (51.30, 6.20), (51.45, 6.60)   # rund 30 km Luftlinie


def drive(tr, t0, steps, odo0=1000.0, gap=60):
    """Fahrt mit Messwerten alle ``gap`` Sekunden; gibt (beendete Fahrt, Zeit danach) zurück."""
    out, t = None, t0
    for i, (lat, lon, odo) in enumerate(steps):
        out = tr.feed(t, odo, (lat, lon)) or out
        t += gap
    return out, t


def test_trip_with_odometer_and_position():
    tr = trips.TripTracker(gap_s=600)
    t = 1_800_000_000.0
    for _ in range(5):
        assert tr.feed(t, 1000.0, HOME) is None
        t += 60
    legs = [(HOME[0] + (WORK[0] - HOME[0]) * i / 10, HOME[1] + (WORK[1] - HOME[1]) * i / 10, 1000 + 3 * i) for i in range(1, 11)]
    for lat, lon, odo in legs:
        assert tr.feed(t, odo, (lat, lon)) is None
        t += 60
    done = None
    for _ in range(12):   # parken: nach 10 Minuten ohne Bewegung ist die Fahrt zu Ende
        done = tr.feed(t, 1030.0, WORK) or done
        t += 60
    assert done and done["km"] == 30.0 and done["source"] == "odometer" and not done["approx"]
    assert done["start_odo"] == 1000.0 and done["end_odo"] == 1030.0
    assert trips.haversine_m(*done["start_pos"], *HOME) < 1 and trips.haversine_m(*done["end_pos"], *WORK) < 1
    assert done["end_ts"] - done["start_ts"] == 9 * 60   # erster bis letzter Bewegungswert


def test_gps_only_distance_and_short_trips_are_dropped():
    tr = trips.TripTracker(gap_s=300, min_km=0.3)
    t = 1_800_000_000.0
    tr.feed(t, None, HOME)
    done = None
    pts = [(HOME[0] + 0.01 * i, HOME[1]) for i in range(1, 6)]   # etwa 5,5 km
    for p in pts:
        t += 60
        tr.feed(t, None, p)
    for _ in range(7):
        t += 60
        done = tr.feed(t, None, pts[-1]) or done
    assert done and done["source"] == "gps" and 5.3 < done["km"] < 5.8
    # 200 m Umparken: unter 0,3 km, keine Fahrt
    t += 60
    tr.feed(t, None, (pts[-1][0] + 0.002, pts[-1][1]))
    for _ in range(7):
        t += 60
        assert tr.feed(t, None, (pts[-1][0] + 0.002, pts[-1][1])) is None


def test_gps_jitter_is_not_a_trip():
    tr = trips.TripTracker()
    t = 1_800_000_000.0
    for i in range(60):
        assert tr.feed(t + i * 60, 5000.0, (HOME[0] + 0.0003 * (i % 2), HOME[1])) is None   # etwa 30 m Rauschen
    assert tr.trip is None


def test_slow_odometer_marks_trip_as_approximate():
    tr = trips.TripTracker(gap_s=600)
    tr.feed(1_800_000_000.0, 1000.0, None)
    tr.feed(1_800_000_000.0 + 3 * 3600, 1042.0, None)   # nur ein späterer Stand: Fahrt war irgendwann dazwischen
    done = None
    t = 1_800_000_000.0 + 3 * 3600
    for _ in range(12):
        t += 60
        done = tr.feed(t, 1042.0, None) or done
    assert done and done["km"] == 42.0 and done["approx"] is True


def test_odometer_glitches_are_ignored():
    tr = trips.TripTracker()
    t = 1_800_000_000.0
    tr.feed(t, 10000.0, None)
    tr.feed(t + 60, 99999.0, None)     # Sprung um 90000 km
    tr.feed(t + 120, 9000.0, None)     # Rückgang
    assert tr.trip is None


def test_phone_fallback_ignores_walking():
    tr = trips.TripTracker(gap_s=300, min_speed_kmh=15)
    t = 1_800_000_000.0
    tr.feed(t, None, HOME)
    for i in range(1, 30):   # 200 m pro Minute = 12 km/h: zu Fuß oder Rad
        tr.feed(t + i * 60, None, (HOME[0] + 0.0018 * i, HOME[1]))
    assert tr.trip is None
    t2 = t + 3600
    tr.feed(t2, None, HOME)
    for i in range(1, 8):    # 800 m pro Minute = 48 km/h
        tr.feed(t2 + i * 60, None, (HOME[0] + 0.0072 * i, HOME[1]))
    assert tr.trip is not None


def test_dump_restore_continues_the_trip():
    a = trips.TripTracker(gap_s=600)
    t = 1_800_000_000.0
    a.feed(t, 1000.0, HOME)
    a.feed(t + 60, 1005.0, (HOME[0] + 0.05, HOME[1]))
    import json
    b = trips.TripTracker(gap_s=600)
    b.restore(json.loads(json.dumps(a.dump())))
    done = None
    for i in range(12):
        done = b.feed(t + 120 + i * 60, 1005.0, (HOME[0] + 0.05, HOME[1])) or done
    assert done and done["km"] == 5.0


def test_drivers_and_buttons():
    d = trips.parse_drivers("Anna=device_tracker.u_handy, Ben\nanna, ,Cora = person.cora")
    assert [x["name"] for x in d] == ["Anna", "Ben", "Cora"] and d[0]["tracker"] == "device_tracker.u_handy" and d[2]["tracker"] == "person.cora"
    b = trips.driver_buttons(d, "abc123")
    assert b[1] == {"id": "ded_drv|abc123|1", "title": "Ben"} and max(len(x["id"]) for x in b) < 64
    assert trips.parse_button("ded_drv|abc123|1") == ("abc123", 1) and trips.parse_button("x|y") is None and trips.parse_button(None) is None


# ---------------------------------------------------------------- im Fahrzeug
def test_vehicle_records_trip_and_asks_for_driver(tmp_path, monkeypatch):
    from test_vehicle_flow import Sim, const, vehicle
    sim = Sim(tmp_path, monkeypatch)
    sim.v.o.update({const.CONF_TRIPS_ON: True, const.CONF_TRIP_DRIVERS: "Anna, Ben", const.CONF_TRIP_GAP: 10, const.CONF_TRIP_ASK_DRIVER: True, const.CONF_TRIP_ASK_PURPOSE: True})
    sim.v._trip_init()
    sent = []

    async def fake_send(hass, name, key, o, cfg, channel, text, quick=False, buttons=None):
        sent.append((channel, text, buttons))
        return True, ""

    async def fake_addr(hass, lat, lon):
        return None

    monkeypatch.setattr(vehicle.chan, "send", fake_send)
    monkeypatch.setattr(vehicle.receipt, "address_at", fake_addr)
    monkeypatch.setattr(vehicle.Vehicle, "channels", lambda self: ["companion"])
    sim.run(60)
    for km in range(16650, 16700, 5):   # 50 km
        sim.run(60, km=km)
    sim.run(15 * 60)
    sim._drain()
    trips_ = sim.v.data["trips"]
    assert len(trips_) == 1 and 45 <= trips_[0]["km"] <= 55 and trips_[0]["driver"] is None
    assert sent and sent[0][2][0]["title"] == "Anna" and sent[0][2][1]["title"] == "Ben"
    # Taste „Ben“ antippen
    import asyncio
    reply = asyncio.run(sim.v.trip_action(sent[0][2][1]["id"]))
    assert "Ben" in reply and sim.v.data["trips"][0]["driver"] == "Ben"
    sim._drain()   # nach dem Fahrer kommt die zweite Frage: privat oder dienstlich
    pur = sent[-1][2]
    assert [b["title"] for b in pur] == ["Privat", "Dienstlich"] and "Privat oder dienstlich" in sent[-1][1]
    assert "Dienstlich" in asyncio.run(sim.v.trip_action(pur[1]["id"])) and sim.v.data["trips"][0]["purpose"] == "business"
    assert asyncio.run(sim.v.trip_action("ded_pur|unbekannt|private")) is None
    assert asyncio.run(sim.v.trip_action("ded_drv|unbekannt|0")) is None
    csv_text = sim.v.trips_csv()
    assert "Ben" in csv_text and "Dienstlich" in csv_text and csv_text.count("\n") == 2
    assert sim.v.set_trip_driver(trips_[0]["id"], "") ["driver"] is None
    assert sim.v.delete_trip(trips_[0]["id"]) and sim.v.data["trips"] == []


def test_single_driver_is_set_without_asking(tmp_path, monkeypatch):
    from test_vehicle_flow import Sim, const, vehicle
    sim = Sim(tmp_path, monkeypatch)
    sim.v.o.update({const.CONF_TRIPS_ON: True, const.CONF_TRIP_DRIVERS: "Anna", const.CONF_TRIP_GAP: 5, const.CONF_TRIP_ASK_PURPOSE: True})
    sim.v._trip_init()
    sent = []

    async def fake_send(*a, **k):
        sent.append(a)
        return True, ""

    async def fake_addr(hass, lat, lon):
        return None

    monkeypatch.setattr(vehicle.chan, "send", fake_send)
    monkeypatch.setattr(vehicle.receipt, "address_at", fake_addr)
    monkeypatch.setattr(vehicle.Vehicle, "channels", lambda self: ["companion"])
    sim.run(60)
    for km in range(16650, 16670, 5):
        sim.run(60, km=km)
    sim.run(10 * 60)
    sim._drain()
    assert sim.v.data["trips"][0]["driver"] == "Anna"
    assert len(sent) == 1 and [b["id"].split("|")[0] for b in sent[0][8]] == ["ded_pur", "ded_pur"]   # nur die Frage privat/dienstlich, keine Fahrer-Frage
    assert sim.v.set_trip_purpose(sim.v.data["trips"][0]["id"], "private")["purpose"] == "private" and sim.v.set_trip_purpose("x", "private") is None


def test_format_address():
    receipt = importlib.import_module("ded_flow.receipt")
    assert receipt.format_address({"road": "Hauptstraße", "house_number": "12", "postcode": "12345", "town": "Musterstadt"}) == "Hauptstraße 12, 12345 Musterstadt"
    assert receipt.format_address({"amenity": "Parkplatz", "village": "Beispieldorf"}) == "Parkplatz, Beispieldorf"
    assert receipt.format_address({}) is None


def test_csv_has_destination_gps_and_address(tmp_path, monkeypatch):
    from test_vehicle_flow import Sim
    sim = Sim(tmp_path, monkeypatch)
    sim.v.data["trips"] = [{"id": "t1", "ts_start": 1_800_000_000, "ts_end": 1_800_002_000, "km": 12.3, "start_odo": 100.0, "end_odo": 112.3, "driver": "Anna", "purpose": "private",
                            "start_addr": "Hauptstraße 1, 12345 Musterstadt", "end_addr": "Bahnhofstraße 2, 54321 Beispieldorf", "start_lat": 51.3, "start_lon": 6.2, "end_lat": 51.4123456, "end_lon": 6.5}]
    rows = sim.v.trips_csv().splitlines()
    head, row = rows[0].split(";"), rows[1].split(";")
    i = head.index("ziel_gps")
    assert row[i] == "51.412346, 6.500000" and row[i - 1] == "Bahnhofstraße 2, 54321 Beispieldorf" and "start_gps" not in head and "Hauptstraße 1, 12345 Musterstadt" in row


def test_manual_trip(tmp_path, monkeypatch):
    from test_vehicle_flow import Sim
    sim = Sim(tmp_path, monkeypatch)
    t = sim.v.add_trip(1_800_000_000, 1_800_002_000, 25.04, start_odo=1000, start_addr="Musterweg 1, 12345 Musterstadt", end_addr="Beispielplatz 2, 54321 Beispieldorf", end_pos=(51.4, 6.5), driver="Anna", purpose="business")
    assert t["km"] == 25.0 and t["end_odo"] == 1025.0 and t["purpose"] == "business" and sim.v.trip_list()[0]["id"] == t["id"]
    import pytest
    with pytest.raises(ValueError):
        sim.v.add_trip(1_800_002_000, 1_800_000_000, 5)
    with pytest.raises(ValueError):
        sim.v.add_trip(1_800_000_000, 1_800_002_000, 0)
    assert sim.v.add_trip(1_800_000_000, 1_800_002_000, 3, purpose="unsinn")["purpose"] is None


def _drive(sim):
    sim.run(60)
    for km in range(16650, 16670, 5):
        sim.run(60, km=km)
    sim.run(10 * 60)
    sim._drain()


def test_no_trip_questions_by_default_and_default_purpose(tmp_path, monkeypatch):
    from test_vehicle_flow import Sim, const, vehicle
    sim = Sim(tmp_path, monkeypatch)
    sim.v.o.update({const.CONF_TRIPS_ON: True, const.CONF_TRIP_DRIVERS: "Anna, Ben", const.CONF_TRIP_GAP: 5, const.CONF_TRIP_DEFAULT_PURPOSE: "business"})
    sim.v._trip_init()
    sent = []

    async def fake_send(*a, **k):
        sent.append(a)
        return True, ""

    async def fake_addr(hass, lat, lon):
        return None

    monkeypatch.setattr(vehicle.chan, "send", fake_send)
    monkeypatch.setattr(vehicle.receipt, "address_at", fake_addr)
    monkeypatch.setattr(vehicle.Vehicle, "channels", lambda self: ["companion", "telegram"])
    _drive(sim)
    assert sim.v.data["trips"][0]["purpose"] == "business"
    assert not [s for s in sent if s[-1] is not None and s[-1] != False]   # keine Fragen mit Tasten


def test_trip_questions_follow_channel_switch_and_test_trip(tmp_path, monkeypatch):
    import asyncio
    from test_vehicle_flow import Sim, const, vehicle
    sim = Sim(tmp_path, monkeypatch)
    sim.v.o.update({const.CONF_TRIPS_ON: True, const.CONF_TRIP_DRIVERS: "Anna, Ben", const.CONF_TRIP_ASK_DRIVER: True, const.CONF_TRIP_ASK_PURPOSE: True, const.CONF_TRIP_NOTIFY["companion"]: False})
    sim.v._trip_init()
    sent = []

    async def fake_send(hass, name, key, o, cfg, channel, text, quick=False, buttons=None):
        sent.append((channel, buttons))
        return True, ""

    monkeypatch.setattr(vehicle.chan, "send", fake_send)
    monkeypatch.setattr(vehicle.Vehicle, "channels", lambda self: ["companion", "telegram"])
    t = asyncio.run(sim.v.simulate_trip())
    assert t["source"] == "test" and sent and all(ch == "telegram" for ch, _ in sent)
    assert any(b and b[0]["id"].startswith("ded_drv|") for _, b in sent)


def test_sensor_alert_and_service_due_become_log_rows(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    from test_vehicle_flow import Sim, const, vehicle
    sim = Sim(tmp_path, monkeypatch)
    sim.v.o.update({const.CONF_TRIPS_ON: True, const.CONF_TRIP_ALERTS: ["binary_sensor.motor_warnung"]})
    ev = lambda old, new: NS(data={"entity_id": "binary_sensor.motor_warnung", "old_state": NS(state=old, attributes={}), "new_state": NS(state=new, attributes={"friendly_name": "Motorwarnung"})})   # noqa: E731
    sim.v._alert_changed(ev("unavailable", "on"))   # Neustart: nichts
    sim.v._alert_changed(ev("off", "off"))
    assert not sim.v.data.get("trips")
    sim.v._alert_changed(ev("off", "on"))
    sim.v._alert_changed(ev("off", "on"))   # Doppelmeldung binnen einer Stunde: ignoriert
    t = sim.v.data["trips"]
    assert len(t) == 1 and t[0]["event"] == "Motorwarnung: on" and t[0]["km"] == 0
    assert "⚠ Motorwarnung: on" in sim.v.trips_csv()
    sim.v.data["service"] = {"odometer": 0.0, "interval": 1.0, "ts": 0}
    monkeypatch.setattr(vehicle.Vehicle, "current_km", lambda self: 50.0)
    sim.v._service_alert()
    sim.v._service_alert()
    assert [x["event"] for x in sim.v.data["trips"]].count("Inspektion fällig") == 1


def test_detect_alert_sensors_and_open_window_after_trip(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("discover_t", pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "drive_energy_doc" / "discover.py")
    discover = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(discover)
    from test_vehicle_flow import Sim, const, vehicle
    c = lambda eid, dom, **k: {"entity_id": eid, "domain": dom, "unit": k.get("unit"), "device_class": k.get("dc"), "state_class": k.get("sc"), "translation_key": None, "original_name": k.get("name") or eid.split(".", 1)[1], "name": None, "enabled": True}   # noqa: E731
    found = discover.detect_alerts([
        c("binary_sensor.car_tire_pressure_warning", "binary_sensor"), c("binary_sensor.car_window_front", "binary_sensor", dc="window"), c("sensor.car_oil_level_state", "sensor"),
        c("sensor.car_inspection_in", "sensor", unit="km"), c("binary_sensor.car_door_lock", "binary_sensor"), c("sensor.car_mileage", "sensor", unit="km", sc="total_increasing"),
        c("binary_sensor.car_charging", "binary_sensor", dc="battery_charging"), c("binary_sensor.car_check_engine", "binary_sensor", dc="problem")])
    assert found == ["binary_sensor.car_tire_pressure_warning", "binary_sensor.car_window_front", "sensor.car_oil_level_state", "binary_sensor.car_check_engine"]
    sim = Sim(tmp_path, monkeypatch)
    assert not vehicle.Vehicle._is_problem("sensor.car_oil", "1.8")   # Zahlenwerte: kein Problem
    assert vehicle.Vehicle._is_problem("sensor.car_warning_lights", "2") and not vehicle.Vehicle._is_problem("sensor.car_warning_lights", "0")
    assert vehicle.Vehicle._is_problem("sensor.car_oil", "low") and not vehicle.Vehicle._is_problem("sensor.car_oil", "ok") and not vehicle.Vehicle._is_problem("sensor.car_err", "no_error")
    assert vehicle.Vehicle._is_opening("sensor.car_window_state_front", NS(attributes={})) and not vehicle.Vehicle._is_opening("sensor.car_oil", NS(attributes={}))
    sim.v.o.update({const.CONF_TRIPS_ON: True, const.CONF_TRIP_ALERTS: ["binary_sensor.car_window_front"]})
    st = NS(state="on", attributes={"device_class": "window", "friendly_name": "Fenster vorne"})
    monkeypatch.setattr(sim.hass.states, "get", lambda eid: st, raising=False)
    sim.v._alert_changed(NS(data={"entity_id": "binary_sensor.car_window_front", "old_state": NS(state="off", attributes={}), "new_state": st}))
    assert not sim.v.data.get("trips")   # Fenster öffnen allein zählt nicht
    sim.v._open_check()
    assert sim.v.data["trips"][0]["event"] == "Fenster vorne: offen nach der Fahrt"


def test_infer_driver_by_phone_distance():
    T = trips
    drv = [{"name": "Anna", "tracker": "device_tracker.u"}, {"name": "Ben", "tracker": ""}]
    near = {"Anna": [(t, 40.0) for t in range(0, 300, 15)]}
    far = {"Anna": [(t, 100.0 + t * 20) for t in range(0, 300, 15)]}   # Auto fährt weg, Handy bleibt stehen
    assert T.infer_driver(drv, near, 0, 300) == "Anna"            # Handy durchgehend beim Auto
    assert T.infer_driver(drv, far, 0, 300) == "Ben"              # Anna sicher nicht im Auto, nur Ben übrig
    assert T.infer_driver(drv, {}, 0, 300) is None                  # keine Handydaten
    assert T.infer_driver(drv, {"Anna": near["Anna"][:2]}, 0, 300) is None   # zu wenige Messwerte
    both = [{"name": "Anna", "tracker": "a"}, {"name": "Ben", "tracker": "b"}]
    assert T.infer_driver(both, {"Anna": near["Anna"], "Ben": near["Anna"]}, 0, 300) is None   # beide beim Auto: unklar
    assert T.infer_driver(both, {"Anna": far["Anna"], "Ben": near["Anna"]}, 0, 300) == "Ben"
    mixed = {"Anna": [(t, 100.0 if t < 60 else 900.0) for t in range(0, 300, 15)]}
    assert T.infer_driver(drv, mixed, 0, 300) == "Ben"


def test_vehicle_sets_driver_by_exclusion(tmp_path, monkeypatch):
    from test_vehicle_flow import Sim, const, vehicle
    sim = Sim(tmp_path, monkeypatch)
    sim.v.o.update({const.CONF_TRIPS_ON: True, const.CONF_TRIP_DRIVERS: "Anna=device_tracker.u, Ben", const.CONF_TRIP_GAP: 5})
    sim.v._trip_init()
    n = {"i": 0}

    def car_pos(self):
        n["i"] += 1
        return (51.0 + 0.002 * min(n["i"], 12), 6.0)   # das Auto fährt los und bleibt dann stehen

    async def fake_addr(hass, lat, lon):
        return None

    monkeypatch.setattr(vehicle.Vehicle, "_read_pos", car_pos)
    monkeypatch.setattr(vehicle.Vehicle, "_tracker_pos", lambda self, e: (51.0, 6.0) if e == "device_tracker.u" else None)   # Annas Handy bleibt zu Hause
    monkeypatch.setattr(vehicle.receipt, "address_at", fake_addr)
    monkeypatch.setattr(vehicle.Vehicle, "channels", lambda self: [])
    sim.run(60)
    for km in range(16650, 16700, 5):
        sim.run(60, km=km)
    sim.run(10 * 60)
    sim._drain()
    t = sim.v.data["trips"][0]
    assert t["driver"] == "Ben" and t.get("driver_guess") is True


def test_vehicle_excludes_driver_whose_phone_is_home_while_car_is_away(tmp_path, monkeypatch):
    from test_vehicle_flow import Sim, const, vehicle
    sim = Sim(tmp_path, monkeypatch)
    sim.v.o.update({const.CONF_TRIPS_ON: True, const.CONF_TRIP_DRIVERS: "Anna=device_tracker.u_router, Ben", const.CONF_TRIP_GAP: 5})
    sim.v._trip_init()

    async def fake_addr(hass, lat, lon):
        return None

    monkeypatch.setattr(vehicle.Vehicle, "_tracker_pos", lambda self, e: None)   # kein GPS
    monkeypatch.setattr(vehicle.Vehicle, "_car_away", lambda self: True)
    monkeypatch.setattr(vehicle.Vehicle, "_phone_home", lambda self, e: e == "device_tracker.u_router")
    monkeypatch.setattr(vehicle.receipt, "address_at", fake_addr)
    monkeypatch.setattr(vehicle.Vehicle, "channels", lambda self: [])
    sim.run(60)
    for km in range(16650, 16700, 5):
        sim.run(60, km=km)
    sim.run(10 * 60)
    sim._drain()
    t = sim.v.data["trips"][0]
    assert t["driver"] == "Ben" and t.get("driver_guess") is True


def test_infer_driver_by_leaving_at_same_time():
    drv = [{"name": "Anna", "tracker": "a"}, {"name": "Ben", "tracker": "b"}]
    assert trips.infer_driver(drv, {}, 0, 300, departed=["Ben"]) == "Ben"
    assert trips.infer_driver(drv, {}, 0, 300, departed=["Ben", "Anna"]) is None
    far = {"Ben": [(t, 100.0 + t * 20) for t in range(0, 300, 15)]}
    assert trips.infer_driver(drv, far, 0, 300, departed=["Ben"]) == "Anna"   # Abstand sagt: Ben nicht im Auto


def test_vehicle_driver_from_simultaneous_departure(tmp_path, monkeypatch):
    from test_vehicle_flow import Sim, const, vehicle
    sim = Sim(tmp_path, monkeypatch)
    sim.v.o.update({const.CONF_TRIPS_ON: True, const.CONF_TRIP_DRIVERS: "Anna=device_tracker.u, Ben=device_tracker.m", const.CONF_TRIP_GAP: 5})
    sim.v._trip_init()

    async def fake_addr(hass, lat, lon):
        return None

    monkeypatch.setattr(vehicle.Vehicle, "_tracker_pos", lambda self, e: None)
    monkeypatch.setattr(vehicle.Vehicle, "_car_away", lambda self: False)
    monkeypatch.setattr(vehicle.Vehicle, "_left_at", lambda self, e: vehicle.time.time() - 120 if e == "device_tracker.m" else None)   # Bens Handy ist vor 2 Minuten weg, Annas zu Hause
    monkeypatch.setattr(vehicle.receipt, "address_at", fake_addr)
    monkeypatch.setattr(vehicle.Vehicle, "channels", lambda self: [])
    sim.run(60)
    for km in range(16650, 16700, 5):
        sim.run(60, km=km)
    sim.run(10 * 60)
    sim._drain()
    t = sim.v.data["trips"][0]
    assert t["driver"] == "Ben" and t.get("driver_guess") is True


def test_problems_line_for_panel_header(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    from test_vehicle_flow import Sim, const, vehicle
    sim = Sim(tmp_path, monkeypatch)
    sts = {
        "binary_sensor.car_windows": NS(state="on", attributes={"friendly_name": "Audi Windows", "device_class": "window"}),
        "binary_sensor.car_hood": NS(state="off", attributes={"friendly_name": "Audi Hood", "device_class": "door"}),
        "sensor.car_warning_lights": NS(state="2", attributes={"friendly_name": "Audi Warning lights"}),
        "binary_sensor.car_tire": NS(state="on", attributes={"friendly_name": "Audi Tire pressure"}),
        "sensor.car_oil": NS(state="ok", attributes={"friendly_name": "Audi Oil"}),
    }
    sim.v.o.update({const.CONF_TRIP_ALERTS: list(sts)})
    monkeypatch.setattr(sim.hass.states, "get", lambda eid: sts.get(eid), raising=False)
    p = sim.v.problems()
    assert [(x["k"], x["t"]) for x in p] == [("warn", "Warning lights: 2"), ("warn", "Tire pressure")], p   # offene Fenster stehen nicht im Kopf
    sim.v.data["service"] = {"odometer": 0.0, "interval": 1.0, "ts": 0}
    monkeypatch.setattr(vehicle.Vehicle, "current_km", lambda self: 50.0)
    assert sim.v.problems()[-1] == {"k": "info", "t": "Inspektion fällig"}
    sts["sensor.car_service_oil"] = NS(state="PENDING", attributes={"friendly_name": "Audi Service oil"})
    sim.v.o.update({const.CONF_TRIP_ALERTS: list(sts)})
    assert not any("oil" in x["t"].lower() for x in sim.v.problems())   # „steht an“ ist noch keine Meldung
    sts["sensor.car_service_oil"] = NS(state="OVERDUE", attributes={"friendly_name": "Audi Service oil"})
    assert {"k": "info", "t": "Service oil: überfällig"} in sim.v.problems()   # fälliger Service freundlich und als Info
    sts["sensor.car_fault_memory"] = NS(state="32", attributes={"friendly_name": "Audi Fault memory"})
    sim.v.o.update({const.CONF_TRIP_ALERTS: list(sts)})
    assert not any("memory" in x["t"].lower() for x in sim.v.problems())   # Fehlerspeicher-Zähler ist technisch


def test_infer_driver_from_in_car_signals():
    drv = [{"name": "Anna", "tracker": ""}, {"name": "Ben", "tracker": ""}]
    assert trips.infer_driver(drv, {}, 0, 300, signals={"Anna": "this"}) == "Anna"
    assert trips.infer_driver(drv, {}, 0, 300, signals={"Anna": "other"}) == "Ben"    # sitzt in einem anderen Auto
    assert trips.infer_driver(drv, {}, 0, 300, signals={"Anna": "car"}) == "Anna"     # Fokus „Fahren“: irgendein Auto
    assert trips.infer_driver(drv, {}, 0, 300, signals={"Anna": "car", "Ben": "this"}) == "Ben"
    far = {"Anna": [(t, 100.0 + t * 20) for t in range(0, 300, 15)]}
    assert trips.infer_driver(drv, far, 0, 300, signals={"Anna": "car"}) == "Ben"     # Fokus an, aber Handy blieb weit weg: Abstand gewinnt


def test_vehicle_matches_car_names_from_signal(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS
    from test_vehicle_flow import Sim, vehicle
    sim = Sim(tmp_path, monkeypatch)
    sim.v.name, sim.v.plate = "Audi Q4 e-tron", "XX AB 123"
    other = NS(name="BMW X1", plate="XX CD 456")
    sim.hass.data.setdefault(vehicle.DOMAIN, {})["vehicles"] = {"a": sim.v, "b": other}
    assert sim.v._car_named("Audi") == "this" and sim.v._car_named("audi q4") == "this"
    assert sim.v._car_named("BMW") == "other" and sim.v._car_named("XX CD 456") == "other"
    assert sim.v._car_named("Persönlich") is None and sim.v._car_named("") is None
    sim.v._sig = {"Anna": ["this", "this", "this", "other"], "Ben": ["car", "this"]}
    assert sim.v._signal_summary() == {"Anna": "this"}   # Ben: 50 % → keine klare Aussage


def test_late_receipt_does_not_take_current_car_position(tmp_path, monkeypatch):
    import asyncio
    from test_vehicle_flow import Sim, vehicle
    sim = Sim(tmp_path, monkeypatch)
    calls = []

    async def fake_locate(hass, address):
        calls.append(address)
        return (51.9, 6.9)

    monkeypatch.setattr(vehicle.receipt, "locate_address", fake_locate)
    known = {"id": "k", "ts": 1.0, "created": 1.0, "lat": 51.5, "lon": 6.0, "address": "Teststr. 1, 12345 Musterstadt"}
    sim.v.data["entries"] = [known]
    e = sim.v._new_manual_entry()
    e["lat"], e["lon"] = 51.7, 6.3   # das Auto steht inzwischen auf der Arbeit
    sim.v._retime(e, e["created"] - 45 * 60)   # Beleg über 40 Minuten später geschickt
    assert e["lat"] is None
    e["address"] = "Teststr. 1, 12345 Musterstadt"
    asyncio.run(sim.v._locate_entry(e))
    assert (e["lat"], e["lon"]) == (51.5, 6.0) and e["pos_source"] == "station" and not calls   # aus dem früheren Eintrag derselben Tankstelle
    e2 = sim.v._new_manual_entry()
    sim.v._retime(e2, e2["created"] - 60)   # kurz danach: Position des Autos bleibt
    assert e2["lat"] == (sim.v._pos[0] if sim.v._pos else None)
    e3 = {**e, "id": "z", "lat": None, "lon": None, "pos_source": None, "address": "Andere Str. 9, 54321 Beispielort"}
    asyncio.run(sim.v._locate_entry(e3))
    assert (e3["lat"], e3["lon"]) == (51.9, 6.9) and calls == ["Andere Str. 9, 54321 Beispielort"]


def test_charge_continues_only_when_it_is_the_same_charge():
    charge = importlib.import_module("ded_flow.charge")
    a = {"id": "a", "ts": 1000.0, "ts_start": 400.0, "level_from": 20.0, "level_to": 30.0, "odometer": 100.0, "quantity": 7.7, "total": 2.16}
    b = {"id": "b", "ts": 1900.0, "ts_start": 1300.0, "level_from": 30.0, "level_to": 40.0, "odometer": 100.0, "quantity": 7.7, "total": 2.16}
    assert charge.continues(a, b, 20.0)                       # Säule meldet alle paar Minuten, Auto stand still
    assert charge.continues(a, {**b, "odometer": None, "lat": None}, None)
    assert not charge.continues(a, {**b, "ts_start": a["ts"] + 3 * 3600})   # lange Pause: neue Ladung
    assert not charge.continues(a, {**b, "level_from": 55.0})               # Ladestand dazwischen gefallen: gefahren oder entladen
    assert not charge.continues(a, {**b, "odometer": 140.0})                # gefahren
    assert not charge.continues(a, b, 2500.0)                              # anderer Ort
    assert not charge.continues({**a, "kind": "extra"}, b)
    m = charge.merge(a, b)
    assert m["level_from"] == 20.0 and m["level_to"] == 40.0 and m["quantity"] == 15.4 and m["total"] == 4.32
