"""National coastal grid: missing-tile handling, connected depth and the sparse grid build."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("scipy")
REPO = Path(__file__).resolve().parents[1]
for extra in (REPO / "worker", REPO / "src", REPO / "scripts"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import coastal_khoa_board as ckb  # noqa: E402
from climaterisk_worker import coastal_connectivity as cc  # noqa: E402

BBOX = (129.5, 37.2, 130.5, 37.8)  # spans tiles N37_E129 and N37_E130


def test_connected_depth_wall_and_sea() -> None:
    z = np.array([[np.nan, 0.2, 0.5, 3.0, 0.1, 0.1]], np.float32)
    sea = np.array([[True, False, False, False, False, False]])
    d = cc.connected_depth(z, 1.0, sea, np.zeros_like(sea))
    assert d.dtype == np.float32
    np.testing.assert_allclose(d, [[np.nan, 0.8, 0.5, 0.0, 0.0, 0.0]], atol=1e-6)


def test_missing_tile_is_not_sea() -> None:
    z = np.array([[np.nan, 0.2, np.nan, 0.1]], np.float32)
    sea = np.array([[True, False, True, False]])  # NaN z would make col 2 "sea"
    miss = np.array([[False, False, True, False]])
    d = cc.connected_depth(z, 1.0, sea & ~miss, miss)
    assert np.isnan(d[0, 2]) and d[0, 3] == 0.0 and d[0, 1] == pytest.approx(0.8)


def test_nan_elevation_outside_sea_mask_is_nan_not_zero() -> None:
    z = np.array([[np.nan, np.nan, 0.2, 3.0]], np.float32)
    sea = np.array([[True, False, False, False]])  # col 1: NaN elevation, not flagged sea/missing
    d = cc.connected_depth(z, 1.0, sea, np.zeros_like(sea))
    assert np.isnan(d[0, 1])
    assert d[0, 2] == pytest.approx(0.8) and d[0, 3] == 0.0


def _fake_load_tile(la: int, lo: int, *, allow_download: bool) -> tuple[np.ndarray, np.ndarray]:
    assert allow_download is False
    if (la, lo) == (37, 130):
        raise cc.TerrainUnavailable("not cached")
    return np.zeros((1200, 1200), np.float32), np.ones((1200, 1200), np.float32)


def test_build_mosaic_missing_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cc, "load_tile", _fake_load_tile)
    m = cc.build_mosaic(BBOX, allow_download=False, missing_ok=True)
    assert m.missing is not None and m.missing[:, 1200:].all() and not m.missing[:, :1200].any()
    assert np.isnan(m.zmin[:, 1200:]).all()
    with pytest.raises(cc.TerrainUnavailable):
        cc.build_mosaic(BBOX, allow_download=False)
    assert cc.build_mosaic((129.1, 37.1, 129.9, 37.9), allow_download=False).missing is None


def test_run_writes_sparse_grid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    n = cc.CELLS_PER_DEG

    def tile(la: int, lo: int, *, allow_download: bool) -> tuple[np.ndarray, np.ndarray]:
        if (la, lo) == (37, 130):
            raise cc.TerrainUnavailable("not cached")
        zmin = np.full((n, n), 8.0, np.float32)
        zmin[:, :100] = np.nan  # sea on the west edge
        for j, h in enumerate((0.5, 1.2, 1.8)):  # three low strips, higher each
            zmin[:, 100 + 20 * j : 120 + 20 * j] = h
        return zmin, zmin + 1.0

    def fake_land(mos: cc.Mosaic, shp: Path) -> np.ndarray:
        land = np.ones(mos.shape, dtype=bool)
        land[:, :100] = False
        land[:, mos.shape[1] // 2 + n // 2 :] = False  # east half of the missing tile is sea
        return land

    stations = pd.DataFrame(
        {"name": ["a", "b"], "lat": [37.3, 37.7], "lon": [129.6, 129.6], "ahhw_m": [1.0, 1.0]}
    )
    monkeypatch.setattr(cc, "load_tile", tile)
    monkeypatch.setattr(cc, "land_mask", fake_land)
    monkeypatch.setattr(cc, "load_stations", lambda path: stations)
    meta = ckb.run(out_dir=tmp_path, bbox=BBOX)
    g = np.load(tmp_path / "coastal_khoa_kor.grid.npz")
    assert g["state"].dtype == np.uint8 and set(np.unique(g["state"])) <= {0, 1, 2}
    assert np.all(np.diff(g["idx_0"]) > 0) and np.all(g["depth_0"] > 0)
    assert len(g["idx_2"]) >= len(g["idx_1"]) >= len(g["idx_0"]) > 0  # higher datum floods more
    assert meta["missing_tiles"] == ["N37_E130"] and meta["layer_kind"] == "grid"
    assert [k["key"] for k in meta["keys"]] == ["slr0", "slr0.5", "slr1"]
    assert (g["state"] == 2).sum() == meta["n_no_data_cells"] > 0
    assert meta["counts"]["slr0"]["flooded"] == len(g["idx_0"])
    payload: dict[str, Any] = json.loads(
        (tmp_path / "coastal_khoa_kor.board.json").read_text("utf-8")
    )
    assert payload["pieces"] == [] and payload["meta"]["grid_file"] == "coastal_khoa_kor.grid.npz"
    assert (tmp_path / "coastal_khoa_kor.meta.json").exists()
    # missing cells carry no depth
    miss_flat = np.flatnonzero(g["state"].ravel() == 2)
    assert not np.isin(g["idx_2"], miss_flat).any()
