"""Representative figures of the intro page (README, GitHub Pages): one per peril, computed values only.

Usage:
    <climada-env>/bin/python -I scripts/intro_figures.py [all|heat|coastal|river]

Reads (never writes) under CLIMATERISK_DATA_ROOT (default ~/Data/climaterisk):
    derived/board/heat_utci_stations_kor.board.json   UTCI >=38 degC days at ASOS stations (KOGL type 1 inputs)
    derived/board/coastal_khoa_kor.grid.npz            KHOA AHHW connected bathtub depth, 3 arcsec (GLO-30 derived)
    derived/board/coastal_flood_hist_kor.geojson       reference: WRI Aqueduct coastal 30 arcsec, 100-year depth
    derived/board/river_flood_hist_kor.geojson         reference: CLIMADA Data API river flood 150 arcsec, 100-year depth
    external/municipality/sgis/bnd_sido|sigungu_00_2025_2Q.shp   SGIS boundaries (base map only)
Writes docs/img/intro_{heat,coastal,river}.png and docs/img/intro_figure_numbers.csv (every number on a figure, with
its source file).

Never drawn: 홍수위험지도 polygons (공공누리 제4유형) - the rank-1 river/urban layer is described in text only.
Style follows the agrivoltaic paper rules (VISUALIZATION_RULES_KO.md): one hue per peril, darker = larger,
no data = grey + hatch (never 0), map furniture on every map, EPSG:5179, no title inside the graphic.
"""

from __future__ import annotations

import csv
import json
import math
import os
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pyproj
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from matplotlib.patches import Polygon as MPoly
from shapely.geometry import box

REPO = pathlib.Path(__file__).resolve().parents[1]
OUT = REPO / "docs" / "img"
DATA = pathlib.Path(
    os.environ.get("CLIMATERISK_DATA_ROOT", pathlib.Path.home() / "Data/climaterisk")
)
BOARD = DATA / "derived" / "board"
SGIS = DATA / "external" / "municipality" / "sgis"

# ---------------------------------------------------------------- style (agrivoltaic paper rules)
MM = 1 / 25.4
W = 180 * MM
FS, FS_S, FS_L = 7.0, 6.0, 8.0
INK, SOFT, FAINT, LAND = "#111111", "#55554F", "#B9B8B0", "#F1F0EA"
NODATA = "#DDDBD2"
HAZ = {"sea": "#1295A1", "flood": "#5B4BB7", "heat": "#D6336C"}
plt.rcParams.update(
    {
        "font.family": "Arial",
        "font.size": FS,
        "legend.fontsize": FS_S,
        "axes.linewidth": 0.6,
        "axes.edgecolor": INK,
        "text.color": INK,
        "xtick.color": INK,
        "ytick.color": INK,
        "xtick.major.size": 2.5,
        "ytick.major.size": 2.5,
        "hatch.linewidth": 0.4,
        "axes.unicode_minus": True,
        "savefig.dpi": 300,
        "legend.frameon": False,
    }
)

NUMS: list[dict] = []


def num(fig: str, label: str, value: object, source: str) -> None:
    """Register a number printed on a figure, with the file it comes from."""
    NUMS.append({"figure": fig, "label": label, "value": value, "source": source})


def ramp(hex_: str, n: int, lo: float = 0.18, hi: float = 1.0) -> list:
    """Single-hue ramp from a light tint to a shade darker than the hue (darkness = magnitude)."""
    c = np.array(matplotlib.colors.to_rgb(hex_))
    out = []
    for t in np.linspace(lo, hi, n):
        out.append(tuple(1 - (1 - c) * t) if t <= 0.8 else tuple(c * (1 - (t - 0.8) * 1.6)))
    return [tuple(np.clip(o, 0, 1)) for o in out]


def mn(x: str) -> str:
    return str(x).replace("-", "−")


# ---------------------------------------------------------------- base map + furniture (EPSG:5179, metres)
TO5179 = pyproj.Transformer.from_crs(4326, 5179, always_xy=True)
TO4326 = pyproj.Transformer.from_crs(5179, 4326, always_xy=True)
KOREA = (735e3, 1400e3, 1445e3, 2080e3)
_ADMIN: dict[str, gpd.GeoDataFrame] = {}


def admin(level: str) -> gpd.GeoDataFrame:
    if level not in _ADMIN:
        g = gpd.read_file(SGIS / f"bnd_{level}_00_2025_2Q.shp").to_crs(5179)
        g["geometry"] = g.geometry.simplify(400 if level == "sido" else 60)
        _ADMIN[level] = g
    return _ADMIN[level]


def graticule(ax, step: float) -> None:
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    cx, cy = TO4326.transform(
        [x0, x1, x0, x1, (x0 + x1) / 2, (x0 + x1) / 2], [y0, y0, y1, y1, y0, y1]
    )
    lo0, lo1, la0, la1 = min(cx), max(cx), min(cy), max(cy)
    lons = np.arange(math.floor(lo0 / step) * step, lo1 + step, step)
    lats = np.arange(math.floor(la0 / step) * step, la1 + step, step)
    xt, xl, yt, yl = [], [], [], []
    for lo in lons:
        la = np.linspace(la0 - step, la1 + step, 200)
        x, y = TO5179.transform(np.full_like(la, lo), la)
        ax.plot(x, y, color=INK, lw=0.25, alpha=0.35, zorder=1.5)
        xb = np.interp(y0, y, x)
        if x0 < xb < x1:
            xt.append(xb)
            xl.append(f"{round(lo, 6):g}°E")
    for la in lats:
        lo = np.linspace(lo0 - step, lo1 + step, 200)
        x, y = TO5179.transform(lo, np.full_like(lo, la))
        ax.plot(x, y, color=INK, lw=0.25, alpha=0.35, zorder=1.5)
        yb = np.interp(x0, x, y)
        if y0 < yb < y1:
            yt.append(yb)
            yl.append(f"{round(la, 6):g}°N")
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_xticks(xt)
    ax.set_xticklabels(xl, fontsize=FS_S)
    ax.set_yticks(yt)
    ax.set_yticklabels(yl, fontsize=FS_S, rotation=90, va="center")
    ax.tick_params(length=2, pad=1.5)


def north_arrow(ax, fx: float, fy: float, size: float = 0.07) -> None:
    """Arrow to true north at its own position (EPSG:5179 grid convergence is not zero off 127.5 deg E)."""
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    x, y = x0 + fx * (x1 - x0), y0 + fy * (y1 - y0)
    lo, la = TO4326.transform(x, y)
    xn, yn = TO5179.transform(lo, la + 0.05)
    ang = math.atan2(xn - x, yn - y)
    L = size * (y1 - y0)

    def rot(px, py):
        return (
            x + px * math.cos(ang) + py * math.sin(ang),
            y - px * math.sin(ang) + py * math.cos(ang),
        )

    ax.add_patch(
        MPoly(
            [rot(0, L), rot(0.28 * L, -0.12 * L), rot(0, 0.08 * L)],
            fc=INK,
            ec=INK,
            lw=0.5,
            zorder=20,
        )
    )
    ax.add_patch(
        MPoly(
            [rot(0, L), rot(-0.28 * L, -0.12 * L), rot(0, 0.08 * L)],
            fc="white",
            ec=INK,
            lw=0.5,
            zorder=20,
        )
    )
    tx, ty = rot(0, 1.22 * L)
    ax.text(tx, ty, "N", ha="center", va="center", fontsize=FS, weight="bold", zorder=20)


def scale_bar(ax, fx: float, fy: float, km: float) -> None:
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    x, y = x0 + fx * (x1 - x0), y0 + fy * (y1 - y0)
    h = 0.008 * (y1 - y0)
    m = km * 1000
    for a, b, c in ((0, 0.25, INK), (0.25, 0.5, "white"), (0.5, 1, INK)):
        ax.add_patch(Rectangle((x + a * m, y), (b - a) * m, h, fc=c, ec=INK, lw=0.5, zorder=20))
    for v in (0, 0.5, 1):
        ax.text(
            x + v * m,
            y - 0.9 * h,
            f"{km * v:g}" + (" km" if v == 1 else ""),
            ha="center",
            va="top",
            fontsize=FS_S,
            zorder=20,
        )


def map_axes(ax, extent, step: float, fine: bool = False) -> None:
    x0, x1, y0, y1 = extent
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.set_facecolor("white")
    lay = admin("sigungu" if fine else "sido")
    lay = lay[lay.intersects(box(x0, y0, x1, y1))]
    lay.plot(ax=ax, color=LAND, edgecolor="none", zorder=1)
    lay.boundary.plot(ax=ax, color="#8E8D86", linewidth=0.3, zorder=1.2)
    graticule(ax, step)
    for s in ax.spines.values():
        s.set_visible(True)
        s.set_linewidth(0.9)


def boundaries_on_top(ax, extent, fine: bool) -> None:
    x0, x1, y0, y1 = extent
    lay = admin("sigungu" if fine else "sido")
    lay[lay.intersects(box(x0, y0, x1, y1))].boundary.plot(
        ax=ax, color="#8E8D86", linewidth=0.3, zorder=6
    )


def locator(fig, rect, extent) -> None:
    ax = fig.add_axes(rect)
    x0, x1, y0, y1 = extent
    admin("sido").plot(ax=ax, color=LAND, edgecolor="#8E8D86", linewidth=0.2)
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec=INK, lw=1.0, zorder=5))
    ax.set_xlim(735e3, 1330e3)
    ax.set_ylim(1445e3, 2080e3)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(True)
        s.set_linewidth(0.6)


def panel(ax, letter: str, title: str) -> None:
    ax.text(
        0,
        1.02,
        letter,
        transform=ax.transAxes,
        fontsize=FS_L + 1,
        weight="bold",
        va="bottom",
        ha="left",
    )
    ax.text(0.06, 1.02, title, transform=ax.transAxes, fontsize=FS, va="bottom", ha="left")


def source_line(fig, text: str) -> None:
    """Small grey source note at the bottom, wrapped to the figure width (about one 6 pt character per mm)."""
    import textwrap

    width = int(fig.get_figwidth() / MM * 0.92)
    fig.text(
        0.01,
        0.01,
        textwrap.fill(text, width),
        fontsize=FS_S,
        color=SOFT,
        va="bottom",
        ha="left",
        linespacing=1.3,
    )


def save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png", dpi=300, facecolor="white")
    plt.close(fig)
    print(f"  wrote docs/img/{name}.png")


def binned_legend(ax, colors, labels, title, extra: list | None = None, loc="lower right") -> None:
    hs = [Patch(fc=c, ec="none", label=lab) for c, lab in zip(colors, labels, strict=False)] + (
        extra or []
    )
    ax.legend(
        handles=hs,
        title=title,
        loc=loc,
        fontsize=FS_S,
        title_fontsize=FS_S,
        handlelength=1.2,
        borderaxespad=0.4,
    )


# 150 arcsec cells (CLIMADA Data API river flood / LitPop, EIOPA CLIMADA-App data files) drawn as an outline grid
def climada_cells(ax, extent, res_deg: float = 150 / 3600) -> None:
    x0, x1, y0, y1 = extent
    cx, cy = TO4326.transform([x0, x1, x0, x1], [y0, y0, y1, y1])
    for lo in np.arange(math.floor(min(cx) / res_deg) * res_deg, max(cx) + res_deg, res_deg):
        la = np.linspace(min(cy) - 0.1, max(cy) + 0.1, 50)
        x, y = TO5179.transform(np.full_like(la, lo), la)
        ax.plot(x, y, color=INK, lw=0.35, ls=(0, (3, 2)), alpha=0.7, zorder=7)
    for la in np.arange(math.floor(min(cy) / res_deg) * res_deg, max(cy) + res_deg, res_deg):
        lo = np.linspace(min(cx) - 0.1, max(cx) + 0.1, 50)
        x, y = TO5179.transform(lo, np.full_like(lo, la))
        ax.plot(x, y, color=INK, lw=0.35, ls=(0, (3, 2)), alpha=0.7, zorder=7)


# ---------------------------------------------------------------- figure 1: heat (UTCI days at stations)
def heat() -> None:
    src = BOARD / "heat_utci_stations_kor.board.json"
    b = json.loads(src.read_text(encoding="utf-8"))
    pts = b["points"]
    meta = b["meta"]
    xs, ys = TO5179.transform([p["lon"] for p in pts], [p["lat"] for p in pts])
    specs = [
        (
            "obs_2000_2019",
            "UTCI ≥38 °C days per year, observed 2000–2019 (May–Sep)",
            [0, 5, 10, 20, 30, 1e9],
            ["< 5", "5–10", "10–20", "20–30", "≥ 30"],
            "days / yr",
        ),
        (
            "ssp585_change",
            "Change by SSP5-8.5 2051–2060 (observed + monthly TAMAX delta)",
            [-1e9, 5, 10, 15, 20, 1e9],
            ["< +5", "+5–10", "+10–15", "+15–20", "≥ +20"],
            "days / yr",
        ),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(W, 104 * MM))
    fig.subplots_adjust(left=0.06, right=0.99, top=0.95, bottom=0.12, wspace=0.12)
    cols = ramp(HAZ["heat"], 5)
    for ax, (key, title, edges, labels, unit), letter in zip(axes, specs, "ab", strict=False):
        map_axes(ax, KOREA, 1.0)
        vals = np.array(
            [np.nan if p["values"][key] is None else p["values"][key] for p in pts], dtype=float
        )
        ok = ~np.isnan(vals)
        idx = np.clip(np.digitize(vals[ok], edges[1:-1]), 0, 4)
        ax.scatter(
            np.array(xs)[ok],
            np.array(ys)[ok],
            s=16,
            c=[cols[i] for i in idx],
            edgecolors=INK,
            linewidths=0.4,
            zorder=10,
        )
        ax.scatter(
            np.array(xs)[~ok],
            np.array(ys)[~ok],
            s=16,
            facecolors=NODATA,
            edgecolors=SOFT,
            linewidths=0.4,
            hatch="//////",
            zorder=9,
        )
        n_ok, n_nd = int(ok.sum()), int((~ok).sum())
        num("intro_heat", f"{key} stations with a value", n_ok, str(src))
        num("intro_heat", f"{key} stations without a value", n_nd, str(src))
        nd = Line2D(
            [],
            [],
            marker="o",
            ls="",
            mfc=NODATA,
            mec=SOFT,
            mew=0.4,
            ms=4.5,
            label=f"no value ({n_nd} stations)",
        )
        binned_legend(ax, cols, labels, unit, [nd])
        north_arrow(ax, 0.08, 0.86)
        scale_bar(ax, 0.06, 0.06, 100)
        panel(ax, letter, title)
    num("intro_heat", "stations", meta["n_stations"], str(src))
    source_line(
        fig,
        "EPSG:5179 · one point per KMA ASOS station, no interpolation between stations · UTCI from ASOS hourly "
        "data + MK-PRISM v3.1 daily max (KMA); future: KMA AR6 5-model TAMAX monthly delta · boundaries SGIS 2025-2Q",
    )
    save(fig, "intro_heat")


# ---------------------------------------------------------------- figure 2: coastal (reference 30" vs KHOA 3")


COASTAL_LL = (126.45, 126.85, 35.85, 36.15)
COASTAL_EDGES = [0, 0.25, 0.5, 1.0, 2.0, 1e9]
COASTAL_LABELS = ["< 0.25", "0.25–0.5", "0.5–1", "1–2", "≥ 2"]


def _ll_extent(extent_ll) -> tuple:
    lo0, lo1, la0, la1 = extent_ll
    xa, ya = TO5179.transform([lo0, lo1], [la0, la1])
    return (xa[0], xa[1], ya[0], ya[1])


def _coastal_style():
    cols = ramp(HAZ["sea"], 5)
    return cols, ListedColormap(cols), BoundaryNorm([*COASTAL_EDGES[:-1], 100], len(cols))


def _coastal_ref(ax, extent, fig_name: str) -> None:
    """Reference: WRI Aqueduct 30 arcsec, 100-year coastal depth (board pieces)."""
    _, cmap, norm = _coastal_style()
    src = BOARD / "coastal_flood_hist_kor.geojson"
    ref = gpd.read_file(src).to_crs(5179)
    ref = ref[ref.intersects(box(extent[0], extent[2], extent[1], extent[3]))]
    ref = ref[ref["rp100"] > 0]
    map_axes(ax, extent, 0.1, fine=True)
    ref.plot(ax=ax, column="rp100", cmap=cmap, norm=norm, edgecolor="none", zorder=3)
    boundaries_on_top(ax, extent, True)
    climada_cells(ax, extent)
    num(fig_name, "reference pieces drawn (rp100 > 0)", len(ref), str(src))


def _coastal_khoa(ax, extent, extent_ll, fig_name: str) -> None:
    """Rank 1: KHOA AHHW connected bathtub, 3 arcsec (90 m), present."""
    _, cmap, norm = _coastal_style()
    lo0, lo1, la0, la1 = extent_ll
    src = BOARD / "coastal_khoa_kor.grid.npz"
    z = np.load(src)
    west, north, res = float(z["west"]), float(z["north"]), float(z["res_deg"])
    state = z["state"]
    rows, cols_n = state.shape
    r0, r1 = int((north - la1) / res), math.ceil((north - la0) / res)
    c0, c1 = int((lo0 - west) / res), math.ceil((lo1 - west) / res)
    sub = state[r0:r1, c0:c1]
    depth = np.full(state.size, np.nan, dtype=np.float32)
    depth[z["idx_0"]] = z["depth_0"]
    depth = depth.reshape(rows, cols_n)[r0:r1, c0:c1]
    lon_e = west + np.arange(c0, c1 + 1) * res
    lat_e = north - np.arange(r0, r1 + 1) * res
    LO, LA = np.meshgrid(lon_e, lat_e)
    X, Y = TO5179.transform(LO, LA)
    map_axes(ax, extent, 0.1, fine=True)
    shown = np.ma.masked_where(~((sub == 1) & (depth > 0)), depth)
    ax.pcolormesh(X, Y, shown, cmap=cmap, norm=norm, shading="flat", zorder=3, rasterized=True)
    nd = np.ma.masked_where(sub != 2, np.ones_like(depth))
    if nd.count():
        ax.pcolor(X, Y, nd, facecolor=NODATA, hatch="//////", edgecolor="none", zorder=3)
    boundaries_on_top(ax, extent, True)
    climada_cells(ax, extent)
    num(fig_name, "KHOA flooded cells in view", int(((sub == 1) & (depth > 0)).sum()), str(src))
    num(fig_name, "KHOA no-data cells in view", int((sub == 2).sum()), str(src))


def coastal(extent_ll=COASTAL_LL) -> None:
    extent = _ll_extent(extent_ll)
    cols, _, _ = _coastal_style()
    fig, axes = plt.subplots(1, 2, figsize=(W, 118 * MM))
    fig.subplots_adjust(left=0.07, right=0.99, top=0.93, bottom=0.24, wspace=0.14)
    _coastal_ref(axes[0], extent, "intro_coastal")
    panel(axes[0], "a", "Reference: global model, 30″ (≈ 0.9 km), 100-year flood depth")
    _coastal_khoa(axes[1], extent, extent_ll, "intro_coastal")
    panel(axes[1], "b", "Rank 1: KHOA tide level (AHHW), sea-connected, 3″ (≈ 90 m)")
    cell = Line2D(
        [],
        [],
        color=INK,
        lw=0.6,
        ls=(0, (3, 2)),
        label="150″ cell (≈ 4.6 × 3.7 km): CLIMADA Data API, EIOPA CLIMADA-App",
    )
    for ax in axes:
        north_arrow(ax, 0.92, 0.82, 0.09)
        scale_bar(ax, 0.05, 0.05, 10)
    hs = [Patch(fc=c, ec="none", label=lab) for c, lab in zip(cols, COASTAL_LABELS, strict=False)]
    hs += [
        Patch(fc=NODATA, ec=SOFT, hatch="//////", lw=0.4, label="no data (no GLO-30 tile)"),
        cell,
    ]
    fig.legend(
        handles=hs,
        title="depth (m)",
        loc="lower center",
        ncol=4,
        bbox_to_anchor=(0.5, 0.07),
        fontsize=FS_S,
        title_fontsize=FS_S,
        handlelength=1.2,
        columnspacing=1.2,
    )
    locator(fig, [0.005, 0.66, 0.065, 0.24], extent)
    source_line(
        fig,
        "EPSG:5179 · a: WRI Aqueduct Floods v2 inuncoast, historical sea level with subsidence, 100-year return period "
        "(30″) · b: KHOA harmonic constants (AHHW = M2+S2+K1+O1) + Copernicus GLO-30 3″ block minimum, present AHHW, "
        "no defences (dikes, seawalls) · a and b are different quantities: the figure compares resolution, not values",
    )
    save(fig, "intro_coastal")


def viewer(extent_ll=COASTAL_LL) -> None:
    """Two map-only images on identical axes for the site's swipe viewer (same extent, size and furniture)."""
    extent = _ll_extent(extent_ll)
    for name, draw in (
        ("intro_viewer_ref", lambda ax: _coastal_ref(ax, extent, "intro_viewer")),
        ("intro_viewer_khoa", lambda ax: _coastal_khoa(ax, extent, extent_ll, "intro_viewer")),
    ):
        fig, ax = plt.subplots(1, 1, figsize=(W * 0.62, W * 0.62 * 0.8))
        fig.subplots_adjust(left=0.1, right=0.98, top=0.98, bottom=0.08)
        draw(ax)
        north_arrow(ax, 0.92, 0.82, 0.09)
        scale_bar(ax, 0.05, 0.05, 10)
        fig.savefig(OUT / f"{name}.png", dpi=200, facecolor="white")
        plt.close(fig)
        print(f"  wrote docs/img/{name}.png")


# ---------------------------------------------------------------- figure 3: river (reference 150" only, Seomjin)
def river(extent_ll=(127.15, 127.70, 35.05, 35.42), focus=("36520", "36530")) -> None:
    """CLIMADA 150" river-flood reference zoomed on the middle Seomjin (Gokseong, Gurye), a reach it marks wet."""
    lo0, lo1, la0, la1 = extent_ll
    xa, ya = TO5179.transform([lo0, lo1], [la0, la1])
    extent = (xa[0], xa[1], ya[0], ya[1])
    edges = [0, 0.5, 1.0, 2.0, 5.0, 1e9]
    labels = ["< 0.5", "0.5–1", "1–2", "2–5", "≥ 5"]
    cols = ramp(HAZ["flood"], 5)
    cmap = ListedColormap(cols)
    norm = BoundaryNorm([*edges[:-1], 100], cmap.N)
    src = BOARD / "river_flood_hist_kor.geojson"
    ref = gpd.read_file(src).to_crs(5179)
    foc = ref[ref["code"].isin(focus)]
    foc_wet = foc[foc["rp100"] > 0]
    num("intro_river", "Gokseong + Gurye pieces", len(foc), str(src))
    num("intro_river", "Gokseong + Gurye pieces with 100-year depth > 0", len(foc_wet), str(src))
    num(
        "intro_river",
        "Gokseong + Gurye max 100-year depth (m)",
        round(float(foc_wet["rp100"].max()), 2),
        str(src),
    )
    view = ref[ref.intersects(box(extent[0], extent[2], extent[1], extent[3])) & (ref["rp100"] > 0)]
    num("intro_river", "pieces drawn in view (rp100 > 0)", len(view), str(src))

    fig, ax = plt.subplots(1, 1, figsize=(W * 0.62, 118 * MM))
    fig.subplots_adjust(left=0.1, right=0.98, top=0.93, bottom=0.2)
    map_axes(ax, extent, 0.1, fine=True)
    view.plot(ax=ax, column="rp100", cmap=cmap, norm=norm, edgecolor="none", zorder=3)
    boundaries_on_top(ax, extent, True)
    climada_cells(ax, extent)
    sg = admin("sigungu")
    sg = sg[sg["SIGUNGU_CD"].isin(focus)]
    sg.boundary.plot(ax=ax, color=INK, linewidth=1.0, zorder=8)
    for _, row in sg.iterrows():
        pt = row.geometry.representative_point()
        ax.text(
            pt.x,
            pt.y,
            {"36520": "Gokseong", "36530": "Gurye"}[row["SIGUNGU_CD"]],
            fontsize=FS_S,
            ha="center",
            va="center",
            zorder=21,
            bbox={"boxstyle": "square,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.85},
        )
    panel(ax, "", "Reference: CLIMADA river flood, 150″ (≈ 4.6 km), 100-year depth")
    north_arrow(ax, 0.94, 0.55, 0.08)
    scale_bar(ax, 0.6, 0.07, 10)
    cell = Line2D(
        [],
        [],
        color=INK,
        lw=0.6,
        ls=(0, (3, 2)),
        label="150″ cell: CLIMADA Data API, EIOPA CLIMADA-App",
    )
    hs = [Patch(fc=c, ec="none", label=lab) for c, lab in zip(cols, labels, strict=False)] + [cell]
    fig.legend(
        handles=hs,
        title="depth (m)",
        loc="lower center",
        ncol=3,
        bbox_to_anchor=(0.55, 0.07),
        fontsize=FS_S,
        title_fontsize=FS_S,
        handlelength=1.2,
        columnspacing=1.2,
    )
    locator(fig, [0.83, 0.75, 0.145, 0.17], extent)
    source_line(
        fig,
        "EPSG:5179 · CLIMADA Data API river_flood historical 1980–2000, KOR, 150″ (CC BY 4.0) · cut by SGIS 2025-2Q "
        "districts · one depth per 150″ cell, so a whole cell reads as wet or dry · rank 1 (official MoE flood "
        "hazard maps) is not drawn: KOGL type 4, shown on our machine only",
    )
    save(fig, "intro_river")


def main(argv: list[str]) -> None:
    what = argv[1] if len(argv) > 1 else "all"
    for name, fn in (("heat", heat), ("coastal", coastal), ("river", river), ("viewer", viewer)):
        if what in ("all", name):
            fn()
    if NUMS:
        with open(OUT / "intro_figure_numbers.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["figure", "label", "value", "source"])
            w.writeheader()
            for row in NUMS:
                row = dict(row, source=row["source"].replace(str(DATA), "<DATA_ROOT>"))
                w.writerow(row)


if __name__ == "__main__":
    main(sys.argv)
