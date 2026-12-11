"""National coastal grid build: constants and npz layout only (uv env; no scipy needed)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "worker"))

import coastal_khoa_board as ckb  # noqa: E402


def test_state_constants_and_cell_state() -> None:
    assert (ckb.STATE_SEA, ckb.STATE_LAND, ckb.STATE_NO_DATA) == (0, 1, 2)
    land = np.array([[True, True, False, True]])
    znan = np.array([[False, True, True, True]])
    miss = np.array([[False, False, True, True]])
    out = ckb.cell_state(land, znan, miss)
    assert out.dtype == np.uint8
    assert out.tolist() == [[1, 0, 0, 2]]


def test_write_grid_layout(tmp_path: Path) -> None:
    state = np.array([[0, 1, 1], [1, 1, 2]], np.uint8)
    d0 = np.array([[np.nan, 0.0, 0.4], [0.0, 1.5, np.nan]], np.float32)
    d1 = np.array([[np.nan, 0.2, 0.9], [0.1, 2.0, np.nan]], np.float32)
    p = tmp_path / "g.npz"
    ckb.write_grid(p, west=124.0, north=38.9, res_deg=1 / 1200, state=state, depths=[d0, d1])
    g = np.load(p)
    assert g["west"].shape == () and g["west"].dtype == np.float64
    assert g["state"].dtype == np.uint8 and g["state"].tolist() == state.tolist()
    assert g["idx_0"].dtype == np.int64 and g["idx_0"].tolist() == [2, 4]
    assert g["depth_0"].dtype == np.float32
    np.testing.assert_allclose(g["depth_0"], [0.4, 1.5])
    assert g["idx_1"].tolist() == [1, 2, 3, 4]
    np.testing.assert_allclose(g["depth_1"], [0.2, 0.9, 0.1, 2.0])


def test_layer_keys_from_increments() -> None:
    keys = ckb.layer_keys([0.0, 0.5, 1.0])
    assert [k["key"] for k in keys] == ["slr0", "slr0.5", "slr1"]
    assert keys[0]["label"] == "약최고고조면(AHHW) · 현재" and keys[2]["label"] == "AHHW + 1.0 m"
    assert all(k["quantity"] == "water_depth_m" and k["scale"] == "level" for k in keys)
