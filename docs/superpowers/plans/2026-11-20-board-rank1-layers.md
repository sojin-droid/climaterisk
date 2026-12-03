# Board Rank-1 Layers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The board map shows the rank-1 result of each peril (UTCI station points, KHOA connected-bathtub coastal grid, official flood-map polygons per view), and labels every older layer 참고.

**Architecture:**
- Two new board layer kinds are built once into `<DATA_ROOT>/derived/board/`: `points` (UTCI, one row per ASOS station) and `grid` (coastal depth, sparse 90 m grid + cell state). Both are ordinary `<layer>.board.json` files with `"pieces": []`, so every existing piece-only code path (regions, 시군구 panel) skips them without change.
- The flood map is a third kind, `floodmap`: a virtual layer (no file) whose polygons are read per view, in memory, by a pure numpy/stdlib shapefile reader in the API process, and returned with `Cache-Control: no-store`. Nothing is written.
- Rank-1 / 검증 / 참고 labels come from the method registry at serve time (`climaterisk.board.roles`), so no old layer is rebuilt.

**Tech Stack:** Python 3.11 (FastAPI API in the uv env: numpy + stdlib only, no scipy/shapely/pyproj), CLIMADA env for builds (scipy, rasterio, geopandas, pythermalcomfort), React 18 + react-leaflet 4, Playwright (CI).

**Spec:** `docs/superpowers/specs/2026-11-20-board-rank1-layers-design.md` (binding). Parent: `docs/superpowers/specs/2026-11-16-method-registry-design.md` (rules 0–6, "지도 화면" section).

## Global Constraints

- **홍수위험지도 (공공누리 제4유형):** never rasterise, store, cache or commit its geometry or anything derived from it (no file, no disk tile cache, no browser HTTP cache, no log line with coordinates). Display only on the local machine. Polygons are read in memory per request and discarded (an in-process LRU of parsed bytes is allowed; nothing on disk).
- **Flood-map tests:** use synthetic zips written by the test itself (pattern of `tests/test_korea_local_flood_maps.py`, but with the stdlib writer of Task 5 because the API env has no geopandas). Tests touching real maps are opt-in with `CLIMATERISK_REAL_MAPS=1` and skipped otherwise. No test opens a real zip by default.
- **No downloads.** GLO-30 is read with `allow_download=False`. Never modify `~/Data/climaterisk/cache` from tests (conftest isolates `CLIMATERISK_DATA_ROOT`; tests that touch `load_tile` monkeypatch it).
- **NaN = no data, 0 = computed none.** JSON writes `null` for NaN. Never fill from a neighbour, another station, another return period or another model.
- **UTCI is drawn only at stations.** No interpolation, no 시군구 fill, no nearest-station value at a click away from a station.
- **Reference layers stay** (not removed, not re-ranked) and are labelled 참고.
- **Units:** UTCI in days per year (`일/년`), depth in metres (`m`).
- **Project conventions (CLAUDE.md):** type hints + Google docstrings on public functions; `Algorithm:` section (LaTeX + ASCII) for math; log shapes/counts, never arrays or coordinates; conventional commits ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; never commit data files.
- **Environments:**
  - uv env (API, most tests): `cd ~/Developer/climaterisk-registry && export PATH=$HOME/.local/bin:/usr/bin:/bin; uv run --all-extras pytest <files> -q -p no:cacheprovider; echo exit=$?` — `-q` prints no summary here, so **check `exit=0`**.
  - CLIMADA env (scipy / rasterio / geopandas / pythermalcomfort tests and the real builds): `/Users/junsojin/Developer/climaterisk/.climada-env/bin/python -m pytest <files> -q -p no:cacheprovider; echo exit=$?` (no pydantic there: never import `climaterisk.config`, `climaterisk.board.palette` or `climaterisk.board.store` from code that runs in this env).
  - Lint: `uv run --all-extras ruff check . && uv run --all-extras ruff format --check . && uv run --all-extras mypy src/`.
  - Frontend type check: the worktree has no `node_modules`. Run `ln -s ~/Developer/climaterisk/frontend/climaterisk/node_modules frontend/climaterisk/node_modules && npm --prefix frontend/climaterisk run typecheck; echo exit=$?; rm frontend/climaterisk/node_modules` (plain `rm` of the symlink only; never commit it).
  - Playwright browsers are not installed locally: write/modify e2e specs under `frontend/climaterisk/e2e/` for CI; locally only type-check them.
- **Real national builds** (UTCI all stations, coastal national grid) are run once by the controller in Task 9, never inside unit tests.
- **Config, not literals:** layer names, limits and display factors live in a new `rank1` section of `assets/libraries/visual_board.json` (bump `_meta.version` to `1.4.0`, `updated` `2026-11-20`); colours in `assets/libraries/board_palettes.json`.

## Review Focus

1. **A station whose own data fails the rules while a neighbour passes:** `open_field_utci` falls back to the nearest usable station; at a station point that would paint the neighbour's value. Expected: grey 값 없음 with the reason. (Task 1 test `test_station_with_foreign_row_is_null`.)
2. **A land GLO-30 tile that is not cached (Ulleungdo, N37_E130):** a NaN elevation is "sea" in `tidal_mask`; a missing tile must instead be NaN 값 없음 and must neither flood nor act as sea for its neighbours. (Task 3 test `test_missing_tile_is_not_sea`.)
3. **A view where a basin has the 100-y national map but not the 200-y one:** at 200 y the basin is listed `no_file_for_rp` and nothing from the 100-y file is drawn. (Task 6 test `test_no_file_for_rp_is_listed_not_borrowed`.)
4. **Fast panning at city zoom:** an older, slower flood-map response must not replace the newer view, and the old request is aborted. (Task 7 e2e `floodmap: stale response is dropped`.)
5. **Clicking the coastal layer on the sea or a dry cell:** sea reads 바다, dry land reads `0 m (침수 없음)`, a missing tile reads 값 없음 — three different answers, never all "0". (Task 4 test `test_grid_lookup_states`.)

Also pinned (lower likelihood): the flood-map response is not cached by the browser (`Cache-Control: no-store`, Task 6); a request from a non-loopback client is refused (Task 6).

---

## Shared shapes (read by every task)

`<layer>.board.json` for the new kinds is `{"meta": {...}, "pieces": [], ...}`. Meta fields common to all kinds (in addition to the existing `layer, label, peril, units, hazard_source, boundary_source, use_tier, use_tier_reason, notes`):

| field | points (UTCI) | grid (coastal) | floodmap (virtual) |
|---|---|---|---|
| `layer_kind` | `"points"` | `"grid"` | `"floodmap"` |
| `method_id` | `"hw.open_field_utci"` | `"cf.khoa_ahhw_bathtub"` | `"rf.floodmap_class"` / `"pf.floodmap_urban_class"` |
| `key_kind` | `"metric"` | `"metric"` | `"return_period"` |
| `keys` | 5 keys (Task 1) | 3 keys (Task 3) | — |
| `periods_kept` | `[]` | `[]` | `[100, 200, 500]` / `[100]` |
| `max_supported`, `record_years` | `null` | `null` | `null` |
| `resolution_arcsec`, `cell_km_ns`, `cell_km_ew` | `null` | `3.0`, `0.0926`, `0.074` (as computed) | `null` |
| `boundary_source` | `"관측소 지점 (경계 없음)"` | `"SGIS 시도 2025_2Q (바다/육지 구분만)"` | `"환경부 홍수위험지도 원형"` |
| extra | `risk_caveat`, `min_valid_years`, `n_stations`, `n_with_value` | `bounds` `[[south, west], [north, east]]`, `grid_file`, `res_deg`, `display_factor`, `missing_tiles`, `check` | `families`, `min_zoom`, `max_span_deg`, `quantity: "floodmap_depth_class"` |

Absent `layer_kind` means `"pieces"` (every existing layer). Task 8 adds `method_role` (`"main"|"check"|"reference"`), `method_rank` (`1|null`) and `role_label` (`"1순위"|"검증"|"참고"`) to every listed meta at serve time.

New `visual_board.json` section (each task adds its own sub-key):

```json
"rank1": {
  "heat_utci": {"layer": "heat_utci_stations_kor"},
  "coastal": {"layer": "coastal_khoa_kor", "bbox": [124.0, 33.0, 131.9, 38.9], "display_factor": 3},
  "floodmap_view": {"min_zoom": 13, "max_span_deg": 0.35, "max_files_per_view": 8,
                    "max_vertices": 800000, "view_margin": 0.1, "layers": {...}},
  "layer_methods": {...}
}
```

---

### Task 1: UTCI station layer build

**Files:**
- Create: `scripts/heat_utci_board.py`
- Modify: `assets/libraries/visual_board.json` (add `rank1.heat_utci`, version 1.4.0)
- Test: `tests/test_board_heat_utci_build.py` (uv env)

**Interfaces:**
- Consumes: `climaterisk_worker.heat_utci` — `read_station_table(path)`, `station_locations(table, date)`, `open_field_utci(points, cfg, root=None, future=None)` (points are `(lat, lon)`; rows carry `station_id`, `station_name`, `utci_days_ge38`, `utci_days_ge38_future`, `n_valid_years`, `radiation_station_id`, `status`, `reason`; `record`, `sub_check`); `climaterisk.physical_risk.metrics.load_config()["heat_utci"]`; `climaterisk.paths.kma_dir()`, `paths.derived_board_dir()`.
- Produces:
  - `station_table(cfg: dict[str, Any], root: Path | None = None) -> pd.DataFrame` — columns `stnId, name, lat, lon`; stations in force on `f"{obs_years[1]}-09-30"` (same rule as `heat_utci._Run`) that have a folder `<root>/asos_hourly/<stnId>/`; sorted by `stnId`.
  - `layer_keys(cfg: dict[str, Any]) -> list[dict[str, Any]]` — exactly five keys, in this order, built from config values (`headline_threshold_c`, `obs_years`, `future.future_years`, `future.scenario_keys` values):
    `obs_2000_2019` (quantity `utci_days_per_year`), `ssp245_2051_2060`, `ssp585_2051_2060` (quantity `utci_days_per_year`), `ssp245_change`, `ssp585_change` (quantity `change_days`, scale `"difference"`); units `"일/년"` for all; labels e.g. `"UTCI ≥38 °C 일수 · 관측 2000–2019 (5–9월)"`, `"… · SSP2-4.5 2051–2060 (관측 + 월 변화량)"`, `"UTCI ≥38 °C 일수 변화 · SSP2-4.5 2051–2060 − 관측"`.
  - `assemble_points(stations: pd.DataFrame, rows_by_ssp: dict[str, list[dict[str, Any]]], cfg: dict[str, Any]) -> list[dict[str, Any]]` — one dict per station: `{"id": int, "name": str, "lon": float, "lat": float, "values": {key: float | None}, "n_valid_years": int | None, "radiation_station_id": int | None, "reason": str | None}`.
  - `run(out_dir: Path | None = None, root: Path | None = None) -> dict[str, Any]` — writes `<out>/heat_utci_stations_kor.board.json` (`{"meta", "pieces": [], "points"}`) and `.meta.json` (meta only); returns meta.
  - `main()` CLI (`--out`, `--root`), run with the CLIMADA env.

Rules for `assemble_points` (decisions, not left open):
- `rows_by_ssp` holds the rows of `open_field_utci(points, cfg, future=ssp)` for each `ssp` in `cfg["future"]["caches"]` (`ssp245`, `ssp585`); the present value comes from both runs and must agree (`abs diff <= 1e-9` or both None); otherwise raise `ValueError("present UTCI differs between future runs")`.
- A station's values are all None, with `reason`, when: the row's `status == "NO_HAZARD_DATA"` (reason = row reason); or `row["station_id"] != stnId` (reason `"own station fails the data rules; nearest usable is <id>"` — never the neighbour's value); or `n_valid_years < cfg["min_valid_years"]`.
- `<ssp>_change = future − present` (days), None when either side is None. Round nothing.

Meta: `layer_kind "points"`, `peril "heatwave"`, `method_id "hw.open_field_utci"`, `default_key "obs_2000_2019"`, `use_tier "S"` and `use_tier_reason` copied in substance from the `heatwave` row of `docs/SCOPE.md` §3, `risk_caveat` = `cfg["risk_caveat"]` verbatim, `notes` = [threshold + months + obs years sentence; future method sentence from `cfg["future"]["note"]`; "관측소가 없는 곳에는 값을 그리지 않습니다 (보간·시군구 채움 없음)"], `hazard_source` = the adapter's source text (`KoreaLocalUtciAdapter.describe().hazard_source` wording), `min_valid_years`, `n_stations`, `n_with_value` (`{key: count}`), `check` = the present run's `sub_check` with any per-asset list dropped (diagnostic only), `record` = `{"hazard_data_version", "assumptions"}` from `out["record"]`, `built_utc`, `runtime_seconds`.

- [ ] **Step 1: Write the failing tests** (monkeypatch `hu.open_field_utci` with a fake that returns rows keyed by the input points; build a tiny `asos_hourly/` tree + station CSV in `tmp_path`)

```python
def test_layer_keys_follow_config() -> None:
    keys = hub.layer_keys(CFG)
    assert [k["key"] for k in keys] == ["obs_2000_2019", "ssp245_2051_2060", "ssp585_2051_2060",
                                        "ssp245_change", "ssp585_change"]
    assert [k["quantity"] for k in keys] == ["utci_days_per_year"] * 3 + ["change_days"] * 2
    assert all(k["units"] == "일/년" for k in keys)

def test_station_table_needs_a_folder_and_a_location_in_force(tmp_path) -> None:
    # 3 stations in the CSV: 108 (open, folder), 119 (open, no folder), 999 (closed 2015, folder)
    assert hub.station_table(CFG, root=tmp_path)["stnId"].tolist() == [108]

def test_values_and_change() -> None:
    pts = hub.assemble_points(STATIONS, {"ssp245": [row(108, 12.0, fut=20.5)],
                                         "ssp585": [row(108, 12.0, fut=31.0)]}, CFG)
    assert pts[0]["values"] == {"obs_2000_2019": 12.0, "ssp245_2051_2060": 20.5,
                                "ssp585_2051_2060": 31.0, "ssp245_change": 8.5, "ssp585_change": 19.0}

def test_station_with_foreign_row_is_null() -> None:
    p = hub.assemble_points(STATIONS, {"ssp245": [row(119, 12.0, fut=20.0)],   # fallback row
                                       "ssp585": [row(119, 12.0, fut=25.0)]}, CFG)[0]
    assert p["id"] == 108 and set(p["values"].values()) == {None}
    assert "119" in p["reason"]

def test_short_record_and_no_data_are_null_not_zero() -> None:
    p = hub.assemble_points(STATIONS, {s: [row(108, 0.0, fut=0.0, years=14)] for s in SSPS}, CFG)[0]
    assert set(p["values"].values()) == {None}
    q = hub.assemble_points(STATIONS, {s: [row(108, 0.0, fut=0.0)] for s in SSPS}, CFG)[0]
    assert q["values"]["obs_2000_2019"] == 0.0 and q["values"]["ssp245_change"] == 0.0  # computed 0 kept

def test_present_must_agree_between_runs() -> None:
    with pytest.raises(ValueError, match="present UTCI differs"):
        hub.assemble_points(STATIONS, {"ssp245": [row(108, 12.0, fut=20.0)],
                                       "ssp585": [row(108, 12.5, fut=25.0)]}, CFG)

def test_run_writes_points_layer(tmp_path, monkeypatch) -> None:
    meta = hub.run(out_dir=tmp_path / "board", root=KMA)   # fake open_field_utci
    data = json.loads((tmp_path / "board/heat_utci_stations_kor.board.json").read_text("utf-8"))
    assert data["pieces"] == [] and len(data["points"]) == meta["n_stations"]
    assert meta["layer_kind"] == "points" and meta["method_id"] == "hw.open_field_utci"
    assert meta["risk_caveat"] == CFG["risk_caveat"]
    assert json.loads((tmp_path / "board/heat_utci_stations_kor.meta.json").read_text("utf-8")) == meta
    assert "NaN" not in (tmp_path / "board/heat_utci_stations_kor.board.json").read_text("utf-8")
```

`CFG` = the real `heat_utci` section from `assets/libraries/physical_risk_config.json` (read with `json`); `row(stn, present, fut, years=20)` builds a dict with the keys above (`station_id=stn`, `utci_days_ge38=present`, `utci_days_ge38_future=fut`, `n_valid_years=years`, `status="OK"`).

- [ ] **Step 2: Run to verify failure** — uv env, `tests/test_board_heat_utci_build.py`; expected `exit=1` (module not found).
- [ ] **Step 3: Implement** `scripts/heat_utci_board.py` with the signatures above (header pattern of `scripts/heat_days_board.py`: `_console`, `sys.path` for `worker/` and `src/`; import `climaterisk_worker.heat_utci` at module top is fine — it needs only numpy/pandas; JSON via `json.dumps(..., allow_nan=False)` after converting NaN to None). Add `rank1.heat_utci.layer` to `visual_board.json`.
- [ ] **Step 4: Run tests** — expected `exit=0`; lint clean.
- [ ] **Step 5: Commit** — `feat(board): build UTCI station layer (points, present + SSP futures + change)`.

---

### Task 2: Serve and draw the UTCI points

**Files:**
- Modify: `src/climaterisk/board/store.py` (`layer_kind`, `geojson`, `lookup`)
- Modify: `src/climaterisk/board/palette.py` (`change_days` like `change`)
- Modify: `assets/libraries/board_palettes.json` (quantity `utci_days_per_year`; section `change_days`; `_meta.version` 1.2.0)
- Modify: `frontend/climaterisk/src/lib/board.ts`, `frontend/climaterisk/src/views/BoardView.tsx`
- Create: `frontend/climaterisk/src/views/board/UtciStations.tsx`
- Test: `tests/test_board_points.py` (uv), `tests/test_board_palettes.py` (extend), `frontend/climaterisk/e2e/board-utci.spec.ts`

**Interfaces:**
- Consumes: Task 1 file shape.
- Produces:
  - `store.layer_kind(layer: dict[str, Any]) -> str` — `meta.get("layer_kind", "pieces")`.
  - `store.geojson(layer, key)` on a points layer → `FeatureCollection` of `Point` features `[lon, lat]` with properties `{"id", "name", "value", "values", "n_valid_years", "radiation_station_id", "reason"}` (`value = values[key]`, null kept).
  - `store.lookup(layer, lon, lat)` → `None` for a points layer (router answers 404 "no value away from stations").
  - `palette.classes("change_days")`, `palette.color("change_days", v)` — same rule as `"change"` on `spec["change_days"]`.
  - TS: `BoardMeta.layer_kind?: "pieces" | "points" | "grid" | "floodmap"`, `risk_caveat?`, `method_id?`; `resolution_arcsec`, `cell_km_ns`, `cell_km_ew` become `number | null`; `BoardScale` gains `"difference"`; `paletteClasses`/`paletteColor` handle `"change_days"` exactly like `"change"`; `fmtDays(v: number | null | undefined, scale: BoardScale): string` (`"12.0 일/년"`, change `"+8.5일"` / `"−1.0일"`, null `"값 없음"`).
  - `UtciStationLayer({ fc, palettes, quantity, onPick })` (react-leaflet `GeoJSON` with `pointToLayer` → `L.circleMarker`, radius 6, white 1 px outline, fill = `paletteColor`, null → `shared.null`), `StationPanel({ station, meta, keys, spec })` (`data-testid="station-panel"`), `StationList({ fc, onPick })` (`<details data-testid="station-list">`, one button per station `"<name> (<id>)"`, sorted by id).

Palette values (decided; status `provisional`, basis text required by the palette test):
- `quantities.utci_days_per_year`: `{"family": "heat", "units": "일/년", "label": "UTCI ≥38 °C 일수", "breaks": [1, 5, 10, 20, 30], "steps": [0, 1, 2, 3, 4, 5], "zero_means_none": true, "status": "provisional", "basis": "폭염일수(heat_days_per_year)와 같은 구간 — 검증 층과 나란히 비교하기 위함. 38 °C = Bröde et al. 2012 '매우 강한 열 스트레스' 하한."}`
- `change_days`: `{"label": "변화 · change (미래 − 기준, 일)", "units": "일/년", "breaks": [-20, -10, -2, 2, 10, 20], "colors": <the 7 colours of change.colors>, "labels": ["−20일 이하", "−20 – −10일", "−10 – −2일", "−2 – +2일 (변화 없음)", "+2 – +10일", "+10 – +20일", "+20일 초과"], "basis": "PiYG, 0 대칭; 변화량(차이)이라 배율 팔레트(change)와 구간이 다름.", "status": "provisional"}`

BoardView changes (only these):
- The GeoJSON fetch effect runs for `pieces` and `points` (unchanged call `getBoardGeojson(meta.layer, key, true)`).
- For `points`: render `UtciStationLayer` instead of the piece `GeoJSON`; do not mount `ClickLookup`; side panel shows `StationList` and, when a station is picked, `StationPanel` with name/id, every key value via `fmtDays`, `n_valid_years` as `"사용 연수 N년"`, reason when null, the active key's label (scenario note) and `meta.risk_caveat` (`data-testid="risk-caveat"`).
- `badge-resolution` for `points`: `"관측소 지점 (격자 없음) · N개 관측소"`.
- `PERIL_LABELS` unchanged here.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_board_points.py — POINTS = {"meta": {... "layer_kind": "points", "key_kind": "metric",
#   "keys": [obs (utci_days_per_year), ssp245_change (change_days)] ...}, "pieces": [],
#   "points": [{"id": 108, ... "values": {"obs_2000_2019": 12.0, "ssp245_change": 8.5}},
#              {"id": 119, ... "values": {"obs_2000_2019": None, "ssp245_change": None}, "reason": "x"}]}
def test_points_geojson(board_dir) -> None:
    fc = store.geojson(store.load_layer("utci_test"), "obs_2000_2019")
    assert [f["geometry"]["type"] for f in fc["features"]] == ["Point", "Point"]
    assert fc["features"][0]["geometry"]["coordinates"] == [126.97, 37.57]
    assert fc["features"][1]["properties"]["value"] is None
    assert fc["features"][1]["properties"]["reason"] == "x"

def test_points_have_no_lookup_and_no_regions(board_dir, client) -> None:
    assert store.lookup(store.load_layer("utci_test"), 126.97, 37.57) is None
    assert client.get("/api/board/layers/utci_test/lookup?lon=126.97&lat=37.57").status_code == 404
    assert client.get("/api/board/layers/utci_test/regions").json() == []
    assert client.get("/api/board/layers/utci_test/geojson?key=ssp245_change").status_code == 200
    assert client.get("/api/board/layers/utci_test/geojson?key=nope").status_code == 400

# tests/test_board_palettes.py (add)
def test_change_days_rule() -> None:
    cd = SPEC["change_days"]
    assert palette.color("change_days", 0.0) == cd["colors"][3]
    assert palette.color("change_days", 25.0) == cd["colors"][-1]
    assert palette.color("change_days", None) == SPEC["shared"]["null"]["color"]
    assert [c["label"] for c in palette.classes("change_days")] == cd["labels"]
    assert math.hypot(*_oklab(cd["colors"][3])[1:]) < 0.01
    assert palette.color("utci_days_per_year", 0.0) == SPEC["shared"]["zero"]["color"]
```

`board_dir` / `client` fixtures follow `tests/test_board_api.py` (write the file into `tmp_path`, monkeypatch `store.board_dir`). Extend `test_exported_layers_name_known_quantities` to accept `q == "change_days"`.

E2E `board-utci.spec.ts` (page.route fixtures like `board-flow.spec.ts`): layers = [UTCI meta]; geojson route returns 2 points (one null). Assert: `legend-title` contains `UTCI ≥38 °C 일수`; legend lists `≤ 1`, `> 30`, `자료 없음 · no data`; `badge-resolution` contains `관측소 지점`; no request to `**/lookup*` after clicking the map at (400, 300); open `station-list`, click `서울 (108)` → `station-panel` contains `12.0 일/년`, `사용 연수 20년`; `risk-caveat` contains `Reading limit`; click the `ssp245_change` key button → legend contains `−2 – +2일 (변화 없음)` and the panel contains `+8.5일`; the null station panel shows `값 없음` and its reason.

- [ ] **Step 2: Run to verify failure** — uv env `tests/test_board_points.py tests/test_board_palettes.py`; expected `exit=1`.
- [ ] **Step 3: Implement** store/palette/JSON changes (keep `_prepare` working on `pieces: []`; `palette._fmt` unchanged), then the TS changes and `UtciStations.tsx`.
- [ ] **Step 4: Run** — uv tests `exit=0`; lint; frontend typecheck (symlink procedure) `exit=0`.
- [ ] **Step 5: Commit** — `feat(board): draw UTCI station points with station panel and caveat`.

---

### Task 3: National coastal grid build (KHOA AHHW connected bathtub)

**Files:**
- Modify: `worker/climaterisk_worker/coastal_connectivity.py` (`Mosaic.missing`, `build_mosaic(..., missing_ok=False)`, new `connected_depth`)
- Create: `scripts/coastal_khoa_board.py`
- Modify: `assets/libraries/visual_board.json` (`rank1.coastal`)
- Test: `tests/test_coastal_national.py` (CLIMADA env; scipy), `tests/test_board_coastal_build_light.py` (uv env: constants and npz layout only)

**Interfaces:**
- Consumes: `cc.load_tile(la, lo, *, allow_download)`, `cc.TerrainUnavailable`, `cc.land_mask(mosaic, shp)`, `cc.station_threshold_grid(mosaic, stations)`, `cc.load_stations(path)`, `cc.tidal_mask(z, threshold, sea)`; config `coastal_local.slr_increments_m` (`[0.0, 0.5, 1.0]`); paths `paths.external_dir("khoa", "tidebed_harmonics_20250812.csv")`, `paths.external_dir("municipality", "sgis", "bnd_sido_00_2025_2Q.shp")`.
- Produces:
  - `Mosaic` gains `missing: np.ndarray | None = None` (bool, True on cells of tiles that could not be read). Existing callers unchanged.
  - `build_mosaic(bbox, *, allow_download: bool, missing_ok: bool = False) -> Mosaic` — with `missing_ok=True` a `TerrainUnavailable` tile leaves NaN in `zmin`/`zmax`, sets `missing` True on it and is listed in the log by name (count at INFO); with `False` behaviour is unchanged (raises).
  - `connected_depth(z: np.ndarray, datum: np.ndarray | float, sea: np.ndarray, missing: np.ndarray) -> np.ndarray` (float32):

    ```
    Algorithm:
      $$T = \mathrm{tidal}(z', \tau, S'),\ z' = z \text{ with } +\infty \text{ on } M,\ S' = S \setminus M$$
      $$d = \begin{cases}\mathrm{NaN} & c \in S \cup M \\ \max(\tau - z, 0) & c \in T \\ 0 & \text{otherwise}\end{cases}$$
      ASCII: missing cells are walls (z=+inf, never sea); depth = datum - z on tidal cells, 0 on other land, NaN on sea and missing.
    ```
    `z` m above MSL, `tau` datum m (AHHW of the nearest station + increment), `S` sea, `M` missing.
  - Script constants `STATE_SEA = 0`, `STATE_LAND = 1`, `STATE_NO_DATA = 2`.
  - `cell_state(land: np.ndarray, z_nan: np.ndarray, missing: np.ndarray) -> np.ndarray` (uint8): `NO_DATA` where `missing & land`; `SEA` where `~land` or (`z_nan & ~missing`); else `LAND`. (A missing tile outside the SGIS land polygons is sea — so open-sea tiles that were never cached do not turn grey.)
  - `write_grid(path: Path, *, west: float, north: float, res_deg: float, state: np.ndarray, depths: list[np.ndarray]) -> None` — `np.savez_compressed` with `west`, `north`, `res_deg` (0-d float64), `state` (uint8, rows north→south), and for each key position `i`: `idx_<i>` (int64 sorted flat indices of cells with depth > 0) and `depth_<i>` (float32, same order, metres).
  - `run(out_dir: Path | None = None, bbox: tuple[float, float, float, float] | None = None) -> dict[str, Any]` — bbox default `rank1.coastal.bbox`; `allow_download=False`, `missing_ok=True`; writes `coastal_khoa_kor.grid.npz`, `coastal_khoa_kor.board.json` (`{"meta", "pieces": []}`) and `.meta.json`; returns meta.

Decisions:
- Sea for the main method: `sea = (~land | isnan(zmin)) & ~missing`, exactly the adapter's rule plus the missing-tile exclusion.
- Keys: `slr0`, `slr0.5`, `slr1` (from `f"slr{inc:g}"`, as in the adapter), labels `"약최고고조면(AHHW) · 현재"`, `"AHHW + 0.5 m"`, `"AHHW + 1.0 m"`, quantity `water_depth_m`, units `m`, scale `level`; `default_key "slr0"`.
- Sub check (diagnostic only, recorded in `meta.check`, never changes the depth): `tidal_mask(zmax, base, sea)` (structures kept) vs the `slr0` main result: `{"method": "structures_kept_connectivity", "n_flooded_main", "n_flooded_structures_kept", "share_main_not_flooded_with_structures"}`.
- Memory: 48 tiles → 7200 × 9600 cells; `zmin`, `zmax`, threshold (float32, ~276 MB each), labels (int32, ~276 MB) and masks; peak ≈ 2 GB. Connectivity is computed on the single national array (seams handled by construction); no tile-wise split.
- Meta: `layer_kind "grid"`, `peril "coastal_flood"`, `method_id "cf.khoa_ahhw_bathtub"`, `use_tier "S"` + reason from the `coastal_flood` row of `docs/SCOPE.md`, `hazard_source` ("KHOA 조화상수(약최고고조면 = M2+S2+K1+O1) + Copernicus GLO-30 3″ 블록 최소 + SGIS 시도 육지"), `bounds`, `res_deg = 1/1200`, `resolution_arcsec 3.0`, `cell_km_ns`/`cell_km_ew` (computed at the bbox mid-latitude), `display_factor` from config, `grid_file "coastal_khoa_kor.grid.npz"`, `missing_tiles` (names), `counts` per key (`flooded`, `max_depth_m`), `n_no_data_cells`, `check`, `notes` (hazard only, no defences; 0 m dry land is not painted; missing tile = 값 없음 and acts as a wall).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_coastal_national.py (CLIMADA env; pytest.importorskip("scipy"))
def test_connected_depth_wall_and_sea() -> None:
    z = np.array([[np.nan, 0.2, 0.5, 3.0, 0.1, 0.1]], np.float32)
    sea = np.array([[True, False, False, False, False, False]])
    d = cc.connected_depth(z, 1.0, sea, np.zeros_like(sea))
    np.testing.assert_allclose(d, [[np.nan, 0.8, 0.5, 0.0, 0.0, 0.0]], atol=1e-6)

def test_missing_tile_is_not_sea() -> None:
    z = np.array([[np.nan, 0.2, np.nan, 0.1]], np.float32)
    sea = np.array([[True, False, True, False]])          # NaN z would make col 2 "sea"
    miss = np.array([[False, False, True, False]])
    d = cc.connected_depth(z, 1.0, sea & ~miss, miss)
    assert np.isnan(d[0, 2]) and d[0, 3] == 0.0 and d[0, 1] == pytest.approx(0.8)

def test_build_mosaic_missing_ok(monkeypatch) -> None:
    def fake(la, lo, *, allow_download):
        assert allow_download is False
        if (la, lo) == (37, 130):
            raise cc.TerrainUnavailable("not cached")
        return np.zeros((1200, 1200), np.float32), np.ones((1200, 1200), np.float32)
    monkeypatch.setattr(cc, "load_tile", fake)
    m = cc.build_mosaic((129.5, 37.2, 130.5, 37.8), allow_download=False, missing_ok=True)
    assert m.missing is not None and m.missing[:, 1200:].all() and not m.missing[:, :1200].any()
    assert np.isnan(m.zmin[:, 1200:]).all()
    with pytest.raises(cc.TerrainUnavailable):
        cc.build_mosaic((129.5, 37.2, 130.5, 37.8), allow_download=False)

def test_run_writes_sparse_grid(tmp_path, monkeypatch) -> None:
    # fake load_tile (tile N37_E129 with a low coastal strip, tile N37_E130 raising TerrainUnavailable
    # and partly inside the fake land mask), fake land_mask, 2-station KHOA table in tmp;
    # BBOX = (129.5, 37.2, 130.5, 37.8) spans the two tiles
    meta = ckb.run(out_dir=tmp_path, bbox=BBOX)
    g = np.load(tmp_path / "coastal_khoa_kor.grid.npz")
    assert g["state"].dtype == np.uint8 and set(np.unique(g["state"])) <= {0, 1, 2}
    assert np.all(np.diff(g["idx_0"]) > 0) and np.all(g["depth_0"] > 0)
    assert len(g["idx_2"]) >= len(g["idx_1"]) >= len(g["idx_0"])        # higher datum floods more
    assert meta["missing_tiles"] == ["N37_E130"] and meta["layer_kind"] == "grid"
    assert [k["key"] for k in meta["keys"]] == ["slr0", "slr0.5", "slr1"]
    assert (g["state"] == 2).sum() == meta["n_no_data_cells"] > 0
```

```python
# tests/test_board_coastal_build_light.py (uv env) — the script imports scipy/rasterio lazily
def test_state_constants_and_cell_state() -> None:
    land = np.array([[True, True, False, True]]); znan = np.array([[False, True, True, True]])
    miss = np.array([[False, False, True, True]])
    assert ckb.cell_state(land, znan, miss).tolist() == [[1, 0, 0, 2]]
```

- [ ] **Step 2: Run to verify failure** — CLIMADA env `tests/test_coastal_national.py`, uv env `tests/test_board_coastal_build_light.py`; expected `exit=1`. Also run `tests/test_coastal_connectivity.py tests/test_coastal_engine.py` in the CLIMADA env before changing anything and record `exit`.
- [ ] **Step 3: Implement** (script keeps scipy/rasterio/geopandas imports inside functions so the light test imports it in the uv env).
- [ ] **Step 4: Run** — both new test files `exit=0`; the existing coastal tests still `exit=0`; lint.
- [ ] **Step 5: Commit** — `feat(board): national KHOA connected-bathtub coastal grid build`.

---

### Task 4: Serve and draw the coastal grid

**Files:**
- Create: `src/climaterisk/board/grid.py`
- Modify: `src/climaterisk/board/store.py` (grid layers: `geojson` raises `ValueError("grid layer: use /image")`, `lookup` delegates to `grid.grid_lookup`), `src/climaterisk/api/routers/board.py` (image route)
- Modify: `frontend/climaterisk/src/lib/board.ts`, `frontend/climaterisk/src/views/BoardView.tsx`
- Create: `frontend/climaterisk/src/views/board/CoastalGrid.tsx`
- Test: `tests/test_board_grid.py` (uv), `frontend/climaterisk/e2e/board-coastal.spec.ts`

**Interfaces:**
- Consumes: Task 3 npz layout and state constants; `palette.color("water_depth_m", v)`, `palette.load_palettes()["shared"]`.
- Produces:
  - `SEA, LAND, NO_DATA = 0, 1, 2` in `grid.py` (Task 3's script constants must equal these — test).
  - `@dataclass(frozen=True) class Grid: west: float; north: float; res_deg: float; state: np.ndarray; idx: list[np.ndarray]; depth: list[np.ndarray]` with `cell(lon, lat) -> tuple[int, int] | None` (`r = floor((north - lat)/res)`, `c = floor((lon - west)/res)`).
  - `load_grid(layer: dict[str, Any]) -> Grid` — reads `store.board_dir() / meta["grid_file"]`, cached in the module dict `_cache: dict[str, tuple[float, Grid]]` by `(path, mtime)` (same pattern as `store.load_layer`); the PNG memo is `_png_cache` and is cleared with it. Missing file → `FileNotFoundError` (router → 503).
  - `grid_lookup(layer: dict[str, Any], lon: float, lat: float) -> dict[str, Any] | None` → `{"lon", "lat", "state": "sea" | "land" | "no_data", "values": {key: float | None}, "res_deg"}`; land: depth from `searchsorted` or `0.0`; sea and no_data: every value `None`; outside the grid → `None`.
  - `grid_png(layer: dict[str, Any], key: str) -> bytes` — RGBA PNG of `ceil(H/f) × ceil(W/f)` (`f = meta.display_factor`), cached in memory per `(layer, key, npz mtime)`. Per display block: any flooded cell → `palette.color("water_depth_m", max depth in block)` at alpha `round(255 * shared.fill_opacity)`; else any `NO_DATA` cell → `shared.null.color` at the same alpha; else transparent `(0,0,0,0)`. Dry land (0 m) is **not painted** (documented in meta notes and the legend).
  - `encode_png(rgba: np.ndarray) -> bytes` — stdlib `zlib` + `struct` (signature, IHDR colour type 6, filter byte 0 per row, IDAT, IEND, CRC32).
  - Router: `GET /board/layers/{name}/image?key=` → `Response(content=png, media_type="image/png")`; 400 for a non-grid layer or unknown key; 404 unknown layer; 503 `"grid file missing: rebuild with scripts/coastal_khoa_board.py"` when the npz is absent. `GET /layers/{name}/lookup` on a grid layer returns the `grid_lookup` dict (404 outside).
  - TS: `GridLookup` type; `getGridLookup(layer, lon, lat)` (same URL as `getBoardLookup`); `gridImageUrl(layer, key)`.
  - `CoastalGridOverlay({ meta, keyName })` — react-leaflet `ImageOverlay` with `url=gridImageUrl(...)`, `bounds=meta.bounds`, `className="board-grid-image"` (CSS `image-rendering: pixelated`), `opacity` 1 (alpha is in the PNG). `GridPanel({ hit, meta })` (`data-testid="grid-panel"`): land → `"1.23 m"` or `"0 m (침수 없음)"`, sea → `"바다"`, no_data → `"값 없음 (지형 타일 없음)"`; all three keys listed.
- BoardView: no GeoJSON fetch for `grid`; render `CoastalGridOverlay`; `ClickLookup` calls `getGridLookup`; `badge-resolution` for grid: `"지형 격자 3″ ≈ 90 m (표시 그림 약 270 m, 클릭 값은 90 m 칸)"` from meta; legend uses `water_depth_m` classes plus the line `"0 m 땅은 칠하지 않음"` (`data-testid="legend-grid-note"`).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_board_grid.py — write a 4-row × 6-column synthetic `cf_test.grid.npz` (3 keys, states
# sea / land / no_data, display_factor 2) + `cf_test.board.json` (grid_file "cf_test.grid.npz") into
# the tmp board_dir; LAND_FLOODED, LAND_DRY, SEA_PT, NO_DATA_PT are cell-centre (lon, lat) pairs
def test_grid_lookup_states(board_dir) -> None:
    lay = store.load_layer("cf_test")
    assert grid.grid_lookup(lay, *LAND_FLOODED)["values"] == {"slr0": 0.8, "slr0.5": 1.3, "slr1": 1.8}
    dry = grid.grid_lookup(lay, *LAND_DRY)
    assert dry["state"] == "land" and dry["values"] == {"slr0": 0.0, "slr0.5": 0.0, "slr1": 0.3}
    sea = grid.grid_lookup(lay, *SEA_PT)
    assert sea["state"] == "sea" and set(sea["values"].values()) == {None}
    nd = grid.grid_lookup(lay, *NO_DATA_PT)
    assert nd["state"] == "no_data" and set(nd["values"].values()) == {None}
    assert grid.grid_lookup(lay, 100.0, 10.0) is None

def test_png_is_valid_and_paints_only_flood_and_no_data(board_dir) -> None:
    png = grid.grid_png(store.load_layer("cf_test"), "slr0")
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", png[16:24]); assert (w, h) == (3, 2)        # factor 2 on 6×4
    rgba = decode(png)        # test helper: zlib.decompress IDAT, strip filter bytes
    assert tuple(rgba[1, 2]) == (0, 0, 0, 0)                             # sea-only block
    assert rgba[0, 0, :3].tolist() == hex_rgb(palette.color("water_depth_m", 0.8))
    assert rgba[1, 0, :3].tolist() == hex_rgb(SPEC["shared"]["null"]["color"])

def test_image_route(board_dir, client) -> None:
    r = client.get("/api/board/layers/cf_test/image?key=slr0")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert client.get("/api/board/layers/cf_test/image?key=nope").status_code == 400
    assert client.get("/api/board/layers/rf_test/image?key=100").status_code == 400
    assert client.get("/api/board/layers/cf_test/geojson?key=slr0").status_code == 400
    (board_dir / "cf_test.grid.npz").unlink()
    grid._cache.clear(); grid._png_cache.clear()
    assert client.get("/api/board/layers/cf_test/image?key=slr0").status_code == 503

def test_state_constants_match_build_script() -> None:
    import coastal_khoa_board as ckb
    assert (ckb.STATE_SEA, ckb.STATE_LAND, ckb.STATE_NO_DATA) == (grid.SEA, grid.LAND, grid.NO_DATA)
```

E2E `board-coastal.spec.ts`: layers = [coastal meta with `bounds`]; route `**/image?key=*` → 1×1 transparent PNG (base64 literal), record requested keys; route lookup → land 0.8 m fixture. Assert: an `img.board-grid-image` exists with `src` containing `/image?key=slr0`; `legend-grid-note` visible; map click → `grid-panel` contains `0.80 m` and `AHHW + 1.0 m`; switch key `AHHW + 0.5 m` → image src contains `key=slr0.5`; a second lookup fixture with `state: "sea"` → panel contains `바다`; a third with `state: "no_data"` → `값 없음`.

- [ ] **Step 2: Run to verify failure** — uv `tests/test_board_grid.py`; `exit=1`.
- [ ] **Step 3: Implement** `grid.py`, store/router branches, TS and `CoastalGrid.tsx`.
- [ ] **Step 4: Run** — uv tests + earlier board tests (`tests/test_board_api.py tests/test_board_points.py tests/test_board_palettes.py`) `exit=0`; lint; frontend typecheck `exit=0`.
- [ ] **Step 5: Commit** — `feat(board): serve the coastal grid as PNG overlay with 90 m click lookup`.

---

### Task 5: Flood-map reader primitives (stdlib + numpy, in memory)

**Files:**
- Create: `src/climaterisk/board/floodmap_read.py`
- Test: `tests/test_floodmap_read.py` (uv), `tests/test_floodmap_read_crosscheck.py` (CLIMADA env, geopandas cross-check), shared writer `tests/_shpzip.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class ShpRecord: xy: np.ndarray  # (n, 2) float64, map CRS; parts: np.ndarray  # int64 ring start indices` (null shape → `xy.shape == (0, 2)`).
  - `read_member(zpath: Path, suffix: str) -> bytes` — first member ending in `suffix` (case-insensitive) read into memory with `zipfile`; never extracts. `KeyError` when absent.
  - `read_shp_records(data: bytes) -> list[ShpRecord]` — polygon (5) and null (0) shapes; others raise `ValueError`. Coordinates via `np.frombuffer(..., "<f8")`.
  - `read_dbf_column(data: bytes, column: str, encoding: str = "cp949") -> list[str]` — dBASE III: record count (bytes 4–8), header length (8–10), record length (10–12), 32-byte field descriptors until `0x0D`; skips deleted records (`*`); values stripped. `KeyError` when the column is absent.
  - `ring_groups(rec: ShpRecord) -> list[list[np.ndarray]]` — rings closed; an outer ring is clockwise (shoelace area < 0, shapefile convention), each counter-clockwise ring is a hole of the latest outer ring; a hole before any outer ring is treated as an outer ring.
  - `tm5186_to_lonlat(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]` and `lonlat_to_tm5186(lon, lat)` — Transverse Mercator on GRS80 (`a = 6378137`, `f = 1/298.257222101`), `φ0 = 38°`, `λ0 = 127°`, `k0 = 1`, `FE = 200000`, `FN = 600000` (EPSG:5186); Snyder (1987) USGS PP 1395 §8 series (forward 8-9…8-11, inverse 8-12…8-18 with footpoint latitude). Korea 2000 ≡ WGS84 at this precision (no datum shift).
  - `prj_is_5186(prj_text: str | None) -> bool` — **controller ruling (2026-11-20):** the worker reprojects any file whose `.prj` is not EPSG:5186 (`floodmap_depth.py` lines ~530–533, 931); this reader cannot. `None`/empty `.prj` → True (the worker's default). Otherwise parse the WKT and return True only when it is a Transverse Mercator on GRS80 with latitude_of_origin 38, central_meridian 127, scale_factor 1, false_easting 200000, false_northing 600000 (tolerance 1e-6; accept the `Korea_2000_Korea_Central_Belt_2010` and `EPSG","5186"` spellings). Task 6 must report a file whose `.prj` fails this as `unreadable` with reason `crs_unsupported` and draw nothing from it (never draw a misplaced polygon). Tests: synthetic `.prj` for 5186 (True), for EPSG:5174 Bessel (False), for 5179 (False), missing (True). The Task 9 real-map opt-in run reports how many real files are `crs_unsupported`.
  - `clip_ring(xy: np.ndarray, box: tuple[float, float, float, float]) -> np.ndarray` — Sutherland–Hodgman against `(xmin, ymin, xmax, ymax)`, output closed; `(0, 2)` when fewer than 3 distinct vertices remain. A ring entirely inside is returned unchanged (same values, same order).
- `tests/_shpzip.py`: `write_polygon_zip(path: Path, stem: str, records: list[tuple[str, list[list[tuple[float, float]]]]]) -> Path` — writes `<stem>.shp/.shx/.dbf` (field `SEG_CODE` C(10)) inside a zip in memory; rings given clockwise for outers, counter-clockwise for holes; header bounds from the data (all zeros when there is no record).

- [ ] **Step 1: Write the failing tests**

```python
BASE = [((200000, 600000), (127.0, 38.0)),
        ((150000, 450000), (126.440851659, 36.647138399)),
        ((260000, 550000), (127.678964524, 37.547565894)),
        ((330245.30271475617, 508177.9260056978), (128.466342789, 37.163616562)),
        ((180000, 250000), (126.781323423, 34.845711026))]   # pyproj 3.7.2 EPSG:5186 -> 4326, 2026-11-20

def test_tm_inverse_matches_pyproj_baseline() -> None:
    x, y = np.array([b[0] for b in BASE]).T
    lon, lat = fr.tm5186_to_lonlat(x, y)
    np.testing.assert_allclose(np.c_[lon, lat], [b[1] for b in BASE], rtol=0, atol=1e-6)

def test_tm_forward_round_trip() -> None:
    lon, lat = np.array([b[1] for b in BASE]).T
    x, y = fr.lonlat_to_tm5186(lon, lat)
    np.testing.assert_allclose(np.c_[x, y], [b[0] for b in BASE], rtol=0, atol=0.05)   # 5 cm

def test_shp_and_dbf_round_trip(tmp_path) -> None:
    outer = [(0, 0), (0, 10), (10, 10), (10, 0)]; hole = [(2, 2), (4, 2), (4, 4), (2, 4)]
    zp = write_polygon_zip(tmp_path / "RFM_SBSN_NTN_1001_100.zip", "RFM_SBSN_NTN_1001_100",
                           [("N330", [outer, hole]), ("N332", [[(20, 0), (20, 5), (25, 5), (25, 0)]])])
    recs = fr.read_shp_records(fr.read_member(zp, ".shp"))
    assert fr.read_dbf_column(fr.read_member(zp, ".dbf"), "SEG_CODE") == ["N330", "N332"]
    groups = fr.ring_groups(recs[0])
    assert len(groups) == 1 and len(groups[0]) == 2              # outer + its hole
    assert len(fr.ring_groups(recs[1])) == 1

def test_clip_ring() -> None:
    sq = np.array([[0, 0], [0, 10], [10, 10], [10, 0], [0, 0]], float)
    inside = fr.clip_ring(sq, (-1, -1, 11, 11)); np.testing.assert_array_equal(inside, sq)
    half = fr.clip_ring(sq, (5, -1, 11, 11))
    assert half[:, 0].min() == 5 and np.array_equal(half[0], half[-1])
    assert abs(shoelace(half)) == pytest.approx(50.0)
    assert fr.clip_ring(sq, (20, 20, 30, 30)).shape == (0, 2)
```

```python
# tests/test_floodmap_read_crosscheck.py (CLIMADA env; importorskip("geopandas"))
def test_geopandas_reads_the_same_codes_and_areas(tmp_path) -> None:
    zp = write_polygon_zip(...)       # same two records
    gdf = gpd.read_file(f"zip://{zp}!RFM_SBSN_NTN_1001_100.shp")
    assert list(gdf["SEG_CODE"]) == ["N330", "N332"]
    assert gdf.geometry.area.round(6).tolist() == [96.0, 25.0]
```

- [ ] **Step 2: Run to verify failure** — uv `tests/test_floodmap_read.py`, CLIMADA `tests/test_floodmap_read_crosscheck.py`; `exit=1`.
- [ ] **Step 3: Implement** `floodmap_read.py` (docstrings with `Algorithm:` for TM and Sutherland–Hodgman; mypy strict) and `tests/_shpzip.py`.
- [ ] **Step 4: Run** — both `exit=0`; lint.
- [ ] **Step 5: Commit** — `feat(board): in-memory shapefile reader and EPSG:5186 transform for flood-map display`.

---

### Task 6: Flood-map view endpoint (per view, writes nothing)

**Files:**
- Create: `src/climaterisk/board/floodmap_view.py`
- Modify: `src/climaterisk/board/store.py` (virtual layers in `list_layers` / `load_layer`; `geojson` raises `ValueError("floodmap layer: use /board/floodmap")`; `lookup` → None)
- Modify: `src/climaterisk/api/routers/board.py` (`GET /board/floodmap`)
- Modify: `assets/libraries/visual_board.json` (`rank1.floodmap_view`), `assets/libraries/board_palettes.json` (quantity `floodmap_depth_class`), `src/climaterisk/board/palette.py` (`code_color`, codes in `classes`)
- Test: `tests/test_board_floodmap_view.py` (uv), `tests/test_board_floodmap_real.py` (opt-in)

**Interfaces:**
- Consumes: Task 5 functions; `paths.floodmap_dir()`, `paths.cache_dir("floodmap", "rfm_index.json")` and `("floodmap", "cfm_index.json")` (written by the Models tab through `floodmap_depth.map_index`; this module only reads them).
- Produces:
  - Constants mirrored from `worker/climaterisk_worker/floodmap_depth.py` (drift-tested): `RIVER_FOLDERS` (= `fd.FAMILIES`), `URBAN_FOLDERS` (= `fd.URBAN_FAMILIES`), `BANDS` (= `fd.BANDS`), `basin_of(name: str) -> str | None` (same results as `fd.basin_of`).
  - `class ViewRefused(Exception)` with `status: int` and `message: str`.
  - `virtual_layers() -> list[dict[str, Any]]` — metas of `rank1.floodmap_view.layers` when `paths.floodmap_dir()` is a directory; else `[]`.
  - `fresh_index(root: Path, cache: Path, folders: dict[str, dict[int, str]]) -> tuple[list[dict[str, Any]], list[str]]` — read-only: returns rows whose zip exists under `root/<folder>/<name>` and whose `(size, mtime_ns)` equals the zip's stat; rows of the older format (no `size`/`mtime_ns`) are accepted with `last_known_bounds: True` when the zip exists (Part 1 migration trade-off); and the list of zip names that exist but have no usable row (`unindexed`). Rows are matched by `(folder, file name)`, not by absolute path. Missing cache file → `ViewRefused(503, "색인 없음: Models 탭에서 국내 모델 하천/도시 침수를 한 번 실행하면 만들어집니다")`. Never writes.
  - `view_polygons(layer: str, rp: int, bbox: tuple[float, float, float, float]) -> dict[str, Any]` — see rules; returns
    `{"type": "FeatureCollection", "features": [...], "layer", "rp", "files_read": [names], "basins_in_view": [...], "no_map": [{"basin", "family", "rp", "reason"}], "unreadable": [{"file", "reason"}], "notes": [...]}`; each feature `{"type": "Feature", "geometry": MultiPolygon (lon/lat, 6 decimals), "properties": {"code", "band", "family", "basin", "rp"}}`.
  - Router `GET /board/floodmap?layer=&rp=&bbox=w,s,e,n` → 200 JSON with header `Cache-Control: no-store`; `ViewRefused` → its status + `{"detail": message}`; 403 unless `request.client.host in {"127.0.0.1", "::1"}`; 400 malformed bbox / unknown layer / rp not in the layer's `periods_kept`.
  - `palette.code_color(quantity: str, code: str | None) -> str` (unknown/None → `shared.null.color`); `palette.classes("floodmap_depth_class")` → one class per code in code order with the code's label.

Config (`rank1.floodmap_view`): `min_zoom 13`, `max_span_deg 0.35`, `max_files_per_view 8`, `max_vertices 800000`, `view_margin 0.1`, and `layers`:
- `floodmap_river_kor`: `label "하천 홍수 · 홍수위험지도 원형 (국가·지방하천)"`, `peril "river_flood"`, `families ["national", "local"]`, `periods_kept [100, 200, 500]`, `method_id "rf.floodmap_class"`, `use_tier "I"` + reason from the `river_flood` SCOPE row, `hazard_source "환경부 홍수위험지도 하천범람지도 (공공누리 제4유형) — 이 컴퓨터 화면에서만 표시, 저장하지 않음"`.
- `floodmap_urban_kor`: `label "도시 침수 · 도시침수지도 원형 (100년)"`, `peril "pluvial_flood"`, `families ["urban"]`, `periods_kept [100]`, `method_id "pf.floodmap_urban_class"`, tier from the SCOPE pluvial row (or `"S"` with the reason "공식 지도 100년 하나, 현재만" if the row is absent).

Palette `quantities.floodmap_depth_class`: `{"family": "water", "units": "m", "label": "침수심 등급 (홍수위험지도)", "codes": {"N330": {"step": 1, "label": "0.5 m 미만"}, "N331": {"step": 2, "label": "0.5 – 1.0 m"}, "N332": {"step": 3, "label": "1.0 – 2.0 m"}, "N333": {"step": 4, "label": "2.0 – 5.0 m"}, "N334": {"step": 5, "label": "5.0 m 이상"}}, "status": "provisional", "basis": "환경부 홍수위험지도 침수심 구간. SEG_CODE↔구간 순서는 추정(공식 미확인; floodmap_depth.BANDS)."}`.

Rules of `view_polygons` (decided):
1. Refuse before reading anything: span `east − west` or `north − south` > `max_span_deg` → `ViewRefused(413, "보기가 너무 넓습니다: 확대하세요")`.
2. View box in map CRS = envelope of the projected bbox corners and edge midpoints, grown by `view_margin` of its width/height on each side.
3. Shown `(family, rp)` set: river `rp == 100` → `{("national", 100), ("local", 100)}`; river 200/500 → `{("national", rp)}` and a note `"지방하천 지도는 100년만 있어 이 빈도에서는 그리지 않습니다 (빌려 쓰지 않음)"`; urban → `{("urban", 100)}`.
4. `rows_in_view` = fresh rows of the layer's folder set (all families/rps of that layer) whose bounds intersect the view box; `basins_in_view` = their basins (sorted). Note: `"유역 경계 자료가 없어, 지도 파일이 하나도 없는 유역은 이 목록에 나오지 않습니다"`.
5. For each basin in view and each shown `(family, rp)` with no fresh non-empty row: reason `"map_unreadable"` if a zip of that name exists (unindexed / stale), `"empty_file"` if the row is `empty`, else `"no_file_for_rp"`. Never substitute another rp.
6. Files to read = shown rows in view, not empty; more than `max_files_per_view` → `ViewRefused(413, …)`. Read order: local before national (national drawn on top).
7. Per file: `read_member` `.shp` + `.dbf`; per record: `ring_groups`, keep groups whose outer bbox intersects the view box, `clip_ring` each ring, drop empty outers (and their holes), project with `tm5186_to_lonlat`; one feature per `(file, code)`. Running vertex total > `max_vertices` → `ViewRefused(413, …)`. A file that fails to open/parse → `unreadable` with `reason "map_unreadable"`, others still returned.
8. Logging: counts only (`files`, `features`, `vertices`) at DEBUG; never coordinates.

- [ ] **Step 1: Write the failing tests** (synthetic maps with `tests/_shpzip.py` under the conftest-isolated `<DATA_ROOT>/external/other/floodmap/<folder>/`; index JSON written by the test into `<DATA_ROOT>/cache/floodmap/rfm_index.json` with matching `size`/`mtime_ns`; squares placed in EPSG:5186 around (200000, 450000) so the view bbox ≈ (126.99, 36.64, 127.03, 36.67))

```python
def test_constants_match_worker() -> None:
    from climaterisk_worker import floodmap_depth as fd
    assert fv.RIVER_FOLDERS == fd.FAMILIES and fv.URBAN_FOLDERS == fd.URBAN_FAMILIES
    assert fv.BANDS == fd.BANDS
    assert set(SPEC["quantities"]["floodmap_depth_class"]["codes"]) == set(fd.BANDS)
    for n in ["RFM_SBSN_NTN_1001_100.zip", "RFM_SBSN_RGN_2018_100.zip", "CFM_SBSN_1001_100.zip", "RFM_SBSN_NTN_3004_200.zip"]:
        assert fv.basin_of(n) == fd.basin_of(n)

def test_view_returns_classes_in_lonlat(maps, client) -> None:
    r = client.get(f"/api/board/floodmap?layer=floodmap_river_kor&rp=100&bbox={VIEW}")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    fc = r.json()
    assert {f["properties"]["code"] for f in fc["features"]} == {"N330", "N332"}
    assert {f["properties"]["family"] for f in fc["features"]} == {"national", "local"}
    lon, lat = fc["features"][0]["geometry"]["coordinates"][0][0][0]
    assert 126.9 < lon < 127.1 and 36.6 < lat < 36.7
    assert fc["features"][0]["properties"]["band"] in {"0.5 m 미만", "1.0 – 2.0 m"}

def test_no_file_for_rp_is_listed_not_borrowed(maps, client) -> None:
    fc = client.get(f"/api/board/floodmap?layer=floodmap_river_kor&rp=200&bbox={VIEW}").json()
    assert fc["features"] == []                              # basin 1001 has 100 y only
    assert {"basin": "1001", "family": "national", "rp": 200, "reason": "no_file_for_rp"} in fc["no_map"]
    assert any("지방하천" in n for n in fc["notes"])

def test_outside_view_reads_no_file(maps, client, monkeypatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(fr, "read_member", lambda p, s: opened.append(p.name) or ORIG(p, s))
    client.get(f"/api/board/floodmap?layer=floodmap_river_kor&rp=100&bbox={FAR_VIEW}")
    assert opened == []

def test_refusals(maps, client) -> None:
    assert client.get(f"/api/board/floodmap?layer=floodmap_river_kor&rp=100&bbox=126,36,127,37").status_code == 413
    assert client.get(f"/api/board/floodmap?layer=floodmap_urban_kor&rp=200&bbox={VIEW}").status_code == 400
    assert client.get("/api/board/floodmap?layer=floodmap_river_kor&rp=100&bbox=1,2,3").status_code == 400
    far = TestClient(create_app(), client=("192.168.0.9", 5000))
    assert far.get(f"/api/board/floodmap?layer=floodmap_river_kor&rp=100&bbox={VIEW}").status_code == 403

def test_stale_index_row_is_unreadable_not_zero(maps, client) -> None:
    os.utime(NTN_1001_100, ns=(1, 1))                        # stat no longer matches the row
    fc = client.get(f"/api/board/floodmap?layer=floodmap_river_kor&rp=100&bbox={VIEW}").json()
    assert {"file": "RFM_SBSN_NTN_1001_100.zip", "reason": "map_unreadable"} in fc["unreadable"]

def test_missing_index_is_503(maps, client) -> None:
    INDEX.unlink()
    assert client.get(f"/api/board/floodmap?layer=floodmap_river_kor&rp=100&bbox={VIEW}").status_code == 503

def test_a_call_writes_nothing(maps, client, tmp_path, monkeypatch) -> None:
    t = tmp_path / "t"; t.mkdir(); monkeypatch.setattr(tempfile, "tempdir", str(t))
    before = snapshot(paths.data_root())                     # {relpath: (size, mtime_ns)}
    client.get(f"/api/board/floodmap?layer=floodmap_river_kor&rp=100&bbox={VIEW}")
    assert snapshot(paths.data_root()) == before and list(t.iterdir()) == []

def test_virtual_layers_listed_only_with_map_folder(maps, client, monkeypatch, tmp_path) -> None:
    names = [m["layer"] for m in client.get("/api/board/layers").json()]
    assert {"floodmap_river_kor", "floodmap_urban_kor"} <= set(names)
    meta = client.get("/api/board/layers/floodmap_river_kor").json()
    assert meta["layer_kind"] == "floodmap" and meta["min_zoom"] == 13
    assert client.get("/api/board/layers/floodmap_river_kor/geojson?rp=100").status_code == 400
    monkeypatch.setattr(paths, "floodmap_dir", lambda: tmp_path / "none")
    assert "floodmap_river_kor" not in [m["layer"] for m in client.get("/api/board/layers").json()]

def test_code_colours() -> None:
    ramp = SPEC["families"]["water"]["ramp"]
    assert palette.code_color("floodmap_depth_class", "N332") == ramp[3]
    assert palette.code_color("floodmap_depth_class", "N999") == SPEC["shared"]["null"]["color"]
    assert [c["label"] for c in palette.classes("floodmap_depth_class")][0] == "0.5 m 미만"
```

```python
# tests/test_board_floodmap_real.py
pytestmark = pytest.mark.skipif(os.environ.get("CLIMATERISK_REAL_MAPS") != "1",
                                reason="real 홍수위험지도 opt-in (CLIMATERISK_REAL_MAPS=1)")
def test_real_seoul_view(monkeypatch) -> None:
    # point CLIMATERISK_DATA_ROOT at ~/Data/climaterisk for this test only (read-only)
    out = fv.view_polygons("floodmap_river_kor", 100, (126.90, 37.50, 127.05, 37.58))
    assert out["features"] and out["files_read"]
    # plus the writes-nothing snapshot of the real data root around the call
```

- [ ] **Step 2: Run to verify failure** — uv `tests/test_board_floodmap_view.py`; `exit=1`.
- [ ] **Step 3: Implement** `floodmap_view.py`, store/router/palette/config changes. In `test_every_peril_has_a_family_and_quantities_are_well_formed` add: a quantity with `codes` has no `breaks`, and every code entry has an int `step` within the family ramp and a non-empty `label`.
- [ ] **Step 4: Run** — new tests + all `tests/test_board_*.py` + `tests/test_no_floodmap_geometry.py` (uv) `exit=0`; lint.
- [ ] **Step 5: Commit** — `feat(board): per-view official flood-map polygons in memory (no-store, loopback only)`.

---

### Task 7: Draw the flood-map polygons

**Files:**
- Create: `frontend/climaterisk/src/views/board/FloodmapLayer.tsx`
- Modify: `frontend/climaterisk/src/lib/board.ts`, `frontend/climaterisk/src/views/BoardView.tsx`
- Test: `frontend/climaterisk/e2e/board-floodmap.spec.ts`

**Interfaces:**
- Consumes: Task 6 endpoint and meta (`min_zoom`, `periods_kept`, `quantity`).
- Produces:
  - TS: `FloodmapView` type (the Task 6 response); `getFloodmapView(layer: string, rp: number, bbox: [number, number, number, number], signal: AbortSignal): Promise<FloodmapView>` — `fetch(url, { signal, cache: "no-store" })`, never stored in a module-level cache (unlike `getBoardGeojson`).
  - `FloodmapLayer({ meta, rp, palettes, onState })` — inside `MapContainer`; listens to `moveend`/`zoomend` (and mount); below `meta.min_zoom` it fetches nothing and reports `{ kind: "zoom" }`; otherwise debounces 300 ms, aborts the previous request (`AbortController`) and ignores any response whose request id is not the latest; renders `GeoJSON` keyed by request id, style `fillColor = codeColor(code)`, `fillOpacity = shared.fill_opacity`, `weight 0` (no stroke: clip edges along the view border stay invisible); reports `{ kind: "ok", view }`, `{ kind: "refused", message }` or `{ kind: "error", message }`.
  - `codeColor(spec: PaletteSpec, quantity: string, code: string | null): string` and `paletteClasses` support for `codes` quantities (one class per code, label from spec).
  - `FloodmapPanel({ state, meta })` (`data-testid="floodmap-panel"`): zoom note `"도시 단위로 확대하면 홍수위험지도가 보입니다 (확대 13 이상)"` (`data-testid="floodmap-zoom-note"`); files read count `"읽은 지도 파일 N개"`; `no_map` rows as `"유역 1202 · 국가하천 200년: 이 빈도의 지도 없음"` (reason texts: `no_file_for_rp` → `이 빈도의 지도 없음`, `empty_file` → `빈 지도 파일`, `map_unreadable` → `파일을 읽을 수 없음`); `notes`; licence line `"공공누리 제4유형 · 이 컴퓨터 화면에서만 표시, 저장하지 않음"` (`data-testid="floodmap-licence"`).
- BoardView: no GeoJSON fetch, no `ClickLookup` for `floodmap`; RP buttons as for return-period layers; legend from `floodmap_depth_class` classes plus `"등급 순서는 추정(공식 확인 전)"`; `badge-resolution`: `"공식 지도 원형 (격자 없음)"`; `PERIL_LABELS.pluvial_flood = "도시 침수"`.

- [ ] **Step 1: Write the failing e2e spec** (`board-floodmap.spec.ts`; page.route fixtures)

```ts
test("floodmap: zoom note, then polygons and no-map list at city zoom", async ({ page }) => {
  // layers = [river floodmap meta]; route **/api/board/floodmap?* records URLs
  await page.goto("/?view=board");
  await expect(page.getByTestId("floodmap-zoom-note")).toContainText("확대 13 이상");
  expect(requested).toHaveLength(0);
  for (let i = 0; i < 6; i++) await page.getByRole("button", { name: "Zoom in" }).click();
  await expect(page.getByTestId("floodmap-panel")).toContainText("읽은 지도 파일 1개");
  await expect(page.getByTestId("floodmap-panel")).toContainText("유역 1202 · 국가하천 200년: 이 빈도의 지도 없음");
  await expect(page.getByTestId("floodmap-licence")).toBeVisible();
  const legend = page.getByTestId("legend");
  for (const l of ["0.5 m 미만", "0.5 – 1.0 m", "1.0 – 2.0 m", "2.0 – 5.0 m", "5.0 m 이상"]) await expect(legend).toContainText(l);
  expect(new URL(requested.at(-1)!).searchParams.get("bbox")!.split(",")).toHaveLength(4);
  await page.getByRole("button", { name: "200년" }).click();
  await expect.poll(() => requested.at(-1)).toContain("rp=200");
});

test("floodmap: stale response is dropped", async ({ page }) => {
  // first floodmap request is fulfilled after 1500 ms with code N334; the second at once with N330
  // after zooming in, pan (drag) once quickly; assert the panel shows the second response's
  // file count ("읽은 지도 파일 2개") and never switches back to the first ("1개") after 2 s
});

test("floodmap: refused view shows the message", async ({ page }) => {
  // route returns 413 {"detail": "보기가 너무 넓습니다: 확대하세요"} -> panel shows it, no error banner
});
```

- [ ] **Step 2: Type-check fails** — frontend typecheck (symlink procedure) on the spec + missing component; `exit` ≠ 0.
- [ ] **Step 3: Implement** `FloodmapLayer.tsx`, lib functions, BoardView branches.
- [ ] **Step 4: Typecheck** `exit=0`; re-run uv board tests (unchanged backend) `exit=0`.
- [ ] **Step 5: Commit** — `feat(board): draw official flood-map polygons per view at city zoom`.

---

### Task 8: Layer list labelling (1순위 / 검증 / 참고)

**Files:**
- Create: `src/climaterisk/board/roles.py`
- Modify: `src/climaterisk/board/store.py` (`list_layers` and `load_layer` meta returned with role fields — on a copy, the cache stays untouched), `assets/libraries/visual_board.json` (`rank1.layer_methods`)
- Modify: `frontend/climaterisk/src/lib/board.ts`, `frontend/climaterisk/src/views/BoardView.tsx`
- Test: `tests/test_board_roles.py` (uv), `frontend/climaterisk/e2e/board-roles.spec.ts`; adjust `frontend/climaterisk/e2e/board-flow.spec.ts` only if its fixture needs `method_role` (it must keep passing without it).

**Interfaces:**
- Consumes: `climaterisk.physical_risk.method_registry.main_method(tag, 1)`, `.checks(tag)`, `load_registry()`.
- Produces:
  - `PERIL_TAG: dict[str, str] = {"river_flood": "RF", "pluvial_flood": "PF", "coastal_flood": "CF", "tropical_cyclone": "TC", "heatwave": "HW", "heat_mortality": "HM"}`.
  - `ROLE_LABELS = {"main": "1순위", "check": "검증", "reference": "참고"}`.
  - `layer_role(meta: dict[str, Any], layer_methods: dict[str, str]) -> dict[str, Any]` → `{"method_id": str | None, "method_role": "main" | "check" | "reference", "method_rank": 1 | None, "role_label": str}`. `method_id` = `meta["method_id"]`, else `layer_methods[meta["layer"]]`, else `layer_methods[meta["base_layer"]]` (change layers follow their base), else None. Role: `main` if it equals the rank-1 `method_id` of `PERIL_TAG[peril]`; `check` if it equals a `check_id` of that tag; otherwise `reference` (peril without a tag, e.g. wildfire/drought, is always `reference`).
- `rank1.layer_methods` (decided): every `tropical_cyclone_*_kor` layer of `visual_board.json` (`hist`, `rcp45_2040`, `rcp60_2040`, `rcp85_2040`) → `"tc.dataapi_country"` (they read the CLIMADA Data API country TC set, the registry's rank-1 dataset); `"heat_days_kor"` → `"hw.utci_vs_heat_days"` (검증). No entry for ISIMIP river, Aqueduct coastal, heat_health, wildfire, drought → 참고.
- Frontend:
  - `layerGroups` order: `"1순위 · Rank 1 — <peril>"`, then `"검증 · Check — <peril>"`, then `"참고 · Reference — <peril>"` and `"참고 · Reference — 변화 — <peril>"` (change layers); a meta without `method_role` is reference.
  - Default layer on open: the first `main` layer in list order (fallback: first non-change layer, as today).
  - `data-testid="badge-role"`: main → `"1순위 — 방법 등록표의 주 방법 (<method_id>)"`; check → `"검증 — 주 방법을 확인하는 보조 계산이며 결과가 아닙니다"`; reference → `"참고 — 등록표의 1순위가 아닌 다른 방법입니다. 대표값이 아니며 빈칸을 채우지 않습니다"`.
  - The 시군구 panel rows show the role label before the layer label.

- [ ] **Step 1: Write the failing tests**

```python
def test_roles_from_registry() -> None:
    lm = {"tropical_cyclone_hist_kor": "tc.dataapi_country", "heat_days_kor": "hw.utci_vs_heat_days"}
    r = roles.layer_role
    assert r({"layer": "heat_utci_stations_kor", "peril": "heatwave", "method_id": "hw.open_field_utci"}, lm)["role_label"] == "1순위"
    assert r({"layer": "heat_days_kor", "peril": "heatwave"}, lm)["method_role"] == "check"
    assert r({"layer": "river_flood_hist_kor", "peril": "river_flood"}, lm)["method_role"] == "reference"
    assert r({"layer": "tropical_cyclone_change_rcp45_kor", "peril": "tropical_cyclone",
              "base_layer": "tropical_cyclone_hist_kor"}, lm)["method_rank"] == 1
    assert r({"layer": "wildfire_hist_kor", "peril": "wildfire"}, lm)["role_label"] == "참고"

def test_every_configured_method_is_in_the_registry() -> None:
    cfg = json.loads((LIB / "visual_board.json").read_text("utf-8"))["rank1"]
    ids = set(cfg["layer_methods"].values()) | {m["method_id"] for m in cfg["floodmap_view"]["layers"].values()}
    known = {m["method_id"] for t in mr.load_registry()["tags"].values() for m in t["main"]} \
          | {c["check_id"] for t in mr.load_registry()["tags"].values() for c in t["checks"]}
    assert ids <= known

def test_list_layers_carries_roles_and_cache_is_not_mutated(board_dir, client) -> None:
    metas = {m["layer"]: m for m in client.get("/api/board/layers").json()}
    assert metas["rf_test"]["role_label"] == "참고"
    assert "role_label" not in store.load_layer("rf_test")["meta"]   # served copy only (_with_role)
    assert client.get("/api/board/layers/rf_test").json()["method_role"] == "reference"
```

`store._with_role(meta: dict[str, Any]) -> dict[str, Any]` returns a new dict; `list_layers()` itself keeps returning the raw metas (other store functions use it) — the router's `/layers` and `/layers/{name}` apply `_with_role`.

E2E `board-roles.spec.ts`: layers fixture = [river ISIMIP meta (reference), UTCI meta with `method_role: "main"`, heat_days meta with `method_role: "check"`]; assert the selector's first optgroup label starts with `1순위`, the selected layer on open is the UTCI layer, `badge-role` contains `1순위`; select the ISIMIP layer → `badge-role` contains `참고 — 등록표의 1순위가 아닌`.

- [ ] **Step 2: Run to verify failure** — uv `tests/test_board_roles.py`; `exit=1`.
- [ ] **Step 3: Implement** roles, store wrapping, config, frontend grouping/badge/default.
- [ ] **Step 4: Run** — all `tests/test_board_*.py` (uv) `exit=0`; `tests/test_method_registry*.py` (whichever exist) `exit=0`; lint; frontend typecheck `exit=0`.
- [ ] **Step 5: Commit** — `feat(board): label layers 1순위 / 검증 / 참고 from the method registry`.

---

### Task 9: Real national builds and docs (controller)

**Files:**
- Modify: `docs/VISUAL_BOARD_KO.md` (new section "1순위 층": three kinds, keys, NaN/0 rules, flood-map licence rule, roles), `docs/DATA_LAYOUT.md` (path inventory: `derived/board/heat_utci_stations_kor.{board,meta}.json`, `derived/board/coastal_khoa_kor.{board,meta}.json`, `coastal_khoa_kor.grid.npz`; flood-map view writes nothing), `docs/superpowers/specs/2026-11-16-method-registry-design.md` ("2부 할 일": mark the 지도 화면 item done, with the commit range).

- [ ] **Step 1: UTCI build** — `export CLIMATERISK_DATA_ROOT=~/Data/climaterisk; /Users/junsojin/Developer/climaterisk/.climada-env/bin/python scripts/heat_utci_board.py`. Expected: `heat_utci_stations_kor.board.json` with `n_stations` = stations of `station_table` (≤ 97); report `n_with_value` per key, the stations without value and their reasons, and runtime.
- [ ] **Step 2: Coastal build** — same env, `scripts/coastal_khoa_board.py`. Before: `ls ~/Data/climaterisk/cache/glo30_blockmin | wc -l` (expect 68) and record; after: the same count (no new cache files expected because only cached tiles are readable offline; if it grew, report which). Report `missing_tiles`, `n_no_data_cells`, flooded counts per key, `check`, npz size, peak memory (`/usr/bin/time -l`), runtime.
- [ ] **Step 3: Smoke the API** — start the backend, `curl -s localhost:<port>/api/board/layers | python3 -c 'import json,sys; [print(m["layer"], m.get("role_label")) for m in json.load(sys.stdin)]'`; fetch `image?key=slr0` (check PNG header and size only); one flood-map view in Seoul (print feature count and `files_read` count only, never geometry); then confirm `git status` shows no data file and `find ~/Data/climaterisk -newer <marker> -type f` lists only the two built layers' files.
- [ ] **Step 4: Opt-in real test** — `CLIMATERISK_REAL_MAPS=1` uv run of `tests/test_board_floodmap_real.py` with `CLIMATERISK_DATA_ROOT=~/Data/climaterisk`; `exit=0`.
- [ ] **Step 5: Docs + commit** — `docs(board): rank-1 layers (UTCI points, KHOA grid, flood-map view) and data layout`.

---
