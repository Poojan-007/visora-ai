/** @type {import('tailwindcss').Config} */
// Colours come from CSS variables (src/index.css) so the shop can be dark (matching
// the Visora logo) while the developer Lab page stays light (.theme-light).
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        display: ["'Plus Jakarta Sans'", "Inter", "sans-serif"],
      },
      colors: {
        canvas: v("canvas"), // page background
        surface: v("surface"), // cards, panels
        surface2: v("surface-2"), // inputs, hover
        ink: v("ink"), // primary text
        muted: v("muted"), // secondary text
        subtle: v("subtle"), // hints, placeholders
        line: v("line"), // borders (use with /10, /15 ...)
        accent: v("accent"), // violet from the logo's magnifier handle
        // legacy scale used by the Lab pages
        brand: { 50: "#f5f3ff", 100: "#ede9fe", 200: "#ddd6fe", 500: "#8b5cf6", 600: "#7c3aed", 700: "#6d28d9", 900: "#2e1065" },
        teal: { 500: "#14b8a6", 600: "#0d9488" },
      },
      boxShadow: { card: "0 1px 2px rgba(0,0,0,.25), 0 8px 24px rgba(0,0,0,.25)" },
    },
  },
  plugins: [],
};
