"""Heimladung aus EV Home Charging: python tests/test_homecharge.py"""
import importlib.util
import pathlib
import sys

base = pathlib.Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("homecharge", base / "custom_components" / "drive_energy_doc" / "homecharge.py")
hc = importlib.util.module_from_spec(spec)
sys.modules["homecharge"] = hc
spec.loader.exec_module(hc)

EV = {"id": "1000", "start": 1000.0, "end": 5000.0, "energy_kwh": 20.0, "cost_eur": 5.0, "avg_price_eur_kwh": 0.25,
      "sun_share": 0.4, "sun_share_incl_battery": 0.7, "max_power_w": 7400, "charging_s": 3600, "vehicle": "Audi Q4"}


def test_valid():
    assert hc.valid(EV)
    assert not hc.valid({**EV, "energy_kwh": 0.0})
    assert not hc.valid({"id": "1"})


def test_choose():
    names = {"a": "Audi Q4", "b": "BMW iX1"}
    assert hc.choose(names, "audi q4") == "a"
    assert hc.choose(names, "Tesla") is None
    assert hc.choose(names, "") is None
    assert hc.choose({"a": "Audi"}, "") == "a"


def test_fields():
    f = hc.fields(EV)
    assert f["quantity"] == 20.0 and f["quantity_source"] == "wallbox" and f["total"] == 5.0 and f["unit_price"] == 0.25
    assert f["solar_pct"] == 70 and f["peak_kw"] == 7.4 and f["avg_kw"] == 20.0
    assert f["ext_ids"] == ["1000"] and f["ts"] == 5000.0 and f["ts_start"] == 1000.0


def test_fields_price_from_cost():
    f = hc.fields({**EV, "avg_price_eur_kwh": None})
    assert f["unit_price"] == 0.25 and f["total"] == 5.0


def test_apply_new_and_dup():
    entries = []
    assert hc.apply(entries, EV) == (None, "new")
    booked = {"id": "x", "ts": 5000.0, "ts_start": 1000.0, "ext_ids": ["1000"], "ext_source": hc.SOURCE}
    assert hc.apply([booked], EV) == (booked, "dup")


def test_apply_merges_detected_charge():
    det = {"id": "d", "ts": 4800.0, "ts_start": 1200.0, "quantity_source": "berechnet", "quantity": 15.0, "level_from": 30, "level_to": 60}
    e, how = hc.apply([det], EV)
    assert how == "merged" and e is det
    assert e["quantity"] == 20.0 and e["quantity_source"] == "wallbox" and e["level_to"] == 60 and e["ts"] == 4800.0 and e["ext_ids"] == ["1000"]


def test_apply_keeps_wallbox_or_receipt_values():
    det = {"id": "d", "ts": 4800.0, "ts_start": 1200.0, "quantity_source": "wallbox", "quantity": 6.9}
    e, how = hc.apply([det], EV)
    assert how == "kept" and e["quantity"] == 6.9 and e["ext_ids"] == ["1000"]
    rec = {"id": "r", "ts": 4800.0, "ts_start": 1200.0, "quantity_source": "beleg", "quantity": 19.0, "receipt": True}
    assert hc.apply([rec], EV)[1] == "kept" and rec["quantity"] == 19.0


def test_apply_split_session_added():
    entries = []
    e1 = {**hc.fields(EV), "id": "n"}
    entries.append(e1)
    ev2 = {**EV, "id": "2000", "start": 5200.0, "end": 6000.0, "energy_kwh": 5.0, "cost_eur": 2.0, "avg_price_eur_kwh": 0.4, "sun_share_incl_battery": 0.0}
    e, how = hc.apply(entries, ev2)
    assert how == "added" and e is e1 and e["quantity"] == 25.0 and e["total"] == 7.0 and e["unit_price"] == 0.28
    assert e["solar_pct"] == 56 and e["ts"] == 6000.0 and e["ext_ids"] == ["1000", "2000"]
    assert hc.apply(entries, ev2)[1] == "dup"


def test_apply_split_into_kept_entry():
    det = {"id": "d", "ts": 8000.0, "ts_start": 900.0, "quantity_source": "wallbox", "quantity": 25.0}
    assert hc.apply([det], EV)[1] == "kept"
    ev2 = {**EV, "id": "2000", "start": 5200.0, "end": 6000.0}
    e, how = hc.apply([det], ev2)
    assert how == "kept" and e["quantity"] == 25.0 and e["ext_ids"] == ["1000", "2000"]


def test_apply_phev_ignores_fuel_and_manual():
    fuel = {"id": "f", "ts": 4800.0, "ts_start": 1200.0}
    assert hc.apply([fuel], EV, phev=True) == (None, "new")
    manual = {"id": "m", "ts": 4800.0, "ts_start": 1200.0, "quantity_source": "manuell"}
    assert hc.apply([manual], EV) == (None, "new")


def test_find_external():
    booked = {"id": "x", "ts": 5000.0, "ts_start": 1000.0, "ext_source": hc.SOURCE}
    assert hc.find_external([booked], 1200, 4800) is booked
    assert hc.find_external([booked], 90000, 91000) is None


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v()
    print("ok")


def test_odometer_adopt_and_keep():
    e = {"odometer": None, "odometer_source": None}
    assert hc.adopt_odometer(e, 42809) and e["odometer"] == 42809.0 and e["odometer_source"] == "sensor"
    assert not hc.adopt_odometer(e, 50000) and e["odometer"] == 42809.0   # vorhandener Stand bleibt
    assert not hc.adopt_odometer({"odometer": None}, None)


def test_detector_odometer_survives_booking():
    det = {"id": "d", "ts": 4900.0, "ts_start": 1000.0, "odometer": 42809.0, "odometer_source": "sensor", "quantity_source": "berechnet",
           "quantity": 10.0, "kind": None, "energy": "electric", "photos": [], "receipt": False}
    e, how = hc.apply([det], EV)
    assert how in ("merged", "kept") and e["odometer"] == 42809.0 and e["odometer_source"] == "sensor"
