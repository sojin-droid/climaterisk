// Visual board: official flood-map polygons per view (rank-1 river/urban flood). Fetched only
// at city zoom, one request per settled view, a stale answer never replaces a newer one.
// The /api/board/* answers are fixtures served by Playwright (page.route); no real map is read.
import { readFileSync } from "node:fs";
import { expect, test, type Page, type Route } from "@playwright/test";

const PALETTES = JSON.parse(
  readFileSync(new URL("../../../assets/libraries/board_palettes.json", import.meta.url), "utf-8"),
);

const META = {
  layer: "river_floodmap_kor",
  label: "하천 홍수 · 홍수위험지도 (fixture)",
  peril: "river_flood",
  layer_kind: "floodmap",
  method_id: "rf.floodmap_class",
  key_kind: "return_period",
  units: "m",
  periods_kept: [100, 200, 500],
  max_supported: null,
  record_years: null,
  resolution_arcsec: null,
  cell_km_ns: null,
  cell_km_ew: null,
  families: ["national", "local"],
  min_zoom: 13,
  max_span_deg: 0.35,
  quantity: "floodmap_depth_class",
  hazard_source: "환경부 홍수위험지도 (fixture)",
  boundary_source: "환경부 홍수위험지도 원형",
  use_tier: "S",
  use_tier_reason: "위험도 지표만",
};

const square = (code: string, x: number) => ({
  type: "Feature",
  geometry: {
    type: "MultiPolygon",
    coordinates: [[[[x, 37.5], [x + 0.001, 37.5], [x + 0.001, 37.501], [x, 37.501], [x, 37.5]]]],
  },
  properties: { code, band: null, family: "national", basin: "1202", rp: 100 },
});

const view = (files: string[], code: string) => ({
  type: "FeatureCollection",
  features: [square(code, 127.0)],
  layer: META.layer,
  rp: 100,
  files_read: files,
  basins_in_view: ["1202"],
  no_map: [{ basin: "1202", family: "national", rp: 200, reason: "no_file_for_rp" }],
  unreadable: [],
  notes: [],
});

async function setup(page: Page, onFloodmap: (route: Route, n: number) => Promise<void> | void) {
  const requested: string[] = [];
  const geojson: string[] = [];
  await page.route("**/api/board/palettes", (r) => r.fulfill({ json: PALETTES }));
  await page.route(/tile\.openstreetmap\.org/, (r) => r.abort());
  await page.route("**/api/board/layers", (r) => r.fulfill({ json: [META] }));
  await page.route("**/geojson*", (r) => {
    geojson.push(r.request().url());
    return r.fulfill({ status: 400, json: { detail: "floodmap layer: use /board/floodmap" } });
  });
  await page.route("**/api/board/floodmap?*", async (r) => {
    requested.push(r.request().url());
    await onFloodmap(r, requested.length);
  });
  return { requested, geojson };
}

// Leaflet ignores a zoom request while a zoom animation runs, so each click waits for the zoom
// level the app publishes (`data-zoom`, set on "zoomend") to reach its target before the next one.
const zoomIn = async (page: Page, times: number) => {
  const container = page.locator(".leaflet-container");
  await expect(container).toHaveAttribute("data-zoom", /^\d+$/);
  const start = Number(await container.getAttribute("data-zoom"));
  for (let i = 1; i <= times; i++) {
    await page.getByRole("button", { name: "Zoom in" }).click();
    await expect(container).toHaveAttribute("data-zoom", String(start + i));
  }
};

test("floodmap: zoom note, then polygons and no-map list at city zoom", async ({ page }) => {
  const { requested, geojson } = await setup(page, (r) =>
    r.fulfill({ json: view(["a.zip"], "N334"), headers: { "cache-control": "no-store" } }),
  );
  await page.goto("/?view=board");
  await expect(page.getByTestId("floodmap-zoom-note")).toContainText("확대 13 이상");
  await expect(page.getByTestId("badge-resolution")).toContainText("공식 지도 원형 (격자 없음)");
  expect(requested).toHaveLength(0);

  await zoomIn(page, 6);
  await expect(page.getByTestId("floodmap-panel")).toContainText("읽은 지도 파일 1개");
  await expect(page.getByTestId("floodmap-panel")).toContainText("유역 1202 · 국가하천 200년: 이 빈도의 지도 없음");
  await expect(page.getByTestId("floodmap-licence")).toBeVisible();
  await expect(page.getByTestId("floodmap-licence")).toContainText("저장하지 않음");

  const legend = page.getByTestId("legend");
  for (const l of ["0.5 m 미만", "0.5 – 1.0 m", "1.0 – 2.0 m", "2.0 – 5.0 m", "5.0 m 이상"]) {
    await expect(legend).toContainText(l);
  }
  await expect(page.getByTestId("legend-order-note")).toContainText("등급 순서는 추정(공식 확인 전)");
  expect(new URL(requested.at(-1)!).searchParams.get("bbox")!.split(",")).toHaveLength(4);

  // polygons are drawn (SVG), filled with the N334 class colour and without any stroke
  const water: string[] = PALETTES.families.water.ramp;
  const fill = water[PALETTES.quantities.floodmap_depth_class.codes.N334.step];
  const polygon = page.locator(".leaflet-overlay-pane path").first();
  await expect(polygon).toHaveCount(1);
  await expect(polygon).toHaveAttribute("fill", fill);
  await expect(polygon).toHaveAttribute("stroke", "none");
  await expect(page.getByTestId("legend")).not.toContainText("자료 없음");

  await page.getByRole("button", { name: "200년" }).click();
  await expect.poll(() => requested.at(-1)).toContain("rp=200");
  expect(geojson).toEqual([]);
});

test("floodmap: stale response is dropped", async ({ page }) => {
  let releaseFirst: () => void = () => undefined;
  const firstHeld = new Promise<void>((res) => (releaseFirst = res));
  let firstSettled: () => void = () => undefined;
  const firstDone = new Promise<void>((res) => (firstSettled = res));
  const { requested } = await setup(page, async (r, n) => {
    if (n === 1) {
      await firstHeld;
      // the browser has aborted this request: fulfilling it may fail, which is fine
      await r.fulfill({ json: view(["a.zip"], "N334") }).catch(() => undefined);
      firstSettled();
    } else {
      await r.fulfill({ json: view(["a.zip", "b.zip"], "N330") });
      releaseFirst();
    }
  });
  await page.goto("/?view=board");
  await zoomIn(page, 6);
  await expect.poll(() => requested.length).toBe(1);
  const box = (await page.locator(".leaflet-container").boundingBox())!;
  const cx = box.x + box.width / 2;
  const cy = box.y + box.height / 2;
  await page.mouse.move(cx, cy);
  await page.mouse.down();
  await page.mouse.move(cx + 60, cy + 40, { steps: 4 });
  await page.mouse.up();
  await expect(page.getByTestId("floodmap-panel")).toContainText("읽은 지도 파일 2개");
  await firstDone; // the older response has been delivered (or dropped) by now
  await expect(page.getByTestId("floodmap-panel")).toContainText("읽은 지도 파일 2개");
  await expect(page.getByTestId("floodmap-panel")).not.toContainText("읽은 지도 파일 1개");
  expect(requested).toHaveLength(2);
});

test("floodmap: refused view shows the message", async ({ page }) => {
  await setup(page, (r) => r.fulfill({ status: 413, json: { detail: "보기가 너무 넓습니다: 확대하세요" } }));
  await page.goto("/?view=board");
  await zoomIn(page, 6);
  await expect(page.getByTestId("floodmap-refused")).toContainText("보기가 너무 넓습니다: 확대하세요");
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("floodmap: unknown class code is drawn as 등급 미상, not as no data", async ({ page }) => {
  await setup(page, (r) =>
    r.fulfill({
      json: { ...view(["a.zip"], "N999"), n_unknown_class: 1, unknown_codes: ["N999"] },
      headers: { "cache-control": "no-store" },
    }),
  );
  await page.goto("/?view=board");
  await zoomIn(page, 6);
  await expect(page.getByTestId("floodmap-unknown-class")).toContainText("N999");
  await expect(page.getByTestId("legend-unknown-class")).toContainText("등급 미상");
  const q = PALETTES.quantities.floodmap_depth_class;
  const fill = PALETTES.families.water.ramp[q.unknown.step];
  const polygon = page.locator(".leaflet-overlay-pane path").first();
  await expect(polygon).toHaveAttribute("fill", fill);
  await expect(polygon).toHaveAttribute("fill-opacity", String(q.unknown.opacity));
  await expect(polygon).not.toHaveAttribute("fill", PALETTES.shared.null.color);
});
