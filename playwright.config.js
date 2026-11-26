import { defineConfig } from '@playwright/test';

// E2E против работающего docker-стека.
// Если сервер на baseURL не поднят — Playwright сам запускает `docker compose up -d --wait`.
// E2E_BASE_URL позволяет указать другой окружение (staging и т.п.).
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  expect: { timeout: 10_000 },
  retries: 0,
  reporter: 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://localhost:8000',
    headless: true,
  },
  webServer: process.env.E2E_NO_WEBSERVER
    ? undefined
    : {
        command: 'docker compose up -d --wait',
        url: `${process.env.E2E_BASE_URL || 'http://localhost:8000'}/api/health/`,
        reuseExistingServer: true,
        timeout: 180_000,
      },
});
