"""In-memory shapefile reader and EPSG:5186 transform for flood-map display.

The 홍수위험지도 (공공누리 제4유형) may be displayed locally but never stored or derived into
files. This module therefore only reads zip members into memory (never extracts) and
parses them with ``numpy`` and the standard library; nothing is written to disk.

The API environment has no shapely/pyproj/fiona, so the few needed primitives live here:
polygon ``.shp`` records, a ``.dbf`` column, ring grouping, Sutherland-Hodgman clipping,
and the Transverse Mercator transform of EPSG:5186 (Korea 2000 / Central Belt 2010).
"""

from __future__ import annotations

import re
import struct
import zipfile
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import numpy as np

from climaterisk.logger import get_logger

logger = get_logger(__name__)

# EPSG:5186 — GRS80 Transverse Mercator (Korea 2000 ≡ WGS84 at this precision).
_A = 6378137.0  # semi-major axis [m]
_F = 1.0 / 298.257222101  # flattening [-]
_PHI0 = np.radians(38.0)  # latitude of origin [rad]
_LAM0 = np.radians(127.0)  # central meridian [rad]
_K0 = 1.0
_FE = 200000.0  # false easting [m]
_FN = 600000.0  # false northing [m]
_MAX_MEMBER_BYTES = 512 * 1024 * 1024  # refuse larger zip members (in-memory read)
_E2 = 2 * _F - _F * _F
_EP2 = _E2 / (1 - _E2)


@dataclass(frozen=True)
class ShpRecord:
    """One shapefile record.

    Attributes:
        xy: ``(n, 2)`` float64 vertices in the map CRS; ``(0, 2)`` for a null shape.
        parts: int64 start index of each ring in ``xy``.
    """

    xy: np.ndarray
    parts: np.ndarray


def read_member(zpath: Path, suffix: str) -> bytes:
    """Read the first zip member ending in ``suffix`` (case-insensitive) into memory.

    Args:
        zpath: Zip archive path.
        suffix: Member suffix, e.g. ``".shp"``.

    Returns:
        Member bytes. Nothing is extracted to disk.

    Raises:
        KeyError: No member ends with ``suffix``.
        ValueError: The member is larger than 512 MB.
    """
    with zipfile.ZipFile(zpath) as zf:
        for name in zf.namelist():
            if name.lower().endswith(suffix.lower()):
                if zf.getinfo(name).file_size > _MAX_MEMBER_BYTES:
                    raise ValueError(f"zip member too large: {suffix}")
                return zf.read(name)
    raise KeyError(suffix)


def _polygon_record(data: bytes, start: int, end: int) -> ShpRecord:
    """Parse and validate one polygon record body spanning ``data[start:end]``."""
    if end - start < 44:
        raise ValueError("polygon record too short")
    n_parts, n_pts = struct.unpack_from("<2i", data, start + 36)
    if not 0 < n_parts <= n_pts or 44 + 4 * n_parts + 16 * n_pts > end - start:
        raise ValueError("polygon record part/point counts out of bounds")
    parts = np.frombuffer(data, "<i4", n_parts, start + 44).astype(np.int64)
    if parts[0] != 0 or parts[-1] >= n_pts or np.any(np.diff(parts) <= 0):
        raise ValueError("polygon record part indices invalid")
    xy = np.frombuffer(data, "<f8", 2 * n_pts, start + 44 + 4 * n_parts)
    return ShpRecord(xy.reshape(n_pts, 2).astype(np.float64), parts)


def read_shp_records(data: bytes) -> list[ShpRecord]:
    """Parse polygon (type 5) and null (type 0) records of a ``.shp`` file.

    Args:
        data: Whole ``.shp`` file bytes.

    Returns:
        One :class:`ShpRecord` per record, in file order.

    Raises:
        ValueError: Bad file code/header, an invalid record length or part/point
            layout, or a record of another shape type.
    """
    if len(data) < 100 or struct.unpack_from(">i", data, 0)[0] != 9994:
        raise ValueError("not a shapefile (bad file code or short header)")
    records: list[ShpRecord] = []
    pos = 100
    n = len(data)
    while pos + 8 <= n:
        (content_words,) = struct.unpack_from(">i", data, pos + 4)
        start = pos + 8
        end = start + 2 * content_words
        if content_words < 2 or end <= pos or end > n:
            raise ValueError("invalid shapefile record length")
        (shape_type,) = struct.unpack_from("<i", data, start)
        if shape_type == 0:
            records.append(ShpRecord(np.empty((0, 2), np.float64), np.empty(0, np.int64)))
        elif shape_type == 5:
            records.append(_polygon_record(data, start, end))
        else:
            raise ValueError(f"unsupported shape type {shape_type}")
        pos = end
    logger.debug("read_shp_records: %d records", len(records))
    return records


def read_dbf_column(data: bytes, column: str, encoding: str = "cp949") -> list[str | None]:
    """Read one column of a dBASE III ``.dbf`` as stripped strings.

    Args:
        data: Whole ``.dbf`` file bytes.
        column: Field name (case-sensitive, as stored).
        encoding: Text encoding of the values.

    Returns:
        Exactly one entry per dbf record, in order; ``None`` for a deleted record, so
        that indices stay aligned with the ``.shp`` records (the caller draws nothing
        for ``None``).

    Raises:
        KeyError: ``column`` is not a field of the file.
        ValueError: The file is shorter than its header declares.
    """
    n_rec, head_len, rec_len = struct.unpack_from("<IHH", data, 4)
    offset = 1  # byte 0 of each record is the deletion flag
    found: tuple[int, int] | None = None
    if head_len + n_rec * rec_len > len(data):
        raise ValueError("dbf shorter than its header declares")
    pos = 32
    while pos < head_len and data[pos] != 0x0D:
        if pos + 32 > len(data):
            raise ValueError("dbf field descriptor is truncated")
        name = data[pos : pos + 11].split(b"\x00")[0].decode("ascii", "replace")
        length = data[pos + 16]
        if name == column:
            found = (offset, length)
        offset += length
        pos += 32
    if found is None:
        raise KeyError(column)
    off, length = found
    out: list[str | None] = []
    for i in range(n_rec):
        rec = head_len + i * rec_len
        if data[rec : rec + 1] == b"*":
            out.append(None)
            continue
        out.append(data[rec + off : rec + off + length].decode(encoding, "replace").strip())
    return out


def _area2(ring: np.ndarray) -> float:
    """Twice the shoelace signed area of a closed ring (positive = counter-clockwise)."""
    x, y = ring[:, 0], ring[:, 1]
    return float(np.sum(x[:-1] * y[1:] - x[1:] * y[:-1]))


def ring_groups(rec: ShpRecord) -> list[list[np.ndarray]]:
    """Group a record's rings into ``[outer, hole, hole, ...]`` lists.

    Shapefile convention: an outer ring is clockwise (shoelace area < 0); each
    counter-clockwise ring is a hole of the latest outer ring. A hole before any outer
    ring is treated as an outer ring. Rings are returned closed.

    Args:
        rec: A parsed record.

    Returns:
        One list per polygon, outer ring first.
    """
    if rec.xy.shape[0] == 0:
        return []
    bounds = [*rec.parts.tolist(), rec.xy.shape[0]]
    groups: list[list[np.ndarray]] = []
    for a, b in pairwise(bounds):
        ring = rec.xy[a:b]
        if ring.shape[0] == 0:
            continue
        if not np.array_equal(ring[0], ring[-1]):
            ring = np.vstack([ring, ring[:1]])
        if _area2(ring) < 0 or not groups:
            groups.append([ring])
        else:
            groups[-1].append(ring)
    return groups


def _clip_edge(
    pts: list[np.ndarray], axis: int, bound: float, keep_greater: bool
) -> list[np.ndarray]:
    def inside(p: np.ndarray) -> bool:
        return bool(p[axis] >= bound) if keep_greater else bool(p[axis] <= bound)

    out: list[np.ndarray] = []
    for cur, nxt in zip(pts, pts[1:] + pts[:1], strict=True):
        cur_in, nxt_in = inside(cur), inside(nxt)
        if cur_in != nxt_in:
            t = (bound - cur[axis]) / (nxt[axis] - cur[axis])
            hit = cur + t * (nxt - cur)
            hit[axis] = bound
            out.append(hit)
        if nxt_in:
            out.append(nxt)
    return out


def clip_ring(xy: np.ndarray, box: tuple[float, float, float, float]) -> np.ndarray:
    """Clip a polygon ring to an axis-aligned box (Sutherland-Hodgman).

    Algorithm:
        The ring is clipped successively against the four half-planes of the box. For a
        directed edge $P_i \\to P_{i+1}$ against a boundary $u = b$ ($u$ is $x$ or $y$):
        keep $P_{i+1}$ if inside; if the edge crosses the boundary add
        $P_i + t\\,(P_{i+1}-P_i)$ with $t = (b - u_i)/(u_{i+1} - u_i)$.
        ASCII: t = (b - u_i) / (u_i+1 - u_i); hit = P_i + t * (P_i+1 - P_i).

    Note:
        Sutherland-Hodgman can join separate pieces of a concave ring with zero-area
        edges along the box boundary, so callers must fill the result without stroking
        its outline.

    Args:
        xy: ``(n, 2)`` ring vertices (closed or open).
        box: ``(xmin, ymin, xmax, ymax)`` in the same units as ``xy``.

    Returns:
        Closed ``(m, 2)`` ring, or ``(0, 2)`` when fewer than 3 distinct vertices remain.
        A ring entirely inside is returned unchanged.
    """
    xmin, ymin, xmax, ymax = box
    ring = np.asarray(xy, dtype=np.float64)
    if ring.shape[0] == 0:
        return np.empty((0, 2))
    if np.all(
        (ring[:, 0] >= xmin) & (ring[:, 0] <= xmax) & (ring[:, 1] >= ymin) & (ring[:, 1] <= ymax)
    ):
        closed_in = ring if np.array_equal(ring[0], ring[-1]) else np.vstack([ring, ring[:1]])
        return closed_in.copy()
    pts = list(ring[:-1] if np.array_equal(ring[0], ring[-1]) else ring)
    for axis, bound, greater in (
        (0, xmin, True),
        (0, xmax, False),
        (1, ymin, True),
        (1, ymax, False),
    ):
        if not pts:
            break
        pts = _clip_edge(pts, axis, bound, greater)
    if len(pts) < 3 or len({(float(p[0]), float(p[1])) for p in pts}) < 3:
        return np.empty((0, 2))
    return np.vstack([*pts, pts[0]])


def _meridian_arc(phi: np.ndarray | float) -> np.ndarray | float:
    """Meridional arc length from the equator [m] (Snyder 3-21)."""
    e2, e4, e6 = _E2, _E2**2, _E2**3
    return _A * (
        (1 - e2 / 4 - 3 * e4 / 64 - 5 * e6 / 256) * phi
        - (3 * e2 / 8 + 3 * e4 / 32 + 45 * e6 / 1024) * np.sin(2 * phi)
        + (15 * e4 / 256 + 45 * e6 / 1024) * np.sin(4 * phi)
        - (35 * e6 / 3072) * np.sin(6 * phi)
    )


def lonlat_to_tm5186(lon: np.ndarray, lat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Forward Transverse Mercator, WGS84/Korea 2000 degrees to EPSG:5186 metres.

    Algorithm:
        Snyder (1987) USGS PP 1395 eqs. 8-9..8-11 on GRS80.
        With $N = a/\\sqrt{1-e^2\\sin^2\\varphi}$,
        $T=\\tan^2\\varphi$, $C=e'^2\\cos^2\\varphi$, $A=(\\lambda-\\lambda_0)\\cos\\varphi$:
        $$x = F_E + k_0 N\\left[A + (1-T+C)\\tfrac{A^3}{6}
        + (5-18T+T^2+72C-58e'^2)\\tfrac{A^5}{120}\\right]$$
        $$y = F_N + k_0\\left\\{M-M_0 + N\\tan\\varphi\\left[\\tfrac{A^2}{2}
        + (5-T+9C+4C^2)\\tfrac{A^4}{24}
        + (61-58T+T^2+600C-330e'^2)\\tfrac{A^6}{720}\\right]\\right\\}$$
        ASCII: x = FE + k0*N*(A + (1-T+C)A^3/6 + ...);
        y = FN + k0*(M - M0 + N*tan(phi)*(A^2/2 + ...)).
        Symbols: lon/lat in degrees; $\\varphi_0=38^\\circ$, $\\lambda_0=127^\\circ$, $k_0=1$,
        $F_E=200000$ m, $F_N=600000$ m, $a=6378137$ m, $f=1/298.257222101$; $M$ meridian arc [m].

    Args:
        lon: Longitude [degrees east].
        lat: Latitude [degrees north].

    Returns:
        ``(x, y)`` easting and northing [m].
    """
    phi = np.radians(np.asarray(lat, dtype=np.float64))
    lam = np.radians(np.asarray(lon, dtype=np.float64))
    s, c = np.sin(phi), np.cos(phi)
    n = _A / np.sqrt(1 - _E2 * s * s)
    t = (s / c) ** 2
    cc = _EP2 * c * c
    a = (lam - _LAM0) * c
    x = _FE + _K0 * n * (
        a + (1 - t + cc) * a**3 / 6 + (5 - 18 * t + t * t + 72 * cc - 58 * _EP2) * a**5 / 120
    )
    y = _FN + _K0 * (
        _meridian_arc(phi)
        - _meridian_arc(_PHI0)
        + n
        * (s / c)
        * (
            a**2 / 2
            + (5 - t + 9 * cc + 4 * cc * cc) * a**4 / 24
            + (61 - 58 * t + t * t + 600 * cc - 330 * _EP2) * a**6 / 720
        )
    )
    return x, y


def tm5186_to_lonlat(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Inverse Transverse Mercator, EPSG:5186 metres to degrees.

    Algorithm:
        Snyder (1987) eqs. 8-12..8-18. Footpoint latitude from
        $M = M_0 + (y-F_N)/k_0$, $\\mu = M/\\left[a(1-e^2/4-3e^4/64-5e^6/256)\\right]$ and
        $\\varphi_1=\\mu+(\\tfrac{3e_1}{2}-\\tfrac{27e_1^3}{32})\\sin 2\\mu
        +(\\tfrac{21e_1^2}{16}-\\tfrac{55e_1^4}{32})\\sin 4\\mu
        +\\tfrac{151e_1^3}{96}\\sin 6\\mu+\\tfrac{1097e_1^4}{512}\\sin 8\\mu$. With
        $D=(x-F_E)/(N_1k_0)$, $R_1=a(1-e^2)/(1-e^2\\sin^2\\varphi_1)^{3/2}$:
        $$\\varphi=\\varphi_1-\\tfrac{N_1\\tan\\varphi_1}{R_1}\\left[\\tfrac{D^2}{2}-(5+3T_1+10C_1-4C_1^2-9e'^2)\\tfrac{D^4}{24}
        +(61+90T_1+298C_1+45T_1^2-252e'^2-3C_1^2)\\tfrac{D^6}{720}\\right]$$
        $$\\lambda=\\lambda_0+\\left[D-(1+2T_1+C_1)\\tfrac{D^3}{6}+(5-2C_1+28T_1-3C_1^2+8e'^2+24T_1^2)\\tfrac{D^5}{120}\\right]/\\cos\\varphi_1$$
        ASCII: phi = phi1 - (N1 tan(phi1)/R1)(D^2/2 - ...); lam = lam0 + (D - ...)/cos(phi1).

    Args:
        x: Easting [m].
        y: Northing [m].

    Returns:
        ``(lon, lat)`` in degrees.
    """
    xa = np.asarray(x, dtype=np.float64)
    ya = np.asarray(y, dtype=np.float64)
    e2, e4, e6 = _E2, _E2**2, _E2**3
    m = _meridian_arc(_PHI0) + (ya - _FN) / _K0
    mu = m / (_A * (1 - e2 / 4 - 3 * e4 / 64 - 5 * e6 / 256))
    e1 = (1 - np.sqrt(1 - e2)) / (1 + np.sqrt(1 - e2))
    phi1 = (
        mu
        + (3 * e1 / 2 - 27 * e1**3 / 32) * np.sin(2 * mu)
        + (21 * e1**2 / 16 - 55 * e1**4 / 32) * np.sin(4 * mu)
        + (151 * e1**3 / 96) * np.sin(6 * mu)
        + (1097 * e1**4 / 512) * np.sin(8 * mu)
    )
    s, c = np.sin(phi1), np.cos(phi1)
    c1 = _EP2 * c * c
    t1 = (s / c) ** 2
    n1 = _A / np.sqrt(1 - e2 * s * s)
    r1 = _A * (1 - e2) / (1 - e2 * s * s) ** 1.5
    d = (xa - _FE) / (n1 * _K0)
    phi = phi1 - (n1 * (s / c) / r1) * (
        d**2 / 2
        - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * _EP2) * d**4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1**2 - 252 * _EP2 - 3 * c1**2) * d**6 / 720
    )
    lam = (
        _LAM0
        + (
            d
            - (1 + 2 * t1 + c1) * d**3 / 6
            + (5 - 2 * c1 + 28 * t1 - 3 * c1**2 + 8 * _EP2 + 24 * t1**2) * d**5 / 120
        )
        / c
    )
    return np.degrees(lam), np.degrees(phi)


def _wkt_param(text: str, name: str) -> float | None:
    m = re.search(rf'PARAMETER\["{name}",\s*([-+0-9.eE]+)', text, re.IGNORECASE)
    return float(m.group(1)) if m else None


def prj_is_5186(prj_text: str | None) -> bool:
    """Whether a ``.prj`` describes EPSG:5186 (the only CRS this reader can display).

    Missing or empty text counts as 5186 (the worker's default). A WKT with no
    ``PARAMETER`` at all is accepted by the name ``Korea_2000_Korea_Central_Belt_2010`` or
    ``EPSG","5186"``. Any WKT with parameters must be ``Transverse_Mercator`` on a GRS80
    or WGS84 spheroid (identical at display precision) with metre units, latitude of
    origin 38, central meridian 127, scale 1, false easting 200000 and false northing
    600000 (tolerance 1e-6); a matching name never overrides a failing parameter.

    Args:
        prj_text: Contents of the ``.prj`` member, or ``None``.

    Returns:
        True when the file is already in EPSG:5186.
    """
    if prj_text is None or not prj_text.strip():
        return True
    if "PARAMETER[" not in prj_text.upper():
        return "Korea_2000_Korea_Central_Belt_2010" in prj_text or 'EPSG","5186"' in prj_text
    if not re.search(r'PROJECTION\["Transverse_Mercator"\]', prj_text, re.IGNORECASE):
        return False
    spheroid = re.search(
        r'SPHEROID\["[^"]*",\s*([-+0-9.eE]+),\s*([-+0-9.eE]+)', prj_text, re.IGNORECASE
    )
    if spheroid is None or abs(float(spheroid.group(1)) - _A) > 1e-3:
        return False
    inv_f = float(spheroid.group(2))
    if min(abs(inv_f - 298.257222101), abs(inv_f - 298.257223563)) > 1e-6:
        return False
    unit = re.findall(r'UNIT\["[^"]*",\s*([-+0-9.eE]+)', prj_text, re.IGNORECASE)
    if not unit or abs(float(unit[-1]) - 1.0) > 1e-9:  # last UNIT = the projected (linear) one
        return False
    expected = {
        "latitude_of_origin": 38.0,
        "central_meridian": 127.0,
        "scale_factor": 1.0,
        "false_easting": 200000.0,
        "false_northing": 600000.0,
    }
    for name, value in expected.items():
        got = _wkt_param(prj_text, name)
        if got is None or abs(got - value) > 1e-6:
            return False
    return True
