// Layer roles: the selector lists 1순위 first, opens on the first rank-1 layer, and the badge
// names the role. The /api/board/* answers are fixtures (page.route), as in board-flow.spec.ts.
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

const PALETTES = JSON.parse(
  readFileSync(new URL("../../../assets/libraries/board_palettes.json", import.meta.url), "utf-8"),
);

const base = {
  units: "m",
  periods_kept: [100],
  max_supported: 460,
  record_years: 920,
  resolution_arcsec: 150,
  cell_km_ns: 4.64,
  cell_km_ew: 3.73,
  boundary_source: "SGIS 시군구 2025_2Q (fixture)",
  use_tier: "I",
  use_tier_reason: "상대 비교와 순위용",
};

const RIVER = {
  ...base,
  layer: "river_flood_hist_kor",
  peril: "river_flood",
  quantity: "water_depth_m",
  hazard_source: "ISIMIP river flood (fixture)",
  method_id: null,
  method_role: "reference",
  method_rank: null,
  role_label: "참고",
};
const UTCI = {
  ...base,
  layer: "heat_utci_stations_kor",
  peril: "heatwave",
  layer_kind: "points",
  key_kind: "metric",
  keys: [{ key: "days_ge_32", label: "UTCI ≥ 32 °C 일수", units: "일/년", scale: "level", quantity: "utci_days_per_year" }],
  default_key: "days_ge_32",
  periods_kept: [],
  max_supported: null,
  record_years: null,
  resolution_arcsec: null,
  cell_km_ns: null,
  cell_km_ew: null,
  units: "일/년",
  hazard_source: "KMA ASOS open-field UTCI (fixture)",
  method_id: "hw.open_field_utci",
  method_role: "main",
  method_rank: 1,
  role_label: "1순위",
};
const HEAT_DAYS = {
  ...UTCI,
  layer: "heat_days_kor",
  layer_kind: undefined,
  method_id: "hw.utci_vs_heat_days",
  method_role: "check",
  method_rank: null,
  role_label: "검증",
};

test("board: layers are grouped 1순위 / 검증 / 참고 and open on the rank-1 layer", async ({ page }) => {
  await page.route("**/api/board/palettes", (r) => r.fulfill({ json: PALETTES }));
  await page.route(/tile\.openstreetmap\.org/, (r) => r.abort());
  await page.route("**/api/board/layers", (r) => r.fulfill({ json: [RIVER, UTCI, HEAT_DAYS] }));
  await page.route("**/api/board/layers/*/geojson?*", (r) =>
    r.fulfill({ json: { type: "FeatureCollection", features: [] } }),
  );

  await page.goto("/?view=board");
  const groups = page.locator("#board-layer optgroup");
  await expect(groups).toHaveCount(3);
  await expect(groups.first()).toHaveAttribute("label", /^1순위/);
  await expect(groups.nth(1)).toHaveAttribute("label", /^검증/);
  await expect(groups.nth(2)).toHaveAttribute("label", /^참고/);

  await expect(page.getByLabel("재해 층 · Layer")).toHaveValue("heat_utci_stations_kor");
  await expect(page.getByTestId("badge-role")).toContainText("1순위 — 방법 등록표의 주 방법 (hw.open_field_utci)");

  await page.getByLabel("재해 층 · Layer").selectOption("heat_days_kor");
  await expect(page.getByTestId("badge-role")).toContainText("검증 — 주 방법을 확인하는 보조 계산이며 결과가 아닙니다");

  await page.getByLabel("재해 층 · Layer").selectOption("river_flood_hist_kor");
  await expect(page.getByTestId("badge-role")).toContainText("참고 — 등록표의 1순위가 아닌");
});
