"""Stdlib-only polygon shapefile zip writer for tests (no geopandas / fiona).

Writes ``<stem>.shp/.shx/.dbf`` into a zip, mirroring the layout of the licensed flood
maps (one polygon record per depth class, field ``SEG_CODE``). Used only with synthetic
geometry: the real maps are never opened or copied by tests.
"""

from __future__ import annotations

import struct
import zipfile
from pathlib import Path

Ring = list[tuple[float, float]]
Record = tuple[str, list[Ring]]


def _closed(ring: Ring) -> Ring:
    return ring if ring[0] == ring[-1] else [*ring, ring[0]]


def _polygon_content(rings: list[Ring]) -> bytes:
    if not rings:
        return struct.pack("<i", 0)  # null shape
    closed = [_closed(r) for r in rings]
    pts = [p for r in closed for p in r]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    parts, start = [], 0
    for r in closed:
        parts.append(start)
        start += len(r)
    out = struct.pack("<i4d2i", 5, min(xs), min(ys), max(xs), max(ys), len(closed), len(pts))
    out += struct.pack(f"<{len(parts)}i", *parts)
    for x, y in pts:
        out += struct.pack("<2d", x, y)
    return out


def _header(length_bytes: int, bounds: tuple[float, float, float, float]) -> bytes:
    head = struct.pack(">i5ii", 9994, 0, 0, 0, 0, 0, length_bytes // 2)
    head += struct.pack("<2i", 1000, 5)
    head += struct.pack("<8d", *bounds, 0.0, 0.0, 0.0, 0.0)
    return head


def write_polygon_zip(path: Path, stem: str, records: list[Record]) -> Path:
    """Write a zipped polygon shapefile with a ``SEG_CODE`` C(10) field.

    Args:
        path: Output ``.zip`` path.
        stem: Member base name (``<stem>.shp`` etc.).
        records: ``(code, rings)``; outers clockwise, holes counter-clockwise. An empty
            ring list writes a null shape.

    Returns:
        ``path``.
    """
    contents = [_polygon_content(rings) for _, rings in records]
    pts = [p for _, rings in records for r in rings for p in r]
    bounds = (
        (
            min(p[0] for p in pts),
            min(p[1] for p in pts),
            max(p[0] for p in pts),
            max(p[1] for p in pts),
        )
        if pts
        else (0.0, 0.0, 0.0, 0.0)
    )
    shp, shx, offset = b"", b"", 50  # offsets in 16-bit words, header = 50
    for i, c in enumerate(contents):
        shp += struct.pack(">2i", i + 1, len(c) // 2) + c
        shx += struct.pack(">2i", offset, len(c) // 2)
        offset += 4 + len(c) // 2
    shp_b = _header(100 + len(shp), bounds) + shp
    shx_b = _header(100 + len(shx), bounds) + shx

    field_len = 10
    rec_len = 1 + field_len
    head_len = 32 + 32 + 1
    dbf = struct.pack("<4BIHH20x", 3, 126, 11, 20, len(records), head_len, rec_len)
    dbf += (
        b"SEG_CODE".ljust(11, b"\x00") + b"C" + b"\x00" * 4 + bytes([field_len, 0]) + b"\x00" * 14
    )
    dbf += b"\x0d"
    for code, _ in records:
        dbf += b" " + code.encode("cp949").ljust(field_len)[:field_len]
    dbf += b"\x1a"

    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(f"{stem}.shp", shp_b)
        zf.writestr(f"{stem}.shx", shx_b)
        zf.writestr(f"{stem}.dbf", dbf)
    return path
