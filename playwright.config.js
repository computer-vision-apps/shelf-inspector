import { defineConfig } from "@playwright/test";

const port = process.env.SHELF_BROWSER_PORT ?? "8130";
if (!/^\d{4,5}$/.test(port)) throw new Error("Invalid shelf browser-test port");
const baseURL = "http://127.0.0.1:" + port;
export default defineConfig({
  testDir: "./tests/browser",
  workers: 1,
  use: { baseURL, channel: "msedge", trace: "retain-on-failure" },
  webServer: {
    command: ".venv\\Scripts\\python.exe -m tools.serve_test --port " + port,
    url: baseURL + "/health/live",
    reuseExistingServer: false
  }
});
