"""Constants for the Thermy integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "thermy"

CONF_CLIMATE_ENTITIES = "climate_entities"
CONF_SENSOR = "sensor"
CONF_WINDOW_SENSORS = "window_sensors"
CONF_HYSTERESIS = "hysteresis"
CONF_WINDOW_OPEN_DELAY = "window_open_delay"
CONF_WINDOW_CLOSE_DELAY = "window_close_delay"
CONF_MIN_TEMP = "min_temp"
CONF_MAX_TEMP = "max_temp"
CONF_TEMP_STEP = "temp_step"
CONF_COMFORT_TEMP = "comfort_temp"
CONF_ECO_TEMP = "eco_temp"
CONF_SUPER_ECO_TEMP = "super_eco_temp"

DEFAULT_HYSTERESIS = 0.3
DEFAULT_WINDOW_OPEN_DELAY = 60
DEFAULT_WINDOW_CLOSE_DELAY = 60
DEFAULT_MIN_TEMP = 5.0
DEFAULT_MAX_TEMP = 30.0
DEFAULT_TEMP_STEP = 0.5
DEFAULT_TARGET_TEMP = 20.0
DEFAULT_COMFORT_TEMP = 21.0
DEFAULT_ECO_TEMP = 19.0
DEFAULT_SUPER_ECO_TEMP = 16.0

# No such preset in Home Assistant core, so it carries our own translation.
PRESET_SUPER_ECO = "super_eco"

# A Thread/Matter write can get lost without an error, so re-check now and then.
REASSERT_INTERVAL = timedelta(minutes=15)
