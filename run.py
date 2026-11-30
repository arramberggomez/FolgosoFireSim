"""Run reproducible FARSITE simulations with perturbed weather inputs."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
import json
import logging
import shutil
import subprocess
from pathlib import Path

from burnprob.combine import combine_burn_probability_snapshots, read_farsite_toa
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


def _simulation_duration_hours(settings_path: str | Path) -> float:
    """Read the configured FARSITE start/end timestamps and return duration."""
    settings = {}
    for line in Path(settings_path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        settings[key.strip().lower()] = value.strip()

    def timestamp(prefix: str) -> datetime:
        hour_value = int(settings[prefix + "hour"])
        hour = hour_value // 100 if hour_value >= 100 else hour_value
        minute = hour_value % 100 if hour_value >= 100 else 0
        minute += int(settings.get(prefix + "min", "0"))
        return datetime(
            2000,
            int(settings[prefix + "month"]),
            int(settings[prefix + "day"]),
            hour,
            minute,
        )

    start = timestamp("start")
    end = timestamp("end")
    while end <= start:
        end = end.replace(year=end.year + 1)
    return (end - start).total_seconds() / 3600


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
    probability_step_hours: float = 24,
) -> list[dict]:
    """Build the FARSITE image and run each perturbation in an isolated folder."""
    if num_iterations < 1:
        raise ValueError("num_iterations must be at least 1")
    if probability_step_hours <= 0:
        raise ValueError("probability_step_hours must be positive")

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
            probability_map = combine_burn_probability_snapshots(
                [result["directory"] for result in results],
                campaign_dir,
                CASE_DIR / "Input/ASCII_files/FolgosoDeCourel_23_07_2022_1246.prj",
                duration_hours=_simulation_duration_hours(DEFAULT_SETTINGS),
                interval_hours=probability_step_hours,
            )
            logger.info(
                "Final probability map saved to %s; created %d time snapshots",
                probability_map["path"],
                len(probability_map["snapshots"]),
            )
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


def combine_campaign(
    campaign_dir: str | Path, probability_step_hours: float = 24
) -> dict:
    """Combine valid runs, skipping incomplete or malformed FARSITE outputs."""
    campaign_dir = Path(campaign_dir).expanduser().resolve()
    run_directories = sorted(
        path for path in campaign_dir.glob("run_*") if path.is_dir()
    )
    required_outputs = (
        "Output/shape.shp",
        "Output/shape.shx",
        "Output/shape.dbf",
        "Output/vector.VCT",
        "Output/raster.toa",
    )
    checked_runs = []
    skipped_runs = []
    for run_dir in run_directories:
        missing = [
            relative_path
            for relative_path in required_outputs
            if not (run_dir / relative_path).is_file()
            or (run_dir / relative_path).stat().st_size == 0
        ]
        if missing:
            skipped_runs.append(
                {"run": run_dir.name, "reason": "missing or empty: " + ", ".join(missing)}
            )
            continue
        try:
            grid, _ = read_farsite_toa(run_dir / "Output/raster.toa")
        except Exception as error:
            skipped_runs.append(
                {"run": run_dir.name, "reason": f"invalid Output/raster.toa: {error}"}
            )
            continue
        checked_runs.append((run_dir, grid))

    # Pick the most common raster grid, so an isolated malformed/misconfigured
    # run cannot determine the grid used by the whole probability map.
    def grid_signature(grid) -> tuple:
        return (
            grid.rows,
            grid.cols,
            round(grid.north, 6),
            round(grid.south, 6),
            round(grid.east, 6),
            round(grid.west, 6),
        )

    signatures = Counter(grid_signature(grid) for _, grid in checked_runs)
    target_grid = signatures.most_common(1)[0][0] if signatures else None
    valid_runs = []
    for run_dir, grid in checked_runs:
        if grid_signature(grid) == target_grid:
            valid_runs.append(run_dir)
        else:
            skipped_runs.append(
                {"run": run_dir.name, "reason": "raster grid differs from the campaign grid"}
            )

    summary = {
        "campaign_dir": str(campaign_dir),
        "found_runs": len(run_directories),
        "valid_runs": len(valid_runs),
        "skipped_runs": len(skipped_runs),
        "valid_run_names": [path.name for path in valid_runs],
        "skipped": skipped_runs,
    }

    if valid_runs:
        try:
            probability_map = combine_burn_probability_snapshots(
                valid_runs,
                campaign_dir,
                CASE_DIR / "Input/ASCII_files/FolgosoDeCourel_23_07_2022_1246.prj",
                duration_hours=_simulation_duration_hours(DEFAULT_SETTINGS),
                interval_hours=probability_step_hours,
            )
            probability_map.update(
                {
                    "found_runs": len(run_directories),
                    "valid_runs": len(valid_runs),
                    "skipped_runs": skipped_runs,
                }
            )
        except Exception as error:
            probability_map = {
                "status": "failed",
                "path": None,
                "found_runs": len(run_directories),
                "valid_runs": len(valid_runs),
                "skipped_runs": skipped_runs,
                "error": str(error),
            }
    else:
        probability_map = {
            "status": "skipped",
            "path": None,
            "found_runs": len(run_directories),
            "valid_runs": 0,
            "skipped_runs": skipped_runs,
            "reason": "No run had all required non-empty outputs and a valid TOA raster",
        }

    summary["probability_map"] = probability_map.get("path")
    summary["status"] = probability_map["status"]
    if probability_map.get("error"):
        summary["error"] = probability_map["error"]
    (campaign_dir / "combine_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    for skipped in skipped_runs:
        logger.warning("Skipping %s: %s", skipped["run"], skipped["reason"])
    logger.info(
        "Combine summary: %d/%d valid simulations; %d skipped",
        len(valid_runs),
        len(run_directories),
        len(skipped_runs),
    )
    manifest_path = campaign_dir / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = {"runs": [{"directory": str(path)} for path in run_directories]}
    manifest["probability_map"] = probability_map
    manifest["combine_summary"] = summary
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
    parser.add_argument(
        "--probability-step-hours",
        type=float,
        default=24,
        help="hours between cumulative probability map snapshots (default: 24)",
    )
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
        map_result = combine_campaign(
            args.combine_only, probability_step_hours=args.probability_step_hours
        )
        logger.info(
            "Combine finished: %d/%d valid simulations; %d skipped",
            map_result["valid_runs"],
            map_result["found_runs"],
            len(map_result["skipped_runs"]),
        )
        if map_result["status"] == "success":
            logger.info(
                "Final probability map saved to %s; created %d time snapshots",
                map_result["path"],
                len(map_result["snapshots"]),
            )
            raise SystemExit(0)
        if map_result["status"] == "skipped":
            logger.error("No valid simulations; no probability maps were created")
        else:
            logger.error("Probability map creation failed: %s", map_result.get("error"))
        raise SystemExit(1)
    run_results = main(
        weather_path=args.weather,
        wind_path=args.wind,
        num_iterations=args.iterations,
        output_dir=args.output_dir,
        image=args.image,
        dockerfile=args.dockerfile,
        probability_step_hours=args.probability_step_hours,
    )
    if any(result["status"] != "success" for result in run_results):
        raise SystemExit(1)
