import { defineConfig, devices } from '@playwright/test'

/**
 * Browser end-to-end tests for AIRA.  Run:  npm run test:e2e
 * Builds the frontend, starts an isolated backend (e2e/server.sh) and drives Chromium through real journeys.
 */
const PORT = Number(process.env.E2E_PORT ?? 8765)

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1, // one shared server and database: journeys run in order
  retries: 0,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'e2e/.report' }]],
  outputDir: 'e2e/.results',
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    ...devices['Desktop Chrome'],
  },
  webServer: {
    command: `npm run build && E2E_PORT=${PORT} zsh e2e/server.sh`,
    url: `http://127.0.0.1:${PORT}/api/health`,
    timeout: 180_000,
    reuseExistingServer: false,
  },
})
