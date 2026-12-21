import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [tailwindcss(), react(), VitePWA({ registerType: "autoUpdate", manifest: { name: "Tender Intelligence", short_name: "Tenders", theme_color: "#0a6e62", background_color: "#f7faf9", display: "standalone", icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" }] } })],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } }
});
