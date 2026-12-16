import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

const configDir = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  test: {
    environment: "jsdom",
    globals: true,
    include: [
      "tests/components/**/*.{test,spec}.{ts,tsx}",
      "tests/unit/**/*.{test,spec}.{ts,tsx}",
    ],
    exclude: ["tests/e2e/**", "tests/fixtures/**", "node_modules/**"],
    setupFiles: ["./tests/setup.ts"],
    server: {
      deps: {
        // Odyssey's ESM build does directory imports of @mui/material/*
        // (e.g. "@mui/material/Accordion"), which Node's native ESM loader
        // rejects. Inlining lets Vite resolve them.
        inline: [/@okta\/odyssey-react-mui/],
      },
    },
  },
  // Next compiles JSX with the automatic runtime (tsconfig "jsx": "preserve"), so
  // components do not import React. Match that here so their JSX runs under Vitest.
  esbuild: {
    jsx: "automatic",
  },
  resolve: {
    alias: {
      "@": path.resolve(configDir, "./src"),
    },
  },
});
