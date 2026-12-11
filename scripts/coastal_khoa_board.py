#!/usr/bin/env python
"""National coastal flood grid ``coastal_khoa_kor`` (board rank-1 coastal layer).

Connected bathtub at the KHOA 약최고고조면 (AHHW = M2+S2+K1+O1 amplitudes of the nearest
station) on Copernicus GLO-30 reduced to 3 arcsec by the block minimum, over the whole of South
Korea in one array (seams are handled by construction). Hazard only: no defences, no loss. Keys
``slr0`` (present), ``slr0.5``, ``slr1`` add the sea-level increments of ``coastal_local`` in
``physical_risk_config.json``. A GLO-30 tile that is not cached (e.g. Ulleungdo, N37_E130) is
never downloaded here: it is 값 없음 on land and acts as a wall (it is not sea). Run with the
CLIMADA env (scipy, rasterio, geopandas)::

    export CLIMATERISK_DATA_ROOT=~/Data/climaterisk
    ./.climada-env/bin/python scripts/coastal_khoa_board.py

Output in ``<DATA_ROOT>/derived/board``: ``coastal_khoa_kor.board.json``
(``{"meta", "pieces": []}``), ``.meta.json`` and ``coastal_khoa_kor.grid.npz``.

Grid file layout (``np.load``; read by the API with numpy only)::

    west, north, res_deg   0-d float64: NW corner of the mosaic (degrees) and cell size (degrees)
    state                  uint8 (rows, cols), rows north -> south, columns west -> east:
                           0 = SEA, 1 = LAND, 2 = NO_DATA (missing GLO-30 tile on land)
    idx_<i>                int64, sorted flat (C-order) indices into ``state`` of the cells whose
                           depth for key position ``i`` is > 0
    depth_<i>              float32, depth in metres of those cells, same order as ``idx_<i>``

A LAND cell absent from ``idx_<i>`` has depth 0 (dry); the key positions follow
``meta["keys"]``. Cell (r, c) covers lon ``west + c*res_deg`` .. +res_deg and lat
``north - r*res_deg`` .. -res_deg.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import _console  # noqa: F401  (UTF-8 console; see scripts/_console.py)
import numpy as np

REPO = Path(__file__).resolve().parents[1]
for extra in (REPO / "worker", REPO / "src"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from climaterisk_worker import coastal_connectivity as cc  # noqa: E402

log = logging.getLogger("coastal_khoa_board")

STATE_SEA = 0
STATE_LAND = 1
STATE_NO_DATA = 2

_GRID_NAME = "coastal_khoa_kor.grid.npz"
_HAZARD_SOURCE = (
    "KHOA 조화상수(약최고고조면 = M2+S2+K1+O1) + Copernicus GLO-30 3″ 블록 최소 + SGIS 시도 육지"
)
_USE_TIER_REASON = (
    "취약성·방어시설 없음(hazard-only). 한국 로컬 연안침수 대표 결과는 KHOA 약최고고조면 "
    "연결성 bathtub(사용자 결정 2026-11-16); 수심만 보고하며 손실·금액은 없다. 방어시설을 "
    "반영하지 않아 매립지는 과대 침수로 읽을 수 있다. docs/SCOPE.md §3 coastal_flood 행."
)


def cell_state(land: np.ndarray, z_nan: np.ndarray, missing: np.ndarray) -> np.ndarray:
    """Per-cell state: SEA, LAND or NO_DATA.

    A missing tile outside the SGIS land polygons is sea, so open-sea tiles that were never
    cached do not turn grey.

    Args:
        land: True inside the SGIS 시도 land polygons.
        z_nan: True where the elevation is NaN.
        missing: True on cells of tiles that could not be read.

    Returns:
        uint8 array of ``STATE_*`` codes.
    """
    state = np.full(land.shape, STATE_LAND, dtype=np.uint8)
    state[~land | (z_nan & ~missing)] = STATE_SEA
    state[missing & land] = STATE_NO_DATA
    return state


def write_grid(
    path: Path,
    *,
    west: float,
    north: float,
    res_deg: float,
    state: np.ndarray,
    depths: list[np.ndarray],
) -> None:
    """Write the state grid and the sparse depths (layout: see the module docstring).

    Args:
        path: Output ``.npz``.
        west: Mosaic west edge (degrees).
        north: Mosaic north edge (degrees).
        res_deg: Cell size (degrees).
        state: uint8 state grid, rows north to south.
        depths: One float32 depth grid (m, NaN allowed) per key position.
    """
    arrays: dict[str, Any] = {
        "west": np.float64(west),
        "north": np.float64(north),
        "res_deg": np.float64(res_deg),
        "state": state.astype(np.uint8, copy=False),
    }
    for i, d in enumerate(depths):
        flat = d.ravel()
        idx = np.flatnonzero(flat > 0)  # NaN compares False; ascending order
        arrays[f"idx_{i}"] = idx.astype(np.int64)
        arrays[f"depth_{i}"] = flat[idx].astype(np.float32)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, **arrays)


def layer_keys(increments: list[float]) -> list[dict[str, Any]]:
    """The layer keys (present datum and sea-level increments), from config values."""
    keys: list[dict[str, Any]] = []
    for inc in increments:
        label = "약최고고조면(AHHW) · 현재" if inc == 0 else f"AHHW + {inc:.1f} m"
        keys.append(
            {
                "key": f"slr{inc:g}",
                "label": label,
                "quantity": "water_depth_m",
                "units": "m",
                "scale": "level",
            }
        )
    return keys


def _board_cfg() -> dict[str, Any]:
    from climaterisk_worker import board

    cfg = json.loads(board.board_config_path().read_text(encoding="utf-8"))
    return dict(cfg["rank1"]["coastal"])


def _input_paths() -> tuple[Path, Path]:
    from climaterisk import paths

    return (
        paths.external_dir("khoa", "tidebed_harmonics_20250812.csv"),
        paths.external_dir("municipality", "sgis", "bnd_sido_00_2025_2Q.shp"),
    )


def run(
    out_dir: Path | None = None, bbox: tuple[float, float, float, float] | None = None
) -> dict[str, Any]:
    """Build the national grid and its metadata; return the metadata.

    Algorithm:
        $$d_k = \\mathrm{connected\\_depth}(z_{min},\\ \\tau_s + \\Delta_k,\\ S,\\ M)$$
        ASCII: depth_k = connected_depth(zmin, ahhw_of_nearest_station + increment_k, sea, missing)

        where $z_{min}$ is the 3-arcsec block-minimum elevation (m above MSL), $\\tau_s$ the
        AHHW of the nearest KHOA station (m), $\\Delta_k$ the sea-level increment of key $k$
        (m), $S = (\\text{outside SGIS land} \\cup \\text{NaN elevation}) \\setminus M$ the sea
        and $M$ the cells of unreadable tiles.

    Args:
        out_dir: Output folder (default ``paths.derived_board_dir()``).
        bbox: ``(lon0, lat0, lon1, lat1)`` (default ``rank1.coastal.bbox``).

    Returns:
        The meta dict (also written as ``.meta.json``).
    """
    from climaterisk.physical_risk import metrics

    t0 = time.time()
    bcfg = _board_cfg()
    layer = str(bcfg["layer"])
    if bbox is None:
        bbox = tuple(float(v) for v in bcfg["bbox"])  # type: ignore[assignment]
    assert bbox is not None
    if out_dir is None:
        from climaterisk import paths

        out_dir = paths.derived_board_dir()
    out_dir = Path(out_dir)
    increments = [float(v) for v in metrics.load_config()["coastal_local"]["slr_increments_m"]]
    keys = layer_keys(increments)
    khoa, shp = _input_paths()

    stations = cc.load_stations(khoa)
    mos = cc.build_mosaic(bbox, allow_download=False, missing_ok=True)
    assert mos.missing is not None
    missing = mos.missing
    land = cc.land_mask(mos, shp)
    z_nan = np.isnan(mos.zmin)
    state = cell_state(land, z_nan, missing)
    sea = (~land | z_nan) & ~missing
    del land
    base = cc.station_threshold_grid(mos, stations)
    log.info("coastal grid shape=%s dtype=%s", mos.zmin.shape, mos.zmin.dtype)

    depths: list[np.ndarray] = []
    counts: dict[str, dict[str, Any]] = {}
    for key, inc in zip(keys, increments, strict=True):
        d = cc.connected_depth(mos.zmin, base + np.float32(inc), sea, missing)
        wet = d > 0
        n = int(wet.sum())
        counts[key["key"]] = {
            "flooded": n,
            "max_depth_m": round(float(d[wet].max()), 3) if n else 0.0,
        }
        depths.append(d)
        log.info("%s: %d flooded cells", key["key"], n)

    # Sub check (diagnostic only; never changes the depth): narrow structures kept (block max).
    kept = cc.connected_depth(mos.zmax, base, sea, missing) > 0
    main0 = depths[0] > 0
    n_main, n_kept = int(main0.sum()), int(kept.sum())
    check = {
        "method": "structures_kept_connectivity",
        "n_flooded_main": n_main,
        "n_flooded_structures_kept": n_kept,
        "share_main_not_flooded_with_structures": (
            float((main0 & ~kept).sum()) / n_main if n_main else None
        ),
    }
    del kept, main0, base, sea, z_nan

    out_dir.mkdir(parents=True, exist_ok=True)
    write_grid(
        out_dir / _GRID_NAME,
        west=mos.west,
        north=mos.north,
        res_deg=mos.res_deg,
        state=state,
        depths=depths,
    )
    ny, nx = mos.shape
    south, east = mos.north - ny * mos.res_deg, mos.west + nx * mos.res_deg
    mid_lat = (mos.north + south) / 2
    cell_ns = mos.res_deg * 111.32
    lost = sorted(
        {
            cc._tile_name(la, lo)
            for la in range(math.floor(bbox[1]), math.floor(bbox[3]) + 1)
            for lo in range(math.floor(bbox[0]), math.floor(bbox[2]) + 1)
            if missing[
                int((mos.north - (la + 1)) * cc.CELLS_PER_DEG),
                int((lo - mos.west) * cc.CELLS_PER_DEG),
            ]
        }
    )
    meta: dict[str, Any] = {
        "layer": layer,
        "label": "연안침수 수심 (KHOA 약최고고조면 연결성 bathtub)",
        "layer_kind": "grid",
        "peril": "coastal_flood",
        "method_id": "cf.khoa_ahhw_bathtub",
        "key_kind": "metric",
        "keys": keys,
        "default_key": keys[0]["key"],
        "units": "m",
        "periods_kept": [],
        "max_supported": None,
        "record_years": None,
        "resolution_arcsec": 3.0,
        "cell_km_ns": round(cell_ns, 4),
        "cell_km_ew": round(cell_ns * math.cos(math.radians(mid_lat)), 4),
        "hazard_source": _HAZARD_SOURCE,
        "boundary_source": "SGIS 시도 2025_2Q (바다/육지 구분만)",
        "use_tier": "S",
        "use_tier_reason": _USE_TIER_REASON,
        "bounds": [[south, mos.west], [mos.north, east]],
        "res_deg": mos.res_deg,
        "display_factor": bcfg["display_factor"],
        "grid_file": _GRID_NAME,
        "missing_tiles": lost,
        "counts": counts,
        "n_no_data_cells": int((state == STATE_NO_DATA).sum()),
        "check": check,
        "notes": [
            "hazard-only: 방어시설(방조제·제방)·폭풍해일·파랑을 반영하지 않음; 약 90 m보다 "
            "좁은 구조물은 블록 최소로 제거됨",
            "0 m(침수 없음)인 육지는 칠하지 않음",
            "GLO-30 타일이 없는 육지 = 값 없음이며 벽으로 취급(바다로 보지 않음)",
        ],
        "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "runtime_seconds": round(time.time() - t0, 1),
    }
    payload = {"meta": meta, "pieces": []}
    (out_dir / f"{layer}.board.json").write_text(
        json.dumps(payload, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    (out_dir / f"{layer}.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    log.info("%s: counts %s, missing tiles %s", layer, counts, lost)
    return meta


def main() -> None:
    """CLI entry point."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="output folder")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    meta = run(args.out)
    print(f"{meta['layer']}: {meta['counts']}, missing tiles {meta['missing_tiles']}")


if __name__ == "__main__":
    main()
