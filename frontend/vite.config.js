import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  // Tailwind 4 runs as a Vite plugin; its setup lives in src/index.css.
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://localhost:6809',
    },
  },
  // Links relative to the page's <base>, which the server sets to the site's
  // root, so the same build works at / and under a sub-path.
  base: './',
  build: {
    outDir: '../backend/thevault/static',
    emptyOutDir: true,
  },
  test: {
    environment: 'happy-dom',
    globals: true,
    setupFiles: ['./src/test-setup.js'],
    include: ['src/**/*.test.{js,jsx}'],
    css: false,
  },
});
