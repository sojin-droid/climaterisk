"""Grid layers (coastal): state-aware lookup, PNG overlay, image route, build-script constants."""

from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

store = pytest.importorskip("climaterisk.board.store")
from climaterisk.board import grid, palette  # noqa: E402

WEST, NORTH, RES = 127.0, 37.0, 0.01


def centre(r: int, c: int) -> tuple[float, float]:
    return WEST + (c + 0.5) * RES, NORTH - (r + 0.5) * RES


# state (rows N->S, cols W->E): L land, S sea, N no data
#   L L S S S S
#   L L S S S S
#   N N L L S S
#   N N L L S S
LAND_FLOODED = centre(0, 0)
LAND_DRY = centre(0, 1)
SEA_PT = centre(0, 3)
NO_DATA_PT = centre(2, 0)

KEYS = [
    {"key": "slr0", "label": "AHHW", "units": "m", "scale": "level", "quantity": "water_depth_m"},
    {"key": "slr0.5", "label": "+0.5", "units": "m", "scale": "level", "quantity": "water_depth_m"},
    {"key": "slr1", "label": "+1.0", "units": "m", "scale": "level", "quantity": "water_depth_m"},
]


def _meta(layer: str, **extra: object) -> dict[str, object]:
    return {
        "layer": layer,
        "label": layer,
        "units": "m",
        "periods_kept": [],
        "max_supported": None,
        "record_years": None,
        "resolution_arcsec": 3.0,
        "cell_km_ns": 0.09,
        "cell_km_ew": 0.07,
        **extra,
    }


@pytest.fixture
def board_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    state = np.array(
        [[1, 1, 0, 0, 0, 0], [1, 1, 0, 0, 0, 0], [2, 2, 1, 1, 0, 0], [2, 2, 1, 1, 0, 0]],
        np.uint8,
    )
    np.savez(
        tmp_path / "cf_test.grid.npz",
        west=np.float64(WEST),
        north=np.float64(NORTH),
        res_deg=np.float64(RES),
        state=state,
        idx_0=np.array([0], np.int64),
        depth_0=np.array([0.8], np.float32),
        idx_1=np.array([0], np.int64),
        depth_1=np.array([1.3], np.float32),
        idx_2=np.array([0, 1], np.int64),
        depth_2=np.array([1.8, 0.3], np.float32),
    )
    cf = {
        "meta": _meta(
            "cf_test",
            layer_kind="grid",
            key_kind="metric",
            keys=KEYS,
            default_key="slr0",
            grid_file="cf_test.grid.npz",
            display_factor=2,
            res_deg=RES,
            bounds=[[NORTH - 4 * RES, WEST], [NORTH, WEST + 6 * RES]],
        ),
        "pieces": [],
    }
    rf = {
        "meta": _meta("rf_test", periods_kept=[100], max_supported=500, quantity="water_depth_m"),
        "pieces": [],
    }
    (tmp_path / "cf_test.board.json").write_text(json.dumps(cf), encoding="utf-8")
    (tmp_path / "rf_test.board.json").write_text(json.dumps(rf), encoding="utf-8")
    monkeypatch.setattr(store, "board_dir", lambda: tmp_path)
    grid._cache.clear()
    grid._png_cache.clear()
    return tmp_path


def decode(png: bytes) -> np.ndarray:
    w, h = struct.unpack(">II", png[16:24])
    pos, idat = 8, b""
    while pos < len(png):
        (n,) = struct.unpack(">I", png[pos : pos + 4])
        tag = png[pos + 4 : pos + 8]
        body = png[pos + 8 : pos + 8 + n]
        (crc,) = struct.unpack(">I", png[pos + 8 + n : pos + 12 + n])
        assert crc == zlib.crc32(tag + body)
        if tag == b"IDAT":
            idat += body
        pos += 12 + n
    raw = np.frombuffer(zlib.decompress(idat), np.uint8).reshape(h, 1 + w * 4)
    assert (raw[:, 0] == 0).all()
    return raw[:, 1:].reshape(h, w, 4)


def hex_rgb(color: str) -> list[int]:
    return [int(color[i : i + 2], 16) for i in (1, 3, 5)]


def test_grid_lookup_states(board_dir: Path) -> None:
    lay = store.load_layer("cf_test")
    assert grid.grid_lookup(lay, *LAND_FLOODED)["values"] == {  # type: ignore[index]
        "slr0": 0.8,
        "slr0.5": 1.3,
        "slr1": 1.8,
    }
    dry = grid.grid_lookup(lay, *LAND_DRY)
    assert dry is not None
    assert dry["state"] == "land" and dry["values"] == {"slr0": 0.0, "slr0.5": 0.0, "slr1": 0.3}
    sea = grid.grid_lookup(lay, *SEA_PT)
    assert sea is not None
    assert sea["state"] == "sea" and set(sea["values"].values()) == {None}
    nd = grid.grid_lookup(lay, *NO_DATA_PT)
    assert nd is not None
    assert nd["state"] == "no_data" and set(nd["values"].values()) == {None}
    assert grid.grid_lookup(lay, 100.0, 10.0) is None
    assert store.lookup(lay, *LAND_FLOODED) == grid.grid_lookup(lay, *LAND_FLOODED)


def test_png_is_valid_and_paints_only_flood_and_no_data(board_dir: Path) -> None:
    png = grid.grid_png(store.load_layer("cf_test"), "slr0")
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", png[16:24])
    assert (w, h) == (3, 2)  # factor 2 on 6 x 4
    rgba = decode(png)
    spec = palette.load_palettes()
    alpha = round(255 * spec["shared"]["fill_opacity"])
    assert tuple(rgba[1, 2]) == (0, 0, 0, 0)  # sea-only block
    assert tuple(rgba[0, 1]) == (0, 0, 0, 0)  # sea-only block
    assert rgba[0, 0, :3].tolist() == hex_rgb(palette.color("water_depth_m", 0.8))
    assert rgba[0, 0, 3] == alpha
    assert rgba[1, 0, :3].tolist() == hex_rgb(spec["shared"]["null"]["color"])
    assert rgba[1, 0, 3] == alpha
    assert tuple(rgba[1, 1]) == (0, 0, 0, 0)  # dry land is not painted
    deep = decode(grid.grid_png(store.load_layer("cf_test"), "slr1"))
    assert deep[0, 0, :3].tolist() == hex_rgb(palette.color("water_depth_m", 1.8))  # block max


def test_encode_png_roundtrip() -> None:
    img = np.arange(2 * 3 * 4, dtype=np.uint8).reshape(2, 3, 4)
    assert (decode(grid.encode_png(img)) == img).all()


def test_image_route(board_dir: Path, client: TestClient) -> None:
    r = client.get("/api/board/layers/cf_test/image?key=slr0")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert client.get("/api/board/layers/cf_test/image?key=nope").status_code == 400
    assert client.get("/api/board/layers/rf_test/image?key=100").status_code == 400
    assert client.get("/api/board/layers/nope/image?key=slr0").status_code == 404
    assert client.get("/api/board/layers/cf_test/geojson?key=slr0").status_code == 400
    look = client.get(
        "/api/board/layers/cf_test/lookup", params={"lon": SEA_PT[0], "lat": SEA_PT[1]}
    )
    assert look.status_code == 200 and look.json()["state"] == "sea"
    assert client.get("/api/board/layers/cf_test/lookup?lon=100&lat=10").status_code == 404
    (board_dir / "cf_test.grid.npz").unlink()
    grid._cache.clear()
    grid._png_cache.clear()
    missing = client.get("/api/board/layers/cf_test/image?key=slr0")
    assert missing.status_code == 503 and "grid file missing" in missing.json()["detail"]


def test_state_constants_match_build_script() -> None:
    import coastal_khoa_board as ckb

    assert (ckb.STATE_SEA, ckb.STATE_LAND, ckb.STATE_NO_DATA) == (grid.SEA, grid.LAND, grid.NO_DATA)


def test_png_rows_follow_web_mercator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Leaflet stretches the image in Mercator y: a cell at 36 N must land on that pixel row."""
    north, south, res = 39.0, 33.0, 0.05
    rows = round((north - south) / res)
    state = np.ones((rows, 4), np.uint8)
    r = 59  # centre lat 39 - 59.5 * 0.05 = 36.025
    lat = north - (r + 0.5) * res
    np.savez(
        tmp_path / "m.grid.npz",
        west=np.float64(127.0),
        north=np.float64(north),
        res_deg=np.float64(res),
        state=state,
        idx_0=np.array([r * 4 + 1], np.int64),
        depth_0=np.array([2.0], np.float32),
    )
    meta = _meta(
        "m",
        layer_kind="grid",
        key_kind="metric",
        keys=KEYS[:1],
        grid_file="m.grid.npz",
        display_factor=1,
    )
    (tmp_path / "m.board.json").write_text(json.dumps({"meta": meta, "pieces": []}))
    monkeypatch.setattr(store, "board_dir", lambda: tmp_path)
    grid._cache.clear()
    grid._png_cache.clear()
    rgba = decode(grid.grid_png(store.load_layer("m"), "slr0"))
    painted = np.flatnonzero(rgba[:, 1, 3] > 0)
    assert rgba.shape[0] == rows and painted.size >= 1

    def y(phi: float) -> float:  # Web Mercator y (independent of the module under test)
        return float(np.log(np.tan(np.pi / 4 + np.radians(phi) / 2)))

    expected = (y(north) - y(lat)) / (y(north) - y(south)) * rows
    assert min(abs(painted - expected)) <= 1
    plate_carree_row = (north - lat) / (north - south) * rows
    assert abs(plate_carree_row - expected) > 1  # the old placement would be off
    assert painted.size <= 2  # not smeared
    assert rgba[:, 0, 3].sum() == 0  # no other column painted


def test_flooded_cell_never_looks_up_as_zero(board_dir: Path) -> None:
    lay = store.load_layer("cf_test")
    grid.load_grid(lay).depth[0][0] = np.float32(0.00001)
    hit = grid.grid_lookup(lay, *LAND_FLOODED)
    assert hit is not None and hit["values"]["slr0"] == 0.0001
