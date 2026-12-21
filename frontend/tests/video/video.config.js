import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: '.', workers: 1, timeout: 600000,
  use: { baseURL: 'http://localhost:5174', browserName: 'chromium', channel: 'chromium', timezoneId: 'Asia/Ho_Chi_Minh', locale: 'vi-VN', actionTimeout: 30000 },
});
