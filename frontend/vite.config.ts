// Сборка консоли (Tailwind — стили компонентов в духе shadcn/ui) и настройки модульных тестов (vitest).
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Алиас @/ — его ждёт shadcn CLI (components.json); старые относительные импорты тоже работают.
  resolve: {
    alias: { "@": "/src" },
  },
  build: {
    // Консоль — внутренний инструмент: один файл ~150 КБ в gzip допустим.
    chunkSizeWarningLimit: 800,
  },
  server: {
    port: 5173,
    // В режиме разработки запросы к API идут на локальный alert-hub-api из Docker Compose.
    proxy: {
      "/api": "http://localhost:8000",
      "/health": "http://localhost:8000",
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test-setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
