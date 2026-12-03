// KHOA coastal grid (rank-1 coastal flood) on the real 90 m grid: the overlay image is the real
// PNG of each key, and a click on a flooded cell, a dry cell, the sea and a cell without a
// GLO-30 tile shows exactly the backend's answer for that cell. The cells are found by asking
// the backend, not chosen from memory.
import { expect, test, type APIRequestContext } from "@playwright/test";
import { api, apiAny, openBoard, pixelOffset, zoomToward, type Meta } from "./real";

type Hit = { lon: number; lat: number; state: "land" | "sea" | "no_data"; res_deg: number; values: Record<string, number | null> };
type Kind = "flooded" | "dry" | "sea" | "no_data";

const fmtDepth = (v: number | null | undefined) =>
  v === null || v === undefined || Number.isNaN(v) ? "값 없음" : v === 0 ? "0 m (침수 없음)" : v < 0.01 ? "< 0.01 m" : `${v.toFixed(2)} m`;

const kindOf = (h: Hit, key: string): Kind =>
  h.state !== "land" ? h.state : (h.values[key] ?? 0) > 0 ? "flooded" : "dry";

/**
 * True when the cells around (lat, lon), two cells out in every direction, are all `kind`: a
 * click a few pixels off then still lands on a cell of that kind.
 */
async function uniform(request: APIRequestContext, layer: string, key: string, lat: number, lon: number, kind: Kind) {
  const d = 2 / 1200;
  for (const dy of [-d, 0, d]) {
    for (const dx of [-d, 0, d]) {
      const r = await apiAny(request, `/api/board/layers/${layer}/lookup?lon=${(lon + dx).toFixed(5)}&lat=${(lat + dy).toFixed(5)}`);
      if (r.status !== 200 || kindOf(r.body as Hit, key) !== kind) return false;
    }
  }
  return true;
}

/** Scan a lat/lon box through the lookup endpoint until every wanted kind has a cell. */
async function findCells(request: APIRequestContext, layer: string, key: string, box: [number, number, number, number], want: Kind[]) {
  const found = new Map<Kind, { lat: number; lon: number }>();
  const [lat0, lat1, lon0, lon1] = box;
  for (let lat = lat0; lat <= lat1 + 1e-9; lat += 0.01) {
    for (let lon = lon0; lon <= lon1 + 1e-9; lon += 0.01) {
      const r = await apiAny(request, `/api/board/layers/${layer}/lookup?lon=${lon.toFixed(4)}&lat=${lat.toFixed(4)}`);
      if (r.status !== 200) continue;
      const k = kindOf(r.body as Hit, key);
      if (want.includes(k) && !found.has(k) && (await uniform(request, layer, key, lat, lon, k))) {
        found.set(k, { lat: Number(lat.toFixed(4)), lon: Number(lon.toFixed(4)) });
      }
      if (want.every((w) => found.has(w))) return found;
    }
  }
  return found;
}

test("coastal: real PNG per key, and the panel shows the backend's answer for real cells", async ({ page, request }) => {
  const layers = await api<Meta[]>(request, "/api/board/layers");
  const meta = layers.find((l) => l.layer_kind === "grid" && l.peril === "coastal_flood")!;
  expect(meta, "a built coastal grid layer").toBeTruthy();
  const keys = meta.keys!;
  const key0 = meta.default_key!;

  // search boxes: the 새만금 / 군산 coast (flooded, dry, sea) and 울릉도 (no GLO-30 tile)
  const west = await findCells(request, meta.layer, key0, [35.7, 36.0, 126.4, 126.8], ["flooded", "dry", "sea"]);
  const east = await findCells(request, meta.layer, key0, [37.45, 37.55, 130.78, 130.95], ["no_data"]);
  const cells = new Map([...west, ...east]);
  expect([...cells.keys()].sort()).toEqual(["dry", "flooded", "no_data", "sea"]);

  const geojson: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/geojson")) geojson.push(r.url());
  });

  // the overlay is the real image of each key
  await openBoard(page, meta.layer);
  const img = page.locator("img.board-grid-image");
  for (const k of [key0, ...keys.map((x) => x.key).filter((x) => x !== key0)]) {
    if (k !== key0) await page.getByRole("button", { name: keys.find((x) => x.key === k)!.label, exact: true }).click();
    await expect(img).toHaveAttribute("src", new RegExp(`/image\\?key=${k.replace(".", "\\.")}$`));
    await expect.poll(() => img.evaluate((e) => (e as HTMLImageElement).complete && (e as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
  }
  await expect(page.getByTestId("badge-resolution")).toContainText("3″");

  for (const [kind, c] of cells) {
    await openBoard(page, meta.layer);
    // A double click zooms around the pointer but rounds the pixel origin at every level, so the
    // target drifts a few dozen pixels by zoom 13: click, read where the backend says the click
    // landed, and step the pointer by the remaining offset until the cell is the target's kind.
    const at = await zoomToward(page, c.lat, c.lon, 13);
    let hit: Hit | null = null;
    for (let attempt = 0; attempt < 4; attempt++) {
      const answer = page.waitForResponse((r) => r.url().includes("/lookup?"));
      await page.mouse.click(at.x, at.y);
      const resp = await answer;
      expect(resp.status()).toBe(200);
      const u = new URL(resp.url());
      hit = (await resp.json()) as Hit;
      if (kindOf(hit, key0) === kind) break;
      const step = pixelOffset(Number(u.searchParams.get("lat")), Number(u.searchParams.get("lon")), c.lat, c.lon, 13);
      at.x += step.dx;
      at.y += step.dy;
    }
    expect(kindOf(hit!, key0), `clicked cell near ${c.lat},${c.lon}`).toBe(kind);
    const panel = page.getByTestId("grid-panel");
    await expect(panel).toContainText(`${hit!.lat.toFixed(4)}°N ${hit!.lon.toFixed(4)}°E`);
    if (hit!.state === "sea") await expect(panel).toContainText("바다");
    else if (hit!.state === "no_data") await expect(panel).toContainText("값 없음 (지형 타일 없음)");
    else for (const k of keys) await expect(panel.locator("tr", { hasText: k.label })).toContainText(fmtDepth(hit!.values[k.key]));
  }

  // a grid layer never asks for GeoJSON
  expect(geojson).toEqual([]);
});
