/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      colors: {
        echo: {
          bg: "var(--echo-background)",
          surface: "var(--echo-surface)",
          elevated: "var(--echo-white)",
          border: "var(--echo-border)",
          accent: "var(--echo-navy)",
          blue: "var(--echo-blue)",
          pale: "var(--echo-pale-blue)",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "BlinkMacSystemFont", "Segoe UI", "sans-serif"],
      },
    },
  },
  plugins: [],
};
