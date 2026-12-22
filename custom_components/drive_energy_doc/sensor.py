"""Sensoren je Fahrzeug."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util

from . import receipt, units
from .const import CONF_WB_POWER, DOMAIN
from .vehicle import Vehicle, live_signal, signal


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    v: Vehicle = hass.data[DOMAIN]["vehicles"][entry.entry_id]
    async_add_entities([TankStatus(v), TankLast(v), TankOdometer(v), TankPrice(v), TankConsumption(v), TankCost(v), TankCost100(v), TankCo2(v), TankCo2Km(v)] + ([NextService(v)] if v.data.get("service") else []) + ([TankConsumptionElectric(v)] if v.phev else []) + ([TankSolar(v), TankLoss(v), LiveKwh(v)] + ([LivePower(v)] if v.o.get(CONF_WB_POWER) else []) if v.electric or v.phev else []))


class _Base(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    key = ""

    def __init__(self, v: Vehicle) -> None:
        self.v = v
        self._attr_unique_id = f"{v.entry.entry_id}_{self.key}"
        self._attr_translation_key = self.key
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, v.entry.entry_id)}, name=f"Drive Energy Doc {v.name}", manufacturer="Drive Energy Doc")

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, signal(self.v.entry.entry_id), self.async_write_ha_state))


class TankStatus(_Base):
    key = "status"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["idle", "candidate", "refuelling"]

    @property
    def native_value(self):
        return self.v.summary()["status"]


class TankLast(_Base):
    key = "last_refuel"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _unrecorded_attributes = frozenset({"recent"})

    @property
    def native_value(self):
        last = self.v.summary()["last"]
        return dt_util.utc_from_timestamp(last["ts"]) if last else None

    @property
    def extra_state_attributes(self):
        last = dict(self.v.summary()["last"] or {})
        su, fuel = self.v.units, not self.v.electric and last.get("energy") != "electric" and last.get("kind") != "extra"
        if last.get("odometer") is not None:
            last["odometer"] = round(units.dist(su, last["odometer"]))   # Meilen im imperialen System
        if fuel and last.get("quantity") is not None:
            last["quantity"] = round(units.vol(su, last["quantity"]), 2)
        if fuel and last.get("unit_price") is not None:
            last["unit_price"] = round(units.price(su, last["unit_price"]), 3)
        return {**{k: last.get(k) for k in ("odometer", "station", "address", "quantity", "unit_price", "total", "level_from", "level_to", "quantity_source", "receipt")}, "license_plate": self.v.plate or None, "recent": self._recent()}

    def _recent(self) -> list[dict]:
        """Die letzten 5 Einträge (neuester zuerst) für Dashboard-Karten, in den Einheiten des Fahrzeugs."""
        su, out = self.v.units, []
        for e in reversed(self.v.entries_with_stats()[-5:]):
            el = self.v.electric or e.get("energy") == "electric"
            fuel = not el and e.get("kind") != "extra"
            item = {
                "date": dt_util.as_local(dt_util.utc_from_timestamp(e["ts"])).isoformat(),
                "kind": e.get("kind") or ("charge" if el else "refuel"),
                "station": e.get("station"),
                "odometer": None if e.get("odometer") is None else round(units.dist(su, e["odometer"])),
                "quantity": None if e.get("quantity") is None else round(units.vol(su, e["quantity"]) if fuel else e["quantity"], 2),
                "unit_price": None if e.get("unit_price") is None else round(units.price(su, e["unit_price"]) if fuel else e["unit_price"], 3),
                "total": e.get("total"),
            }
            if e.get("solar_pct") is not None:
                item["solar_pct"] = e["solar_pct"]
            out.append(item)
        return out


class TankOdometer(_Base):
    """Kilometer- bzw. Meilenstand des letzten Eintrags mit Stand."""

    key = "odometer"
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_unit_of_measurement(self):
        return "mi" if self.v.units["dist"] == "mi" else "km"

    @property
    def native_value(self):
        o = units.dist(self.v.units, self.v.summary()["odometer"])
        return None if o is None else round(o)


class TankCost100(_Base):
    """Kosten je 100 km (bzw. 100 mi) der letzten 12 Monate, alle Beträge inklusive Zubehör."""

    key = "cost_100km_12m"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_unit_of_measurement(self):
        return f"{receipt.currency_symbol(receipt.home_currency(self.hass))}/100 {'mi' if self.v.units['dist'] == 'mi' else 'km'}"

    @property
    def native_value(self):
        c = self.v.summary()["cost_100km_12m"]
        return None if c is None else round(c * (units.KM_PER_MI if self.v.units["dist"] == "mi" else 1), 2)


class TankCo2(_Base):
    """CO₂ der in den letzten 12 Monaten getankten und geladenen Energie (Kraftstoff-Liter und Strom-kWh mal Faktor; Solarstrom zählt 0)."""

    key = "co2_12m"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "kg"
    _attr_suggested_display_precision = 0

    @property
    def native_value(self):
        return self.v.summary()["co2_12m"]


class TankCo2Km(_Base):
    """CO₂ je km (bzw. je Meile) der letzten 12 Monate."""

    key = "co2_km_12m"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_unit_of_measurement(self):
        return "g/mi" if self.v.units["dist"] == "mi" else "g/km"

    @property
    def native_value(self):
        c = self.v.summary()["co2_km_12m"]
        return None if c is None else round(c * (units.KM_PER_MI if self.v.units["dist"] == "mi" else 1), 1)


class NextService(_Base):
    """Entfernung bis zur nächsten Wartung (negativ, wenn überfällig); gesetzt mit dem Dienst ``drive_energy_doc.log_service``."""

    key = "next_service"
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    @property
    def native_unit_of_measurement(self):
        return "mi" if self.v.units["dist"] == "mi" else "km"

    @property
    def native_value(self):
        s = self.v.service_status()
        return None if not s or s["left"] is None else round(units.dist(self.v.units, s["left"]))

    @property
    def extra_state_attributes(self):
        s = self.v.service_status()
        if not s:
            return {}
        su = self.v.units
        return {"last_service_odometer": round(units.dist(su, s["last_odometer"])), "interval": round(units.dist(su, s["interval"])), "due_at": round(units.dist(su, s["due_at"])), "overdue": s["left"] is not None and s["left"] < 0}


class TankLoss(_Base):
    """Durchschnittlicher Ladeverlust der letzten 12 Monate (Wallbox-Energie gegenüber dem, was im Akku ankam)."""

    key = "loss_12m"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "%"

    @property
    def native_value(self):
        return self.v.summary()["loss_12m"]


class _Live(_Base):
    """Werte der laufenden Ladung; 0, solange nicht geladen wird."""

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, live_signal(self.v.entry.entry_id), self.async_write_ha_state))


class LiveKwh(_Live):
    key = "live_kwh"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL   # Energie-Sensoren erlauben kein "measurement"; der Wert startet je Ladung neu
    _attr_native_unit_of_measurement = "kWh"
    _attr_suggested_display_precision = 2

    @property
    def native_value(self):
        live = self.v.live()
        if not live:
            return 0
        q = live.get("wb_kwh") if live.get("wb_kwh") is not None else live.get("est_quantity")   # Wallbox-Zähler, sonst aus dem Ladestand geschätzt
        return 0 if q is None else round(q, 2)


class LivePower(_Live):
    key = "live_power"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "kW"
    _attr_suggested_display_precision = 1

    @property
    def native_value(self):
        live = self.v.live()
        return (live.get("kw") or 0) if live else 0


class TankSolar(_Base):
    """Solaranteil der in den letzten 12 Monaten geladenen Energie (Elektro und Plug-in-Hybrid)."""

    key = "solar_12m"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "%"

    @property
    def native_value(self):
        return self.v.summary()["solar_12m"]


class TankPrice(_Base):
    key = "last_price"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_unit_of_measurement(self):
        return f"{receipt.currency_symbol(receipt.home_currency(self.hass))}/{units.vol_unit(self.v.units, self.v.electric)}"

    @property
    def native_value(self):
        last = self.v.summary()["last"]
        if not last or last.get("unit_price") is None:
            return None
        return last["unit_price"] if self.v.electric else round(units.price(self.v.units, last["unit_price"]), 3)


class TankConsumption(_Base):
    key = "consumption"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_unit_of_measurement(self):
        return units.cons_unit(self.v.units, self.v.electric, self.v.unit)

    @property
    def native_value(self):
        c = units.cons(self.v.units, self.v.summary()["avg_consumption"], self.v.electric)
        return None if c is None else round(c, 2)


class TankConsumptionElectric(_Base):
    """Plug-in-Hybrid: Stromverbrauch (kWh/100 km) neben dem Kraftstoffverbrauch."""

    key = "consumption_electric"
    _attr_state_class = SensorStateClass.MEASUREMENT
    @property
    def native_unit_of_measurement(self):
        return units.cons_unit(self.v.units, True)

    @property
    def native_value(self):
        c = units.cons(self.v.units, self.v.summary()["avg_consumption_electric"], True)
        return None if c is None else round(c, 2)


class TankCost(_Base):
    key = "cost_12m"
    _attr_device_class = SensorDeviceClass.MONETARY

    @property
    def native_unit_of_measurement(self):
        return receipt.home_currency(self.hass)

    @property
    def native_value(self):
        return self.v.summary()["cost_12m"]
