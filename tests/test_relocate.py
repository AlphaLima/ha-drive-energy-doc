"""Position nach Änderung von Tankstelle oder Anschrift im Bearbeiten-Dialog."""
import asyncio

from test_vehicle_flow import Sim, _no_errors, const, vehicle  # noqa: F401  (Fixture)

FALLBACK = (50.0, 8.0)
ARAL = (51.31, 9.49)


def _entry(v, eid, ts, pos, station=None, address=None, created=None):
    e = {"id": eid, "ts": ts, "ts_start": ts, "lat": pos[0] if pos else None, "lon": pos[1] if pos else None, "station": station, "address": address, "station_id": "alt", "photos": []}
    if created:
        e["created"] = created
    v.data["entries"].append(e)
    return e


def _sim(tmp_path, monkeypatch, found=ARAL):
    asked = []

    async def locate(_hass, address):
        asked.append(address)
        return found

    monkeypatch.setattr(vehicle.receipt, "locate_address", locate)
    return Sim(tmp_path, monkeypatch).v, asked


def _edit(v, eid, **fields):
    assert asyncio.run(v.edit_entry(eid, fields))
    return v.get_entry(eid)


def test_new_address_moves_the_fallback_point(tmp_path, monkeypatch):
    v, asked = _sim(tmp_path, monkeypatch)
    _entry(v, "a", 1000, FALLBACK, created=900_000)
    e = _edit(v, "a", station="Aral", address="Hauptstr. 1, Musterstadt")
    assert (e["lat"], e["lon"]) == ARAL and asked == ["Hauptstr. 1, Musterstadt"] and e["station_id"] is None


def test_position_of_an_earlier_entry_is_reused(tmp_path, monkeypatch):
    v, asked = _sim(tmp_path, monkeypatch, found=(1.0, 1.0))
    _entry(v, "old", 1000, ARAL, "Aral", "Hauptstr. 1, Musterstadt")
    _entry(v, "a", 2000, FALLBACK, created=900_000)
    e = _edit(v, "a", station="Aral", address="hauptstr. 1,  Musterstadt")
    assert (e["lat"], e["lon"]) == ARAL and not asked


def test_fallback_points_are_not_copied(tmp_path, monkeypatch):
    v, asked = _sim(tmp_path, monkeypatch)
    _entry(v, "old", 1000, FALLBACK, "Aral", "Hauptstr. 1, Musterstadt", created=900_000)
    _entry(v, "a", 2000, FALLBACK, created=900_000)
    e = _edit(v, "a", station="Aral", address="Hauptstr. 1, Musterstadt")
    assert (e["lat"], e["lon"]) == ARAL and asked


def test_real_gps_nearby_is_kept(tmp_path, monkeypatch):
    v, _ = _sim(tmp_path, monkeypatch)
    near = (ARAL[0] + 0.001, ARAL[1])
    _entry(v, "a", 1000, near)
    e = _edit(v, "a", address="Hauptstr. 1, Musterstadt")
    assert (e["lat"], e["lon"]) == near and "pos_source" not in e


def test_name_only_does_not_move_a_real_position(tmp_path, monkeypatch):
    v, asked = _sim(tmp_path, monkeypatch)
    _entry(v, "old", 1000, ARAL, "Aral", "Hauptstr. 1, Musterstadt")
    _entry(v, "a", 2000, (49.0, 9.0))
    e = _edit(v, "a", station="Aral")
    assert (e["lat"], e["lon"]) == (49.0, 9.0) and not asked


def test_name_only_takes_unambiguous_known_station(tmp_path, monkeypatch):
    v, _ = _sim(tmp_path, monkeypatch)
    _entry(v, "old", 1000, ARAL, "Aral", "Hauptstr. 1, Musterstadt")
    _entry(v, "a", 2000, FALLBACK, created=900_000)
    assert (_edit(v, "a", station="aral")["lat"]) == ARAL[0]
    _entry(v, "other", 1500, (52.5, 13.4), "Aral", "Ring 2, Berlin")
    _entry(v, "b", 3000, FALLBACK, created=900_000)
    assert (_edit(v, "b", station="Aral")["lat"]) == FALLBACK[0], "zwei Filialen gleichen Namens: nicht raten"


def test_picked_coordinates_win_and_note_edit_changes_nothing(tmp_path, monkeypatch):
    v, asked = _sim(tmp_path, monkeypatch)
    _entry(v, "a", 1000, FALLBACK, created=900_000)
    e = _edit(v, "a", station="Jet", address="Weg 3, Beispieldorf", lat=51.4, lon=9.6, station_id="tk1")
    assert (e["lat"], e["lon"], e["station_id"]) == (51.4, 9.6, "tk1") and not asked
    e = _edit(v, "a", note="x", station="Jet", address="Weg 3, Beispieldorf")
    assert e["station_id"] == "tk1" and not asked
