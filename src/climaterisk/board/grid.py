"""Grid layers of the visual board (coastal connected-bathtub depth): PNG overlay and lookup.

The grid file (``<layer>.grid.npz``, written by ``scripts/coastal_khoa_board.py``) holds a state
raster (sea / land / no data) and, per key, the sorted flat indices and depths of the flooded
cells only. This module reads it with numpy alone: the click lookup answers at the native cell,
the picture is a colour-classified PNG reduced by the display factor. Nothing is averaged: a
display block takes the maximum depth of its cells and a block is never filled from a neighbour.

Algorithm:
    Cell of a point: $r = \\lfloor (N - \\varphi)/\\delta \\rfloor$ and
    $c = \\lfloor (\\lambda - W)/\\delta \\rfloor$ with $N$, $W$ the northern and western edge
    (degrees), $\\delta$ the cell size (degrees), $\\varphi$ latitude, $\\lambda$ longitude.
    Display block of a cell with factor $f$: $(\\lfloor r/f \\rfloor, \\lfloor c/f \\rfloor)$;
    block depth $D_b = \\max_{(r,c) \\in b} d_{rc}$. Block colour: class of $D_b$ if $D_b > 0$,
    else the no-data colour if any cell of the block is no data, else transparent.
    ASCII: r = floor((north-lat)/res), c = floor((lon-west)/res); block depth = max over block.
"""

from __future__ import annotations

import struct
import threading
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from climaterisk.board import palette, store
from climaterisk.logger import get_logger

log = get_logger(__name__)

SEA, LAND, NO_DATA = 0, 1, 2
_STATE_NAMES = {SEA: "sea", LAND: "land", NO_DATA: "no_data"}
_DEPTH_QUANTITY = "water_depth_m"
_ROW_EPS = 1e-3  # overlaps below 0.1 % of a source row are float noise, not coverage
_DEPTH_MIN = 10.0**-4  # a flooded cell never rounds to 0 (= dry)
_DEPTH_DECIMALS = 4  # float32 depth -> JSON: 0.8 stays 0.8, not 0.800000011920929

_cache: dict[str, tuple[float, Grid]] = {}
_png_cache: dict[tuple[str, str, float], bytes] = {}
_lock = threading.Lock()


@dataclass(frozen=True)
class Grid:
    """Raster of a grid layer.

    Attributes:
        west: Western edge (degrees east).
        north: Northern edge (degrees north).
        res_deg: Cell size (degrees).
        state: uint8 ``(rows, cols)``, rows north to south; ``SEA`` / ``LAND`` / ``NO_DATA``.
        idx: Per key position, sorted flat (C-order) indices of cells with depth > 0.
        depth: Per key position, depth (m) of those cells, same order.
    """

    west: float
    north: float
    res_deg: float
    state: np.ndarray
    idx: list[np.ndarray]
    depth: list[np.ndarray]

    def cell(self, lon: float, lat: float) -> tuple[int, int] | None:
        """Row and column of the cell containing the point, ``None`` outside the grid."""
        r = int(np.floor((self.north - lat) / self.res_deg))
        c = int(np.floor((lon - self.west) / self.res_deg))
        rows, cols = self.state.shape
        if 0 <= r < rows and 0 <= c < cols:
            return r, c
        return None


def _grid_path(layer: dict[str, Any]) -> Path:
    return store.board_dir() / str(layer["meta"]["grid_file"])


def _key_position(layer: dict[str, Any], key: str) -> int:
    keys = store.layer_keys(layer)
    if key not in keys:
        raise ValueError(f"unknown key {key!r}; valid keys {keys}")
    return keys.index(key)


def load_grid(layer: dict[str, Any]) -> Grid:
    """The grid of a layer, cached by (file, modification time).

    Raises:
        FileNotFoundError: The grid file is absent (rebuild with the build script).
    """
    path = _grid_path(layer)
    mtime = path.stat().st_mtime  # FileNotFoundError when absent
    name = str(path)
    with _lock:
        hit = _cache.get(name)
        if hit is not None and hit[0] == mtime:
            return hit[1]
    n_keys = len(store.layer_keys(layer))
    with np.load(path) as npz:
        grid = Grid(
            west=float(npz["west"]),
            north=float(npz["north"]),
            res_deg=float(npz["res_deg"]),
            state=npz["state"],
            idx=[npz[f"idx_{i}"] for i in range(n_keys)],
            depth=[npz[f"depth_{i}"] for i in range(n_keys)],
        )
    log.info("grid loaded: state shape %s, %d keys", grid.state.shape, n_keys)
    with _lock:
        _cache[name] = (mtime, grid)
        _png_cache.clear()
    return grid


def grid_lookup(layer: dict[str, Any], lon: float, lat: float) -> dict[str, Any] | None:
    """Answer at a point from the native grid cell, ``None`` outside the grid.

    ``state`` is ``"sea"`` / ``"land"`` / ``"no_data"``. A land cell has a depth per key
    (``0.0`` = computed dry); sea and no-data cells carry ``None`` for every key (never 0).

    Raises:
        FileNotFoundError: The grid file is absent.
    """
    grid = load_grid(layer)
    rc = grid.cell(lon, lat)
    if rc is None:
        return None
    r, c = rc
    state = int(grid.state[r, c])
    keys = store.layer_keys(layer)
    values: dict[str, float | None] = {}
    flat = r * grid.state.shape[1] + c
    for i, key in enumerate(keys):
        if state != LAND:
            values[key] = None
            continue
        pos = int(np.searchsorted(grid.idx[i], flat))
        hit = pos < len(grid.idx[i]) and int(grid.idx[i][pos]) == flat
        values[key] = (
            max(round(float(grid.depth[i][pos]), _DEPTH_DECIMALS), _DEPTH_MIN) if hit else 0.0
        )
    return {
        "lon": lon,
        "lat": lat,
        "state": _STATE_NAMES[state],
        "values": values,
        "res_deg": grid.res_deg,
    }


def _hex_rgb(color: str) -> tuple[int, int, int]:
    h = color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def encode_png(rgba: np.ndarray) -> bytes:
    """PNG bytes of an RGBA image (uint8 ``(h, w, 4)``), stdlib zlib + struct, filter 0."""
    if rgba.ndim != 3 or rgba.shape[2] != 4 or rgba.dtype != np.uint8:
        raise ValueError("encode_png needs uint8 (h, w, 4)")
    h, w, _ = rgba.shape

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    raw = np.zeros((h, 1 + w * 4), np.uint8)
    raw[:, 1:] = rgba.reshape(h, w * 4)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw.tobytes(), 6))
        + chunk(b"IEND", b"")
    )


def _mercator_y(lat_deg: np.ndarray | float) -> np.ndarray:
    """Web Mercator ordinate (unit sphere) of a latitude in degrees."""
    y: np.ndarray = np.arcsinh(np.tan(np.radians(lat_deg)))
    return y


def _to_mercator_rows(
    depth: np.ndarray,
    flooded: np.ndarray,
    no_data: np.ndarray,
    north: float,
    south: float,
    row_deg: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Resample block rows (equal in latitude) to rows equal in Web Mercator y.

    Leaflet stretches an image linearly in EPSG:3857 y between its bounds, so the picture
    must have equally spaced Mercator rows. Output row $k$ (of $H$ = input row count) covers
    $y_k = y_N - k (y_N - y_S)/H$ to $y_{k+1}$; the edges are converted back with
    $\\varphi = 2\\arctan(e^{y}) - \\pi/2$ and the output takes the maximum depth, and the
    any-flag of flooded / no-data, of the input rows the latitude band overlaps. ASCII:
    out[k] = max(in[j] for j overlapping the lat band of mercator row k).
    """
    n_rows = depth.shape[0]
    y_n, y_s = float(_mercator_y(north)), float(_mercator_y(south))
    edges = y_n - np.arange(n_rows + 1) * (y_n - y_s) / n_rows
    lat_edges = np.degrees(2 * np.arctan(np.exp(edges)) - np.pi / 2)
    top = np.floor((north - lat_edges[:-1]) / row_deg + _ROW_EPS).astype(int)
    bot = np.ceil((north - lat_edges[1:]) / row_deg - _ROW_EPS).astype(int) - 1
    lo = np.clip(top, 0, n_rows - 1)
    hi = np.clip(np.maximum(bot, top), 0, n_rows - 1)
    out_d = np.zeros_like(depth)
    out_f = np.zeros_like(flooded)
    out_n = np.zeros_like(no_data)
    for k in range(n_rows):
        sl = slice(lo[k], hi[k] + 1)
        out_d[k] = depth[sl].max(axis=0)
        out_f[k] = flooded[sl].any(axis=0)
        out_n[k] = no_data[sl].any(axis=0)
    return out_d, out_f, out_n


def grid_png(layer: dict[str, Any], key: str) -> bytes:
    """RGBA overlay of one key: ``ceil(H/f) x ceil(W/f)`` pixels, ``f = meta.display_factor``.

    A block with any flooded cell is coloured by the class of its maximum depth; else a block
    with any no-data cell is grey; else transparent. Dry land (0 m) and sea are not painted.
    Cached in memory per (layer, key, file modification time).

    Raises:
        ValueError: Unknown key.
        FileNotFoundError: The grid file is absent.
    """
    pos = _key_position(layer, key)
    path = _grid_path(layer)
    mtime = path.stat().st_mtime
    memo = (str(path), key, mtime)
    with _lock:
        hit = _png_cache.get(memo)
    if hit is not None:
        return hit
    grid = load_grid(layer)
    f = int(layer["meta"]["display_factor"])
    rows, cols = grid.state.shape
    hb, wb = -(-rows // f), -(-cols // f)

    flat_flooded = grid.idx[pos]
    blocks = (flat_flooded // cols // f) * wb + (flat_flooded % cols) // f
    depth = np.zeros(hb * wb, np.float32)
    flooded = np.zeros(hb * wb, bool)
    np.maximum.at(depth, blocks, grid.depth[pos])
    flooded[blocks] = True
    no_data = np.zeros(hb * wb, bool)
    nd_flat = np.flatnonzero(grid.state == NO_DATA)
    no_data[(nd_flat // cols // f) * wb + (nd_flat % cols) // f] = True
    depth, flooded, no_data = _to_mercator_rows(
        depth.reshape(hb, wb),
        flooded.reshape(hb, wb),
        no_data.reshape(hb, wb),
        grid.north,
        grid.north - rows * grid.res_deg,
        f * grid.res_deg,
    )
    depth, flooded, no_data = depth.ravel(), flooded.ravel(), no_data.ravel()

    spec = palette.load_palettes()
    alpha = round(255 * float(spec["shared"]["fill_opacity"]))
    classes = palette.classes(_DEPTH_QUANTITY)
    breaks = np.array([c["up_to"] for c in classes[:-1]], np.float64)
    ramp = np.array([_hex_rgb(c["color"]) for c in classes], np.uint8)
    out = np.zeros((depth.size, 4), np.uint8)
    grey = np.array([*_hex_rgb(spec["shared"]["null"]["color"]), alpha], np.uint8)
    out[no_data] = grey
    cls = np.searchsorted(breaks, depth[flooded], side="left")  # = number of breaks below
    out[flooded, :3] = ramp[cls]
    out[flooded, 3] = alpha
    png = encode_png(out.reshape(hb, wb, 4))
    log.debug("grid png: key %s, %dx%d px, %d bytes", key, wb, hb, len(png))
    with _lock:
        _png_cache[memo] = png
    return png
