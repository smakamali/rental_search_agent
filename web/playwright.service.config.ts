import { defineConfig, devices } from "@playwright/test";

/**
 * The screens with the real service behind them, on made-up homes. It has its own ports, database
 * and build folder, so it can run beside the dev server and the sample tests. Needs Postgres
 * (deploy/compose.yaml) and the Python environment. PYTHON names it when it is not `python`.
 */
const WEB = 3102;
const API = 8101;
const origin = `http://localhost:${WEB}`;
const database = process.env.E2E_DATABASE_URL ?? "postgresql+psycopg://homes:homes@localhost:5433/homes_e2e_test";
process.env.E2E_DATABASE_URL = database; // for fixtures.ts
const python = process.env.PYTHON ?? "python";

export default defineConfig({
  testDir: "e2e-service",
  outputDir: "test-results/service",
  fullyParallel: true,
  workers: process.env.CI ? 4 : 8, // they mostly wait
  reporter: "list",
  use: { baseURL: origin, channel: "chrome" },
  projects: [
    { name: "laptop", use: { viewport: { width: 1440, height: 900 } } },
    { name: "phone", use: { ...devices["Pixel 7"], channel: "chrome" } },
  ],
  webServer: [
    {
      command: `"${python}" scripts/dev_service.py --samples --fresh --delay 1.5 --port ${API}`,
      cwd: "..",
      url: `http://127.0.0.1:${API}/api/health`,
      timeout: 60_000,
      env: { DATABASE_URL: database, PUBLIC_ORIGIN: origin, WORKER_THREADS: "8", LOG_LEVEL: "WARNING" },
    },
    {
      command: `npm run build && npx next start -p ${WEB}`,
      url: origin,
      timeout: 120_000,
      env: {
        NEXT_PUBLIC_DATA: "service",
        NEXT_PUBLIC_GOOGLE_MAPS_KEY: "",
        NEXT_TELEMETRY_DISABLED: "1",
        NEXT_DIST_DIR: ".next-service",
        API_ORIGIN: `http://127.0.0.1:${API}`,
      },
    },
  ],
});
