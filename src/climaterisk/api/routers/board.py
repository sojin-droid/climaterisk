"""Visual-board routes: national hazard pieces, point lookup, 시군구 summary (read-only)."""

from __future__ import annotations

import json
import math
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from climaterisk.board import cases, floodmap_view, grid, palette, store
from climaterisk.config import get_settings

router = APIRouter(prefix="/board", tags=["board"])

_VISUAL_BOARD_FILE = "visual_board.json"
_GRID_MISSING = "grid file missing: rebuild with scripts/coastal_khoa_board.py"
_LOOPBACK = {"127.0.0.1", "::1"}


def _layer(name: str) -> dict[str, Any]:
    try:
        return store.load_layer(name)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"unknown board layer {name!r}") from None


@router.get("/palettes")
def palettes() -> dict[str, Any]:
    """The colour spec (``assets/libraries/board_palettes.json``) unchanged."""
    return palette.load_palettes()


@router.get("/layers")
def layers() -> list[dict[str, Any]]:
    """Meta of every available layer, with its method role (1순위 / 검증 / 참고)."""
    return [store._with_role(m) for m in store.list_layers()]


@router.get("/layers/{name}")
def layer_meta(name: str) -> dict[str, Any]:
    """Meta of one layer, with its method role (1순위 / 검증 / 참고)."""
    return store._with_role(_layer(name)["meta"])


@router.get("/layers/{name}/geojson")
def layer_geojson(name: str, rp: float | None = None, key: str | None = None) -> dict[str, Any]:
    """Pieces as GeoJSON with ``value`` for ``key`` (metric layers) or ``rp`` (return period).

    400 if the key / return period is unknown or not computable, or neither is given.
    """
    layer = _layer(name)
    chosen: float | str | None = key if key is not None else rp
    if chosen is None:
        raise HTTPException(status_code=400, detail="give key=<k> (or rp=<years>)")
    try:
        return store.geojson(layer, chosen)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@router.get("/layers/{name}/image")
def layer_image(name: str, key: str | None = None) -> Response:
    """PNG overlay of a grid layer for ``key`` (400 non-grid layer / unknown key, 503 no file)."""
    layer = _layer(name)
    if store.layer_kind(layer) != "grid":
        raise HTTPException(status_code=400, detail="not a grid layer: use /geojson")
    try:
        png = grid.grid_png(layer, key if key is not None else "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail=_GRID_MISSING) from None
    return Response(content=png, media_type="image/png")


@router.get("/layers/{name}/lookup")
def layer_lookup(name: str, lon: float, lat: float) -> dict[str, Any]:
    """Value of the grid-cell piece containing the point (404 outside every piece)."""
    layer = _layer(name)
    try:
        hit = store.lookup(layer, lon, lat)
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail=_GRID_MISSING) from None
    if hit is None:
        if store.layer_kind(layer) == "grid":
            raise HTTPException(status_code=404, detail="outside the grid")
        if store.layer_kind(layer) == "floodmap":
            raise HTTPException(
                status_code=404, detail="no click value (flood-map layer): use /board/floodmap"
            )
        if store.layer_kind(layer) == "points":
            raise HTTPException(
                status_code=404, detail="no value away from stations (points layer)"
            )
        raise HTTPException(status_code=404, detail="no hazard piece at this point")
    return hit


def _parse_bbox(text: str) -> tuple[float, float, float, float]:
    """``west,south,east,north`` in degrees; ValueError when malformed or out of range."""
    parts = text.split(",")
    if len(parts) != 4:
        raise ValueError("bbox needs west,south,east,north")
    w, s, e, n = (float(p) for p in parts)
    if not all(math.isfinite(v) for v in (w, s, e, n)):
        raise ValueError("bbox values must be finite")
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise ValueError("bbox out of range or empty")
    return w, s, e, n


@router.get("/floodmap")
def floodmap(request: Request, layer: str, rp: int, bbox: str) -> JSONResponse:
    """Official flood-map class polygons of one view (loopback clients only, never cached).

    Read in memory per request; nothing is written (공공누리 제4유형). 400 malformed bbox,
    unknown layer or return period not kept by the layer; 403 non-loopback client; 413 / 503
    from ``ViewRefused`` as ``{"detail": ...}``.
    """
    headers = {"Cache-Control": "no-store"}
    if request.client is None or request.client.host not in _LOOPBACK:
        return JSONResponse({"detail": "local machine only"}, status_code=403, headers=headers)
    try:
        box = _parse_bbox(bbox)
        out = floodmap_view.view_polygons(layer, rp, box)
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400, headers=headers)
    except floodmap_view.ViewRefused as exc:
        return JSONResponse({"detail": exc.message}, status_code=exc.status, headers=headers)
    return JSONResponse(out, headers=headers)


@router.get("/layers/{name}/regions/{code}")
def layer_region(name: str, code: str) -> dict[str, Any]:
    """Piece count and min/max per key (and exposure sums) of one 시군구 (no mean)."""
    try:
        return store.region(_layer(name), code)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"unknown region {code!r}") from None


@router.get("/layers/{name}/regions")
def layer_regions(name: str) -> list[dict[str, Any]]:
    """Every 시군구 of one layer: code, name, piece count (sorted by code)."""
    return store.regions(_layer(name))


@router.get("/regions")
def regions() -> list[dict[str, str]]:
    """Union over layers of ``{code, name}`` sorted by code (for the 시군구 search)."""
    return store.all_regions()


@router.get("/regions/{code}")
def region_all(code: str) -> dict[str, Any]:
    """One row per layer for a 시군구: piece count and headline min/max (no mean, no ranking)."""
    try:
        rows = store.region_all(code)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"unknown region {code!r}") from None
    name = next(r["name"] for r in store.all_regions() if r["code"] == code)
    return {"code": code, "name": name, "layers": rows}


@router.get("/ladder")
def ladder() -> list[dict[str, Any]]:
    """The resolution ladder (national / sigungu / point / case) from ``visual_board.json``."""
    cfg = json.loads((get_settings().library_path / _VISUAL_BOARD_FILE).read_text(encoding="utf-8"))
    rungs: list[dict[str, Any]] = cfg["resolution_ladder"]
    return rungs


@router.get("/cases")
def cases_list() -> list[dict[str, Any]]:
    """Configured case twins with availability and badge."""
    return cases.list_cases()


@router.get("/cases/{case_id}")
def case_one(case_id: str) -> dict[str, Any]:
    """One case twin's page data (404 when unknown or not built)."""
    try:
        return cases.load_case(case_id)
    except (KeyError, FileNotFoundError):
        raise HTTPException(status_code=404, detail=f"unknown case {case_id!r}") from None


@router.get("/cases/{case_id}/figures/{file}")
def case_figure(case_id: str, file: str) -> FileResponse:
    """A figure listed in the case config (PNG); anything else is 404."""
    try:
        path = cases.figure_path(case_id, file)
    except (KeyError, FileNotFoundError):
        raise HTTPException(status_code=404, detail="no such figure") from None
    return FileResponse(path, media_type="image/png")
