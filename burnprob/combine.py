"""Read FARSITE arrival-time rasters and write burn-probability GeoTIFFs."""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class FarsiteGrid:
    north: float
    south: float
    east: float
    west: float
    rows: int
    cols: int


def read_farsite_toa(path: str | Path) -> tuple[FarsiteGrid, np.ndarray]:
    """Read FARSITE's ASCII .toa raster (six-line header, then cell values)."""
    path = Path(path)
    with path.open(encoding="ascii") as stream:
        header: dict[str, str] = {}
        for _ in range(6):
            line = stream.readline()
            if not line:
                raise ValueError(f"Incomplete raster header: {path}")
            key, separator, value = line.partition(":")
            if not separator:
                raise ValueError(f"Invalid raster header line in {path}: {line!r}")
            header[key.strip().lower()] = value.strip()
        required = {"north", "south", "east", "west", "rows", "cols"}
        if set(header) != required:
            raise ValueError(f"Unexpected raster header keys in {path}: {sorted(header)}")
        grid = FarsiteGrid(
            north=float(header["north"]),
            south=float(header["south"]),
            east=float(header["east"]),
            west=float(header["west"]),
            rows=int(header["rows"]),
            cols=int(header["cols"]),
        )
        if grid.rows <= 0 or grid.cols <= 0:
            raise ValueError(f"Invalid raster dimensions in {path}: {grid.rows}x{grid.cols}")
        if not (grid.north > grid.south and grid.east > grid.west):
            raise ValueError(f"Invalid raster extent in {path}: {grid}")
        values = np.fromiter(
            (float(token) for line in stream for token in line.split()),
            dtype=np.float32,
        )

    expected_cells = grid.rows * grid.cols
    if values.size != expected_cells:
        raise ValueError(
            f"Raster {path} has {values.size} values; expected {expected_cells} "
            f"({grid.rows} rows x {grid.cols} columns)"
        )
    if not np.isfinite(values).all():
        raise ValueError(f"Raster contains non-finite cell values: {path}")
    if np.any(values < -1):
        raise ValueError(f"Raster contains an unknown negative value below -1: {path}")
    return grid, values.reshape((grid.rows, grid.cols))


def _same_grid(first: FarsiteGrid, other: FarsiteGrid, path: Path) -> None:
    if first.rows != other.rows or first.cols != other.cols:
        raise ValueError(f"Raster dimensions do not match: {path}")
    for field in ("north", "south", "east", "west"):
        if not math.isclose(getattr(first, field), getattr(other, field), abs_tol=1e-6):
            raise ValueError(f"Raster {field} does not match in {path}")


def combine_burn_probability(
    run_directories: list[str | Path],
    output_path: str | Path,
    projection_path: str | Path,
) -> dict:
    """Aggregate completed run .toa files and write cell probabilities [0, 1].

    In FARSITE's time-of-arrival output, -1 means that a cell did not burn;
    zero or a positive arrival time means that it burned.
    """
    if not run_directories:
        raise ValueError("At least one completed run is required to make a probability map")

    raster_paths = [Path(directory) / "Output/raster.toa" for directory in run_directories]
    missing = [str(path) for path in raster_paths if not path.is_file()]
    if missing:
        raise FileNotFoundError("Missing FARSITE arrival-time raster(s): " + ", ".join(missing))

    grid, first_values = read_farsite_toa(raster_paths[0])
    burned_count = (first_values != -1).astype(np.uint32)
    for path in raster_paths[1:]:
        other_grid, values = read_farsite_toa(path)
        _same_grid(grid, other_grid, path)
        burned_count += (values != -1)

    probabilities = burned_count.astype(np.float32) / np.float32(len(raster_paths))
    projection_path = Path(projection_path)
    projection_wkt = projection_path.read_text(encoding="ascii").strip()
    if not projection_wkt:
        raise ValueError(f"Projection file is empty: {projection_path}")

    # Imported here so reading/inspecting .toa files only needs NumPy.
    try:
        import rasterio
        from rasterio.transform import from_origin
    except ImportError as error:
        raise RuntimeError(
            "Writing the GeoTIFF requires rasterio. Install project dependencies "
            "with: python -m pip install -r requirements.txt"
        ) from error

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    transform = from_origin(
        grid.west,
        grid.north,
        (grid.east - grid.west) / grid.cols,
        (grid.north - grid.south) / grid.rows,
    )
    profile = {
        "driver": "GTiff",
        "height": grid.rows,
        "width": grid.cols,
        "count": 1,
        "dtype": "float32",
        "crs": rasterio.crs.CRS.from_wkt(projection_wkt),
        "transform": transform,
        "compress": "deflate",
    }
    with rasterio.open(output_path, "w", **profile) as dataset:
        dataset.write(probabilities, 1)
        dataset.set_band_description(1, "Burn probability")
        dataset.update_tags(
            method="burned runs / completed runs",
            burned_cell_rule="FARSITE .toa value >= 0; -1 means unburned",
            completed_runs=str(len(raster_paths)),
        )

    return {
        "status": "success",
        "path": str(output_path),
        "completed_runs": len(raster_paths),
        "rows": grid.rows,
        "cols": grid.cols,
        "min_probability": float(probabilities.min()),
        "max_probability": float(probabilities.max()),
    }
