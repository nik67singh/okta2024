import tailwindcssAnimate from "tailwindcss-animate";

/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ["class"],
  content: [
    "./index.html",
    "./src/**/*.{ts,tsx,js,jsx}",
    "./agent/**/*.{ts,tsx,js,jsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        heading: [
          "'Inter'",
          "'-apple-system'",
          "'BlinkMacSystemFont'",
          "'Segoe UI'",
          "sans-serif",
        ],
        body: [
          "'Inter'",
          "'-apple-system'",
          "'BlinkMacSystemFont'",
          "'Segoe UI'",
          "sans-serif",
        ],
        mono: ["'Roboto Mono'", "'SFMono-Regular'", "Consolas", "monospace"],
      },
      borderRadius: {
        tight: "4px" /* Odyssey border.radius.tight */,
        main: "6px" /* Odyssey border.radius.main */,
        outer: "12px" /* Odyssey border.radius.outer */,
        round: "1.5em" /* Odyssey border.radius.round */,
        lg: "var(--radius)",
        md: "calc(var(--radius) - 2px)",
        sm: "calc(var(--radius) - 4px)",
      },
      boxShadow: {
        "ods-sm": "var(--ods-shadow-sm)",
        "ods-md": "var(--ods-shadow-md)",
      },
      components: {
        ".scrollbar-pretty":
          "overflow-y-scroll [&::-webkit-scrollbar]:w-1.5 [&::-webkit-scrollbar-thumb]:rounded-full [&::-webkit-scrollbar-thumb]:bg-gray-300 [&::-webkit-scrollbar-track]:bg-transparent",
      },
      colors: {
        background: "var(--background)",
        foreground: "var(--foreground)",
        card: {
          DEFAULT: "var(--card)",
          foreground: "var(--card-foreground)",
        },
        popover: {
          DEFAULT: "var(--popover)",
          foreground: "var(--popover-foreground)",
        },
        primary: {
          DEFAULT: "var(--primary)",
          foreground: "var(--primary-foreground)",
        },
        secondary: {
          DEFAULT: "var(--secondary)",
          foreground: "var(--secondary-foreground)",
        },
        muted: {
          DEFAULT: "var(--muted)",
          foreground: "var(--muted-foreground)",
        },
        accent: {
          DEFAULT: "var(--accent)",
          foreground: "var(--accent-foreground)",
        },
        destructive: {
          DEFAULT: "var(--destructive)",
          foreground: "var(--destructive-foreground)",
        },
        border: "var(--border)",
        input: "var(--input)",
        ring: "var(--ring)",
        /* Odyssey semantic colors for direct usage */
        "ods-primary": {
          lighter: "var(--ods-blue-50)",
          light: "var(--ods-blue-300)",
          DEFAULT: "var(--ods-blue-500)",
          dark: "var(--ods-blue-700)",
          darker: "var(--ods-blue-900)",
        },
        "ods-danger": {
          lighter: "var(--ods-red-50)",
          DEFAULT: "var(--ods-red-500)",
          dark: "var(--ods-red-700)",
        },
        "ods-success": {
          lighter: "var(--ods-green-50)",
          DEFAULT: "var(--ods-green-500)",
          dark: "var(--ods-green-700)",
        },
        "ods-warning": {
          lighter: "var(--ods-yellow-50)",
          DEFAULT: "var(--ods-yellow-500)",
        },
        chart: {
          1: "var(--chart-1)",
          2: "var(--chart-2)",
          3: "var(--chart-3)",
          4: "var(--chart-4)",
          5: "var(--chart-5)",
        },
      },
    },
  },
  plugins: [tailwindcssAnimate],
};
