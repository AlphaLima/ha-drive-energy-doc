"""Binärsensor je Elektro-/Hybridfahrzeug: lädt gerade."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN
from .vehicle import Vehicle, live_signal, signal


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    v: Vehicle = hass.data[DOMAIN]["vehicles"][entry.entry_id]
    if v.electric or v.phev:
        async_add_entities([Charging(v)])


class Charging(BinarySensorEntity):
    """An, solange eine Ladung läuft (gültiger Anstieg, nicht pausiert); aus nach Abschluss des Eintrags."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING
    _attr_translation_key = "charging"

    def __init__(self, v: Vehicle) -> None:
        self.v = v
        self._attr_unique_id = f"{v.entry.entry_id}_charging"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, v.entry.entry_id)}, name=f"Drive Energy Doc {v.name}", manufacturer="Drive Energy Doc")

    async def async_added_to_hass(self) -> None:
        for sig in (signal(self.v.entry.entry_id), live_signal(self.v.entry.entry_id)):
            self.async_on_remove(async_dispatcher_connect(self.hass, sig, self.async_write_ha_state))

    @property
    def is_on(self) -> bool:
        live = self.v.live()
        return bool(live) and not live.get("paused")
