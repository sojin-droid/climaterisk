// The layer list groups the real built layers by their method-registry role (1순위 / 검증 /
// 참고) as the backend reports it, and opens on the first rank-1 layer.
import { expect, test } from "@playwright/test";
import { api, type Meta } from "./real";

const HEAD: Record<string, string> = { main: "1순위", check: "검증", reference: "참고" };
const roleOf = (l: Meta) => (l.method_role === "main" || l.method_role === "check" ? l.method_role : "reference");

test("roles: every real layer sits under its backend role, in 1순위 → 검증 → 참고 order", async ({ page, request }) => {
  const layers = await api<Meta[]>(request, "/api/board/layers");
  expect(layers.length).toBeGreaterThan(0);

  await page.goto("/?view=board");
  const select = page.getByLabel("재해 층 · Layer");
  await expect(select.locator("option")).toHaveCount(layers.length);
  const placed = await page.locator("#board-layer optgroup").evaluateAll((gs) =>
    gs.flatMap((g) =>
      [...g.querySelectorAll("option")].map((o) => ({ group: g.getAttribute("label") ?? "", layer: o.value })),
    ),
  );
  const rank = (group: string) => Object.values(HEAD).findIndex((h) => group.startsWith(h));
  for (const p of placed) {
    const l = layers.find((x) => x.layer === p.layer)!;
    expect(l, p.layer).toBeTruthy();
    expect(p.group.startsWith(HEAD[roleOf(l)]), `${p.layer} under "${p.group}"`).toBeTruthy();
  }
  const ranks = placed.map((p) => rank(p.group));
  expect(ranks).toEqual([...ranks].sort((a, b) => a - b));

  const firstMain = layers.find((l) => roleOf(l) === "main");
  if (firstMain) await expect(select).toHaveValue(firstMain.layer);

  for (const role of Object.keys(HEAD)) {
    const l = layers.find((x) => roleOf(x) === role);
    if (!l) continue;
    await select.selectOption(l.layer);
    await expect(page.getByTestId("badge-role")).toContainText(HEAD[role]);
  }
});
