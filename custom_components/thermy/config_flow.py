"""Config and options flow for the Thermy integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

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
    DEFAULT_TEMP_STEP,
    DEFAULT_WINDOW_CLOSE_DELAY,
    DEFAULT_WINDOW_OPEN_DELAY,
    DOMAIN,
)


def _number(
    minimum: float, maximum: float, step: float, unit: str
) -> selector.NumberSelector:
    """A plain number box."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=step,
            unit_of_measurement=unit,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _schema(current: dict[str, Any], *, with_name: bool) -> vol.Schema:
    """Build the form, pre-filled with the current configuration."""
    fields: dict[Any, Any] = {}
    if with_name:
        fields[
            vol.Required(CONF_NAME, description={"suggested_value": current.get(CONF_NAME)})
        ] = selector.TextSelector()
    fields[
        vol.Required(CONF_CLIMATE_ENTITIES, default=current.get(CONF_CLIMATE_ENTITIES, []))
    ] = selector.EntitySelector(
        selector.EntitySelectorConfig(domain="climate", multiple=True)
    )
    fields[
        vol.Required(
            CONF_SENSOR, description={"suggested_value": current.get(CONF_SENSOR)}
        )
    ] = selector.EntitySelector(
        selector.EntitySelectorConfig(domain=["sensor", "number", "input_number"])
    )
    fields[
        vol.Optional(CONF_WINDOW_SENSORS, default=current.get(CONF_WINDOW_SENSORS, []))
    ] = selector.EntitySelector(
        selector.EntitySelectorConfig(
            domain=["binary_sensor", "input_boolean", "group"], multiple=True
        )
    )
    fields[vol.Required(CONF_HYSTERESIS, default=current.get(CONF_HYSTERESIS, DEFAULT_HYSTERESIS))] = _number(0.1, 5, 0.1, "K")
    fields[vol.Required(CONF_WINDOW_OPEN_DELAY, default=current.get(CONF_WINDOW_OPEN_DELAY, DEFAULT_WINDOW_OPEN_DELAY))] = _number(0, 3600, 10, "s")
    fields[vol.Required(CONF_WINDOW_CLOSE_DELAY, default=current.get(CONF_WINDOW_CLOSE_DELAY, DEFAULT_WINDOW_CLOSE_DELAY))] = _number(0, 3600, 10, "s")
    fields[vol.Required(CONF_MIN_TEMP, default=current.get(CONF_MIN_TEMP, DEFAULT_MIN_TEMP))] = _number(0, 35, 0.5, "°C")
    fields[vol.Required(CONF_MAX_TEMP, default=current.get(CONF_MAX_TEMP, DEFAULT_MAX_TEMP))] = _number(0, 35, 0.5, "°C")
    fields[vol.Required(CONF_TEMP_STEP, default=current.get(CONF_TEMP_STEP, DEFAULT_TEMP_STEP))] = _number(0.1, 1, 0.1, "K")
    fields[vol.Required(CONF_COMFORT_TEMP, default=current.get(CONF_COMFORT_TEMP, DEFAULT_COMFORT_TEMP))] = _number(5, 30, 0.5, "°C")
    fields[vol.Required(CONF_ECO_TEMP, default=current.get(CONF_ECO_TEMP, DEFAULT_ECO_TEMP))] = _number(5, 30, 0.5, "°C")
    fields[vol.Required(CONF_SUPER_ECO_TEMP, default=current.get(CONF_SUPER_ECO_TEMP, DEFAULT_SUPER_ECO_TEMP))] = _number(5, 30, 0.5, "°C")
    return vol.Schema(fields)


def _errors(user_input: dict[str, Any]) -> dict[str, str]:
    """Check what the form cannot check itself."""
    if user_input[CONF_MIN_TEMP] >= user_input[CONF_MAX_TEMP]:
        return {"base": "temp_range"}
    return {}


class ExternalThermostatConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create a thermostat."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for everything in one form."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if not (errors := _errors(user_input)):
                return self.async_create_entry(
                    title=user_input[CONF_NAME], data=user_input
                )
        return self.async_show_form(
            step_id="user",
            data_schema=_schema(user_input or {}, with_name=True),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: Any) -> OptionsFlow:
        """Get the options flow."""
        return ExternalThermostatOptionsFlow()


class ExternalThermostatOptionsFlow(OptionsFlow):
    """Change an existing thermostat."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the same form again, minus the name."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if not (errors := _errors(user_input)):
                return self.async_create_entry(data=user_input)
        current = {**self.config_entry.data, **self.config_entry.options, **(user_input or {})}
        return self.async_show_form(
            step_id="init",
            data_schema=_schema(current, with_name=False),
            errors=errors,
        )
