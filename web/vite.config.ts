import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

export default defineConfig({
  plugins: [react()],
  base: '/hajar-heritage-surveyor/',
  server: {
    proxy: {
      '/tiles': {
        target: 'http://localhost:8765',
        rewrite: (p) => p.replace(/^\/tiles/, ''),
      },
      // Note-refinement Claude proxy (scripts/refine-server.mjs). Same relative
      // path becomes a Vercel function later with no frontend change.
      '/api': {
        target: 'http://localhost:8787',
        changeOrigin: true,
      },
    },
    fs: {
      allow: ['.', path.resolve(__dirname, '../data/tile_archive')],
    },
  },
})
