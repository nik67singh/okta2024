import path from 'node:path';
import { config as loadDotenv } from 'dotenv';
import { defineConfig, devices } from '@playwright/test';

loadDotenv({ path: path.resolve(__dirname, '../config/.env'), quiet: true });

const reportDir = path.resolve(__dirname, '../reports');

export default defineConfig({
  testDir: './tests',
  timeout: 60_000,
  expect: { timeout: 15_000 },
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  globalSetup: require.resolve('./src/auth'),
  reporter: [
    ['list'],
    ['html', { outputFolder: path.join(reportDir, 'studio-playwright-html'), open: 'never' }],
    ['junit', { outputFile: path.join(reportDir, 'junit_studio_typescript.xml') }],
  ],
  use: {
    baseURL: process.env.STUDIO_BASE_URL || 'https://studio.one.dev.atko.ai',
    storageState: path.join(reportDir, 'studio-auth-state.json'),
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  outputDir: path.join(reportDir, 'studio-playwright-results'),
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
