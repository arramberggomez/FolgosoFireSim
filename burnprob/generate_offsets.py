"""
This file handles the logic for randomly altering the weather conditions of the fire
We have selected to alter the following variables:
    1. Temperature
    2. Dew Point
    3. Wind Speed
Note that when using these functions, we need to pass a new value for 
run_num each time otherwise we will just generate the same offsets each time
since we will be using these inside a for loop probably, just pass the iteration num
"""
import numpy as np
import math


# Magnus formula coefficients (Sonntag 1990, for dew point calculations)
MAGNUS_A = 17.62      # dimensionless
MAGNUS_B = 243.12     # °C

# FARSITE rejects a relative humidity of 100 %, so we never write more than this
MAX_RELATIVE_HUMIDITY = 99.0


# Fixed seeds generated with np.random.SeedSequence().entropy
TEMPERATURE_SEED = 13544120462219775242073823499953701847
DEW_POINT_SEED = 130945456509152892764039293494508351168
WIND_SPEED_SEED = 212875373463243069808126632261338475700


def generate_temperature_offset(
    run_num: int,
    seed: int = TEMPERATURE_SEED,
    standard_deviation_celsius: float = 2.0,
) -> float:
    """
    Draw a random temperature offset (in C) for one simulation run.
    The offset is drawn from a normal distribution centred on 0 
    Downstream, this value is added to the actual temperature for the day
    """
    rng = np.random.default_rng([seed, run_num])
    temperature_offset_celsius = rng.normal(loc=0.0, scale=standard_deviation_celsius)
    return round(float(temperature_offset_celsius), 3)


def generate_dew_point_offset(
    run_num: int,
    seed: int = DEW_POINT_SEED,
    standard_deviation_celsius: float = 2.0,
) -> float:
    """
    Draw a random dew point offset (in C) for one simulation run.
    The offset is drawn from a normal distribution centred on 0 
    Downstream, this value is added to the actual dew point for the day
    """
    rng = np.random.default_rng([seed, run_num])
    dew_point_offset_celsius = rng.normal(loc=0.0, scale=standard_deviation_celsius)
    return round(float(dew_point_offset_celsius), 3)



def generate_wind_speed_factor(
    run_num: int,
    seed: int = WIND_SPEED_SEED,
    standard_deviation_fraction: float = 0.25,
) -> float:
    """
    Draw a random wind speed multiplier for one simulation run.
    Every wind speed in the wind file is multiplied by this factor, so the
    whole stream gets stronger or weaker while keeping its hourly pattern.
    The factor is drawn from a lognormal distribution centred on 1, so it is
    always positive and a 25% increase is as likely as a 20% decrease.
    """
    rng = np.random.default_rng([seed, run_num])
    return float(rng.lognormal(mean=0.0, sigma=standard_deviation_fraction))


def calculate_dew_point(temperature_celsius: float, relative_humidity_percent: float) -> float:
    """
    Calculate the dew point (in C) from temperature and relative humidity using the Magnus approximation.
    """
    if not 0 < relative_humidity_percent <= 100:
        raise ValueError(f"Relative humidity must be in (0, 100], got {relative_humidity_percent}")

    gamma = (
        math.log(relative_humidity_percent / 100.0)
        + MAGNUS_A * temperature_celsius / (MAGNUS_B + temperature_celsius)
    )
    return round(MAGNUS_B * gamma / (MAGNUS_A - gamma), 3)


def calculate_relative_humidity(temperature_celsius: float, dew_point_celsius: float) -> float:
    """
    Calculate relative humidity (in %) from temperature and dew point.
    The result is capped at MAX_RELATIVE_HUMIDITY.
    """
    relative_humidity = 100.0 * math.exp(
        MAGNUS_A * dew_point_celsius / (MAGNUS_B + dew_point_celsius)
        - MAGNUS_A * temperature_celsius / (MAGNUS_B + temperature_celsius)
    )
    return round(min(relative_humidity, MAX_RELATIVE_HUMIDITY), 3)

