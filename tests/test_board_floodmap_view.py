"""Per-view official flood-map polygons: in memory, no-store, loopback only, nothing written."""

from __future__ import annotations

import json
import os
import tempfile
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from _shpzip import write_polygon_zip
from climaterisk import paths
from climaterisk.api.main import create_app
from climaterisk.board import floodmap_read as fr
from climaterisk.board import floodmap_view as fv
from climaterisk.board import palette

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "assets/libraries/board_palettes.json").read_text(encoding="utf-8"))
ORIG = fr.read_member

# EPSG:5186 squares around (200000, 450000); the view covers x 199.1-202.7 km, y 449.1-452.4 km.
VIEW = "126.99,36.64,127.03,36.67"
FAR_VIEW = "126.50,36.64,126.54,36.67"
WKT_5174 = (
    'PROJCS["Korean_1985_Modified_Korea_Central_Belt",GEOGCS["GCS_Bessel_1841",'
    'DATUM["D_Bessel_1841",SPHEROID["Bessel_1841",6377397.155,299.1528128]],'
    'PRIMEM["Greenwich",0],UNIT["Degree",0.0174532925199433]],'
    'PROJECTION["Transverse_Mercator"],PARAMETER["latitude_of_origin",38],'
    'PARAMETER["central_meridian",127.0028902777778],PARAMETER["scale_factor",1],'
    'PARAMETER["false_easting",200000],PARAMETER["false_northing",500000],UNIT["Meter",1]]'
)


def sq(x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float]]:
    """Clockwise outer ring (shapefile convention)."""
    return [(x0, y0), (x0, y1), (x1, y1), (x1, y0), (x0, y0)]


def _zip(folder: str, name: str, records: list) -> Path:
    d = paths.floodmap_dir() / folder
    d.mkdir(parents=True, exist_ok=True)
    return write_polygon_zip(d / name, name[:-4], records)


def _row(zp: Path, family: str, rp: int, bounds: list[float]) -> dict:
    st = zp.stat()
    return {
        "path": str(zp),
        "family": family,
        "rp": rp,
        "bounds": bounds,
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
    }


class Maps:
    def __init__(self) -> None:
        nat = fv.RIVER_FOLDERS["national"]
        loc = fv.RIVER_FOLDERS["local"][100]
        self.ntn_1001 = _zip(
            nat[100],
            "RFM_SBSN_NTN_1001_100.zip",
            [("N330", [sq(199500, 449500, 200500, 450500)])],
        )
        self.rgn_2018 = _zip(
            loc, "RFM_SBSN_RGN_2018_100.zip", [("N332", [sq(201000, 450500, 202000, 451500)])]
        )
        self.ntn_far = _zip(
            nat[100], "RFM_SBSN_NTN_3004_100.zip", [("N334", [sq(100000, 300000, 101000, 301000)])]
        )
        self.cfm = _zip(
            fv.URBAN_FOLDERS["urban"][100],
            "CFM_SBSN_1001_100.zip",
            [("N331", [sq(199800, 449800, 200200, 450200)])],
        )
        self.index = paths.cache_dir("floodmap", "rfm_index.json")
        self.index.parent.mkdir(parents=True, exist_ok=True)
        self.write_index()

    def write_index(self) -> None:
        rows = [
            _row(self.ntn_1001, "national", 100, [199500, 449500, 200500, 450500]),
            _row(self.rgn_2018, "local", 100, [201000, 450500, 202000, 451500]),
            _row(self.ntn_far, "national", 100, [100000, 300000, 101000, 301000]),
        ]
        self.index.write_text(json.dumps(rows), encoding="utf-8")
        cfm = [_row(self.cfm, "urban", 100, [199800, 449800, 200200, 450200])]
        (self.index.parent / "cfm_index.json").write_text(json.dumps(cfm), encoding="utf-8")


@pytest.fixture
def maps(monkeypatch: pytest.MonkeyPatch) -> Maps:
    import shutil

    shutil.rmtree(paths.floodmap_dir(), ignore_errors=True)
    shutil.rmtree(paths.cache_dir("floodmap"), ignore_errors=True)
    return Maps()


@pytest.fixture
def client(_isolate_data: None) -> TestClient:
    return TestClient(create_app(), client=("127.0.0.1", 5000))


def get(client: TestClient, layer: str, rp: int, bbox: str):
    return client.get(f"/api/board/floodmap?layer={layer}&rp={rp}&bbox={bbox}")


def test_constants_match_worker() -> None:
    from climaterisk_worker import floodmap_depth as fd

    assert fv.RIVER_FOLDERS == fd.FAMILIES and fv.URBAN_FOLDERS == fd.URBAN_FAMILIES
    assert fv.BANDS == fd.BANDS
    assert set(SPEC["quantities"]["floodmap_depth_class"]["codes"]) == set(fd.BANDS)
    for n in [
        "RFM_SBSN_NTN_1001_100.zip",
        "RFM_SBSN_RGN_2018_100.zip",
        "CFM_SBSN_1001_100.zip",
        "RFM_SBSN_NTN_3004_200.zip",
        "notes.txt",
    ]:
        assert fv.basin_of(n) == fd.basin_of(n)


def test_view_returns_classes_in_lonlat(maps: Maps, client: TestClient) -> None:
    r = get(client, "floodmap_river_kor", 100, VIEW)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    fc = r.json()
    assert {f["properties"]["code"] for f in fc["features"]} == {"N330", "N332"}
    assert {f["properties"]["family"] for f in fc["features"]} == {"national", "local"}
    assert [f["properties"]["family"] for f in fc["features"]] == ["local", "national"]
    lon, lat = fc["features"][0]["geometry"]["coordinates"][0][0][0]
    assert 126.9 < lon < 127.1 and 36.6 < lat < 36.7
    assert fc["features"][0]["properties"]["band"] in {"0.5 m 미만", "1.0 – 2.0 m"}
    assert fc["basins_in_view"] == ["1001", "2018"]
    assert sorted(fc["files_read"]) == ["RFM_SBSN_NTN_1001_100.zip", "RFM_SBSN_RGN_2018_100.zip"]
    assert any("채우기만" in n for n in fc["notes"])  # fill-only display


def test_urban_layer_reads_urban_maps_only(maps: Maps, client: TestClient) -> None:
    fc = get(client, "floodmap_urban_kor", 100, VIEW).json()
    assert [f["properties"]["family"] for f in fc["features"]] == ["urban"]
    assert fc["files_read"] == ["CFM_SBSN_1001_100.zip"]


def test_no_file_for_rp_is_listed_not_borrowed(maps: Maps, client: TestClient) -> None:
    fc = get(client, "floodmap_river_kor", 200, VIEW).json()
    assert fc["features"] == []  # basin 1001 has 100 y only
    assert {"basin": "1001", "family": "national", "rp": 200, "reason": "no_file_for_rp"} in fc[
        "no_map"
    ]
    assert any("지방하천" in n for n in fc["notes"])


def test_outside_view_reads_no_file(maps: Maps, client: TestClient, monkeypatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(fr, "read_member", lambda p, s: opened.append(p.name) or ORIG(p, s))
    get(client, "floodmap_river_kor", 100, FAR_VIEW)
    assert opened == []
    get(client, "floodmap_river_kor", 100, VIEW)
    assert set(opened) == {"RFM_SBSN_NTN_1001_100.zip", "RFM_SBSN_RGN_2018_100.zip"}


def test_refusals(maps: Maps, client: TestClient) -> None:
    assert get(client, "floodmap_river_kor", 100, "126,36,127,37").status_code == 413
    assert get(client, "floodmap_urban_kor", 200, VIEW).status_code == 400
    assert get(client, "floodmap_river_kor", 100, "1,2,3").status_code == 400
    assert get(client, "nope", 100, VIEW).status_code == 400
    far = TestClient(create_app(), client=("192.168.0.9", 5000))
    assert get(far, "floodmap_river_kor", 100, VIEW).status_code == 403


def test_too_many_files_is_refused(
    maps: Maps, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = fv._config

    def tight() -> dict:
        cfg = real()
        return {**cfg, "max_files_per_view": 1}

    monkeypatch.setattr(fv, "_config", tight)
    assert get(client, "floodmap_river_kor", 100, VIEW).status_code == 413


def test_vertex_budget_is_refused(
    maps: Maps, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = fv._config
    monkeypatch.setattr(fv, "_config", lambda: {**real(), "max_vertices": 3})
    assert get(client, "floodmap_river_kor", 100, VIEW).status_code == 413


def test_stale_index_row_is_unreadable_not_zero(maps: Maps, client: TestClient) -> None:
    os.utime(maps.ntn_1001, ns=(1, 1))  # stat no longer matches the row
    fc = get(client, "floodmap_river_kor", 100, VIEW).json()
    assert {"file": "RFM_SBSN_NTN_1001_100.zip", "reason": "index_stale"} in fc["unreadable"]
    assert not any(u["reason"] == "map_unreadable" for u in fc["unreadable"])
    assert "RFM_SBSN_NTN_1001_100.zip" not in fc["files_read"]
    assert {f["properties"]["family"] for f in fc["features"]} == {"local"}


def test_stale_zip_of_a_basin_in_view_is_index_stale_in_no_map(
    maps: Maps, client: TestClient
) -> None:
    # basin 2018 is in view through a fresh national map; its local map is stale
    nat = _zip(
        fv.RIVER_FOLDERS["national"][100],
        "RFM_SBSN_NTN_2018_100.zip",
        [("N330", [sq(201000, 450500, 202000, 451500)])],
    )
    rows = json.loads(maps.index.read_text(encoding="utf-8"))
    rows.append(_row(nat, "national", 100, [201000, 450500, 202000, 451500]))
    maps.index.write_text(json.dumps(rows), encoding="utf-8")
    os.utime(maps.rgn_2018, ns=(1, 1))
    fc = get(client, "floodmap_river_kor", 100, VIEW).json()
    assert {"basin": "2018", "family": "local", "rp": 100, "reason": "index_stale"} in fc["no_map"]
    assert not any(m["reason"] == "map_unreadable" for m in fc["no_map"])


def test_older_row_format_is_accepted_as_last_known(maps: Maps) -> None:
    rows = json.loads(maps.index.read_text(encoding="utf-8"))
    for r in rows:
        r.pop("size"), r.pop("mtime_ns")
    maps.index.write_text(json.dumps(rows), encoding="utf-8")
    got, unindexed = fv.fresh_index(paths.floodmap_dir(), maps.index, fv.RIVER_FOLDERS)
    assert unindexed == [] and len(got) == 3 and all(r["last_known_bounds"] for r in got)


def test_rows_match_by_folder_and_name_not_absolute_path(maps: Maps) -> None:
    rows = json.loads(maps.index.read_text(encoding="utf-8"))
    for r in rows:
        r["path"] = "/elsewhere/" + Path(r["path"]).parent.name + "/" + Path(r["path"]).name
    maps.index.write_text(json.dumps(rows), encoding="utf-8")
    got, unindexed = fv.fresh_index(paths.floodmap_dir(), maps.index, fv.RIVER_FOLDERS)
    assert unindexed == [] and len(got) == 3


def test_missing_index_is_503(maps: Maps, client: TestClient) -> None:
    maps.index.unlink()
    r = get(client, "floodmap_river_kor", 100, VIEW)
    assert r.status_code == 503 and "색인 없음" in r.json()["detail"]


def test_non_5186_prj_is_not_drawn(maps: Maps, client: TestClient) -> None:
    with zipfile.ZipFile(maps.rgn_2018, "a") as zf:
        zf.writestr("RFM_SBSN_RGN_2018_100.prj", WKT_5174)
    maps.write_index()
    fc = get(client, "floodmap_river_kor", 100, VIEW).json()
    assert {"file": "RFM_SBSN_RGN_2018_100.zip", "reason": "crs_unsupported"} in fc["unreadable"]
    assert {f["properties"]["family"] for f in fc["features"]} == {"national"}


def test_malformed_file_is_unreadable_others_still_returned(maps: Maps, client: TestClient) -> None:
    with zipfile.ZipFile(maps.rgn_2018, "w") as zf:
        zf.writestr("RFM_SBSN_RGN_2018_100.shp", b"not a shapefile")
        zf.writestr("RFM_SBSN_RGN_2018_100.dbf", b"")
    maps.write_index()
    fc = get(client, "floodmap_river_kor", 100, VIEW).json()
    assert {"file": "RFM_SBSN_RGN_2018_100.zip", "reason": "map_unreadable"} in fc["unreadable"]
    assert {f["properties"]["family"] for f in fc["features"]} == {"national"}


def test_unreadable_file_is_listed_in_no_map_as_map_unreadable(
    maps: Maps, client: TestClient
) -> None:
    with zipfile.ZipFile(maps.rgn_2018, "w") as zf:
        zf.writestr("RFM_SBSN_RGN_2018_100.shp", b"not a shapefile")
        zf.writestr("RFM_SBSN_RGN_2018_100.dbf", b"")
    maps.write_index()  # fresh row: the failure happens while reading, not at the index
    fc = get(client, "floodmap_river_kor", 100, VIEW).json()
    assert {"basin": "2018", "family": "local", "rp": 100, "reason": "map_unreadable"} in fc[
        "no_map"
    ]
    assert not any(m["reason"] == "index_stale" for m in fc["no_map"])


def test_truncated_dbf_field_descriptors_are_unreadable_not_a_crash(
    maps: Maps, client: TestClient
) -> None:
    import struct

    shp = ORIG(maps.rgn_2018, ".shp")
    # header: 0 records, header length 70, record length 10; the 2nd field descriptor is cut off
    dbf = struct.pack("<4xIHH20x", 0, 70, 10) + b"SEG_CODE\x00\x00\x00C" + b"\x00" * 28
    assert len(dbf) == 72
    with zipfile.ZipFile(maps.rgn_2018, "w") as zf:
        zf.writestr("RFM_SBSN_RGN_2018_100.shp", shp)
        zf.writestr("RFM_SBSN_RGN_2018_100.dbf", dbf)
    maps.write_index()
    r = get(client, "floodmap_river_kor", 100, VIEW)
    assert r.status_code == 200
    assert {"file": "RFM_SBSN_RGN_2018_100.zip", "reason": "map_unreadable"} in r.json()[
        "unreadable"
    ]


def test_empty_file_is_listed_in_no_map(maps: Maps, client: TestClient) -> None:
    rows = json.loads(maps.index.read_text(encoding="utf-8"))
    for r in rows:
        if r["path"].endswith("RFM_SBSN_NTN_1001_100.zip"):
            r["empty"] = True
    maps.index.write_text(json.dumps(rows), encoding="utf-8")
    fc = get(client, "floodmap_river_kor", 100, VIEW).json()
    assert {"basin": "1001", "family": "national", "rp": 100, "reason": "empty_file"} in fc[
        "no_map"
    ]
    assert "RFM_SBSN_NTN_1001_100.zip" not in fc["files_read"]


def test_unknown_class_code_is_kept_with_null_band_and_counted(
    maps: Maps, client: TestClient
) -> None:
    _zip(
        fv.RIVER_FOLDERS["local"][100],
        "RFM_SBSN_RGN_2018_100.zip",
        [
            ("N999", [sq(201000, 450500, 202000, 451500)]),
            ("N332", [sq(201000, 450500, 201500, 451000)]),
        ],
    )
    maps.write_index()
    fc = get(client, "floodmap_river_kor", 100, VIEW).json()
    by_code = {f["properties"]["code"]: f["properties"]["band"] for f in fc["features"]}
    assert by_code["N999"] is None and by_code["N332"] == "1.0 – 2.0 m"
    assert fc["n_unknown_class"] == 1 and fc["unknown_codes"] == ["N999"]
    assert any("등급 미상" in n for n in fc["notes"])
    clean = get(client, "floodmap_urban_kor", 100, VIEW).json()
    assert clean["n_unknown_class"] == 0 and clean["unknown_codes"] == []


def test_record_count_mismatch_is_unreadable(
    maps: Maps, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fr, "read_dbf_column", lambda d, c: ["N330", "N331"])
    fc = get(client, "floodmap_river_kor", 100, VIEW).json()
    assert fc["features"] == [] and len(fc["unreadable"]) == 2


def test_deleted_record_draws_nothing(
    maps: Maps, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fr, "read_dbf_column", lambda d, c: [None])
    fc = get(client, "floodmap_river_kor", 100, VIEW).json()
    assert fc["features"] == [] and fc["unreadable"] == []


def test_polygon_is_clipped_to_view_with_hole(maps: Maps, client: TestClient) -> None:
    hole = [
        (199800, 449800),
        (200200, 449800),
        (200200, 450200),
        (199800, 450200),
        (199800, 449800),
    ]
    big = sq(199000, 449000, 205000, 455000)  # larger than the view on every side
    _zip(
        fv.RIVER_FOLDERS["national"][100],
        "RFM_SBSN_NTN_1001_100.zip",
        [("N333", [big, hole])],
    )
    p = paths.floodmap_dir() / fv.RIVER_FOLDERS["national"][100] / "RFM_SBSN_NTN_1001_100.zip"
    rows = json.loads(maps.index.read_text(encoding="utf-8"))
    rows[0] = _row(p, "national", 100, [199000, 449000, 205000, 455000])
    maps.index.write_text(json.dumps(rows), encoding="utf-8")
    fc = get(client, "floodmap_river_kor", 100, VIEW).json()
    feat = next(f for f in fc["features"] if f["properties"]["family"] == "national")
    outer, *holes = feat["geometry"]["coordinates"][0]
    lons = [pt[0] for pt in outer]
    assert min(lons) > 126.98 and max(lons) < 127.05  # clipped, not the 205 km square
    assert len(holes) == 1


def test_a_call_writes_nothing(
    maps: Maps, client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = tmp_path / "t"
    t.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(t))

    def snapshot(root: Path) -> dict[str, tuple[int, int]]:
        return {
            str(p.relative_to(root)): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in root.rglob("*")
            if p.is_file()
        }

    before = snapshot(paths.data_root())
    assert get(client, "floodmap_river_kor", 100, VIEW).status_code == 200
    assert snapshot(paths.data_root()) == before and list(t.iterdir()) == []


def test_virtual_layers_listed_only_with_map_folder(
    maps: Maps, client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    names = [m["layer"] for m in client.get("/api/board/layers").json()]
    assert {"floodmap_river_kor", "floodmap_urban_kor"} <= set(names)
    meta = client.get("/api/board/layers/floodmap_river_kor").json()
    assert meta["layer_kind"] == "floodmap" and meta["min_zoom"] == 13
    assert meta["quantity"] == "floodmap_depth_class" and meta["periods_kept"] == [100, 200, 500]
    assert client.get("/api/board/layers/floodmap_river_kor/geojson?rp=100").status_code == 400
    assert (
        client.get("/api/board/layers/floodmap_river_kor/lookup?lon=127&lat=36.6").status_code
        == 404
    )
    monkeypatch.setattr(paths, "floodmap_dir", lambda: tmp_path / "none")
    assert "floodmap_river_kor" not in [m["layer"] for m in client.get("/api/board/layers").json()]
    assert client.get("/api/board/layers/floodmap_river_kor").status_code == 404


def test_code_colours() -> None:
    ramp = SPEC["families"]["water"]["ramp"]
    assert palette.code_color("floodmap_depth_class", "N332") == ramp[3]
    unknown = SPEC["quantities"]["floodmap_depth_class"]["unknown"]
    assert palette.code_color("floodmap_depth_class", "N999") == ramp[unknown["step"]]
    assert palette.code_color("floodmap_depth_class", "N999") != SPEC["shared"]["null"]["color"]
    assert 0 < unknown["opacity"] < SPEC["shared"]["fill_opacity"]
    assert palette.code_color("floodmap_depth_class", None) == SPEC["shared"]["null"]["color"]
    assert palette.classes("floodmap_depth_class")[0]["label"] == "0.5 m 미만"
    assert len(palette.classes("floodmap_depth_class")) == 5
