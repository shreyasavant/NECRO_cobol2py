import { defineConfig } from '@playwright/test'

// Two modes:
//  * NECRO_E2E_URL set (CI container smoke test, or a deployed URL): test that server directly, bundled Chromium.
//  * unset: local lab against the Vite dev server (backend on :8000), using the system Chrome.
const external = process.env.NECRO_E2E_URL
export default defineConfig({
  testDir: './e2e',
  timeout: 300_000,
  use: external
    ? { baseURL: external, headless: true, ...(process.env.CI ? {} : { channel: 'chrome' }) }
    : { baseURL: 'http://127.0.0.1:5173', channel: 'chrome', headless: true },
  ...(external ? {} : { webServer: { command: 'npm run dev -- --host 127.0.0.1', url: 'http://127.0.0.1:5173', reuseExistingServer: true } }),
})
