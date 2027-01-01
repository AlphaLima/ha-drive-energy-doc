"""Schätzung, Korrekturfaktor und Ladeart (AC/DC) als reine Funktionen, ohne Home-Assistant-Abhängigkeit, daher testbar.

* Die Schätzung einer Ladung oder Betankung ist Zuwachs (Prozent) mal Kapazität. Der Beleg ersetzt die Menge im Eintrag,
  die Schätzung bleibt als ``est_quantity`` stehen. Aus beiden folgt ein Korrekturfaktor (Beleg geteilt durch Schätzung), der
  Ladeverluste und Fehler der Kapazitätsangabe enthält. Er wird für Einträge ohne Beleg angewendet.
* Die Ladeart wird nur vermutet und mit der Quelle gespeichert: Sensor, Beleg, Leistung (Spitze) oder mittlere Leistung.
  Langsames DC lässt sich nicht von AC trennen, darum gibt es auch „unbekannt“.
"""

from __future__ import annotations

import re

from statistics import median
from typing import Any

MIN_SAMPLES = 3            # so viele Einträge mit Beleg und Schätzung braucht ein Korrekturfaktor
FACTOR_RANGE = (0.5, 1.6)  # Faktoren außerhalb gelten als Messfehler und zählen nicht
DEFAULT_AC_MAX_KW = 11.0
DC_MARGIN = 1.1            # Leistung über Grenze mal Spielraum gilt als DC
MIN_AVG_MINUTES = 5.0      # kürzere Ladungen sind für eine mittlere Leistung zu ungenau
MIN_AVG_PERCENT = 5.0

DC_PARTS = ("ccs", "chademo", "schnell", "fast", "rapid", "gleichstrom", "supercharger", "hpc")   # Teile von Wörtern („Schnellladen“)
AC_PARTS = ("type2", "type 2", "typ2", "typ 2", "mennekes", "wechselstrom", "wallbox", "slow")


def parse_type(text: Any) -> str | None:
    """Ladeart aus dem Text eines Sensors oder der KI: ``dc``, ``ac`` oder None bei keiner oder widersprüchlicher Angabe (etwa „AC/DC“)."""
    t = str(text or "").strip().lower()
    if not t or t in ("unknown", "unavailable", "none", "null", "-"):
        return None
    words = "".join(c if c.isalnum() else " " for c in t).split()
    dc = "dc" in words or any(p in t for p in DC_PARTS)
    ac = "ac" in words or any(p in t for p in AC_PARTS)
    if dc and not ac:
        return "dc"
    if ac and not dc:
        return "ac"
    return None


def est_quantity(e: dict[str, Any], capacity: float) -> float | None:
    """Schätzung der Menge: gespeichert (``est_quantity``) oder aus Zuwachs und Kapazität neu gerechnet."""
    if e.get("est_quantity"):
        return float(e["est_quantity"])
    if e.get("level_from") is not None and e.get("level_to") is not None and capacity:
        pct = float(e["level_to"]) - float(e["level_from"])
        return round(pct / 100 * capacity, 2) if pct > 0 else None
    return None


def samples(entries: list[dict[str, Any]], kind: str, capacity: float, ctype: str | None = None) -> list[float]:
    """Faktoren Beleg/Schätzung der Einträge dieser Energieart (``electric`` oder ``fuel``), optional nur einer Ladeart."""
    out = []
    for e in entries:
        if e.get("kind") == "extra" or ("electric" if e.get("energy") == "electric" else "fuel") != kind:
            continue
        if e.get("quantity_source") not in ("beleg", "wallbox") or not e.get("quantity"):
            continue
        if ctype is not None and e.get("charge_type") != ctype:
            continue
        est = est_quantity(e, capacity)
        if not est or (e.get("quantity_source") == "wallbox" and est < 3):
            continue   # kleine Ladungen: ganze Prozentschritte und der Verzug der Auto-Cloud verfälschen den Faktor
        f = float(e["quantity"]) / est
        if FACTOR_RANGE[0] <= f <= FACTOR_RANGE[1]:
            out.append(f)
    return out


def factor(entries: list[dict[str, Any]], kind: str, capacity: float, ctype: str | None = None) -> tuple[float | None, int, str]:
    """Korrekturfaktor, Anzahl der Einträge und Gruppe (``ac``/``dc``/``all``). Bei bekannter Ladeart zuerst nur diese Art, sonst alle zusammen; unter drei Einträgen kein Faktor."""
    if ctype in ("ac", "dc"):
        s = samples(entries, kind, capacity, ctype)
        if len(s) >= MIN_SAMPLES:
            return round(median(s), 3), len(s), ctype
    s = samples(entries, kind, capacity)
    if len(s) >= MIN_SAMPLES:
        return round(median(s), 3), len(s), "all"
    return None, len(s), "all"


def classify(sensor_type: str | None, peak_w: float | None, avg_kw: float | None, ac_max_kw: float | None) -> tuple[str | None, str | None, float | None]:
    """Ladeart (``ac``/``dc``/None), Quelle (``sensor``/``leistung``/``mittel``) und die gemessene Leistung in kW.

    Reihenfolge: Sensor der Fahrzeug-Integration, Spitzenleistung eines Leistungssensors, mittlere Leistung aus Zuwachs und Dauer.
    Die mittlere Leistung beweist nur DC (über der Grenze), niemals AC: eine lange oder unterbrochene Ladung wirkt langsam."""
    limit = (ac_max_kw or DEFAULT_AC_MAX_KW) * DC_MARGIN
    if sensor_type in ("ac", "dc"):
        return sensor_type, "sensor", (round(peak_w / 1000, 1) if peak_w else None)
    if peak_w:
        kw = peak_w / 1000
        return ("dc" if kw > limit else "ac"), "leistung", round(kw, 1)
    if avg_kw and avg_kw > limit:
        return "dc", "mittel", round(avg_kw, 1)
    return None, None, (round(avg_kw, 1) if avg_kw else None)


def avg_power_kw(qty_kwh: float | None, start_ts: float | None, end_ts: float | None, pct: float | None) -> float | None:
    """Mittlere Leistung in kW aus Menge und Dauer; zu kurze oder kleine Ladungen liefern None."""
    if not qty_kwh or start_ts is None or end_ts is None or pct is None or pct < MIN_AVG_PERCENT:
        return None
    minutes = (end_ts - start_ts) / 60
    if minutes < MIN_AVG_MINUTES:
        return None
    return qty_kwh / (minutes / 60)


CONTINUE_GAP_S = 1800      # eine neue Ladung, die so kurz nach dem Ende der vorigen beginnt, kann deren Fortsetzung sein
CONTINUE_LEVEL_PCT = 2.0   # und beginnt beim Ladestand, bei dem die vorige endete
CONTINUE_KM = 0.5
CONTINUE_M = 300


def continues(prev: dict | None, new: dict, move_m: float | None = None) -> bool:
    """Ist ``new`` nur die Fortsetzung der Ladung ``prev`` (Säule meldet den Ladestand nur alle paar Minuten, das Auto stand dazwischen still)?

    Ja, wenn beide Ladungen sind, ``new`` höchstens 30 Minuten nach dem Ende von ``prev`` beginnt, bei (fast) demselben Ladestand anfängt, wie ``prev`` endete,
    und Kilometerstand und Ort (soweit bekannt) gleich geblieben sind. ``move_m`` ist der Abstand der beiden Orte in Metern, wenn beide bekannt sind."""
    if not prev or "extra" in (prev.get("kind"), new.get("kind")):
        return False
    gap = new.get("ts_start", new["ts"]) - prev["ts"]
    if not -60 <= gap <= CONTINUE_GAP_S:
        return False
    a, b = prev.get("level_to"), new.get("level_from")
    if a is None or b is None or abs(b - a) > CONTINUE_LEVEL_PCT:
        return False
    oa, ob = prev.get("odometer"), new.get("odometer")
    if oa is not None and ob is not None and abs(ob - oa) > CONTINUE_KM:
        return False
    return move_m is None or move_m <= CONTINUE_M


def merge(a: dict, b: dict) -> dict:
    """Zwei Einträge derselben Ladung zu einem zusammenführen (z. B. Ladeziel erreicht und danach erhöht, Ladung dazwischen abgeschlossen).

    ``a`` ist der frühere Eintrag; Mengen, Beträge und Energie werden addiert, Leistungen und Solaranteil nach Menge gewichtet,
    Beginn und Ladestand „von“ kommen vom früheren, Ende und Ladestand „bis“ vom späteren Eintrag."""
    if b["ts"] < a["ts"]:
        a, b = b, a
    out = dict(b)
    out.update({k: v for k, v in a.items() if v not in (None, "", [], {})})

    def add(k):
        x, y = a.get(k), b.get(k)
        return round(x + y, 3) if (x is not None and y is not None) else (x if y is None else y)

    def wavg(k):
        pairs = [(e.get(k), e.get("quantity") or 0) for e in (a, b) if e.get(k) is not None]
        w = sum(q for _, q in pairs)
        return round(sum(v * q for v, q in pairs) / w, 1) if pairs and w else (pairs[0][0] if pairs else None)

    out["id"] = a["id"]
    out["ts_start"] = min(a.get("ts_start", a["ts"]), b.get("ts_start", b["ts"]))
    out["ts"] = b["ts"]
    out["level_from"] = a.get("level_from") if a.get("level_from") is not None else b.get("level_from")
    out["level_to"] = b.get("level_to") if b.get("level_to") is not None else a.get("level_to")
    for k in ("quantity", "est_quantity", "wb_kwh", "gap_kwh"):
        out[k] = add(k)
    t = add("total")
    out["total"] = round(t, 2) if t is not None else None
    if out.get("quantity") and out.get("total"):
        out["unit_price"] = round(out["total"] / out["quantity"], 4)
    for k in ("avg_kw", "solar_pct"):
        out[k] = wavg(k)
    if out.get("solar_pct") is not None:
        out["solar_pct"] = round(out["solar_pct"])
    for k in ("peak_kw", "charge_kw"):
        vals = [e.get(k) for e in (a, b) if e.get(k) is not None]
        out[k] = max(vals) if vals else None
    if "dc" in (a.get("charge_type"), b.get("charge_type")):
        src = a if a.get("charge_type") == "dc" else b
        out["charge_type"], out["charge_src"] = "dc", src.get("charge_src")
    out["photos"] = list(a.get("photos") or []) + [p for p in (b.get("photos") or []) if p not in (a.get("photos") or [])]
    out["receipt"] = bool(a.get("receipt") or b.get("receipt"))
    notes = [n for n in (a.get("note"), b.get("note")) if n]
    out["note"] = " / ".join(dict.fromkeys(notes))
    out["curve"] = bool(a.get("curve") or b.get("curve"))
    for k in ("ack", "consumption", "cons_km", "warn", "photo_urls", "est_factor"):
        out.pop(k, None)   # Warnungen (z. B. „doppelt“) und Verbrauch werden neu berechnet
    return {k: v for k, v in out.items() if v is not None or k in ("total", "unit_price", "quantity", "odometer", "station", "address", "station_id", "lat", "lon", "price_source")}


def parse_price(raw) -> float | None:
    """Feste Preisangabe lesen: auch mit Komma oder Währung dahinter ("0,35", "70 HUF", "€ 0.35/kWh"). None = keine Zahl (z. B. eine Entität)."""
    m = re.match(r"^\s*[€$£]?\s*(\d+(?:[.,]\d+)?)(?![\d.,])", str(raw if raw is not None else ""))
    return float(m[1].replace(",", ".")) if m else None
