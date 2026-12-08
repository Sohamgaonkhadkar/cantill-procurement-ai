import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  testMatch: ["portfolio.spec.ts", "expanded-portfolio.spec.ts"],
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 20_000 },
  outputDir: "../.private/playwright-portfolio",
  use: {
    baseURL: process.env.CORVO_PORTFOLIO_E2E_URL ?? "http://127.0.0.1:3000",
    reducedMotion: "reduce",
    launchOptions: {
      executablePath: process.env.CORVO_BROWSER_EXECUTABLE,
      args: ["--enable-unsafe-swiftshader"],
    },
  },
});
