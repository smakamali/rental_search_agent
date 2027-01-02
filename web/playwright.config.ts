import { defineConfig, devices } from "@playwright/test";

const PORT = 3101;
const phone = { ...devices["Pixel 7"], channel: "chrome" };

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  workers: 4,
  reporter: "list",
  use: { baseURL: `http://localhost:${PORT}`, channel: "chrome" },
  projects: [
    { name: "laptop", testIgnore: "speed.spec.ts", use: { viewport: { width: 1440, height: 900 } } },
    { name: "phone", testIgnore: "speed.spec.ts", use: phone },
    // Alone and last, so that other tests do not slow what it measures. To run only this: --project=speed --no-deps
    { name: "speed", testMatch: "speed.spec.ts", use: phone, fullyParallel: false, dependencies: ["laptop", "phone"] },
  ],
  webServer: {
    command: `npm run build && npx next start -p ${PORT}`,
    url: `http://localhost:${PORT}/search`,
    timeout: 120_000,
    // Blank wins over .env.local, so tests never call Google.
    env: { NEXT_PUBLIC_DATA: "sample", NEXT_PUBLIC_GOOGLE_MAPS_KEY: "", NEXT_TELEMETRY_DISABLED: "1" },
  },
});
