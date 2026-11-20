// Visual board: coastal grid layer (rank-1 coastal). The map is one PNG overlay (/image) and a
// click is answered from the native cell: land (depth), sea (바다), missing tile (값 없음).
// The /api/board/* answers are fixtures served by Playwright (page.route).
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

const PALETTES = JSON.parse(
  readFileSync(new URL("../../../assets/libraries/board_palettes.json", import.meta.url), "utf-8"),
);

// 1x1 transparent PNG
const PNG_1X1 = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
  "base64",
);

const key = (k: string, label: string) => ({ key: k, label, units: "m", scale: "level", quantity: "water_depth_m" });

const META = {
  layer: "coastal_khoa_kor",
  label: "연안침수 수심 (fixture)",
  peril: "coastal_flood",
  layer_kind: "grid",
  key_kind: "metric",
  default_key: "slr0",
  keys: [key("slr0", "AHHW (현재)"), key("slr0.5", "AHHW + 0.5 m"), key("slr1", "AHHW + 1.0 m")],
  units: "m",
  periods_kept: [],
  max_supported: null,
  record_years: null,
  resolution_arcsec: 3.0,
  cell_km_ns: 0.0926,
  cell_km_ew: 0.074,
  res_deg: 1 / 1200,
  display_factor: 3,
  bounds: [[33.0, 124.0], [38.9, 131.9]],
  hazard_source: "KHOA AHHW + GLO-30 (fixture)",
  boundary_source: "SGIS (fixture)",
  use_tier: "S",
  use_tier_reason: "위험도 지표만",
};

const land = { lon: 126.5, lat: 37.0, state: "land", res_deg: 1 / 1200,
  values: { slr0: 0.8, "slr0.5": 1.3, slr1: 1.8 } };
const sea = { lon: 126.5, lat: 37.0, state: "sea", res_deg: 1 / 1200,
  values: { slr0: null, "slr0.5": null, slr1: null } };
const noData = { lon: 126.5, lat: 37.0, state: "no_data", res_deg: 1 / 1200,
  values: { slr0: null, "slr0.5": null, slr1: null } };

test("board: coastal grid is a PNG overlay with a state-aware click answer", async ({ page }) => {
  const imageKeys: string[] = [];
  const geojson: string[] = [];
  let answer: unknown = land;
  let status = 200;
  await page.route("**/api/board/palettes", (r) => r.fulfill({ json: PALETTES }));
  await page.route(/tile\.openstreetmap\.org/, (r) => r.abort());
  await page.route("**/api/board/layers", (r) => r.fulfill({ json: [META] }));
  await page.route("**/geojson*", (r) => {
    geojson.push(r.request().url());
    return r.fulfill({ status: 400, json: { detail: "grid layer: use /image" } });
  });
  await page.route("**/image?key=*", (r) => {
    imageKeys.push(new URL(r.request().url()).searchParams.get("key") ?? "");
    return r.fulfill({ body: PNG_1X1, contentType: "image/png" });
  });
  await page.route("**/lookup*", (r) => r.fulfill({ status, json: answer }));

  await page.goto("/?view=board");
  const img = page.locator("img.board-grid-image");
  await expect(img).toHaveAttribute("src", /\/image\?key=slr0$/);
  await expect(page.getByTestId("legend-grid-note")).toBeVisible();
  await expect(page.getByTestId("legend-grid-note")).toContainText("0 m 땅은 칠하지 않음");
  await expect(page.getByTestId("badge-resolution")).toContainText("지형 격자 3″ ≈ 90 m");
  await expect(page.getByTestId("badge-resolution")).toContainText("약 270 m");

  await page.locator(".leaflet-container").click({ position: { x: 400, y: 300 } });
  const panel = page.getByTestId("grid-panel");
  await expect(panel).toContainText("0.80 m");
  await expect(panel).toContainText("AHHW + 1.0 m");
  await expect(panel).toContainText("1.80 m");

  await page.getByRole("button", { name: "AHHW + 0.5 m" }).click();
  await expect(img).toHaveAttribute("src", /\/image\?key=slr0\.5$/);

  answer = { ...land, values: { slr0: 0, "slr0.5": 0, slr1: 0 } };
  await page.locator(".leaflet-container").click({ position: { x: 420, y: 320 } });
  await expect(panel).toContainText("0 m (침수 없음)");

  answer = sea;
  await page.locator(".leaflet-container").click({ position: { x: 440, y: 340 } });
  await expect(panel).toContainText("바다");

  answer = noData;
  await page.locator(".leaflet-container").click({ position: { x: 460, y: 360 } });
  await expect(panel).toContainText("값 없음");

  status = 503;
  answer = { detail: "grid file missing: rebuild with scripts/coastal_khoa_board.py" };
  await page.locator(".leaflet-container").click({ position: { x: 480, y: 380 } });
  await expect(page.getByTestId("grid-outside")).toContainText("grid file missing");

  expect(imageKeys).toContain("slr0");
  expect(imageKeys).toContain("slr0.5");
  // a grid layer never asks for GeoJSON
  expect(geojson).toEqual([]);
});
