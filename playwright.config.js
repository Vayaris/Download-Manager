const { defineConfig } = require("@playwright/test");

module.exports = defineConfig({
  testDir: "./tests/e2e",
  timeout: 20_000,
  retries: process.env.CI ? 1 : 0,
  use: {
    serviceWorkers: "block",
    ...(process.env.DM_TEST_EDGE === "1" ? { channel: "msedge" } : {}),
    baseURL: "http://127.0.0.1:4173",
    screenshot: "only-on-failure",
  },
  webServer: {
    command: "python -m http.server 4173 --bind 127.0.0.1 --directory frontend",
    url: "http://127.0.0.1:4173/index.html",
    reuseExistingServer: !process.env.CI,
  },
});
