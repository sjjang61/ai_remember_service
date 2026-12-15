/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: {
    // 5173 은 다른 프로젝트가 쓰는 경우가 많아 고정 포트 5174 를 쓴다. 이미 쓰이면 다른 포트로 넘어가지 않고 실패한다.
    port: 5174,
    strictPort: true,
    // API 도 다른 프로젝트와 겹치지 않는 고정 포트 8100 (make 의 API_PORT 와 같은 값을 따른다)
    proxy: { "/api": { target: `http://localhost:${process.env.API_PORT ?? 8100}`, changeOrigin: true } },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
