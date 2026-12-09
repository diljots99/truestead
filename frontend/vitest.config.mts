import react from "@vitejs/plugin-react";
import path from "node:path";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": path.resolve(__dirname, "src") } },
  test: {
    environment: "jsdom",
    setupFiles: ["./tests/setup.ts"],
    include: ["tests/unit/**/*.test.{ts,tsx}"],
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      // Generated API types, Next.js route files and server-only BFF code are covered by e2e tests.
      exclude: [
        "src/lib/api/schema.d.ts",
        "src/app/**",
        "src/lib/bff.ts",
        "src/lib/cardsApi.ts",
        "src/lib/accountsApi.ts",
        "src/lib/assetsApi.ts",
        "src/lib/obligationsApi.ts",
        "src/lib/investmentsApi.ts",
        "src/lib/networthApi.tsx",
        "src/lib/forecastApi.ts",
        "src/lib/taxApi.ts",
        "src/lib/insuranceApi.ts",
        "src/lib/creditApi.ts",
        "src/lib/optimizerApi.ts",
        "src/lib/f05-server.tsx",
        "src/proxy.ts",
        // dev-only component gallery; exercised by the Playwright gallery and axe specs
        "src/components/gallery/**",
      ],
      thresholds: { lines: 100, branches: 100, functions: 100, statements: 100 },
    },
  },
});
