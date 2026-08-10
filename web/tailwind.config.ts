import type { Config } from "tailwindcss";

// Tokens lifted directly from the CRPS mockup so the built app and the
// original design stay in sync.
export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#F6F7F9",
        surface: "#FFFFFF",
        surface2: "#F3F5F8",
        line: "#E6E9EE",
        lineStrong: "#D3D8E0",
        ink: "#14181F",
        ink2: "#495260",
        ink3: "#878E9B",
        accent: "#2751D6",
        accentInk: "#2044BE",
        accentBg: "#EAEFFC",
        good: "#17924A", goodBg: "#E7F6ED",
        warn: "#B0790E", warnBg: "#FAF0D3",
        alert: "#C2560F", alertBg: "#FCEADB",
        bad: "#C81E1E", badBg: "#FBE3E3",
        teal: "#0E7C74", tealBg: "#DCF3F0",
      },
      fontFamily: {
        display: ["Manrope", "sans-serif"],
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "monospace"],
      },
      borderRadius: { card: "14px", ctl: "10px" },
      boxShadow: {
        sm: "0 1px 2px rgba(16,24,40,.05), 0 1px 3px rgba(16,24,40,.04)",
        md: "0 2px 4px rgba(16,24,40,.04), 0 10px 26px rgba(16,24,40,.06)",
      },
    },
  },
  plugins: [],
} satisfies Config;
