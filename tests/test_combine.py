"""Tests for burnprob/combine.py."""

import numpy as np
import pytest

from burnprob.combine import combine_burn_probability_snapshots, read_farsite_toa

HEADER = "north: 100\nsouth: 0\neast: 200\nwest: 0\nrows: 2\ncols: 2\n"


def write_run(base, name, values):
    run_dir = base / name
    (run_dir / "Output").mkdir(parents=True)
    (run_dir / "Output/raster.toa").write_text(HEADER + values + "\n")
    return run_dir


def write_projection(base):
    path = base / "test.prj"
    path.write_text('PROJCS["WGS 84 / UTM zone 29N",GEOGCS["WGS 84",DATUM["WGS_1984",'
                    'SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],'
                    'UNIT["degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],'
                    'PARAMETER["latitude_of_origin",0],PARAMETER["central_meridian",-9],'
                    'PARAMETER["scale_factor",0.9996],PARAMETER["false_easting",500000],'
                    'PARAMETER["false_northing",0],UNIT["metre",1]]')
    return path


def test_read_toa(tmp_path):
    run_dir = write_run(tmp_path, "run", "-1 5\n30 0")
    grid, values = read_farsite_toa(run_dir / "Output/raster.toa")
    assert (grid.rows, grid.cols) == (2, 2)
    assert values.tolist() == [[-1, 5], [30, 0]]


def test_read_toa_wrong_size(tmp_path):
    run_dir = write_run(tmp_path, "run", "-1 5 30")
    with pytest.raises(ValueError):
        read_farsite_toa(run_dir / "Output/raster.toa")


def test_probability_maps(tmp_path):
    rasterio = pytest.importorskip("rasterio")
    runs = [
        write_run(tmp_path, "run_0", "-1 5\n30 0"),
        write_run(tmp_path, "run_1", "-1 -1\n10 0"),
    ]
    result = combine_burn_probability_snapshots(
        runs, tmp_path / "out", write_projection(tmp_path),
        duration_hours=48, interval_hours=24,
    )

    with rasterio.open(result["path"]) as final:
        final_map = final.read(1)
    with rasterio.open(result["snapshots"][0]["path"]) as day1:
        day1_map = day1.read(1)

    nodata = -9999.0
    # Final map: cell burned in one run -> 0.5, in both -> 1, never -> no data.
    assert final_map.tolist() == [[nodata, 0.5], [1.0, 1.0]]
    # After 24 h the cell reached at 30 h has not burned yet in run_0.
    assert day1_map.tolist() == [[nodata, 0.5], [0.5, 1.0]]
    assert np.isclose(result["snapshots"][0]["elapsed_hours"], 24)
