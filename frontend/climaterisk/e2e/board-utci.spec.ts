// Visual board: UTCI station points (rank-1 heat layer). Drawn only at stations: a click on the
// map asks for no lookup, the side panel is reached through the station list.
// The /api/board/* answers are fixtures served by Playwright (page.route).
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

const PALETTES = JSON.parse(
  readFileSync(new URL("../../../assets/libraries/board_palettes.json", import.meta.url), "utf-8"),
);

const META = {
  layer: "heat_utci_stations_kor",
  label: "UTCI 열스트레스 일수 · 관측소",
  peril: "heatwave",
  layer_kind: "points",
  key_kind: "metric",
  default_key: "obs_2000_2019",
  keys: [
    { key: "obs_2000_2019", label: "관측 2000–2019", units: "일/년", scale: "level", quantity: "utci_days_per_year" },
    { key: "ssp245_change", label: "SSP2-4.5 2051–2060 변화", units: "일/년", scale: "difference", quantity: "change_days" },
  ],
  units: "일/년",
  periods_kept: [],
  max_supported: null,
  record_years: null,
  resolution_arcsec: null,
  cell_km_ns: null,
  cell_km_ew: null,
  n_stations: 2,
  n_with_value: { obs_2000_2019: 1, ssp245_change: 1 },
  hazard_source: "KMA ASOS UTCI (fixture)",
  boundary_source: "관측소 지점 (fixture)",
  use_tier: "S",
  use_tier_reason: "위험도 지표만",
  risk_caveat: "Reading limit: UTCI is a hazard at the station; regional risk also needs exposure and adaptation.",
};

const POINTS = {
  type: "FeatureCollection",
  features: [
    { type: "Feature", geometry: { type: "Point", coordinates: [126.97, 37.57] },
      properties: { id: 108, name: "서울", value: 12, n_valid_years: 20, radiation_station_id: 108, reason: null,
        values: { obs_2000_2019: 12, ssp245_change: 8.5 } } },
    { type: "Feature", geometry: { type: "Point", coordinates: [128.9, 37.48] },
      properties: { id: 115, name: "울릉도", value: null, n_valid_years: null, radiation_station_id: null,
        reason: "자체 일사 관측 없음", values: { obs_2000_2019: null, ssp245_change: null } } },
  ],
};

test("board: UTCI stations are points with a station panel and a reading limit", async ({ page }) => {
  const lookups: string[] = [];
  await page.route("**/api/board/palettes", (r) => r.fulfill({ json: PALETTES }));
  await page.route(/tile\.openstreetmap\.org/, (r) => r.abort());
  await page.route("**/api/board/layers", (r) => r.fulfill({ json: [META] }));
  await page.route("**/api/board/layers/*/geojson?*", (r) => r.fulfill({ json: POINTS }));
  await page.route("**/lookup*", (r) => {
    lookups.push(r.request().url());
    return r.fulfill({ status: 404, json: { detail: "no value away from stations" } });
  });

  await page.goto("/?view=board");
  await expect(page.getByTestId("legend-title")).toContainText("UTCI ≥38 °C 일수");
  const legend = page.getByTestId("legend");
  await expect(legend).toContainText("≤ 1");
  await expect(legend).toContainText("> 30");
  await expect(legend).toContainText("자료 없음 · no data");
  await expect(page.getByTestId("badge-resolution")).toContainText("관측소 지점");
  // the reading limit sits under the legend before any station is picked
  await expect(page.getByTestId("legend-caveat")).toContainText("Reading limit");

  // a click away from every station asks for no value
  await page.locator(".leaflet-container").click({ position: { x: 400, y: 300 } });

  await page.getByTestId("station-list").locator("summary").click();
  await page.getByRole("button", { name: "서울 (108)" }).click();
  const panel = page.getByTestId("station-panel");
  await expect(panel).toContainText("12.0 일/년");
  await expect(panel).toContainText("사용 연수 20년");
  await expect(page.getByTestId("risk-caveat")).toContainText("Reading limit");

  await page.getByRole("button", { name: "SSP2-4.5 2051–2060 변화" }).click();
  await expect(legend).toContainText("−2 – +2일 (변화 없음)");
  await expect(panel).toContainText("+8.5일");

  await page.getByRole("button", { name: "울릉도 (115)" }).click();
  await expect(panel).toContainText("값 없음");
  await expect(panel).toContainText("자체 일사 관측 없음");

  // no value is asked for away from the stations (checked last so a late request would show)
  await page.waitForLoadState("networkidle");
  expect(lookups).toEqual([]);
});
