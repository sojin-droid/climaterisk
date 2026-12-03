// Official flood-map polygons (rank-1 river and urban flood) read from the real licensed zips,
// per view, in memory. Every count, class and no-map line on screen is compared with the
// backend's answer for that same view. Nothing is saved: the answers live only in this test's
// memory (no trace, no screenshot; see playwright.real.config.ts). 공공누리 제4유형.
import { expect, test, type Page, type Response } from "@playwright/test";
import { api, openBoard, zoomToward, type Meta } from "./real";

type View = {
  features: { properties: { code: string; family: string; basin: string; rp: number } }[];
  files_read: string[];
  no_map: { basin: string; family: string; rp: number; reason: string }[];
  unreadable: { file: string; reason: string }[];
  n_unknown_class: number;
};
type Palettes = { quantities: { floodmap_depth_class: { codes: Record<string, { label: string }> } } };

// 여의도 (한강 국가하천 구간): the search point for the view; the test asserts only what the
// backend answers there.
const PLACE = { lat: 37.527, lon: 126.924 };
const FAMILY: Record<string, string> = { national: "국가하천", local: "지방하천", urban: "도시침수" };

const isView = (r: Response) => r.url().includes("/api/board/floodmap?");

/** The screen matches one backend answer: file count, every no-map line, one path per feature. */
async function expectShown(page: Page, view: View, palettes: Palettes) {
  const panel = page.getByTestId("floodmap-panel");
  await expect(page.getByTestId("floodmap-files")).toHaveText(`읽은 지도 파일 ${view.files_read.length}개`);
  for (const m of view.no_map) await expect(panel).toContainText(`유역 ${m.basin} · ${FAMILY[m.family] ?? m.family} ${m.rp}년`);
  await expect(page.locator(".leaflet-overlay-pane path")).toHaveCount(view.features.length);
  const codes = palettes.quantities.floodmap_depth_class.codes;
  for (const code of new Set(view.features.map((f) => f.properties.code))) {
    if (codes[code]) await expect(page.getByTestId("legend")).toContainText(codes[code].label);
  }
  if (view.n_unknown_class > 0) await expect(page.getByTestId("floodmap-unknown-class")).toBeVisible();
}

async function layersOf(request: Parameters<typeof api>[0]) {
  const layers = await api<Meta[]>(request, "/api/board/layers");
  const palettes = await api<Palettes>(request, "/api/board/palettes");
  return { layers: layers.filter((l) => l.layer_kind === "floodmap"), palettes };
}

test("floodmap river: zoom note, then the real polygons of 여의도 for each return period", async ({ page, request }) => {
  const { layers, palettes } = await layersOf(request);
  const meta = layers.find((l) => l.peril === "river_flood")!;
  expect(meta, "river flood-map layer").toBeTruthy();
  const views: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/api/board/floodmap?")) views.push(r.url());
  });

  await openBoard(page, meta.layer);
  await expect(page.getByTestId("floodmap-zoom-note")).toContainText(`확대 ${meta.min_zoom} 이상`);
  await expect(page.getByTestId("floodmap-licence")).toContainText("저장하지 않음");
  expect(views).toEqual([]);

  const first = page.waitForResponse((r) => isView(r) && r.url().includes(`rp=${meta.periods_kept[0]}`));
  await zoomToward(page, PLACE.lat, PLACE.lon, meta.min_zoom!);
  let resp = await first;
  expect(resp.status()).toBe(200);
  expect(resp.headers()["cache-control"]).toBe("no-store");
  let view = (await resp.json()) as View;
  expect(view.features.length, "polygons around 여의도").toBeGreaterThan(0);
  console.log(`river rp=${meta.periods_kept[0]}: ${view.features.length} polygons, ${view.files_read.length} files, ${view.no_map.length} no-map lines`);
  await page.waitForLoadState("networkidle");
  await expectShown(page, view, palettes);
  // polygons are drawn without an outline
  await expect(page.locator(".leaflet-overlay-pane path").first()).toHaveAttribute("stroke", "none");

  for (const rp of meta.periods_kept.slice(1)) {
    const next = page.waitForResponse((r) => isView(r) && r.url().includes(`rp=${rp}`));
    await page.getByRole("button", { name: `${rp}년`, exact: true }).click();
    resp = await next;
    expect(resp.status()).toBe(200);
    view = (await resp.json()) as View;
    console.log(`river rp=${rp}: ${view.features.length} polygons, ${view.files_read.length} files, ${view.no_map.length} no-map lines`);
    await page.waitForLoadState("networkidle");
    await expectShown(page, view, palettes);
  }
  // a flood-map layer never asks for GeoJSON
  expect(views.every((u) => !u.includes("/geojson"))).toBeTruthy();
});

test("floodmap urban: the real answer for the same view is what the screen shows", async ({ page, request }) => {
  const { layers, palettes } = await layersOf(request);
  const meta = layers.find((l) => l.peril === "pluvial_flood")!;
  expect(meta, "urban flood-map layer").toBeTruthy();
  await openBoard(page, meta.layer);
  const first = page.waitForResponse(isView);
  await zoomToward(page, PLACE.lat, PLACE.lon, meta.min_zoom!);
  const resp = await first;
  expect(resp.status()).toBe(200);
  const view = (await resp.json()) as View;
  console.log(`urban: ${view.features.length} polygons, ${view.files_read.length} files, ${view.no_map.length} no-map lines`);
  // either polygons or a stated reason: never an empty answer that says nothing
  expect(view.features.length + view.no_map.length + view.unreadable.length).toBeGreaterThan(0);
  await page.waitForLoadState("networkidle");
  await expectShown(page, view, palettes);
});

test("floodmap: after two quick pans the screen shows the last view's answer", async ({ page, request }) => {
  const { layers, palettes } = await layersOf(request);
  const meta = layers.find((l) => l.peril === "river_flood")!;
  const answers = new Map<string, View>();
  const asked: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/api/board/floodmap?")) asked.push(r.url());
  });
  page.on("response", async (r) => {
    if (isView(r) && r.status() === 200) answers.set(r.url(), (await r.json().catch(() => null)) as View);
  });
  await openBoard(page, meta.layer);
  await zoomToward(page, PLACE.lat, PLACE.lon, meta.min_zoom!);
  await expect.poll(() => asked.length).toBeGreaterThan(0);

  const box = (await page.locator(".leaflet-container").boundingBox())!;
  const cx = box.x + box.width / 2;
  const cy = box.y + box.height / 2;
  for (const [dx, dy] of [[160, 0], [0, 120]]) {
    await page.mouse.move(cx, cy);
    await page.mouse.down();
    await page.mouse.move(cx + dx, cy + dy, { steps: 4 });
    await page.mouse.up();
  }
  await page.waitForLoadState("networkidle");
  const last = asked.at(-1)!;
  await expect.poll(() => answers.has(last)).toBeTruthy();
  await expectShown(page, answers.get(last)!, palettes);
});

test("floodmap: a view wider than the served limit shows the backend's refusal", async ({ page, request }) => {
  const { layers } = await layersOf(request);
  const meta = layers.find((l) => l.peril === "river_flood")!;
  // at the minimum zoom one pixel is 360 / (256 * 2^z) degrees: make the map wider than max_span_deg
  const degPerPx = 360 / (256 * 2 ** meta.min_zoom!);
  const width = Math.ceil(meta.max_span_deg! / degPerPx) + 900;
  await page.setViewportSize({ width, height: 900 });
  await openBoard(page, meta.layer);
  const first = page.waitForResponse(isView);
  await zoomToward(page, PLACE.lat, PLACE.lon, meta.min_zoom!);
  const resp = await first;
  expect(resp.status()).toBe(413);
  const detail = ((await resp.json()) as { detail: string }).detail;
  await expect(page.getByTestId("floodmap-refused")).toHaveText(detail);
  await expect(page.getByRole("alert")).toHaveCount(0);
});
