import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": path.resolve(import.meta.dirname, "src") },
  },
  test: {
    environment: "jsdom",
    server: { deps: { inline: ["next-intl"] } },
    globals: true,
    setupFiles: ["./test/setup.ts"],
    env: { OIDC_ISSUER: "https://accounts.resana.example/", COOKIE_SECURE: "true" },
    include: ["test/**/*.test.{ts,tsx}"],
    coverage: { provider: "v8", include: ["src/lib/**", "src/components/**"], reporter: ["text", "lcov"] },
  },
});
