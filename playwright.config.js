import { defineConfig, devices } from '@playwright/test';

const origin = 'http://127.0.0.1:4173';
export default defineConfig({
  testDir: 'tests/e2e',
  use: { baseURL: origin, screenshot: 'only-on-failure' },
  webServer: {
    command: 'python3 -m http.server 4173 --bind 127.0.0.1 --directory site',
    url: origin,
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] } },
    { name: 'mobile', use: { ...devices['Pixel 7'] } },
  ],
});
