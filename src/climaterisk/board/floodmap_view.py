"""Official flood-map polygons for one map view, read in memory and discarded.

The 홍수위험지도 (공공누리 제4유형) may be displayed on the local machine but never stored or
derived into files. ``view_polygons`` therefore opens only the zips whose indexed box meets the
view, parses them in memory (``floodmap_read``), clips to the view and returns GeoJSON. It writes
nothing: no file, no disk cache, and the log carries counts only, never coordinates.

The index (written by the Models tab through ``floodmap_depth.map_index``) is only read here.
A zip whose size/mtime no longer matches its row is reported as unreadable, never drawn.

Algorithm:
    View box in the map CRS: project the bbox corners and edge midpoints with
    ``lonlat_to_tm5186`` and take the envelope $[x_0,x_1]\\times[y_0,y_1]$ (a Transverse
    Mercator edge is curved), then grow it by $m$ of its width and height on each side,
    $x_0' = x_0 - m(x_1-x_0)$ etc. ASCII: box = envelope(projected points); grow by margin*size.
    Each polygon ring is clipped to the box (Sutherland-Hodgman) and projected back to degrees.
"""

from __future__ import annotations

import json
import re
import struct
import zipfile
from pathlib import Path
from typing import Any

import numpy as np

from climaterisk import paths
from climaterisk.board import floodmap_read as fr
from climaterisk.config import get_settings
from climaterisk.logger import get_logger

logger = get_logger(__name__)

# Mirrored from worker/climaterisk_worker/floodmap_depth.py (the API env cannot import the
# worker); tests/test_board_floodmap_view.py::test_constants_match_worker guards against drift.
RIVER_FOLDERS: dict[str, dict[int, str]] = {
    "national": {rp: f"유역별_{rp}년_빈도_국가하천_하천범람지도" for rp in (100, 200, 500)},
    "local": {100: "유역별_100년_빈도_지방하천_하천범람지도"},
}
URBAN_FOLDERS: dict[str, dict[int, str]] = {"urban": {100: "유역별_100년_빈도_도시침수지도"}}
BANDS: dict[str, tuple[float, float | None]] = {
    "N330": (0.0, 0.5),
    "N331": (0.5, 1.0),
    "N332": (1.0, 2.0),
    "N333": (2.0, 5.0),
    "N334": (5.0, None),
}

_VISUAL_BOARD_FILE = "visual_board.json"
_QUANTITY = "floodmap_depth_class"
_INDEX_FILES = {"river_flood": "rfm_index.json", "pluvial_flood": "cfm_index.json"}
_DRAW_ORDER = {"local": 0, "national": 1, "urban": 2}  # later = drawn on top
_NO_INDEX = "색인 없음: Models 탭에서 국내 모델 하천/도시 침수를 한 번 실행하면 만들어집니다"
_TOO_WIDE = "보기가 너무 넓습니다: 확대하세요"
_NOTE_BASINS = "유역 경계 자료가 없어, 지도 파일이 하나도 없는 유역은 이 목록에 나오지 않습니다"
_NOTE_LOCAL = "지방하천 지도는 100년만 있어 이 빈도에서는 그리지 않습니다 (빌려 쓰지 않음)"
_NOTE_FILL = "경계선 없이 채우기만 하세요: 잘린 조각이 상자 가장자리를 따라 이어질 수 있습니다"
_NOTE_STALE = "색인과 일치하지 않는(바뀌었거나 색인에 없는) 지도 파일은 그리지 않고 여기에 적습니다"
_NOTE_UNKNOWN = "등급 코드를 알 수 없는 조각은 '자료 없음'이 아니라 '등급 미상'으로 따로 칠합니다"


class ViewRefused(Exception):
    """The view cannot be served (too wide, too many files, no index ...).

    Attributes:
        status: HTTP status to answer with.
        message: Human-readable reason (Korean), the response ``detail``.
    """

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def basin_of(name: str) -> str | None:
    """The 4-digit basin of a map zip named ``..._<basin>_<rp>.zip``, or None."""
    m = re.search(r"_(\d{4})_\d+\.zip$", str(name))
    return m.group(1) if m else None


def _config() -> dict[str, Any]:
    """The ``rank1.floodmap_view`` block of ``visual_board.json``."""
    path = get_settings().library_path / _VISUAL_BOARD_FILE
    cfg: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))["rank1"]["floodmap_view"]
    return cfg


def _layer_cfg(cfg: dict[str, Any], layer: str) -> dict[str, Any]:
    spec = cfg["layers"].get(layer)
    if spec is None:
        raise ValueError(f"unknown floodmap layer {layer!r}")
    out: dict[str, Any] = spec
    return out


def virtual_layers() -> list[dict[str, Any]]:
    """Metas of the virtual flood-map layers; ``[]`` unless ``paths.floodmap_dir()`` exists."""
    if not paths.floodmap_dir().is_dir():
        return []
    cfg = _config()
    out: list[dict[str, Any]] = []
    for name, spec in cfg["layers"].items():
        out.append(
            {
                "layer": name,
                "label": spec["label"],
                "peril": spec["peril"],
                "units": "m",
                "layer_kind": "floodmap",
                "method_id": spec["method_id"],
                "key_kind": "return_period",
                "periods_kept": list(spec["periods_kept"]),
                "max_supported": None,
                "record_years": None,
                "resolution_arcsec": None,
                "cell_km_ns": None,
                "cell_km_ew": None,
                "hazard_source": spec["hazard_source"],
                "boundary_source": "환경부 홍수위험지도 원형",
                "use_tier": spec["use_tier"],
                "use_tier_reason": spec["use_tier_reason"],
                "notes": [
                    "지도 파일을 화면 영역마다 메모리에서만 읽고 저장하지 않습니다",
                    f"확대 {cfg['min_zoom']} 이상에서만 표시",
                ],
                "families": list(spec["families"]),
                "min_zoom": cfg["min_zoom"],
                "max_span_deg": cfg["max_span_deg"],
                "quantity": _QUANTITY,
            }
        )
    return out


def _stat_key(zp: Path) -> tuple[int, int]:
    st = zp.stat()
    return int(st.st_size), int(st.st_mtime_ns)


def _scan(
    root: Path, cache: Path, folders: dict[str, dict[int, str]]
) -> tuple[list[dict[str, Any]], list[tuple[str, int, str]]]:
    """Fresh index rows and ``(family, rp, name)`` of the zips with no usable row."""
    try:
        loaded = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ViewRefused(503, _NO_INDEX) from None
    if not isinstance(loaded, list):
        raise ViewRefused(503, _NO_INDEX)
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for row in loaded:
        if isinstance(row, dict) and isinstance(row.get("path"), str):
            p = Path(row["path"])
            by_key[(p.parent.name, p.name)] = row
    rows: list[dict[str, Any]] = []
    unindexed: list[tuple[str, int, str]] = []
    for family, per_rp in folders.items():
        for rp, folder in per_rp.items():
            for zp in sorted((root / folder).glob("*.zip")):
                row = by_key.get((folder, zp.name))
                bounds = row.get("bounds") if row else None
                fresh = False
                last_known = False
                if row is not None and isinstance(bounds, list) and len(bounds) == 4:
                    if "size" in row and "mtime_ns" in row:
                        try:
                            fresh = (row["size"], row["mtime_ns"]) == _stat_key(zp)
                        except OSError:
                            fresh = False
                        last_known = bool(row.get("last_known_bounds", False))
                    elif "size" not in row and "mtime_ns" not in row:
                        fresh, last_known = True, True  # older row format: accepted by name
                if not fresh:
                    unindexed.append((family, rp, zp.name))
                    continue
                out: dict[str, Any] = {
                    "family": family,
                    "rp": rp,
                    "name": zp.name,
                    "path": zp,
                    "basin": basin_of(zp.name),
                    "bounds": [float(v) for v in bounds],  # type: ignore[union-attr]
                    "empty": bool(row.get("empty", False)),
                }
                if last_known:
                    out["last_known_bounds"] = True
                rows.append(out)
    return rows, unindexed


def fresh_index(
    root: Path, cache: Path, folders: dict[str, dict[int, str]]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Index rows that still describe their zip, read-only.

    A row is used when its zip exists under ``root/<folder>/<name>`` (matched by folder and
    file name, not by the absolute path stored in the cache) and its ``(size, mtime_ns)``
    equals the zip's stat. A row of the older format (neither field) is accepted with
    ``last_known_bounds`` True while the zip exists (migration trade-off). Nothing is opened
    and nothing is written.

    Args:
        root: The flood-map folder (``paths.floodmap_dir()``).
        cache: Index JSON written by ``floodmap_depth.map_index``.
        folders: ``{family: {rp: folder}}`` to look at.

    Returns:
        ``(rows, unindexed)``: rows with ``family, rp, name, path, basin, bounds, empty``, and
        the names of existing zips without a usable row.

    Raises:
        ViewRefused: 503 when the cache file is missing or unreadable.
    """
    rows, unindexed = _scan(root, cache, folders)
    return rows, [name for _, _, name in unindexed]


def _intersects(b: list[float], box: tuple[float, float, float, float]) -> bool:
    return b[0] <= box[2] and b[2] >= box[0] and b[1] <= box[3] and b[3] >= box[1]


def _view_box(
    bbox: tuple[float, float, float, float], margin: float
) -> tuple[float, float, float, float]:
    """Envelope of the projected bbox corners and edge midpoints, grown by ``margin``."""
    w, s, e, n = bbox
    mx, my = (w + e) / 2, (s + n) / 2
    lon = np.array([w, mx, e, e, e, mx, w, w])
    lat = np.array([n, n, n, my, s, s, s, my])
    x, y = fr.lonlat_to_tm5186(lon, lat)
    x0, x1, y0, y1 = float(x.min()), float(x.max()), float(y.min()), float(y.max())
    gx, gy = (x1 - x0) * margin, (y1 - y0) * margin
    return x0 - gx, y0 - gy, x1 + gx, y1 + gy


def _ring_box_hits(ring: np.ndarray, box: tuple[float, float, float, float]) -> bool:
    return bool(
        ring[:, 0].min() <= box[2]
        and ring[:, 0].max() >= box[0]
        and ring[:, 1].min() <= box[3]
        and ring[:, 1].max() >= box[1]
    )


def _lonlat_ring(ring: np.ndarray) -> list[list[float]]:
    lon, lat = fr.tm5186_to_lonlat(ring[:, 0], ring[:, 1])
    return np.round(np.column_stack([lon, lat]), 6).tolist()  # type: ignore[no-any-return]


def _read_file(
    row: dict[str, Any], box: tuple[float, float, float, float], budget: int
) -> tuple[dict[str, list[list[list[list[float]]]]], int, str | None]:
    """Clipped polygons of one map file, per class code.

    Returns:
        ``(polygons_by_code, vertices, error_reason)``. ``error_reason`` is ``map_unreadable``
        or ``crs_unsupported`` (then the polygons are empty).

    Raises:
        ViewRefused: 413 when ``budget`` vertices are exceeded.
    """
    zpath: Path = row["path"]
    try:
        try:
            prj: str | None = fr.read_member(zpath, ".prj").decode("utf-8", "replace")
        except KeyError:
            prj = None
        if not fr.prj_is_5186(prj):
            return {}, 0, "crs_unsupported"
        records = fr.read_shp_records(fr.read_member(zpath, ".shp"))
        codes = fr.read_dbf_column(fr.read_member(zpath, ".dbf"), "SEG_CODE")
        if len(codes) != len(records):
            return {}, 0, "map_unreadable"
    except (ValueError, KeyError, IndexError, OSError, zipfile.BadZipFile, struct.error):
        return {}, 0, "map_unreadable"
    by_code: dict[str, list[list[list[list[float]]]]] = {}
    vertices = 0
    for rec, code in zip(records, codes, strict=True):
        if code is None or rec.xy.shape[0] == 0:
            continue
        if not _ring_box_hits(rec.xy, box):
            continue
        for group in fr.ring_groups(rec):
            if not _ring_box_hits(group[0], box):
                continue
            outer = fr.clip_ring(group[0], box)
            if outer.shape[0] == 0:
                continue
            rings = [outer]
            for hole in group[1:]:
                if _ring_box_hits(hole, box):
                    clipped = fr.clip_ring(hole, box)
                    if clipped.shape[0]:
                        rings.append(clipped)
            vertices += sum(r.shape[0] for r in rings)
            if vertices > budget:
                raise ViewRefused(413, _TOO_WIDE)
            by_code.setdefault(code, []).append([_lonlat_ring(r) for r in rings])
    return by_code, vertices, None


def view_polygons(layer: str, rp: int, bbox: tuple[float, float, float, float]) -> dict[str, Any]:
    """Official class polygons of ``layer`` at ``rp`` inside ``bbox``, from memory only.

    Rules: refuse a view wider than ``max_span_deg`` before reading anything; read only the
    zips whose indexed box meets the view; never draw another return period (a missing map is
    listed in ``no_map``); an unreadable (``map_unreadable``), non-EPSG:5186
    (``crs_unsupported``) or stale/unindexed (``index_stale``) file is listed in ``unreadable``
    and nothing is drawn from it. Features are for **fill-only** display (clipped pieces may be
    joined by zero-area edges along the view box).

    Args:
        layer: ``floodmap_river_kor`` or ``floodmap_urban_kor``.
        rp: Return period [years], one of the layer's ``periods_kept``.
        bbox: ``(west, south, east, north)`` in degrees.

    Returns:
        FeatureCollection dict with ``layer, rp, files_read, basins_in_view, no_map,
        unreadable, n_unknown_class, unknown_codes, notes``; one MultiPolygon feature
        (lon/lat, 6 decimals) per ``(file, code)`` with properties ``code, band, family,
        basin, rp``; ``band`` is None (counted in ``n_unknown_class``) for a class code the
        palette does not list.

    Raises:
        ValueError: Unknown layer, or ``rp`` not kept by the layer.
        ViewRefused: 413 too wide / too many files / too many vertices; 503 no index.
    """
    cfg = _config()
    spec = _layer_cfg(cfg, layer)
    if rp not in spec["periods_kept"]:
        raise ValueError(f"rp {rp} not in {spec['periods_kept']}")
    w, s, e, n = bbox
    if e - w > cfg["max_span_deg"] or n - s > cfg["max_span_deg"]:
        raise ViewRefused(413, _TOO_WIDE)
    all_folders = {**RIVER_FOLDERS, **URBAN_FOLDERS}
    folders = {f: all_folders[f] for f in spec["families"]}
    cache = paths.cache_dir("floodmap", _INDEX_FILES[spec["peril"]])
    box = _view_box(bbox, float(cfg["view_margin"]))
    rows, unindexed = _scan(paths.floodmap_dir(), cache, folders)

    notes: list[str] = []
    shown: set[tuple[str, int]]
    if spec["peril"] == "pluvial_flood":
        shown = {("urban", 100)}
    elif rp == 100:
        shown = {("national", 100), ("local", 100)}
    else:
        shown = {("national", rp)}
        notes.append(_NOTE_LOCAL)

    in_view = [r for r in rows if _intersects(r["bounds"], box)]
    basins = sorted({str(r["basin"]) for r in in_view if r["basin"] is not None})
    notes.append(_NOTE_BASINS)
    notes.append(_NOTE_FILL)

    fresh_by = {(r["family"], r["rp"], r["basin"]): r for r in rows}
    stale = {(f, p, basin_of(name)) for f, p, name in unindexed}
    no_map: list[dict[str, Any]] = []
    for basin in basins:
        for family, shown_rp in sorted(shown):
            row = fresh_by.get((family, shown_rp, basin))
            if row is not None and not row["empty"]:
                continue
            if row is not None:
                reason = "empty_file"
            elif (family, shown_rp, basin) in stale:
                reason = "index_stale"  # in the folder but not (or no longer) in the index
            else:
                reason = "no_file_for_rp"
            no_map.append({"basin": basin, "family": family, "rp": shown_rp, "reason": reason})

    unreadable: list[dict[str, str]] = [
        {"file": name, "reason": "index_stale"}
        for family, p, name in unindexed
        if (family, p) in shown
    ]
    if unreadable:
        notes.append(_NOTE_STALE)

    to_read = sorted(
        (r for r in in_view if (r["family"], r["rp"]) in shown and not r["empty"]),
        key=lambda r: (_DRAW_ORDER[r["family"]], r["name"]),
    )
    if len(to_read) > cfg["max_files_per_view"]:
        raise ViewRefused(413, _TOO_WIDE)

    features: list[dict[str, Any]] = []
    unknown_codes: set[str] = set()
    n_unknown_class = 0
    files_read: list[str] = []
    vertices = 0
    for row in to_read:
        by_code, used, error = _read_file(row, box, int(cfg["max_vertices"]) - vertices)
        if error is not None:
            unreadable.append({"file": row["name"], "reason": error})
            no_map.append(
                {"basin": row["basin"], "family": row["family"], "rp": row["rp"], "reason": error}
            )
            continue
        vertices += used
        files_read.append(row["name"])
        for code in sorted(by_code):
            band = _band_label(code)
            if band is None:
                n_unknown_class += 1
                unknown_codes.add(code)
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "MultiPolygon", "coordinates": by_code[code]},
                    "properties": {
                        "code": code,
                        "band": band,
                        "family": row["family"],
                        "basin": row["basin"],
                        "rp": row["rp"],
                    },
                }
            )
    if n_unknown_class:
        notes.append(_NOTE_UNKNOWN)
    logger.debug(
        "floodmap view: files=%d features=%d vertices=%d unknown_class=%d",
        len(files_read),
        len(features),
        vertices,
        n_unknown_class,
    )
    return {
        "type": "FeatureCollection",
        "features": features,
        "layer": layer,
        "rp": rp,
        "files_read": files_read,
        "basins_in_view": basins,
        "no_map": no_map,
        "unreadable": unreadable,
        "n_unknown_class": n_unknown_class,
        "unknown_codes": sorted(unknown_codes),
        "notes": notes,
    }


def _band_label(code: str) -> str | None:
    """Palette label of a class code (``0.5 m 미만`` ...), None when the palette lacks it."""
    from climaterisk.board import palette

    for cls in palette.classes(_QUANTITY):
        if cls.get("code") == code:
            return str(cls["label"])
    return None
