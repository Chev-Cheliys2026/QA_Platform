import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        background: "var(--bg-0)",
        surface: "var(--bg-1)",
        field: "var(--field)",
        foreground: "var(--fg)",
        muted: "var(--fg-muted)",
        defect: "var(--defect)",
        proof: "var(--proof)",
        warning: "var(--warn)",
      },
    },
  },
};

export default config;
