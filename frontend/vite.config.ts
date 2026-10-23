import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { configDefaults, defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const apiTarget = env.API_PROXY_TARGET || "http://127.0.0.1:8000";

  return {
    plugins: [react(), tailwindcss()],
    server: {
      port: 5173,
      strictPort: true,
      // In development the browser calls /api on this server, and Vite
      // forwards it to FastAPI. This avoids CORS issues locally.
      proxy: {
        "/api": { target: apiTarget, changeOrigin: true },
      },
    },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      // Playwright end-to-end specs run with `npm run e2e`, not Vitest.
      exclude: [...configDefaults.exclude, "e2e/**"],
      restoreMocks: true,
      // Generous: the first render in a file can be slow on a busy machine.
      testTimeout: 20_000,
      unstubGlobals: true,
      unstubEnvs: true,
    },
  };
});
