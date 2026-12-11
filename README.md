# climaterisk

**한국 자산의 물리적 기후 리스크를 공개 자료만으로 어디까지, 얼마나 촘촘하게 볼 수 있는가.**

climaterisk는 폭염·해안 침수·하천/도시 침수를 재해마다 가장 알맞은 한국 공개 자료와 방법(1순위)으로 계산합니다. 전지구 모델(CLIMADA, WRI Aqueduct)은 지우지 않고 "참고"로 함께 보여줍니다. 재해를 더한 종합 점수는 만들지 않고, 자료가 없는 곳은 0이 아니라 "값 없음"으로 남깁니다.

*Physical climate risk for Korean assets from open data only: one rank-1 method per peril on Korean sources (KMA ASOS, KHOA tides, Copernicus GLO-30, the official flood hazard maps), with global models (CLIMADA, WRI Aqueduct) kept as references. Hazards are shown side by side, never summed; missing stays missing.*

> 이 도구는 저희 컴퓨터에서만 운영합니다. 홍수위험지도(공공누리 제4유형)는 외부에 제공할 수 없기 때문입니다. 기업에는 계산된 값(표, Excel, 보고서)을 드립니다.

## 세 재해, 공개 자료로 본 해상도

### 폭염 — 관측소 지점의 UTCI 체감 열스트레스

![UTCI ≥38 °C days at 95 KMA ASOS stations, observed 2000–2019 and change by SSP5-8.5 2051–2060](docs/img/intro_heat.png)

기상청 ASOS 관측소 95곳에서 일 최고 개활지 UTCI(기온·습도·바람·일사를 함께 반영한 체감 지표)가 38 °C 이상인 날을 셉니다(5–9월, 2000–2019년). 미래(SSP2-4.5, SSP5-8.5, 2051–2060년)는 기상청 AR6 상세 시나리오의 월 최고기온 변화량을 더해 계산합니다. 관측소 사이는 보간하지 않습니다. 자료 기준(사용 연수 15년 이상 등)을 채우지 못한 21곳은 "값 없음"으로 둡니다. 같은 UTCI 증가라도 지역의 건강 위험 증가는 노출과 적응 수준에 따라 다릅니다.

### 해안 침수 — 약 90 m 격자

![Coastal flood depth near Gunsan and Saemangeum: global reference at 30″ versus KHOA AHHW connected bathtub at 3″, with the 150″ CLIMADA cell grid](docs/img/intro_coastal.png)

국립해양조사원 조화상수로 계산한 약최고고조면(AHHW)이 바다와 이어진 낮은 땅을 얼마나 덮는지 3″(약 90 m) 격자로 계산합니다. 해수면 +0.5 m, +1.0 m도 함께 계산합니다. 점선 칸은 CLIMADA 공개 자료와 EIOPA CLIMADA-App이 쓰는 150″(약 4.6 × 3.7 km) 칸 크기입니다. 방조제·제방은 반영하지 않으므로 매립지와 하구는 실제보다 넓게 잠깁니다. a와 b는 서로 다른 양(100년 빈도 해일 vs 평상시 고조)이라 해상도만 비교합니다.

### 하천·도시 침수 — 공식 지도 원형

![CLIMADA river flood 100-year depth at 150″ on the middle Seomjin River (Gokseong, Gurye)](docs/img/intro_river.png)

전지구 하천홍수 모델(CLIMADA, 150″)로 섬진강 중류 곡성·구례를 보면 89개 조각 중 26개에 100년 빈도 수심이 있고 가장 깊은 값은 12.7 m입니다. 다만 칸 하나(약 4.6 km)에 수심이 하나라서, 강가 마을과 산비탈이 한 칸 안에서 같은 값을 받습니다. 같은 모델에서 서울 145개 조각은 100년·250년 빈도 모두 0 m입니다. 그래서 1순위는 환경부 **홍수위험지도 원형**입니다(하천 100·200·500년, 도시침수 100년, 공식 수심 등급). 이 지도는 공공누리 제4유형이라 그림으로 싣지 않고 저희 컴퓨터 화면에서만 엽니다. 기업에는 **자산마다 빈도별 침수 등급**을 값으로 드립니다.

그림에 찍힌 숫자의 출처 파일은 [`docs/img/intro_figure_numbers.csv`](docs/img/intro_figure_numbers.csv), 그림을 다시 그리는 스크립트는 [`scripts/intro_figures.py`](scripts/intro_figures.py)입니다.

## CLIMADA 기반 서비스와 비교

| | **climaterisk (1순위)** | **EIOPA CLIMADA-App** | **delta-climate™ (CLIMADA Technologies)** |
|---|---|---|---|
| 무엇 | 한국 공개 자료 기반 분석, 결과값 제공 | 무료 데스크톱 앱(Windows), 소스 공개 | 상용 SaaS 플랫폼 + API |
| 대상 | 한국 자산을 가진 기업 | 유럽 중소 보험사·감독기관 | 금융·보험·부동산·기업 |
| 범위 | 한국 | 유럽(NUTS2·EEA 단위 집계; 유럽 밖 지원은 설명서에 없음) | 전 세계 |
| 재해 | 폭염(UTCI), 해안 침수, 하천·도시 침수 (+ 참고: 태풍, 가뭄 등) | 유럽 폭풍, 하천 홍수, 지진, 산불, 해안 침수 | 온도·바람·물·지반 계열 200여 개 지표 |
| 해상도 | 관측소 지점 / 3″ ≈ 90 m / 공식 지도 원형 | 150″ (≈ 4.6 km; 자료 파일 이름 기준) | 공개 자료에 없음 ("high-resolution"으로만 표기) |
| 시나리오 | SSP2-4.5·SSP5-8.5 (폭염), 해수면 +0.5·+1.0 m, 지도 빈도 100–500년 | 과거, RCP 2.6·4.5·6.0·8.5 (유럽 폭풍·지진·산불은 과거만) | CMIP6 기반, 2030·2050·2080 (데모 화면 기준) |
| 손실 금액 | 1순위는 위험도(수심·일수)만. CLIMADA 참고 모델로 연평균 손실 계산 가능 | 재현주기 손실, LitPop 노출 | 연평균 손실·꼬리 위험 (바람·홍수 등 주요 재해) |

출처: EIOPA, *CLIMADA-App Documentation* (2026-06-15) 및 [EIOPA 도구 페이지](https://www.eiopa.europa.eu/tools-and-data/open-source-tools-modelling-and-management-climate-change-risks_en); [climada.tech/delta-climate](https://climada.tech/delta-climate) (2026-12-11 확인). CLIMADA Data API는 스스로 "a 4km grid is not suitable for modelling risk at the neighborhood level"이라고 밝힙니다([climada.ethz.ch/climada-api](https://climada.ethz.ch/climada-api/)).

**한 줄 요약:** CLIMADA 기반 서비스는 넓은 지역을 같은 기준(약 4–5 km)으로 봅니다. climaterisk는 한국 한 나라를 관측소·90 m·공식 지도 단위로 봅니다. 대신 위험도 지표 중심이고, 손실 금액은 일부 재해만 참고값으로 냅니다.

## 할 수 있는 것과 할 수 없는 것

| 할 수 있는 것 | 아직 할 수 없는 것 |
|---|---|
| 자산 위치별 폭염 일수(가장 가까운 관측소와 거리 함께), 해안 침수 수심(현재·+0.5·+1.0 m), 홍수지도 침수 등급(빈도별) | 방조제·제방 등 방어시설 반영 |
| 재해마다 주 방법 + 보조 점검(불일치하면 경고) | 건물 구조·용도별 취약성으로 손실 금액 산정 (한국 손실 자료로 검증된 함수 없음) |
| 값 없음과 0을 구분, 출처·자료 연도 명시 | 재해 합산 점수 |
| CLIMADA·Aqueduct 전지구 결과를 참고로 나란히 제시 | 홍수위험지도 원본·그림 제공 |

사용 등급(선별 S / 참고 I / 의사결정 D)은 [docs/SCOPE.md](docs/SCOPE.md)에 재해별로 적었습니다. 현재 D 등급인 재해는 없습니다.

## 기업과 함께 일하는 방식

1. 자산 목록(주소 또는 좌표, 용도)을 받습니다.
2. 저희 컴퓨터에서 재해별 1순위 방법과 참고 모델로 계산합니다.
3. 자산별 값 표(Excel)와 짧은 보고서를 드립니다. 값마다 자료·해상도·연도가 붙습니다.

도구와 홍수위험지도 화면은 넘기지 않습니다.

---

# 개발자용 · For developers

코드는 GPL-3.0으로 공개합니다. 자료는 저장소에 들어 있지 않습니다(`CLIMATERISK_DATA_ROOT`, [docs/DATA_LAYOUT.md](docs/DATA_LAYOUT.md)).

![Physical-risk results for a Tokyo facility — tropical cyclone](docs/img/results-tropical-cyclone.png)

## CLIMADA reference models (Models tab)

**A CLIMADA-based physical-risk assessment tool for portfolios of real-estate assets.** It combines global- and country-level hazards (the CLIMADA Data API global sets and their country cuts — not domestic source data) with asset values to produce probabilistic financial loss (EAL, Potential Loss) for Flood and Tropical Cyclone; Heatwave is reported as hazard exposure only, because no applicable CLIMADA Impact Function exists.

**CLIMADA 기반 다중 부동산 자산 물리적 리스크 평가 도구.** 글로벌·국가 단위 hazard(같은 CLIMADA Data API 계열의 전지구 세트와 그 국가 컷 — 국내 원천자료가 아님)와 자산가치를 결합하여 Flood 및 Tropical Cyclone의 확률적 금융손실(EAL, Potential Loss)을 산정하고, Heatwave는 현재 적용 가능한 CLIMADA Impact Function이 없어 hazard exposure만 제공한다.

V0.2 adds **municipalities as the assessment target**: 269 official representative points
(Statistics Korea SGIS 2025 boundaries, an interior point per 시도 / 시군구 unit — not city
halls, not area aggregates) are screened for Flood / Tropical Cyclone / Heatwave, priced only
with a user-supplied asset value, shown on a map synced with the table, and exported to
`Municipality_Physical_Risk_Report_<N>_Municipalities_<YYYYMMDD>.xlsx` together with the
spatial resolution of every hazard grid and a five-hazard coverage table (drought and sea-level
rise are `NOT_READY`, with reasons). See [`docs/municipality-physical-risk.md`](docs/municipality-physical-risk.md).

Workflow for non-experts — **Select municipalities or your assets → Select hazards → Run → Download Excel** — see
[`docs/PHYSICAL_RISK_USER_GUIDE.md`](docs/PHYSICAL_RISK_USER_GUIDE.md); method and provenance in
[`docs/physical-risk-models.md`](docs/physical-risk-models.md); the asset-level regression baseline
in [`docs/asset-level-validation.md`](docs/asset-level-validation.md) and
`tests/fixtures/asset_level_validation/`. Baseline frozen 2026-09-24 as tag
`v0.1.0-physical-risk-baseline`.

## Quick start

```bash
git clone https://github.com/sojin-droid/climaterisk.git && cd climaterisk
uv sync --all-extras && npm --prefix frontend/climaterisk install
conda env create -f worker/climaterisk_worker/env_climada.yml --prefix ./.climada-env
./run.command          # Windows: run.bat
```

Then in the browser: **Map** (place assets or model a country's exposure) → **Scenarios** →
**Results → Run analysis**. Full walkthrough of every tab, the CLI tools, data access and
troubleshooting: **[docs/USER_GUIDE.md](docs/USER_GUIDE.md)** (한국어 요약:
[docs/USER_GUIDE_KO.md](docs/USER_GUIDE_KO.md)).

## Architecture (three processes)

```
Frontend (Vite+React+TS, react-leaflet)  ──HTTP/JSON──▶  Orchestration API (FastAPI, uv; owns the model)
                                                              │  writes a job + spawns the worker
                                                              ▼
                                                  CLIMADA worker (project-local conda env)
```

The orchestration backend imports **no** geospatial / CLIMADA code (GPL-3.0 boundary); it invokes the
worker as a separate process over a JSON file contract (`src/climaterisk/engines/base.py`). The
worker lives in a **project-local conda env** (`./.climada-env`) and never imports the backend
package. See `docs/ARCHITECTURE.md` and the algorithm/method notes in `docs/`.

## Setup

```bash
# 1. Backend (uv) + frontend (npm) deps
uv sync --all-extras
npm --prefix frontend/climaterisk install

# 2. CLIMADA worker — a project-local conda env (never a global/named env).
#    Needs conda/mamba (the GDAL/PROJ/rasterio stack is not pip-installable).
conda env create -f worker/climaterisk_worker/env_climada.yml --prefix ./.climada-env
./.climada-env/bin/python -c "import climada; print('climada ok')"
```

The backend finds the worker interpreter via `CLIMATERISK_WORKER_ENV_DIR` (default `.climada-env`);
all paths and ports live in `.env` / `config.py` (copy `.env.example` → `.env` to override).

## Run the app

```bash
./run.command          # macOS/Linux: backend (uvicorn) + frontend (Vite); checks the worker env, opens the app
```

**macOS: a double-clickable app.** Build it once, then launch the platform from the Dock or
Launchpad instead of a terminal:

```bash
./scripts/make_macos_app.command       # builds "/Applications/Physical Risk.app"
```

Clicking the icon starts both servers and opens the UI; Cmd-Q (or the Dock icon's Quit) stops
them. `--name "CLIMADA (physical risk tool)"` labels it differently. The app embeds this
checkout's path, so rebuild it if you move the repository, and keep the checkout **out of
`~/Downloads`, `~/Desktop` and `~/Documents`** — macOS blocks app access to those folders, and
the servers then fail with `Operation not permitted`. Log: `~/Library/Logs/PhysicalRisk.log`.

**Windows: a no-install bundle.** `scripts\make_windows_bundle.ps1` builds
`build\climaterisk-win64-<version>.zip` — one conda-pack environment (CLIMADA + the backend's
dependencies), the program, the built UI served by the backend, and a double-clickable
launcher; the target machine needs neither uv, Node nor conda. Unzip into a **short path**
(e.g. `C:\climaterisk`) and start `Start climaterisk.bat`. Details and constraints:
[docs/WINDOWS_BUNDLE.md](docs/WINDOWS_BUNDLE.md).

On Windows (developer checkout), double-click `run.bat` (or run `powershell -ExecutionPolicy Bypass -File run.ps1`
from a terminal) — same behavior: stops stale servers, installs missing deps, starts both
servers, waits for the backend health check, then opens the app. On Windows the worker env
check looks for `.climada-env\python.exe`.

Backend defaults to `http://127.0.0.1:8099`, frontend to `http://localhost:5174`.

## How hazard data is managed

CLIMADA needs `Hazard` / `Exposures` objects, not raw downloads — so the platform has an **import
layer** that converts each source into a CLIMADA-ready hazard and files it in a **local catalog**.

- **Data root** — large inputs, derived products and caches live outside the checkout under
  `CLIMATERISK_DATA_ROOT` (default `~/Data/climaterisk`); layout, resolution rules, migration and
  the full path inventory: **[docs/DATA_LAYOUT.md](docs/DATA_LAYOUT.md)**. Nothing depends on the
  working directory or on where the repository sits.
- **Offline mode** — `CLIMATERISK_OFFLINE=1`: the worker never contacts the network; it reads
  the local catalog and CLIMADA's own download cache (Data API datasets fetched on an earlier
  online run), and anything never fetched fails fast. Downloads and ingests are refused, maps
  have no basemap tiles. The Data tab's *Offline readiness* card says what is cached and how to prepare
  (`GET /api/status/offline`; `docs/USER_GUIDE.md` §7a).
- **Local catalog** — `<DATA_ROOT>/derived/hazard_db/` (a pre-migration repo-local `data/hazard_db/`
  keeps serving until `scripts/migrate_data_root.py` moves it) with a `catalog.json` manifest keyed by
  `(peril, climate_scenario, region, year)`. Physical runners resolve hazards from here **first** and
  fall back to the live CLIMADA Data API. Add data with `scripts/build_hazard.py` or the UI's
  *Data → Fetch & ingest* — both write the HDF5 **and** register it, so the matching runner picks it
  up automatically (no manual wiring).
- **Importers** (`worker/climaterisk_worker/ingest.py`) — one refiner per source. Wired today:
  CLIMADA Data API (tropical cyclone, river flood, wildfire, earthquake), WRI Aqueduct (river and
  coastal flood), Copernicus DEM (for TC surge) and IBTrACS TCTracks; a TCRain refiner exists in
  the worker but is not yet accepted by the API. New formats map onto the standardized-grid
  on-ramp (`hazard_convert.py`).
- **CLIMADA's data directory** — `CLIMATERISK_CLIMADA_DATA_DIR`, recommended
  `<DATA_ROOT>/external/climada` (unset: CLIMADA's own default, `~/climada/data/`). When set, the
  worker points the CLIMADA library there through a project-scoped `climada.conf` generated under
  `<DATA_ROOT>/cache/` — the user's global CLIMADA configuration is never touched. It holds
  CLIMADA's Data API cache and the LitPop / WorldPop / E-OBS drop-ins; the only login-gated one
  is the GPW population raster. See `assets/libraries/data_sources.json` and `docs/DATA_LAYOUT.md`.

## Data sources

Every external dataset, its link and whether you can fetch it without an account:
**[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)** (generated from
`assets/libraries/data_sources.json`, so it cannot drift from what the code reads).

## Reproduce the analyses from a fresh clone

Everything needed is public and scripted except the login-gated Korean files. Seeds are pinned
(`--seed 42`), so the numbers come out identical. Times are rough, on a laptop with a normal
connection.

```bash
# 0. Environments (once; ~15 min, several GB for the conda env) — see Setup above
uv sync --all-extras && npm --prefix frontend/climaterisk install
conda env create -f worker/climaterisk_worker/env_climada.yml --prefix ./.climada-env

# 1. Observed climate for the heat perils: E-OBS daily Tmax, 0.25° ensemble mean (843 MB, no login)
#    into CLIMADA's data directory (the value of CLIMATERISK_CLIMADA_DATA_DIR; CLIMADA's default shown)
CLIMADA_DIR="${CLIMATERISK_CLIMADA_DATA_DIR:-$HOME/climada/data}"; mkdir -p "$CLIMADA_DIR"
curl -sSfL -o "$CLIMADA_DIR/tg_ens_mean_0.25deg_reg_v31.0e.nc" \
  https://knmi-ecad-assets-prd.s3.amazonaws.com/ensembles/data/Grid_0.25deg_reg_ensemble/tg_ens_mean_0.25deg_reg_v31.0e.nc

# 2. Country boundaries + population (both login-free). Either use the app's Data tab
#    (Natural Earth 110m, WorldPop) or fetch them directly. The Natural Earth layer is what
#    `--register` uses to clip a country's grid to its land — without it the clip silently
#    falls back to the bounding box (neighbouring countries' cells leak in).
mkdir -p data/downloads && curl -sSfL -o data/downloads/ne_110m_admin_0_countries.geojson \
  https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_admin_0_countries.geojson
for iso in ESP KOR; do lo=$(echo $iso | tr A-Z a-z); \
  curl -sSfL -o "$CLIMADA_DIR/${lo}_ppp_2020_1km_Aggregated.tif" \
  https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2020/${iso}/${lo}_ppp_2020_1km_Aggregated.tif; done

# 3. Spain heat mortality, one run (~4 min, reads E-OBS): files the observed hazard
#    (827 cells × 45 summers) in the local catalog, runs the synthetic reference-city ensemble,
#    and attributes the 2020→2050 increase to warming (+1.5 °C) vs ageing. Then the poster figure.
./.climada-env/bin/python scripts/heatwave_europe.py --country ESP --seasons 300 --seed 42 \
  --register --decompose --warming-c 1.5 --demography-year 2050
./.climada-env/bin/python scripts/heatwave_poster_figure.py --recompute            # docs/poster figure
#    (Run them in this order and as one command: every heatwave_europe.py run rewrites
#     data/heatwave_europe/results.json, which the figure script reads.)

# 4. Run everything through the platform
./run.command      # then: Map → place assets (or "Modeled exposure" → population) → Results → Run analysis
```

Check your setup against these numbers (a `heat_mortality` run, RCP4.5 / 2020, two point assets
with 1,000 people each, ~90 s including the worker start-up):

| Asset | Expected annual heat-attributable deaths | per 100,000 |
|---|---:|---:|
| Madrid (40.42 N, 3.70 W) | 0.085 | 8.5 |
| Zamora (41.50 N, 5.75 W) | 0.167 | 16.7 |

Return periods stop at 22.5 years (half of the 45-summer record). These came out identical on a
fresh clone with a freshly built worker env (2026-09-04).

What each step reproduces:

| Result | Where it comes from | Deterministic? |
|---|---|---|
| Spain heat mortality on observed summers (3,522 deaths/yr, 2022 ranked first) | step 3, `--register`, then a `heat_mortality` run in the app on a population exposure | yes (observed input) |
| Reference-city figure, comfort bands, 2020→2050 warming/ageing split (baseline 2,117 → 6,065 deaths/yr: +1,620 warming, +1,318 ageing, +1,010 joint) | step 3, `--decompose --warming-c 1.5 --demography-year 2050` + `heatwave_poster_figure.py` | yes (seed 42) |
| Korean typhoon / river flood / wildfire / earthquake runs | no step needed — runners fetch from the CLIMADA Data API when the local catalog has no entry (CLIMADA keeps its own download cache in its data directory); to run offline, pre-cache into the local catalog (`<DATA_ROOT>/derived/hazard_db/`) via `scripts/build_hazard.py cache …` or the Data tab | yes |
| Supply-chain (WIOD16, ~900 MB), uncertainty, cost-benefit, finance, transition | first run downloads what it needs | yes (seeded) |

Not reproducible without a human step (all free, but gated):

| Data | Gate | Where it plugs in |
|---|---|---|
| KMA 남한상세 1 km scenarios (Korean heat) | 기후변화 상황지도 account | drop under `<DATA_ROOT>/external/kma/` (default `~/Data/climaterisk/external/kma/`), then `scripts/heat_korea.py register` — file list in `docs/KMA_DOWNLOAD_LIST.md` |
| GPW v4 population (LitPop) | NASA Earthdata login | CLIMADA's data directory — WorldPop above is the login-free alternative |
| 재해연보 loss statistics, KOSIS age structure | 공공데이터포털 / KOSIS API key | vulnerability calibration (`docs/RISK_REGISTER.md` §C) |
| 홍수위험지도 SHP (4.9 GB) | none, but non-commercial licence | `scripts/fetch_floodmap_kor.py` → `<DATA_ROOT>/external/other/floodmap/`; no code path reads it |

Run results themselves (`data/app.db`, `data/runs/`) are not committed: re-run them; they come out the same.

## Develop & test

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy src/ && uv run pytest

# Engine + heat-peril tests (need CLIMADA — run in the worker env; backend-only tests skip themselves there):
./.climada-env/bin/python -m pytest tests/test_physical_regression.py tests/test_heat_mortality.py tests/test_kma_scenario.py
```

The backend suite runs CLIMADA-free (the engine regression is auto-skipped); it is pinned against a
captured CLIMADA baseline and run in the worker env.

```bash
# Browser flows (Playwright): municipalities → RUN → Excel, import assets → RUN → Excel.
# Starts its own backend (port 8199) and Vite (5199) against a fake worker — no conda env,
# no network, deterministic (tests/e2e/fake_worker.py). First time: npx playwright install chromium
npm --prefix frontend/climaterisk run test:e2e
```

## Status

Asset-level **physical risk** (CLIMADA — 15 perils incl. TC + surge + rainfall, river/coastal
flood, wildfire, earthquake, European windstorm, heat mortality; cost-benefit, **Sobol**
uncertainty, ECMWF TC forecast, 7 exposure sources, EM-DAT calibration runner) and
**transition risk** (NGFS Phase-5 carbon-cost passthrough) plus the TCFD/ISSB report and the
finance CRP view are working end-to-end — the capability-by-capability record (each with the
implementing module) is **[docs/CLIMADA_COVERAGE.md](docs/CLIMADA_COVERAGE.md)**, audited
against the code 2026-09-06 and updated 2026-09-07 (geography-aware regional vulnerability
defaults by country; heat-mortality scenario routing; calibration persistence; cost-benefit is
tropical-cyclone only and says so). Regional defaults are CLIMADA-shipped presets selected by
CLIMADA's own country tables — **not validated against Korean observed losses yet**.

What each peril computes, and with which vulnerability defaults:
**[docs/METHODOLOGY.md](docs/METHODOLOGY.md)**. Which of that is CLIMADA-native, which is
platform-custom, and which is missing — per peril and per component, with a doc-vs-code
consistency audit: **[docs/CLIMADA_METHODS.md](docs/CLIMADA_METHODS.md)** (2026-09-07). Known methodology gaps (uncalibrated
defaults, missing bands, sub-peril combination) with severity and fixes:
**[docs/GAP_ANALYSIS_KO.md](docs/GAP_ANALYSIS_KO.md)** (한국어). Korea data localization
plan and source licences: **[docs/RISK_REGISTER.md](docs/RISK_REGISTER.md)**. **Which results may be
used for what** — a use tier per peril (S screening / I indicative / D decision-grade; today no
peril is D), the acute/chronic boundary and the promotion conditions:
**[docs/SCOPE.md](docs/SCOPE.md)** (한국어, 2026-10-12). Adding a peril — every file to touch, the
five design decisions to make first, and the definition of done:
**[docs/ADDING_A_PERIL.md](docs/ADDING_A_PERIL.md)** (한국어).


## Conference poster

A0 poster on heat mortality as a CLIMADA peril (Spain, MoMo-validated) and the platform's other perils: https://sojin-droid.github.io/climaterisk/poster/ — source under `docs/poster/`, figure regenerated by `scripts/heatwave_poster_figure.py`.
