import { defineConfig } from "vite";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  // Relative, so fonts and images referenced from the CSS resolve next to it
  // under Django's STATIC_URL.
  base: "./",
  plugins: [tailwindcss()],
  build: {
    manifest: true,
    outDir: "dist",
    rollupOptions: {
      input: "src/main.js",
    },
  },
});
