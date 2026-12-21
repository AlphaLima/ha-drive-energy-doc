"""Tankerkennung als reine Zustandsmaschine (keine Home-Assistant-Abhängigkeit, daher testbar).

Regeln:
* Ein Tankvorgang beginnt beim ersten Anstieg des Füllstands. Alle weiteren Anstiege
  werden zu demselben Vorgang addiert (kein Eintrag pro Prozentschritt).
* Er gilt erst als Tanken, wenn der Gesamtzuwachs ``min_increase`` (Standard 5 %) erreicht.
  Fällt der Stand vorher wieder, war es Rauschen und der Kandidat wird verworfen.
* Er endet, wenn ``settle_seconds`` lang kein Zuwachs mehr kam UND (bei Verbrennern)
  das Fahrzeug weiter als ``min_distance`` Meter vom Tankort entfernt ist.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from math import asin, cos, radians, sin, sqrt
from typing import Any

EPS = 0.05
MOVE_TOLERANCE_M = 200.0   # Elektro: bewegt sich das Fahrzeug weiter vom Beginn weg, steigt der Akku durch Rekuperation und nicht durch Laden
MOVE_TOLERANCE_KM = 1.0    # dasselbe über den Kilometerstand, wenn es keinen GPS-Tracker gibt
CANDIDATE_TIMEOUT_S = 600
# Akku: beim langsamen Laden liegt zwischen zwei Prozentschritten weit mehr als 10 Minuten (77 kWh an 3,4 kW: rund 15, an 1,4 kW: rund 35 Minuten)
CANDIDATE_TIMEOUT_EL_S = 2 * 3600
UNPLUG_SETTLE_S = 120      # Abgesteckt: nur noch kurz auf eine verspätete Meldung des Ladestands warten
MAX_HOLD_S = 48 * 3600     # Elektro: so lange darf eine Ladung ohne Anstieg offen bleiben, wenn weder Wegfahren noch Abstecken erkannt wird


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Entfernung in Metern."""
    p1, p2 = radians(lat1), radians(lat2)
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * asin(sqrt(a))


def _norm(text: str | None) -> str:
    return " ".join(str(text or "").split()).casefold()


def placeholder_position(entries: list[dict], entry: dict) -> bool:
    """Ist die Position nur ein Ersatzpunkt? Ja, wenn der Eintrag mehr als 3 Stunden nachgetragen wurde (Position vom Zeitpunkt der Eingabe) oder sie sich
    auf ~10 m mit einem Eintrag anderer Anschrift deckt. Aus Tankstelle oder Anschrift ermittelte Positionen (``pos_source``) zählen nicht dazu."""
    if entry.get("lat") is None or entry.get("lon") is None or entry.get("pos_source"):
        return False
    if entry.get("created") and abs((entry.get("ts") or entry["created"]) - entry["created"]) > 3 * 3600:
        return True
    spot = (round(entry["lat"], 4), round(entry["lon"], 4))
    return any(x is not entry and x.get("lat") is not None and x.get("lon") is not None and (round(x["lat"], 4), round(x["lon"], 4)) == spot
               and _norm(x.get("address")) != _norm(entry.get("address")) for x in entries)


def known_position(entries: list[dict], entry: dict, only_if_unambiguous: bool = False) -> tuple[float, float] | None:
    """Position derselben Tankstelle aus einem anderen Eintrag (gleiche Anschrift, ohne Anschrift gleicher Name); der jüngste gilt.
    ``only_if_unambiguous``: nichts liefern, wenn die Treffer an verschiedenen Orten liegen (gleicher Name, andere Filiale)."""
    station, address = _norm(entry.get("station")), _norm(entry.get("address"))
    if not station and not address:
        return None
    hits = [x for x in entries if x is not entry and x.get("lat") is not None and x.get("lon") is not None
            and (_norm(x.get("address")) == address if address else _norm(x.get("station")) == station) and not placeholder_position(entries, x)]
    if not hits:
        return None
    best = max(hits, key=lambda x: x.get("ts") or 0)
    if only_if_unambiguous and any(haversine_m(best["lat"], best["lon"], x["lat"], x["lon"]) > MOVE_TOLERANCE_M for x in hits):
        return None
    return (best["lat"], best["lon"])


@dataclass
class Pending:
    start_level: float
    level: float
    start_ts: float
    last_increase_ts: float
    lat: float | None = None
    lon: float | None = None
    odometer: float | None = None
    valid: bool = False
    extras: dict[str, Any] = field(default_factory=dict)  # Preis/Station/Beleg, vom Aufrufer befüllt


class FuelDetector:
    """Eine Instanz je Fahrzeug."""

    def __init__(
        self,
        min_increase: float = 5.0,
        settle_seconds: float = 60,
        min_distance: float = 250,
        require_distance: bool = True,
        pending: dict | None = None,
        reject_moving: bool = False,
    ) -> None:
        self.reject_moving = reject_moving   # nur für Akkus: Anstieg während der Fahrt ist Rekuperation, kein Laden
        self.min_increase = min_increase
        self.settle_seconds = settle_seconds
        self.min_distance = min_distance
        self.require_distance = require_distance
        self.prev_level: float | None = None
        self.prev_odo: float | None = None   # Kilometerstand bei der vorigen Meldung des Füllstands
        self.pending: Pending | None = Pending(**pending) if pending else None

    def dump(self) -> dict | None:
        return asdict(self.pending) if self.pending else None

    def on_level(self, level: float, ts: float, pos: tuple[float, float] | None, odometer: float | None) -> str | None:
        """Neuer Füllstand. Rückgabe: 'started', 'valid', 'cancelled' oder None."""
        prev, self.prev_level = self.prev_level, level
        prev_odo = self.prev_odo
        if odometer is not None:
            self.prev_odo = odometer
        if prev is None:
            return None
        if level > prev + EPS:
            p = self.pending
            if p is not None and self.reject_moving and self._moved(p, pos, odometer):
                if not p.valid:
                    self.pending = None   # Kandidat entsteht beim Fahren (Rekuperation): verwerfen, der nächste Anstieg beginnt neu
                    return "cancelled"
                return None   # nach dem Laden schon weggefahren: weitere Anstiege (Rekuperation) zählen nicht mehr mit
            if p is None:
                p = self.pending = Pending(
                    start_level=prev, level=level, start_ts=ts, last_increase_ts=ts,
                    lat=pos[0] if pos else None, lon=pos[1] if pos else None, odometer=odometer,
                )
                event = "started"
                if self.reject_moving and odometer is not None and prev_odo is not None and odometer - prev_odo >= MOVE_TOLERANCE_KM:
                    # Datenlücke: Das Auto hat seit der vorigen Meldung gefahren UND geladen (Backend lieferte zwischendurch nichts).
                    # Der Anstieg ist nur die Differenz, geladen wurde mehr; die Position ist meist veraltet.
                    p.extras["gap_km"] = round(odometer - prev_odo, 1)
                    p.lat = p.lon = None
            else:
                p.level = level
                p.last_increase_ts = ts
                event = None
                if p.lat is None and pos:  # Position erst später bekannt geworden
                    p.lat, p.lon = pos
                if p.odometer is None:
                    p.odometer = odometer
            if not p.valid and p.level - p.start_level >= self.min_increase:
                p.valid = True
                return "valid"
            return event
        if level < prev - EPS and self.pending and not self.pending.valid:
            self.pending = None  # Stand fällt wieder: Rauschen / Fahrt, kein Tanken
            return "cancelled"
        return None

    @staticmethod
    def _moved(p: "Pending", pos: tuple[float, float] | None, odometer: float | None) -> bool:
        """Hat sich das Fahrzeug seit dem Beginn des Vorgangs bewegt (GPS weiter als 200 m oder Kilometerstand um mindestens 1 km)?"""
        if pos is not None and p.lat is not None and haversine_m(p.lat, p.lon, pos[0], pos[1]) > MOVE_TOLERANCE_M:
            return True
        return odometer is not None and p.odometer is not None and abs(odometer - p.odometer) >= MOVE_TOLERANCE_KM

    @staticmethod
    def _can_tell_moving(p: "Pending", pos: tuple[float, float] | None, odometer: float | None) -> bool:
        """Gibt es Position oder Kilometerstand, an denen sich Wegfahren erkennen lässt?"""
        return (pos is not None and p.lat is not None) or (odometer is not None and p.odometer is not None)

    def finish_now(self) -> dict | None:
        """Laufenden (gültigen) Vorgang sofort abschließen, z. B. per Knopf im Panel, ohne Wegfahren oder Abstecken."""
        p = self.pending
        if p is None or not p.valid:
            return None
        done = asdict(p)
        self.pending = None
        return done

    def check(self, ts: float, pos: tuple[float, float] | None, odometer: float | None = None, plugged: bool | None = None) -> dict | None:
        """Periodisch aufrufen. Liefert den fertigen Tankvorgang oder None.

        Elektro (``reject_moving``): Pausen beim Laden (Wolken beim Überschussladen) beenden die Ladung nicht. Sie endet, wenn das Auto wegfährt
        oder abgesteckt wird (``plugged`` False). Gibt es weder Position/Kilometerstand noch Stecker-Meldung, gilt wie beim Tanken die Abschlusszeit."""
        p = self.pending
        if p is None:
            return None
        if not p.valid:
            timeout = CANDIDATE_TIMEOUT_EL_S if self.reject_moving and plugged is not False else CANDIDATE_TIMEOUT_S
            # seither gefahren (nur Kilometerstand, GPS kann springen): sonst schluckte der alte Kandidat den ersten Anstieg der nächsten Ladung
            driven = self.reject_moving and odometer is not None and p.odometer is not None and odometer - p.odometer >= MOVE_TOLERANCE_KM
            if driven or ts - p.last_increase_ts > timeout:
                self.pending = None
            return None
        if self.reject_moving and self._moved(p, pos, odometer):
            p.extras["moved"] = True   # einmal weggefahren bleibt weggefahren
        wait = min(self.settle_seconds, UNPLUG_SETTLE_S) if self.reject_moving and plugged is False else self.settle_seconds
        if ts - p.last_increase_ts < wait:
            return None
        if self.reject_moving and (plugged is not None or self._can_tell_moving(p, pos, odometer) or p.extras.get("moved")):
            ended = plugged is False or p.extras.get("moved") or ts - p.last_increase_ts > MAX_HOLD_S
            if not ended:
                return None
        elif self.require_distance:
            if pos is None or p.lat is None or haversine_m(p.lat, p.lon, pos[0], pos[1]) <= self.min_distance:
                return None
        done = asdict(p)
        self.pending = None
        return done
