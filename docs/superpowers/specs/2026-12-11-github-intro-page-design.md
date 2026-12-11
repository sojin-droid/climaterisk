# GitHub intro page: what open data can do for Korean physical climate risk

Date: 2026-12-11 · Step A (README) now, step B (GitHub Pages site) after; both asked for by the user.

## Intent

The public repository is the tool's introduction for companies that need a physical climate-risk analysis. It must show, with pictures and numbers, what resolution and level open data reaches in Korea, and where that stands next to CLIMADA-based services (EIOPA CLIMADA-App, delta-climate™ by CLIMADA Technologies). The tool itself is never offered: it runs on the user's Mac mini only (flood-map licence); computed values may be shown (user decision 2026-12-11).

Today the README leads with a Tokyo tropical-cyclone example and CLIMADA global hazards, which the method registry has since moved to "참고". The page tells the opposite of the code.

## Goals

1. **README rewritten (A)**, in this order:
   1. One-line claim: Korea, open data only, per-peril rank-1 method, hazard-only where no loss model is sourced.
   2. Three representative figures, one per peril (heat, coastal, river/urban flood) — see Figures.
   3. Comparison table, one row per peril × column per tool: our rank-1 method | EIOPA CLIMADA-App | delta-climate™. Columns: data source, spatial resolution, scenarios/horizons, monetary loss (yes/no), coverage. Every cell cites its source; unknown = "공개 자료에 없음" (never guessed).
   4. (Dropped 2026-12-11 at the user's request: the can/cannot table and the how-we-work section. The page is the tool description, one figure per peril with its text, and the comparison table.)
   5. Developer section moved below (install, run, tests), shortened; links to docs/.
2. **GitHub Pages site (B)**, later: the same content with larger figures and a resolution comparison viewer, built from `docs/site/` by GitHub Actions; README links to it.
   - As built (2026-12-11): hand-written static `docs/site/index.html`, no generator. `.github/workflows/pages.yml` copies it and `docs/img/intro_*.png` into the root of the existing `gh-pages` branch (the Pages source), leaving `poster/` untouched; Pages settings unchanged. The viewer is a swipe between two map-only coastal images (`intro_viewer_ref.png`, `intro_viewer_khoa.png`) drawn on identical axes by `scripts/intro_figures.py viewer`.
3. Repository tidy-up: description and topics updated; stale remote branches listed for the user to approve deletion.

## Figures (computed values only)

- **Heat:** UTCI ≥38 °C days at the ASOS stations (points, no interpolation), present and SSP5-8.5 2051–2060 change, side by side.
- **Coastal:** KHOA AHHW connected-bathtub depth (3″ ≈ 90 m) for one coastal area, next to the CLIMADA/Aqueduct reference cell grid of the same area: the resolution difference in one picture.
- **River/urban flood:** no map picture. Drawing the 홍수위험지도 outside our machine is not allowed (공공누리 제4유형). Instead: the CLIMADA river-flood reference grid (150″) for one city, plus a text panel stating that the rank-1 layer is the official flood-map polygon, shown only on our machine, and what values we return from it (depth class per asset). [Builder proposal — confirm.]

All figures follow `paper/figs/VISUALIZATION_RULES_KO.md` (paper figure style) and the dataviz checks; PNG in `docs/img/`.

## Comparison facts gathered so far

- EIOPA CLIMADA-App, documentation "Release latest", 2026-06-15 (EIOPA site): hazards Storm Europe, river flood, earthquake, wildfire, coastal flood; scenarios historical and RCP 2.6/4.5/6.0/8.5 (no future for storm, earthquake, wildfire); coastal flood RCP 4.5/8.5 for 2030/2050/2080; exposure LitPop; data files named `150arcsec` (≈ 4.6 km N–S, ≈ 3.7 km E–W at 37° N); return-period hazard and risk maps, NUTS2/EEA aggregation; Windows desktop app; for small and medium insurers and supervisors. Coverage outside Europe: not stated [미확인].
- delta-climate™: only third-party listings read so far [미확인]; the vendor's own pages must be read before any cell is filled.
- Ours: UTCI 95 ASOS stations (74 with a value, 2000–2019); KHOA AHHW + GLO-30 3″ grid, +0.5/+1.0 m increments; official 홍수위험지도 polygons, 100/200/500 y (urban 100 y).

## Non-goals

- No hosted demo, no downloadable data bundle, no "lightweight model" release now.
- No marketing claims without a source; no score or ranking against other tools.

## Anti-goals

- Any flood-map geometry, raster or screenshot in the repository or on the site.
- A comparison cell filled from memory or a third-party listing.
- Asset-level due-diligence data (고객실사자료) in any figure.

## Approaches

- A. README rewrite (chosen first): visible the moment a company opens the repository; one place to maintain.
- B. GitHub Pages site (chosen next): room for large figures and a viewer; more to build and maintain.
- C. Private link page outside GitHub (not chosen): GitHub visitors would not see it.

## Left to the builder

Figure areas (which coastal city), exact table wording, Korean/English balance (Korean first, English summary), site generator for B.
