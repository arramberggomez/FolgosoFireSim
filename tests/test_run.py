"""Tests for run.py (only the parts that don't need Docker)."""

import json

import pytest

from burnprob.read_files import WeatherDay, WindHour, read_weather, read_wind
from run import (
    DEFAULT_SETTINGS,
    DEFAULT_WEATHER,
    DEFAULT_WIND,
    _simulation_duration_hours,
    _write_weather,
    _write_wind,
    combine_campaign,
    perturb_weather,
    perturb_wind,
)


def make_day():
    return WeatherDay(7, 14, 0.5, 500, 1400, 18.0, 35.0, 80.0, 20.0, 769.0)


def test_zero_offsets_keep_weather():
    day = make_day()
    [new] = perturb_weather([day], 0.0, 0.0)
    assert new.min_temp_c == day.min_temp_c
    assert new.max_humidity_pct == pytest.approx(day.max_humidity_pct, abs=0.01)
    assert new.min_humidity_pct == pytest.approx(day.min_humidity_pct, abs=0.01)


def test_warmer_day_is_drier():
    day = make_day()
    [new] = perturb_weather([day], 3.0, 0.0)
    assert new.max_temp_c == day.max_temp_c + 3.0
    assert new.min_humidity_pct < day.min_humidity_pct


def test_wind_only_changes_speed():
    hour = WindHour(7, 14, 1500, 10.0, 120.0, 50.0)
    [new] = perturb_wind([hour], 1.5)
    assert new.speed_kmh == 15
    assert new.direction_deg == hour.direction_deg
    assert new.cloud_cover_pct == hour.cloud_cover_pct


def test_duration_of_folgoso_case():
    # 14 July 15:00 to 23 July 15:00
    assert _simulation_duration_hours(DEFAULT_SETTINGS) == 216


def test_weather_file_round_trip(tmp_path):
    weather = read_weather(DEFAULT_WEATHER)
    path = tmp_path / "weather.wtr"
    _write_weather(path, weather)
    assert read_weather(path) == weather


def test_wind_file_round_trip(tmp_path):
    wind = read_wind(DEFAULT_WIND)
    path = tmp_path / "wind.wnd"
    _write_wind(path, wind)
    assert read_wind(path) == wind


def test_combine_skips_incomplete_runs(tmp_path):
    (tmp_path / "run_0000/Output").mkdir(parents=True)
    result = combine_campaign(tmp_path)

    assert result["status"] == "skipped"
    assert result["valid_runs"] == 0
    summary = json.loads((tmp_path / "combine_summary.json").read_text())
    assert summary["skipped_runs"] == 1
