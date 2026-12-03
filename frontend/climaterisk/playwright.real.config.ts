// Board rank-1 layers checked in a real browser against the REAL data on this machine:
// <CLIMATERISK_DATA_ROOT>/derived/board (UTCI stations, KHOA coastal grid) and the licensed
// 홍수위험지도 zips under external/. No page.route, no fixture, no fake worker: every expected
// value is read from the running backend's own answer.
//
// Local only. CI has no data root and must never hold the flood maps (공공누리 제4유형:
// overlay on this machine only), so this config is not part of `npm run test:e2e`.
// Run: npm run test:e2e:real
//
// Nothing a test sees is written to disk: trace, screenshot and video are off (a trace would
// store the flood-map responses), and the only reporter is the console list.
import { defineConfig, devices } from "@playwright/test";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "..", "..");
const BACKEND_PORT = 8198;
const FRONTEND_PORT = 5198;

export default defineConfig({
  testDir: "./e2e-real",
  outputDir: path.join(os.tmpdir(), "climaterisk-e2e-real"),
  timeout: 180_000,
  expect: { timeout: 30_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: "list",
  use: {
    baseURL: `http://127.0.0.1:${FRONTEND_PORT}`,
    trace: "off",
    screenshot: "off",
    video: "off",
    ...devices["Desktop Chrome"],
  },
  webServer: [
    {
      // the real backend: data root from the environment / .env / ~/Data/climaterisk
      command: `uv run --all-extras uvicorn climaterisk.api.main:app --host 127.0.0.1 --port ${BACKEND_PORT}`,
      cwd: REPO,
      url: `http://127.0.0.1:${BACKEND_PORT}/api/health`,
      reuseExistingServer: false,
      timeout: 180_000,
      env: { CLIMATERISK_BACKEND_PORT: String(BACKEND_PORT), PYTHONUTF8: "1" },
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${FRONTEND_PORT} --strictPort`,
      cwd: HERE,
      url: `http://127.0.0.1:${FRONTEND_PORT}`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { CLIMATERISK_BACKEND_PORT: String(BACKEND_PORT) },
    },
  ],
});
