import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig, devices } from "@playwright/test";

const LOCAL_URL = "http://127.0.0.1:8100";

// BASE_URL points at an app that is already running (Docker). Without it, start the backend here.
const externalUrl = process.env.BASE_URL;

function localServer() {
  return {
    // `exec` makes uvicorn receive the shutdown signal itself.
    command:
      "exec uv run uvicorn app.main:app --host 127.0.0.1 --port 8100 --timeout-graceful-shutdown 2",
    cwd: "../backend",
    url: `${LOCAL_URL}/api/health`,
    reuseExistingServer: false,
    gracefulShutdown: { signal: "SIGTERM" as const, timeout: 5_000 },
    env: {
      LLM_MOCK: "true",
      MASSIVE_API_KEY: "",
      FINALLY_DB_PATH: join(mkdtempSync(join(tmpdir(), "finally-e2e-")), "finally.db"),
    },
  };
}

export default defineConfig({
  testDir: "./specs",
  // The specs share one server and database, so they run one at a time, in file name order.
  workers: 1,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  // A retry would not get a fresh database, and would hide flakiness.
  retries: 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: externalUrl ?? LOCAL_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1600, height: 1000 } },
    },
  ],
  webServer: externalUrl ? undefined : localServer(),
});
