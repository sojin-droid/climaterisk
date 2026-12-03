// Helpers for the real-data board checks (playwright.real.config.ts). Expected values always
// come from the running backend (BACKEND), never from a constant in a test.
import { expect, type APIRequestContext, type Page } from "@playwright/test";

export const BACKEND = "http://127.0.0.1:8198";

export async function api<T>(request: APIRequestContext, path: string): Promise<T> {
  const resp = await request.get(`${BACKEND}${path}`);
  expect(resp.ok(), `${path} -> ${resp.status()}`).toBeTruthy();
  return (await resp.json()) as T;
}

/** Status and body of a backend answer that may be an error (lookup outside, 413, …). */
export async function apiAny(request: APIRequestContext, path: string): Promise<{ status: number; body: any }> {
  const resp = await request.get(`${BACKEND}${path}`);
  return { status: resp.status(), body: await resp.json().catch(() => null) };
}

export type Meta = {
  layer: string;
  label: string;
  peril: string;
  layer_kind?: string;
  key_kind?: string;
  default_key?: string;
  keys?: { key: string; label: string; scale: string; quantity: string }[];
  periods_kept: number[];
  min_zoom?: number;
  max_span_deg?: number;
  risk_caveat?: string;
  method_role?: string | null;
  role_label?: string;
};

/** Open the board on `layer` and wait until its legend is drawn. */
export async function openBoard(page: Page, layer: string): Promise<void> {
  await page.goto("/?view=board");
  const select = page.getByLabel("재해 층 · Layer");
  await expect(select).toBeVisible();
  if ((await select.inputValue()) !== layer) await select.selectOption(layer);
  await expect(select).toHaveValue(layer);
  await expect(page.getByTestId("legend-title")).toBeVisible();
}

// The board map opens at this centre (BoardView.tsx MapContainer center); the zoom is read
// from the map itself (data-zoom).
const START: [number, number] = [36.2, 127.9];
const mx = (lon: number) => (lon + 180) / 360;
const my = (lat: number) => {
  const s = Math.sin((lat * Math.PI) / 180);
  return 0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI);
};

/**
 * Double-click toward (lat, lon) until the map reaches `zoom`. Leaflet zooms a double click
 * around the clicked point, so the point stays under the same pixel; that pixel is returned
 * (page coordinates) for a later click on exactly this place.
 */
export async function zoomToward(page: Page, lat: number, lon: number, zoom: number): Promise<{ x: number; y: number }> {
  const container = page.locator(".leaflet-container");
  await expect(container).toHaveAttribute("data-zoom", /^\d+$/);
  const z0 = Number(await container.getAttribute("data-zoom"));
  const box = (await container.boundingBox())!;
  const scale = 256 * 2 ** z0;
  const x = box.x + box.width / 2 + (mx(lon) - mx(START[1])) * scale;
  const y = box.y + box.height / 2 + (my(lat) - my(START[0])) * scale;
  expect(x > box.x && x < box.x + box.width && y > box.y && y < box.y + box.height, "target inside the map").toBeTruthy();
  for (let z = z0 + 1; z <= zoom; z++) {
    await page.mouse.dblclick(x, y);
    await expect(container).toHaveAttribute("data-zoom", String(z));
  }
  return { x, y };
}

/** Screen offset (px) from the point (lat0, lon0) to (lat1, lon1) at `zoom` (Web Mercator). */
export function pixelOffset(lat0: number, lon0: number, lat1: number, lon1: number, zoom: number): { dx: number; dy: number } {
  const scale = 256 * 2 ** zoom;
  return { dx: (mx(lon1) - mx(lon0)) * scale, dy: (my(lat1) - my(lat0)) * scale };
}
