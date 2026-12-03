# Board map: rank-1 layers (UTCI points, KHOA coastal grid, flood-map polygons)

Date: 2026-11-20 · Part 2 of the method registry (`2026-11-16-method-registry-design.md`) · approved by the user ("우선 다 진행하자").

## Intent

The board map still shows the old global models (ISIMIP river, Aqueduct coastal). Since 2026-11-16 the method registry names a Korean rank-1 method per peril. The map must show those rank-1 results so the map and the Models tab tell the same story. The old layers stay, labelled "참고" (reference).

## Goals

1. **Heat (HW) — UTCI station layer.** One point per ASOS station (97), coloured by mean annual days with daily-max open-field UTCI ≥ the headline threshold (`heat_utci.headline_threshold_c`) over `heat_utci.obs_years`, May–Sep.
   - Layers: present; SSP2-4.5 2051–2060; SSP5-8.5 2051–2060 (the future method of PR #62: monthly TAMAX delta, `heat_utci.future`); change = future − present, in days.
   - A station with fewer than `min_valid_years` valid years is a grey "값 없음" point. Nothing is drawn away from stations (user decision 2026-11-20: points only, no 시군구 fill, no interpolation).
   - Click: station name/id, value, years used, scenario note, and the `heat_utci.risk_caveat` text (same UTCI rise ≠ same regional risk).
2. **Coastal (CF) — KHOA AHHW connected bathtub grid.** National run of `coastal_connectivity` on the 90 m (3 arcsec) block-minimum GLO-30 mosaic: depth = datum − ground on sea-connected low cells, datum = nearest-station AHHW (+ increment).
   - Layers for the increments in `coastal_local.slr_increments_m` (0, +0.5, +1.0 m).
   - Stored once under `<DATA_ROOT>/derived/board/` (GLO-30 derived data may be stored). Missing GLO-30 tiles → NaN ("값 없음"), never 0; no download (`allow_download=False`).
   - Shown as one image overlay per layer; click returns depth (m) or 값 없음 / 0 m (dry land).
3. **River (RF) and urban (PF) — official flood-map polygons as they are.** The server reads only the polygons inside the current map view from the licensed zips, in memory, and returns them to the local browser. Nothing is written: no geometry file, no raster, no tile cache, no aggregation.
   - Loaded only at city zoom (a fixed minimum zoom); at national zoom the map shows a short note instead.
   - Selectors: river (national + local maps) or urban; return period 100 / 200 / 500 y (urban: 100 only, as on disk).
   - Colour = official depth class bands; legend uses the official class labels.
   - Where a basin has no map for the chosen period the view says so (no-map ≠ 0 m).

## Non-goals

- No 시군구 aggregation of any rank-1 layer (UTCI: user decision; flood map: KOGL type 4 no-modification).
- No new hazard method, no loss calculation on the board, no downloads.
- Basin-boundary NaN handling for the platform (deferred by the user 2026-11-19).

## Anti-goals

- Writing flood-map geometry or anything derived from it to disk, logs or the repo.
- Drawing a UTCI value where there is no station, or 0 where there is no data.
- Removing or re-ranking the reference layers.

## Constraints

- 홍수위험지도 (공공누리 제4유형): overlay only, never rasterise, store or commit geometry; display on the user's machine only (user decision 2026-11-16). Opening zips must not trigger a mass iCloud download: read only the zips whose index box intersects the view, through the existing stat-keyed index cache.
- ASOS (KOGL type 1) and GLO-30 derived values may be stored.
- Units: days for UTCI, metres for depth. NaN = no data; 0 = computed and none.
- Existing board conventions: layers described in `assets/libraries/visual_board.json`, built by `scripts/board_layer.py` into `derived/board/`, served by `src/climaterisk/api/routers/board.py` + `climaterisk.board.store`, drawn by `frontend/climaterisk/src/views/BoardView.tsx` (Leaflet).

## Approaches

One sensible way per layer, so no choice was put to the user beyond the UTCI display:

- UTCI: points (chosen) vs nearest-station 시군구 fill (rejected by the user: hides within-시군구 contrast).
- Coastal: stored 90 m grid drawn as an image (chosen) vs vector cells (too many features) vs per-view recomputation (slow; the grid is allowed to be stored).
- Flood map: per-view in-memory reads (chosen; the only form the licence allows) vs pre-cut tiles (stores geometry — forbidden) vs 시군구 aggregation (rejected 2026-11-16).

## Order

UTCI → coastal → flood-map polygons; each lands on its own commits with tests, one PR at the end.

## Left to the builder

File names, endpoint paths, the exact minimum zoom, image encoding of the coastal grid, colour ramps (reuse `board_palettes.json` style: per-peril colours), and how the layer list marks rank-1 vs 참고.
