"""Shows whether Thermy currently treats the window as open."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_WINDOW_SENSORS, DOMAIN, signal_window


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the window entity, but only if window sensors are configured."""
    config = {**entry.data, **entry.options}
    if not config.get(CONF_WINDOW_SENSORS):
        return
    async_add_entities([ThermyWindow(entry.entry_id, config)])


class ThermyWindow(BinarySensorEntity):
    """On while an open window is holding the heating off, delay included."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = BinarySensorDeviceClass.WINDOW
    _attr_translation_key = "window"

    def __init__(self, entry_id: str, config: dict[str, Any]) -> None:
        """Initialise from the merged config entry data and options."""
        self._attr_unique_id = f"{entry_id}_window"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=config[CONF_NAME],
            manufacturer="Thermy",
            entry_type=DeviceEntryType.SERVICE,
        )
        self._entry_id = entry_id

    async def async_added_to_hass(self) -> None:
        """Take the state the climate entity has worked out, and follow it."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, signal_window(self._entry_id), self._async_window_changed
            )
        )

    @property
    def is_on(self) -> bool:
        """Whether the heating is currently held off by a window."""
        return bool(
            self.hass.data.get(DOMAIN, {}).get(self._entry_id, {}).get("window_open")
        )

    @callback
    def _async_window_changed(self, _value: bool) -> None:
        """Write the new state out."""
        self.async_write_ha_state()
