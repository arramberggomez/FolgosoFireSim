"""Tests for burnprob/generate_offsets.py."""

import pytest

from burnprob.generate_offsets import (
    calculate_dew_point,
    calculate_relative_humidity,
    generate_dew_point_offset,
    generate_temperature_offset,
    generate_wind_speed_factor,
)


def test_same_run_gives_same_offsets():
    assert generate_temperature_offset(5) == generate_temperature_offset(5)
    assert generate_dew_point_offset(5) == generate_dew_point_offset(5)
    assert generate_wind_speed_factor(5) == generate_wind_speed_factor(5)


def test_different_runs_give_different_offsets():
    assert generate_temperature_offset(1) != generate_temperature_offset(2)
    assert generate_wind_speed_factor(1) != generate_wind_speed_factor(2)


def test_wind_factor_is_positive():
    assert all(generate_wind_speed_factor(i) > 0 for i in range(200))


def test_dew_point_round_trip():
    dew_point = calculate_dew_point(25.0, 40.0)
    assert calculate_relative_humidity(25.0, dew_point) == pytest.approx(40.0, abs=0.01)


def test_humidity_capped_at_99():
    # FARSITE does not accept 100 %
    assert calculate_relative_humidity(20.0, 25.0) == pytest.approx(99.0)
    assert calculate_relative_humidity(20.0, 19.9) == pytest.approx(99.0)


def test_invalid_humidity_raises():
    with pytest.raises(ValueError):
        calculate_dew_point(20.0, 0)
