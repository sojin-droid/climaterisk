"""CLIMADA-env cross-check: geopandas reads the synthetic writer's zips identically."""

from __future__ import annotations

from pathlib import Path

import pytest

from _shpzip import write_polygon_zip

gpd = pytest.importorskip("geopandas")


def test_geopandas_reads_the_same_codes_and_areas(tmp_path: Path) -> None:
    outer = [(0, 0), (0, 10), (10, 10), (10, 0)]
    hole = [(2, 2), (4, 2), (4, 4), (2, 4)]
    stem = "RFM_SBSN_NTN_1001_100"
    zp = write_polygon_zip(
        tmp_path / f"{stem}.zip",
        stem,
        [("N330", [outer, hole]), ("N332", [[(20, 0), (20, 5), (25, 5), (25, 0)]])],
    )
    gdf = gpd.read_file(f"zip://{zp}!{stem}.shp")
    assert list(gdf["SEG_CODE"]) == ["N330", "N332"]
    assert gdf.geometry.area.round(6).tolist() == [96.0, 25.0]
