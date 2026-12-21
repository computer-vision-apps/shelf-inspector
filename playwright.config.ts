import { defineConfig } from "@playwright/test";

const port = process.env.SHELF_BROWSER_PORT ?? "8130";
if (!/^\d{4,5}$/.test(port)) throw new Error("Invalid shelf browser-test port");
const baseURL = "http://127.0.0.1:" + port;
const screenshots = process.env.SHELF_SCREENSHOTS === "1";
const models = screenshots || process.env.SHELF_TEST_MODELS === "1";

// Use Edge on Windows and Playwright's full Chromium in headless mode in CI.
// The service serves the built web app from ./dist, so run `npm run build` first.
export default defineConfig({
  testDir: "./tests/browser",
  testMatch: screenshots ? "**/screenshots.spec.ts" : models ? "**/models.spec.ts"
    : ["**/journey.spec.ts", "**/recovery.spec.ts"],
  workers: 1,
  timeout: 90_000,
  reporter: [["list"]],
  use: { baseURL, channel: process.env.CI ? "chromium" : "msedge", trace: "retain-on-failure" },
  webServer: {
    command: `node tools/run-python.mjs -m tools.serve_test --port ${port}${models ? " --with-models" : ""}`,
    // One-pass detection keeps the real-photo journeys short.
    env: { SHELF_DETECTOR_PROFILE: "fast", SHELF_DETECTOR_THREADS: "8" },
    url: baseURL + "/health/live",
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
