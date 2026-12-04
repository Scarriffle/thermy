"""A thermostat that regulates on an external sensor."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.components.climate.const import (
    ATTR_HVAC_MODE,
    ATTR_HVAC_MODES,
    ATTR_PRESET_MODE,
    ATTR_MAX_TEMP,
    ATTR_MIN_TEMP,
    DOMAIN as CLIMATE_DOMAIN,
    PRESET_AWAY,
    PRESET_COMFORT,
    PRESET_ECO,
    PRESET_NONE,
    SERVICE_SET_HVAC_MODE,
    SERVICE_SET_TEMPERATURE,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_TEMPERATURE,
    CONF_NAME,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.restore_state import RestoreEntity

from .const import (
    CONF_CLIMATE_ENTITIES,
    CONF_COMFORT_TEMP,
    CONF_ECO_TEMP,
    CONF_HYSTERESIS,
    CONF_MAX_TEMP,
    CONF_MIN_TEMP,
    CONF_SENSOR,
    CONF_SUPER_ECO_TEMP,
    CONF_TEMP_STEP,
    CONF_WINDOW_CLOSE_DELAY,
    CONF_WINDOW_OPEN_DELAY,
    CONF_WINDOW_SENSORS,
    DEFAULT_COMFORT_TEMP,
    DEFAULT_ECO_TEMP,
    DEFAULT_HYSTERESIS,
    DEFAULT_MAX_TEMP,
    DEFAULT_MIN_TEMP,
    DEFAULT_SUPER_ECO_TEMP,
    DEFAULT_TARGET_TEMP,
    DEFAULT_TEMP_STEP,
    DEFAULT_WINDOW_CLOSE_DELAY,
    DEFAULT_WINDOW_OPEN_DELAY,
    DOMAIN,
    REASSERT_INTERVAL,
)
from .logic import should_heat, windows_open

_LOGGER = logging.getLogger(__name__)

# How far two setpoints may differ and still count as the same value.
EPSILON = 0.05


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the thermostat for a config entry."""
    async_add_entities([ExternalThermostat(entry.entry_id, {**entry.data, **entry.options})])


class ExternalThermostat(ClimateEntity, RestoreEntity):
    """Regulates on an external sensor by driving real thermostats full blast or off."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_translation_key = "thermy"
    _attr_should_poll = False
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    # PRESET_AWAY carries the Super-Eco label: the better-thermostat-ui-card
    # only colours and icons the seven presets Home Assistant core defines.
    _attr_preset_modes = [PRESET_NONE, PRESET_COMFORT, PRESET_ECO, PRESET_AWAY]

    def __init__(self, entry_id: str, config: dict[str, Any]) -> None:
        """Initialise from the merged config entry data and options."""
        self._attr_unique_id = entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=config[CONF_NAME],
            manufacturer="Thermy",
            entry_type=DeviceEntryType.SERVICE,
        )
        self._thermostats: list[str] = list(config[CONF_CLIMATE_ENTITIES])
        self._sensor: str = config[CONF_SENSOR]
        self._windows: list[str] = list(config.get(CONF_WINDOW_SENSORS) or [])
        self._hysteresis = float(config.get(CONF_HYSTERESIS, DEFAULT_HYSTERESIS))
        self._open_delay = float(config.get(CONF_WINDOW_OPEN_DELAY, DEFAULT_WINDOW_OPEN_DELAY))
        self._close_delay = float(config.get(CONF_WINDOW_CLOSE_DELAY, DEFAULT_WINDOW_CLOSE_DELAY))
        self._attr_min_temp = float(config.get(CONF_MIN_TEMP, DEFAULT_MIN_TEMP))
        self._attr_max_temp = float(config.get(CONF_MAX_TEMP, DEFAULT_MAX_TEMP))
        self._attr_target_temperature_step = float(config.get(CONF_TEMP_STEP, DEFAULT_TEMP_STEP))
        self._preset_temps = {
            PRESET_COMFORT: float(config.get(CONF_COMFORT_TEMP, DEFAULT_COMFORT_TEMP)),
            PRESET_ECO: float(config.get(CONF_ECO_TEMP, DEFAULT_ECO_TEMP)),
            PRESET_AWAY: float(
                config.get(CONF_SUPER_ECO_TEMP, DEFAULT_SUPER_ECO_TEMP)
            ),
        }

        # A freshly added entry starts heating: nobody sets up a heating
        # integration to then wonder why nothing heats. A restart restores
        # whatever it was last set to instead.
        self._hvac_mode = HVACMode.HEAT
        self._preset_mode = PRESET_NONE
        self._target_temp: float | None = None
        self._external: float | None = None
        self._heating = False
        self._window_open = False
        self._window_pending: bool | None = None
        self._window_timer: CALLBACK_TYPE | None = None
        # What we last asked each real thermostat for: (setpoint, hvac mode).
        self._written: dict[str, tuple[float | None, str | None]] = {}
        self._fallback_logged = False

    # --- lifecycle ---------------------------------------------------------

    async def async_added_to_hass(self) -> None:
        """Restore state, subscribe to the sensors and take control."""
        await super().async_added_to_hass()

        if (last := await self.async_get_last_state()) is not None:
            if last.state in (HVACMode.OFF, HVACMode.HEAT):
                self._hvac_mode = HVACMode(last.state)
            try:
                self._target_temp = float(last.attributes[ATTR_TEMPERATURE])
            except (KeyError, TypeError, ValueError):
                pass
            if last.attributes.get(ATTR_PRESET_MODE) in self._attr_preset_modes:
                self._preset_mode = last.attributes[ATTR_PRESET_MODE]
        if self._target_temp is None:
            self._target_temp = DEFAULT_TARGET_TEMP

        # After a restart the current window state applies at once, no delay.
        self._window_open = windows_open(self._window_states())

        self.async_on_remove(
            async_track_state_change_event(self.hass, [self._sensor], self._async_sensor_changed)
        )
        if self._windows:
            self.async_on_remove(
                async_track_state_change_event(self.hass, self._windows, self._async_window_changed)
            )
        self.async_on_remove(
            async_track_state_change_event(
                self.hass, self._thermostats, self._async_thermostat_changed
            )
        )
        self.async_on_remove(
            async_track_time_interval(self.hass, self._async_reassert, REASSERT_INTERVAL)
        )
        self.async_on_remove(self._cancel_window_timer)

        await self._async_control()

    async def async_will_remove_from_hass(self) -> None:
        """Hand the real thermostats back, so none is left stuck at full blast."""
        if self._hvac_mode == HVACMode.HEAT and self._target_temp is not None:
            for entity_id in self._thermostats:
                await self._async_push(entity_id, HVACMode.HEAT, self._target_temp)
        await super().async_will_remove_from_hass()

    # --- what the UI shows -------------------------------------------------

    @property
    def current_temperature(self) -> float | None:
        """Temperature of the external sensor."""
        return self._external

    @property
    def target_temperature(self) -> float | None:
        """Temperature we regulate to."""
        return self._target_temp

    @property
    def hvac_mode(self) -> HVACMode:
        """Whether this thermostat is switched on."""
        return self._hvac_mode

    @property
    def hvac_action(self) -> HVACAction:
        """Whether we are currently calling for heat."""
        if self._hvac_mode == HVACMode.OFF or self._window_open:
            return HVACAction.OFF
        return HVACAction.HEATING if self._heating else HVACAction.IDLE

    @property
    def preset_mode(self) -> str:
        """The preset whose temperature we are on, or none after a manual change."""
        return self._preset_mode

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose what the regulation is looking at, for debugging."""
        return {
            "external_sensor": self._sensor,
            "external_temperature": self._external,
            "thermostats": self._thermostats,
            "window_open": self._window_open,
            # Named as Better Thermostat names it: better-thermostat-ui-card
            # treats an entity with this attribute as one of its own and then
            # reads window_open for the window symbol.
            "call_for_heat": self._heating,
        }

    # --- commands ----------------------------------------------------------

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set the temperature we regulate to; this leaves any preset."""
        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is None:
            return
        self._target_temp = float(temperature)
        self._preset_mode = PRESET_NONE
        await self._async_control()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Switch the thermostat on or off."""
        self._hvac_mode = hvac_mode
        await self._async_control()

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Switch to a preset and take its temperature."""
        self._preset_mode = preset_mode
        # PRESET_NONE has no temperature of its own: it keeps the current one.
        if (temperature := self._preset_temps.get(preset_mode)) is not None:
            self._target_temp = temperature
        await self._async_control()

    async def async_turn_on(self) -> None:
        """Switch on."""
        await self.async_set_hvac_mode(HVACMode.HEAT)

    async def async_turn_off(self) -> None:
        """Switch off."""
        await self.async_set_hvac_mode(HVACMode.OFF)

    # --- regulation --------------------------------------------------------

    async def _async_control(self) -> None:
        """Work out what the real thermostats should do, and tell them."""
        if self._target_temp is None:
            return
        self._external = self._read_external()

        if self._hvac_mode == HVACMode.OFF or self._window_open:
            self._heating = False
            for entity_id in self._thermostats:
                await self._async_push_off(entity_id)
        elif self._external is None:
            if not self._fallback_logged:
                _LOGGER.warning(
                    "%s has no usable temperature, letting %s regulate on their own sensors",
                    self._sensor,
                    ", ".join(self._thermostats),
                )
                self._fallback_logged = True
            self._heating = True
            for entity_id in self._thermostats:
                await self._async_push_heat(entity_id, self._target_temp)
        else:
            self._fallback_logged = False
            self._heating = should_heat(
                self._external, self._target_temp, self._hysteresis, self._heating
            )
            for entity_id in self._thermostats:
                if self._heating:
                    await self._async_push_heat(entity_id, None)
                else:
                    await self._async_push_off(entity_id)

        self.async_write_ha_state()

    async def _async_push_heat(self, entity_id: str, temperature: float | None) -> None:
        """Ask one thermostat to heat; no temperature means its own maximum."""
        if (state := self.hass.states.get(entity_id)) is None:
            return
        if temperature is None:
            temperature = _as_float(state.attributes.get(ATTR_MAX_TEMP)) or DEFAULT_MAX_TEMP
        await self._async_push(entity_id, HVACMode.HEAT, temperature)

    async def _async_push_off(self, entity_id: str) -> None:
        """Ask one thermostat to stop heating."""
        if (state := self.hass.states.get(entity_id)) is None:
            return
        if HVACMode.OFF in (state.attributes.get(ATTR_HVAC_MODES) or []):
            await self._async_push(entity_id, HVACMode.OFF, None)
            return
        # No off mode on this device: park it at its own minimum instead.
        minimum = _as_float(state.attributes.get(ATTR_MIN_TEMP)) or DEFAULT_MIN_TEMP
        await self._async_push(entity_id, HVACMode.HEAT, minimum)

    async def _async_push(
        self, entity_id: str, hvac_mode: str, temperature: float | None
    ) -> None:
        """Send mode and setpoint to one thermostat, skipping what already matches."""
        state = self.hass.states.get(entity_id)
        if state is None or state.state == STATE_UNAVAILABLE:
            return

        previous = self._written.get(entity_id, (None, None))
        # Turning off leaves the setpoint alone, so keep remembering it.
        want_temp = previous[0] if temperature is None else temperature
        if self._written.get(entity_id) == (want_temp, hvac_mode):
            return
        # Remember before writing: our own writes come back as state events and
        # must not look like somebody turning the dial on the device.
        self._written[entity_id] = (want_temp, hvac_mode)

        if state.state != hvac_mode:
            await self._async_call(entity_id, SERVICE_SET_HVAC_MODE, {ATTR_HVAC_MODE: hvac_mode})
            state = self.hass.states.get(entity_id) or state
        if temperature is not None:
            current = _as_float(state.attributes.get(ATTR_TEMPERATURE))
            if current is None or abs(current - temperature) > EPSILON:
                await self._async_call(
                    entity_id, SERVICE_SET_TEMPERATURE, {ATTR_TEMPERATURE: temperature}
                )

    async def _async_call(self, entity_id: str, service: str, data: dict[str, Any]) -> None:
        """Call a climate service on one thermostat."""
        _LOGGER.debug("%s: %s %s", entity_id, service, data)
        await self.hass.services.async_call(
            CLIMATE_DOMAIN,
            service,
            {ATTR_ENTITY_ID: entity_id, **data},
            context=self._context,
        )

    def _read_external(self) -> float | None:
        """Read the external sensor, or None if it has nothing usable."""
        # shortcut: assumes the sensor reports in the unit this entity uses (°C);
        # add unit conversion if anyone ever runs this in a °F household.
        state = self.hass.states.get(self._sensor)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        return _as_float(state.state)

    # --- events ------------------------------------------------------------

    @callback
    def _async_sensor_changed(self, _event: Event) -> None:
        """React to a new external temperature."""
        self.hass.async_create_task(self._async_control())

    @callback
    def _async_reassert(self, _now: Any) -> None:
        """Re-send anything a thermostat silently dropped."""
        for entity_id, (temperature, hvac_mode) in list(self._written.items()):
            if (state := self.hass.states.get(entity_id)) is None:
                continue
            actual = _as_float(state.attributes.get(ATTR_TEMPERATURE))
            drifted = (hvac_mode is not None and state.state != hvac_mode) or (
                temperature is not None and actual is not None
                and abs(actual - temperature) > EPSILON
            )
            if drifted:
                _LOGGER.debug("%s drifted from what we wrote, sending again", entity_id)
                self._written.pop(entity_id, None)
        self.hass.async_create_task(self._async_control())

    @callback
    def _async_thermostat_changed(self, event: Event) -> None:
        """Adopt a setpoint somebody set on the device itself or in its app."""
        new_state = event.data.get("new_state")
        if new_state is None or new_state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return
        if new_state.entity_id not in self._written:
            # We have not taken control of this one yet; whatever it says now is
            # left over from before and must not count as a command.
            return
        written_temp = self._written[new_state.entity_id][0]

        changed = False
        # shortcut: a setpoint equal to the one we wrote is indistinguishable from
        # our own echo, so dialling exactly that value is not picked up.
        temperature = _as_float(new_state.attributes.get(ATTR_TEMPERATURE))
        if (
            temperature is not None
            and written_temp is not None
            and abs(temperature - written_temp) > EPSILON
            and self._attr_min_temp <= temperature <= self._attr_max_temp
        ):
            _LOGGER.debug("%s was set to %s, taking that as the new target",
                          new_state.entity_id, temperature)
            self._target_temp = temperature
            self._preset_mode = PRESET_NONE
            changed = True
        if new_state.state == HVACMode.HEAT and self._hvac_mode == HVACMode.OFF:
            self._hvac_mode = HVACMode.HEAT
            changed = True

        if changed:
            self._written.clear()
            self.hass.async_create_task(self._async_control())

    @callback
    def _async_window_changed(self, _event: Event) -> None:
        """Start, keep or drop the delay before the window state takes effect."""
        open_now = windows_open(self._window_states())
        if open_now == self._window_open:
            # Flipped back before the delay was up.
            self._cancel_window_timer()
            return
        if self._window_pending == open_now:
            return
        self._cancel_window_timer()
        self._window_pending = open_now
        delay = self._open_delay if open_now else self._close_delay
        self._window_timer = async_call_later(self.hass, delay, self._async_window_timeout)

    @callback
    def _async_window_timeout(self, _now: Any) -> None:
        """The window has held its state long enough."""
        self._window_timer = None
        if self._window_pending is None:
            return
        self._window_open = self._window_pending
        self._window_pending = None
        self.hass.async_create_task(self._async_control())

    @callback
    def _cancel_window_timer(self) -> None:
        """Drop a pending window delay."""
        if self._window_timer is not None:
            self._window_timer()
            self._window_timer = None
        self._window_pending = None

    def _window_states(self) -> list[str]:
        """Current states of all window sensors."""
        return [
            state.state
            for entity_id in self._windows
            if (state := self.hass.states.get(entity_id)) is not None
        ]


def _as_float(value: Any) -> float | None:
    """Return value as a float, or None if it is not a number."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
