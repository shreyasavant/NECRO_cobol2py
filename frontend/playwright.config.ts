import { defineConfig } from '@playwright/test'

// Uses the system Chrome so no browser download is required.
// Expects the backend on :8000; the Vite dev server is started automatically.
export default defineConfig({
  testDir: './e2e',
  timeout: 180_000,
  use: { baseURL: 'http://127.0.0.1:5173', channel: 'chrome', headless: true },
  webServer: { command: 'npm run dev -- --host 127.0.0.1', url: 'http://127.0.0.1:5173', reuseExistingServer: true },
})
