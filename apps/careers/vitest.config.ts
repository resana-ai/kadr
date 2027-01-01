import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "src"),
      "server-only": path.resolve(import.meta.dirname, "node_modules/server-only/empty.js"),
    },
  },
  test: {
    environment: "jsdom",
    server: { deps: { inline: ["next-intl"] } },
    globals: true,
    setupFiles: ["./test/setup.ts"],
    env: {
      CAREERS_REVALIDATE_SECRET: "test-revalidate-secret-with-enough-length",
      CAREERS_UPLOAD_ORIGINS: "http://localhost:8080",
    },
    include: ["test/**/*.test.{ts,tsx}"],
    coverage: { provider: "v8", include: ["src/lib/**", "src/components/**"], reporter: ["text", "lcov"] },
  },
});
