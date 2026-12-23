"""Einzelfahrten erkennen (reine Funktionen und Klassen ohne Home-Assistant-Abhängigkeit, daher testbar).

Eine Fahrt beginnt, sobald sich der Kilometerstand erhöht oder die Position des Autos sich weiter als ``move_m`` bewegt,
und endet, wenn sich ``gap_s`` Sekunden lang nichts mehr bewegt hat. Die Strecke kommt aus dem Kilometerstand, fehlt er, aus der
Summe der Positionssprünge (Luftlinie). Fehlen die Sensoren des Autos, kann ersatzweise das Handy des Fahrers gefüttert werden
(``min_speed_kmh``: Gehen und Radfahren zählen dann nicht als Autofahrt).
"""

from __future__ import annotations

from typing import Any

from .detector import haversine_m

MAX_JUMP_KM = 2000.0   # größerer Sprung des Kilometerstands = Messfehler


def _dist(a, b) -> float | None:
    return haversine_m(a[0], a[1], b[0], b[1]) if a and b else None


class TripTracker:
    def __init__(self, gap_s: float = 600.0, min_km: float = 0.3, move_m: float = 150.0, min_speed_kmh: float = 0.0) -> None:
        self.gap_s, self.min_km, self.move_m, self.min_speed = float(gap_s), float(min_km), float(move_m), float(min_speed_kmh)
        self.ref: dict[str, Any] | None = None    # letzter Stand des geparkten Fahrzeugs
        self.trip: dict[str, Any] | None = None   # laufende Fahrt

    # ------------------------------------------------------------------ Bewegung erkennen
    def _moved(self, base: dict[str, Any], ts: float, odo: float | None, pos) -> tuple[bool, float]:
        """Hat sich gegenüber ``base`` etwas bewegt? Rückgabe (bewegt, Positionssprung in m)."""
        moved = False
        if odo is not None and base.get("odo") is not None:
            d = odo - base["odo"]
            if 0.05 <= d <= MAX_JUMP_KM:   # ein Rückgang oder riesiger Sprung ist ein Messfehler und zählt nicht
                moved = True
        dist = _dist(base.get("pos"), pos)
        if dist is not None and dist >= self.move_m:
            if self.min_speed <= 0 or dist / max(ts - base["ts"], 1.0) * 3.6 >= self.min_speed:
                moved = True
            else:
                dist = 0.0
        return moved, dist or 0.0

    # ------------------------------------------------------------------ Messwert einspeisen
    def feed(self, ts: float, odo: float | None = None, pos=None) -> dict[str, Any] | None:
        """Neuer Messwert (Zeit, Kilometerstand in km, Position als (lat, lon)). Rückgabe: eine beendete Fahrt oder None."""
        pos = tuple(pos) if pos else None
        if self.ref is None:
            self.ref = {"ts": ts, "odo": odo, "pos": pos}
            return None
        if self.trip is None:
            moved, dist = self._moved(self.ref, ts, odo, pos)
            if moved:
                self.trip = {"start_ts": ts, "start_odo": self.ref.get("odo"), "start_pos": self.ref.get("pos"), "end_ts": ts, "end_odo": odo if odo is not None else self.ref.get("odo"), "end_pos": pos or self.ref.get("pos"), "path_m": dist, "last_move": ts, "approx": ts - self.ref["ts"] > self.gap_s}
                return None
            self.ref = {"ts": ts, "odo": odo if odo is not None else self.ref.get("odo"), "pos": pos or self.ref.get("pos")}
            return None
        t = self.trip
        moved, dist = self._moved({"ts": t["end_ts"], "odo": t["end_odo"], "pos": t["end_pos"]}, ts, odo, pos)
        if moved:
            t.update(end_ts=ts, last_move=ts, end_odo=odo if odo is not None else t["end_odo"], end_pos=pos or t["end_pos"])
            t["path_m"] += dist
            return None
        if ts - t["last_move"] >= self.gap_s:
            return self._finish(ts)
        return None

    def _finish(self, ts: float) -> dict[str, Any] | None:
        t, self.trip = self.trip, None
        self.ref = {"ts": ts, "odo": t["end_odo"], "pos": t["end_pos"]}
        if t["start_odo"] is not None and t["end_odo"] is not None and t["end_odo"] >= t["start_odo"]:
            km, source = t["end_odo"] - t["start_odo"], "odometer"
        else:
            km, source = t["path_m"] / 1000, "gps"
        if km < self.min_km:
            return None
        return {"start_ts": t["start_ts"], "end_ts": t["end_ts"], "start_odo": t["start_odo"], "end_odo": t["end_odo"], "start_pos": t["start_pos"], "end_pos": t["end_pos"], "km": round(km, 1), "source": source, "approx": bool(t["approx"])}

    # ------------------------------------------------------------------ Speichern über Neustarts
    def dump(self) -> dict[str, Any]:
        return {"ref": self.ref, "trip": self.trip}

    def restore(self, data: dict[str, Any] | None) -> None:
        data = data or {}
        self.ref, self.trip = data.get("ref"), data.get("trip")
        for d in (self.ref, self.trip):   # Positionen kommen aus JSON als Listen
            for k in ("pos", "start_pos", "end_pos"):
                if d and d.get(k):
                    d[k] = tuple(d[k])


def parse_drivers(text: str | None) -> list[dict[str, str]]:
    """Fahrer aus einem Textfeld: ``Anna=device_tracker.anna_handy, Ben`` (Name, optional ``=`` Handy-Tracker), Komma oder Zeilenumbruch."""
    out: list[dict[str, str]] = []
    for part in str(text or "").replace("\n", ",").split(","):
        name, _, tracker = part.partition("=")
        name = name.strip()
        if name and all(d["name"].casefold() != name.casefold() for d in out):
            out.append({"name": name, "tracker": tracker.strip()})
    return out


def driver_buttons(drivers: list[dict[str, str]], trip_id: str) -> list[dict[str, str]]:
    """Tasten für die Frage „Wer ist gefahren?“: ``id`` trägt Fahrt und Position des Fahrers (kurz, Telegram erlaubt 64 Byte)."""
    return [{"id": f"ded_drv|{trip_id}|{i}", "title": d["name"]} for i, d in enumerate(drivers)]


PURPOSES = ("private", "business")


def purpose_buttons(trip_id: str, titles: dict[str, str]) -> list[dict[str, str]]:
    """Tasten für die Frage „privat oder dienstlich?“ (``titles``: Anzeigetext je Schlüssel)."""
    return [{"id": f"ded_pur|{trip_id}|{p}", "title": titles[p]} for p in PURPOSES]


def parse_purpose(data: str | None) -> tuple[str, str] | None:
    parts = str(data or "").split("|")
    if len(parts) == 3 and parts[0] == "ded_pur" and parts[2] in PURPOSES:
        return parts[1], parts[2]
    return None


def parse_button(data: str | None) -> tuple[str, int] | None:
    parts = str(data or "").split("|")
    if len(parts) == 3 and parts[0] == "ded_drv" and parts[2].isdigit():
        return parts[1], int(parts[2])
    return None


def infer_driver(drivers: list[dict[str, str]], samples: dict[str, list[tuple[float, float]]], start_ts: float, end_ts: float, near_m: float = 300.0, far_m: float = 500.0, departed: list[str] | None = None, signals: dict[str, str] | None = None) -> str | None:
    """Fahrer aus den Handys schließen. ``samples``: je Fahrer (Zeit, Abstand des Handys zum Auto in m), gemessen während der Fahrt.

    ``departed``: Fahrer, deren Handy etwa zur selben Zeit wie das Auto den Ort verlassen hat (Anwesenheit „home“ → weg).
    Handy durchgehend beim Auto → war im Auto. Handy bleibt weit weg → war nicht im Auto. Genau ein Fahrer im Auto ergibt ihn; sonst (keiner eindeutig im Auto)
    bleibt er übrig, wenn alle anderen sicher nicht im Auto waren (Ausschlussverfahren, auch für Fahrer ohne Handy). Unklar: None.
    """
    with_car, away = [], []
    for d in drivers:
        s = [x[1] for x in samples.get(d["name"], []) if start_ts <= x[0] <= end_ts + 1]
        if len(s) < 3:
            continue
        if sum(1 for x in s if x <= near_m) / len(s) >= 0.8:
            with_car.append(d["name"])
        elif sum(1 for x in s if x > far_m) / len(s) >= 0.5:
            away.append(d["name"])
    departed = list(departed or [])
    strong = [n for n, s in (signals or {}).items() if s == "this"]
    for name, sig in (signals or {}).items():   # Kurzbefehl/Fokus: „this“ = in genau diesem Auto, „other“ = in einem anderen, „car“ = in irgendeinem Auto
        if sig == "this":
            if name in away:
                away.remove(name)
            if name not in with_car:
                with_car.append(name)
        elif sig == "other":
            if name in with_car:
                with_car.remove(name)
            if name not in away:
                away.append(name)
        elif sig == "car":
            departed.append(name)
    for name in ([] if strong else departed):   # gleichzeitig mit dem Auto weggefahren, außer die Abstandsmessung sagt eindeutig „nicht im Auto“
        if name not in with_car and name not in away:
            with_car.append(name)
    if len(with_car) == 1:
        return with_car[0]
    if not with_car:
        rest = [d["name"] for d in drivers if d["name"] not in away]
        if len(rest) == 1 and away:
            return rest[0]
    return None
