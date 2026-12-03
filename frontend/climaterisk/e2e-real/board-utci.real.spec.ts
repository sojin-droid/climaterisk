// UTCI station points (rank-1 heat layer) on the real ASOS-based board layer: the station list,
// every key's value and every no-value reason are compared with the backend's own GeoJSON.
import { expect, test } from "@playwright/test";
import { api, openBoard, type Meta } from "./real";

type Station = {
  id: number;
  name: string;
  value: number | null;
  n_valid_years: number | null;
  reason: string | null;
  values: Record<string, number | null>;
};
type Points = { features: { properties: Station }[] };

const fmtDays = (v: number | null | undefined, scale: string) =>
  v === null || v === undefined || Number.isNaN(v)
    ? "값 없음"
    : scale === "difference"
      ? `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(1)}일`
      : `${v.toFixed(1)} 일/년`;

test("UTCI: real stations, each key's value and the no-value reason as served", async ({ page, request }) => {
  const layers = await api<Meta[]>(request, "/api/board/layers");
  const meta = layers.find((l) => l.layer_kind === "points" && l.peril === "heatwave")!;
  expect(meta, "a built UTCI station layer").toBeTruthy();
  const keys = meta.keys!;
  const fc = await api<Points>(request, `/api/board/layers/${meta.layer}/geojson?key=${meta.default_key}`);
  const stations = fc.features.map((f) => f.properties);
  const withValue = stations.find((s) => s.value !== null)!;
  const noValue = stations.find((s) => s.value === null && s.reason)!;
  expect(withValue, "a station with a value").toBeTruthy();
  expect(noValue, "a station without a value and a reason").toBeTruthy();

  const lookups: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/lookup")) lookups.push(r.url());
  });
  await openBoard(page, meta.layer);
  await expect(page.getByTestId("badge-resolution")).toContainText("관측소 지점");
  await expect(page.getByTestId("legend-caveat")).toContainText(meta.risk_caveat!.slice(0, 40));

  const list = page.getByTestId("station-list");
  await expect(list.locator("summary")).toHaveText(`관측소 ${stations.length}개`);
  await list.locator("summary").click();

  const panel = page.getByTestId("station-panel");
  await page.getByRole("button", { name: `${withValue.name} (${withValue.id})`, exact: true }).click();
  await expect(panel).toContainText(withValue.name);
  await expect(panel).toContainText(`사용 연수 ${withValue.n_valid_years}년`);
  for (const k of keys) {
    await expect(panel.locator("tr", { hasText: k.label })).toContainText(fmtDays(withValue.values[k.key], k.scale));
  }

  // switching the map key keeps the list open and the panel on the station
  const other = keys.find((k) => k.key !== meta.default_key)!;
  await page.getByRole("button", { name: other.label, exact: true }).click();
  await expect(page.getByTestId("active-key-note")).toContainText(other.label);
  await expect(list).toHaveAttribute("open", "");

  await page.getByRole("button", { name: `${noValue.name} (${noValue.id})`, exact: true }).click();
  await expect(panel).toContainText(noValue.name);
  await expect(page.getByTestId("station-reason")).toContainText(noValue.reason!);
  await expect(page.getByTestId("risk-caveat")).toContainText(meta.risk_caveat!.slice(0, 40));

  // a click on the map away from the stations asks for no value
  await page.locator(".leaflet-container").click({ position: { x: 30, y: 30 } });
  await page.waitForLoadState("networkidle");
  expect(lookups).toEqual([]);
});
