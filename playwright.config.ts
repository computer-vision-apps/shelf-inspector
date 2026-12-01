import { defineConfig } from "@playwright/test";

const port = process.env.SHELF_BROWSER_PORT ?? "8130";
if (!/^\d{4,5}$/.test(port)) throw new Error("Invalid shelf browser-test port");
const baseURL = "http://127.0.0.1:" + port;

// Locally this drives the installed Microsoft Edge; in CI (Ubuntu) it uses Playwright's Chromium.
// The service serves the built web app from ./dist, so run `npm run build` first.
export default defineConfig({
  testDir: "./tests/browser",
  workers: 1,
  timeout: 90_000,
  reporter: [["list"]],
  use: { baseURL, channel: process.env.CI ? undefined : "msedge", trace: "retain-on-failure" },
  webServer: {
    command: `node tools/run-python.mjs -m tools.serve_test --port ${port}`,
    // The one-pass detector profile keeps the real-photo journey short; models are optional (CI has none).
    env: { SHELF_DETECTOR_PROFILE: "fast", SHELF_DETECTOR_THREADS: "8" },
    url: baseURL + "/health/live",
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
