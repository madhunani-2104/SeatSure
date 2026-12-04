/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#050814",
          900: "#0A1024",
          800: "#111A3A",
          700: "#1A254F",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      keyframes: {
        "orb-float": {
          "0%, 100%": { transform: "translate3d(0, 0, 0) scale(1)" },
          "33%": { transform: "translate3d(28px, -22px, 0) scale(1.06)" },
          "66%": { transform: "translate3d(-20px, 18px, 0) scale(0.96)" },
        },
        "orb-float-reverse": {
          "0%, 100%": { transform: "translate3d(0, 0, 0) scale(1)" },
          "33%": { transform: "translate3d(-32px, 24px, 0) scale(0.95)" },
          "66%": { transform: "translate3d(24px, -18px, 0) scale(1.05)" },
        },
        "particle-drift": {
          "0%": { transform: "translate3d(0, 0, 0)", opacity: "0.18" },
          "50%": { transform: "translate3d(14px, -28px, 0)", opacity: "0.55" },
          "100%": { transform: "translate3d(0, 0, 0)", opacity: "0.18" },
        },
        "wave-shift": {
          "0%, 100%": { backgroundPosition: "0% 50%" },
          "50%": { backgroundPosition: "100% 50%" },
        },
        "fade-slide-up": {
          "0%": { opacity: "0", transform: "translate3d(0, 14px, 0)" },
          "100%": { opacity: "1", transform: "translate3d(0, 0, 0)" },
        },
        shimmer: {
          "0%": { backgroundPosition: "-200% 0" },
          "100%": { backgroundPosition: "200% 0" },
        },
        "check-pop": {
          "0%": { transform: "scale(0.6)", opacity: "0" },
          "70%": { transform: "scale(1.08)", opacity: "1" },
          "100%": { transform: "scale(1)", opacity: "1" },
        },
        "glow-pulse": {
          "0%, 100%": { boxShadow: "0 0 0 0 rgba(139, 92, 246, 0.35)" },
          "50%": { boxShadow: "0 0 24px 2px rgba(59, 130, 246, 0.35)" },
        },
      },
      animation: {
        "orb-float": "orb-float 16s ease-in-out infinite",
        "orb-float-reverse": "orb-float-reverse 20s ease-in-out infinite",
        "particle-drift": "particle-drift 9s ease-in-out infinite",
        "wave-shift": "wave-shift 12s ease infinite",
        "fade-slide-up": "fade-slide-up 0.42s cubic-bezier(0.16, 1, 0.3, 1) both",
        shimmer: "shimmer 1.8s linear infinite",
        "check-pop": "check-pop 0.45s cubic-bezier(0.34, 1.56, 0.64, 1) both",
        "glow-pulse": "glow-pulse 2.8s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
