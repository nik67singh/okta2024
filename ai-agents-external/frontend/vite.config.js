import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

// https://vite.dev/config/
export default defineConfig({
	plugins: [react()],
	server: {
		port: 3000,
	},
	build: {
		lib: {
			entry: "./src/widget-entry.tsx",
			name: "ChatWidget",
			fileName: "chat-widget",
			formats: ["iife"],
		},
	},
	define: {
		"process.env": {},
	},
	resolve: {
		alias: {
			"@": path.resolve(__dirname, "./src"),
		}
	}
});
