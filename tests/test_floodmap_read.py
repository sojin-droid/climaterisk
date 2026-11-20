"""Tests for the in-memory flood-map reader primitives (synthetic zips only)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from _shpzip import write_polygon_zip
from climaterisk.board import floodmap_read as fr

BASE = [
    ((200000, 600000), (127.0, 38.0)),
    ((150000, 450000), (126.440851659, 36.647138399)),
    ((260000, 550000), (127.678964524, 37.547565894)),
    ((330245.30271475617, 508177.9260056978), (128.466342789, 37.163616562)),
    ((180000, 250000), (126.781323423, 34.845711026)),
]  # pyproj 3.7.2 EPSG:5186 -> 4326, 2026-11-20

OUTER = [(0, 0), (0, 10), (10, 10), (10, 0)]
HOLE = [(2, 2), (4, 2), (4, 4), (2, 4)]
RECORDS = [("N330", [OUTER, HOLE]), ("N332", [[(20, 0), (20, 5), (25, 5), (25, 0)]])]

PRJ_5186 = (
    'PROJCS["Korea_2000_Korea_Central_Belt_2010",GEOGCS["GCS_Korea_2000",'
    'DATUM["D_Korea_2000",SPHEROID["GRS_1980",6378137.0,298.257222101]],'
    'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],'
    'PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",200000.0],'
    'PARAMETER["False_Northing",600000.0],PARAMETER["Central_Meridian",127.0],'
    'PARAMETER["Scale_Factor",1.0],PARAMETER["Latitude_Of_Origin",38.0],UNIT["Meter",1.0]]'
)
PRJ_5174 = (
    'PROJCS["Korean_1985_Modified_Korea_Central_Belt",GEOGCS["GCS_Korean_Datum_1985",'
    'DATUM["D_Korean_Datum_1985",SPHEROID["Bessel_1841",6377397.155,299.1528128]],'
    'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],'
    'PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",200000.0],'
    'PARAMETER["False_Northing",500000.0],PARAMETER["Central_Meridian",127.0028902777778],'
    'PARAMETER["Scale_Factor",1.0],PARAMETER["Latitude_Of_Origin",38.0],UNIT["Meter",1.0]]'
)
PRJ_5179 = (
    'PROJCS["Korea_2000_Korea_Unified_Coordinate_System",GEOGCS["GCS_Korea_2000",'
    'DATUM["D_Korea_2000",SPHEROID["GRS_1980",6378137.0,298.257222101]],'
    'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],'
    'PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",1000000.0],'
    'PARAMETER["False_Northing",2000000.0],PARAMETER["Central_Meridian",127.5],'
    'PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",38.0],UNIT["Meter",1.0]]'
)


def shoelace(xy: np.ndarray) -> float:
    x, y = xy[:, 0], xy[:, 1]
    return float(0.5 * np.sum(x[:-1] * y[1:] - x[1:] * y[:-1]))


def test_tm_inverse_matches_pyproj_baseline() -> None:
    x, y = np.array([b[0] for b in BASE]).T
    lon, lat = fr.tm5186_to_lonlat(x, y)
    np.testing.assert_allclose(np.c_[lon, lat], [b[1] for b in BASE], rtol=0, atol=1e-6)


def test_tm_forward_round_trip() -> None:
    lon, lat = np.array([b[1] for b in BASE]).T
    x, y = fr.lonlat_to_tm5186(lon, lat)
    np.testing.assert_allclose(np.c_[x, y], [b[0] for b in BASE], rtol=0, atol=0.05)


def test_tm_origin_is_exact() -> None:
    x, y = fr.lonlat_to_tm5186(np.array([127.0]), np.array([38.0]))
    np.testing.assert_allclose([x[0], y[0]], [200000.0, 600000.0], rtol=0, atol=1e-6)


def test_shp_and_dbf_round_trip(tmp_path: Path) -> None:
    zp = write_polygon_zip(tmp_path / "RFM_SBSN_NTN_1001_100.zip", "RFM_SBSN_NTN_1001_100", RECORDS)
    recs = fr.read_shp_records(fr.read_member(zp, ".shp"))
    assert fr.read_dbf_column(fr.read_member(zp, ".dbf"), "SEG_CODE") == ["N330", "N332"]
    groups = fr.ring_groups(recs[0])
    assert len(groups) == 1 and len(groups[0]) == 2
    assert len(fr.ring_groups(recs[1])) == 1
    with pytest.raises(KeyError):
        fr.read_dbf_column(fr.read_member(zp, ".dbf"), "NOPE")
    with pytest.raises(KeyError):
        fr.read_member(zp, ".prj")


def test_null_shape_and_empty_file(tmp_path: Path) -> None:
    zp = write_polygon_zip(tmp_path / "a.zip", "a", [("N330", []), ("N331", [OUTER])])
    recs = fr.read_shp_records(fr.read_member(zp, ".shp"))
    assert recs[0].xy.shape == (0, 2) and fr.ring_groups(recs[0]) == []
    assert recs[1].xy.shape == (5, 2)
    empty = write_polygon_zip(tmp_path / "b.zip", "b", [])
    assert fr.read_shp_records(fr.read_member(empty, ".shp")) == []


def test_non_polygon_shape_rejected() -> None:
    import struct

    head = struct.pack(">i5ii", 9994, 0, 0, 0, 0, 0, 54) + struct.pack("<2i8d", 1000, 1, *[0.0] * 8)
    body = struct.pack(">2i", 1, 10) + struct.pack("<i2d", 1, 0.0, 0.0)  # point
    with pytest.raises(ValueError):
        fr.read_shp_records(head + body)


def test_ring_groups_hole_before_outer_is_outer() -> None:
    ccw = np.array([[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]], float)
    rec = fr.ShpRecord(xy=ccw, parts=np.array([0], dtype=np.int64))
    assert len(fr.ring_groups(rec)) == 1


def test_clip_ring() -> None:
    sq = np.array([[0, 0], [0, 10], [10, 10], [10, 0], [0, 0]], float)
    inside = fr.clip_ring(sq, (-1, -1, 11, 11))
    np.testing.assert_array_equal(inside, sq)
    half = fr.clip_ring(sq, (5, -1, 11, 11))
    assert half[:, 0].min() == 5 and np.array_equal(half[0], half[-1])
    assert abs(shoelace(half)) == pytest.approx(50.0)
    assert fr.clip_ring(sq, (20, 20, 30, 30)).shape == (0, 2)


@pytest.mark.parametrize(
    ("prj", "expected"),
    [(PRJ_5186, True), (PRJ_5174, False), (PRJ_5179, False), (None, True), ("", True)],
)
def test_prj_is_5186(prj: str | None, expected: bool) -> None:
    assert fr.prj_is_5186(prj) is expected


def test_prj_epsg_spelling_accepted() -> None:
    assert fr.prj_is_5186('PROJCS["x",AUTHORITY["EPSG","5186"]]') is True
