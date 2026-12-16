import { defineConfig } from '@playwright/test';
import base from './playwright.config';

export default defineConfig(base, {
  testDir: './local-tests',
  use: { baseURL: 'http://localhost:3001' },
});
