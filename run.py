"""Run reproducible FARSITE simulations with perturbed weather inputs."""

from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import datetime, timezone
import json
import logging
import shutil
import subprocess
from pathlib import Path

from burnprob.combine import combine_burn_probability
from burnprob.generate_offsets import (
    calculate_dew_point,
    calculate_relative_humidity,
    generate_dew_point_offset,
    generate_temperature_offset,
    generate_wind_speed_factor,
)
from burnprob.read_files import WeatherDay, WindHour, read_weather, read_wind


PROJECT_DIR = Path(__file__).resolve().parent
CASE_DIR = PROJECT_DIR / "02-Folgoso_de_Courel"
DEFAULT_WEATHER = CASE_DIR / "Input/GIS_themes/FolgosoDeCourel_weather.wtr"
DEFAULT_WIND = CASE_DIR / "Input/GIS_themes/FolgosoDeCourel_wind.wnd"
DEFAULT_SETTINGS = CASE_DIR / "Settings_simulacio.txt"
DEFAULT_IMAGE = "folgoso-firesim"
logger = logging.getLogger("burnprob")


def perturb_weather(
    weather: list[WeatherDay], temperature_offset: float, dew_point_offset: float
) -> list[WeatherDay]:
    """Apply one temperature and dew-point shift consistently to all days."""
    perturbed = []
    for day in weather:
        morning_dew_point = calculate_dew_point(day.min_temp_c, day.max_humidity_pct)
        afternoon_dew_point = calculate_dew_point(day.max_temp_c, day.min_humidity_pct)
        min_temp = day.min_temp_c + temperature_offset
        max_temp = day.max_temp_c + temperature_offset
        max_humidity = calculate_relative_humidity(
            min_temp, morning_dew_point + dew_point_offset
        )
        min_humidity = calculate_relative_humidity(
            max_temp, afternoon_dew_point + dew_point_offset
        )
        perturbed.append(
            replace(
                day,
                min_temp_c=min_temp,
                max_temp_c=max_temp,
                max_humidity_pct=max_humidity,
                min_humidity_pct=min_humidity,
            )
        )
    return perturbed


def perturb_wind(wind: list[WindHour], speed_factor: float) -> list[WindHour]:
    """Scale every hourly wind speed, preserving direction and cloud cover."""
    return [replace(hour, speed_kmh=round(hour.speed_kmh * speed_factor)) for hour in wind]


def _write_weather(path: Path, weather: list[WeatherDay]) -> None:
    with path.open("w", encoding="ascii", newline="\n") as stream:
        for day in weather:
            stream.write(
                f"{day.month} {day.day} {day.precipitation_mm:.3f} "
                f"{day.hour_of_min_temp} {day.hour_of_max_temp} "
                f"{day.min_temp_c:.3f} {day.max_temp_c:.3f} "
                f"{day.max_humidity_pct:.3f} {day.min_humidity_pct:.3f} "
                f"{day.elevation_m:.3f}\n"
            )


def _write_wind(path: Path, wind: list[WindHour]) -> None:
    with path.open("w", encoding="ascii", newline="\n") as stream:
        for hour in wind:
            stream.write(
                f"{hour.month:02d} {hour.day:02d} {hour.hour:03d} "
                f"{hour.speed_kmh:g} {hour.direction_deg:g} {hour.cloud_cover_pct:g}\n"
            )


def _prepare_run_directory(
    run_dir: Path,
    weather: list[WeatherDay],
    wind: list[WindHour],
    settings_path: Path,
    temperature_offset: float,
    dew_point_offset: float,
    wind_speed_factor: float,
) -> None:
    """Copy immutable FARSITE inputs and write run-specific files/settings."""
    run_dir.mkdir(parents=True, exist_ok=False)
    shutil.copytree(CASE_DIR / "Input", run_dir / "Input")
    output_dir = run_dir / "Output"
    output_dir.mkdir()

    _write_weather(
        run_dir / "Input/GIS_themes/FolgosoDeCourel_weather.wtr",
        perturb_weather(weather, temperature_offset, dew_point_offset),
    )
    _write_wind(
        run_dir / "Input/GIS_themes/FolgosoDeCourel_wind.wnd",
        perturb_wind(wind, wind_speed_factor),
    )

    settings = settings_path.read_text(encoding="utf-8")
    (run_dir / "Settings_simulacio.txt").write_text(settings, encoding="utf-8")


def _build_docker_image(image: str, dockerfile: Path) -> None:
    subprocess.run(
        [
            "docker", "build", "--tag", image,
            "--file", str(dockerfile), str(PROJECT_DIR),
        ],
        check=True,
    )


def run_farsite(run_dir: Path, image: str = DEFAULT_IMAGE) -> subprocess.CompletedProcess[str]:
    """Run the configured FARSITE command in Docker, mounting this run's files."""
    return subprocess.run(
        [
            "docker", "run", "--rm",
            "--mount", f"type=bind,source={run_dir.resolve()},target=/workspace",
            "--workdir", "/workspace",
            image,
            "-i", "Settings_simulacio.txt",
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def main(
    weather_path: str | Path = DEFAULT_WEATHER,
    wind_path: str | Path = DEFAULT_WIND,
    num_iterations: int = 3,
    output_dir: str | Path | None = None,
    image: str = DEFAULT_IMAGE,
    dockerfile: str | Path = PROJECT_DIR / "Dockerfile",
) -> list[dict]:
    """Build the FARSITE image and run each perturbation in an isolated folder."""
    if num_iterations < 1:
        raise ValueError("num_iterations must be at least 1")

    weather = read_weather(weather_path)
    wind = read_wind(wind_path)
    if not weather or not wind:
        raise ValueError("Weather and wind input files must contain at least one record")

    if output_dir is None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        campaign_dir = PROJECT_DIR / "runs" / stamp
    else:
        campaign_dir = Path(output_dir).expanduser().resolve()
    campaign_dir.mkdir(parents=True, exist_ok=False)

    _build_docker_image(image, Path(dockerfile).resolve())

    results = []
    for run_num in range(num_iterations):
        temperature_offset = generate_temperature_offset(run_num)
        dew_point_offset = generate_dew_point_offset(run_num)
        wind_speed_factor = generate_wind_speed_factor(run_num)
        run_dir = campaign_dir / f"run_{run_num:04d}"
        _prepare_run_directory(
            run_dir,
            weather,
            wind,
            DEFAULT_SETTINGS,
            temperature_offset,
            dew_point_offset,
            wind_speed_factor,
        )

        process = run_farsite(run_dir, image=image)
        (run_dir / "farsite.log").write_text(process.stdout or "", encoding="utf-8")
        required_outputs = [
            run_dir / "Output/shape.shp",
            run_dir / "Output/vector.VCT",
            run_dir / "Output/raster.toa",
        ]
        missing_outputs = [
            str(path.relative_to(run_dir))
            for path in required_outputs
            if not path.is_file()
        ]
        success = process.returncode == 0 and not missing_outputs
        result = {
            "run": run_num,
            "status": "success" if success else "failed",
            "returncode": process.returncode,
            "missing_outputs": missing_outputs,
            "temperature_offset_c": temperature_offset,
            "dew_point_offset_c": dew_point_offset,
            "wind_speed_factor": wind_speed_factor,
            "directory": str(run_dir),
        }
        results.append(result)
        logger.info(
            "Run %d: %s (exit %d; missing outputs: %s)",
            run_num,
            result["status"],
            process.returncode,
            ", ".join(missing_outputs) or "none",
        )

    if all(result["status"] == "success" for result in results):
        try:
            probability_map = combine_burn_probability(
                [result["directory"] for result in results],
                campaign_dir / "burn_probability.tif",
                CASE_DIR / "Input/ASCII_files/FolgosoDeCourel_23_07_2022_1246.prj",
            )
            logger.info("Probability map saved to %s", probability_map["path"])
        except Exception as error:
            probability_map = {"status": "failed", "error": str(error)}
            logger.exception("Could not create the probability map")
    else:
        probability_map = {
            "status": "skipped",
            "reason": "At least one simulation failed or did not produce all required outputs",
        }

    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "runs": results,
        "probability_map": probability_map,
    }
    (campaign_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    if probability_map["status"] == "failed":
        raise RuntimeError(probability_map["error"])
    return results


def combine_campaign(campaign_dir: str | Path) -> dict:
    """Create a probability map from an already completed campaign directory."""
    campaign_dir = Path(campaign_dir).expanduser().resolve()
    run_directories = sorted(
        path for path in campaign_dir.glob("run_*") if path.is_dir()
    )
    if not run_directories:
        raise ValueError(f"No run directories found in campaign: {campaign_dir}")
    missing_rasters = [
        str(path / "Output/raster.toa")
        for path in run_directories
        if not (path / "Output/raster.toa").is_file()
    ]
    if missing_rasters:
        raise FileNotFoundError(
            "Cannot combine an incomplete campaign; missing raster(s): "
            + ", ".join(missing_rasters)
        )

    probability_map = combine_burn_probability(
        run_directories,
        campaign_dir / "burn_probability.tif",
        CASE_DIR / "Input/ASCII_files/FolgosoDeCourel_23_07_2022_1246.prj",
    )
    manifest_path = campaign_dir / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = {"runs": [{"directory": str(path)} for path in run_directories]}
    manifest["probability_map"] = probability_map
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return probability_map


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--combine-only",
        type=Path,
        metavar="CAMPAIGN_DIR",
        help="combine an existing campaign without rerunning FARSITE",
    )
    parser.add_argument("--iterations", type=int, default=3)
    parser.add_argument("--weather", type=Path, default=DEFAULT_WEATHER)
    parser.add_argument("--wind", type=Path, default=DEFAULT_WIND)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--image", default=DEFAULT_IMAGE)
    parser.add_argument("--dockerfile", type=Path, default=PROJECT_DIR / "Dockerfile")
    return parser.parse_args()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    args = _parse_args()
    if args.combine_only:
        map_result = combine_campaign(args.combine_only)
        logger.info("Probability map saved to %s", map_result["path"])
        raise SystemExit(0)
    run_results = main(
        weather_path=args.weather,
        wind_path=args.wind,
        num_iterations=args.iterations,
        output_dir=args.output_dir,
        image=args.image,
        dockerfile=args.dockerfile,
    )
    if any(result["status"] != "success" for result in run_results):
        raise SystemExit(1)
