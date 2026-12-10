import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// En desarrollo, /api va al backend FastAPI (uv run fastapi dev ...)
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  // maplibre-gl 6 carga su worker por URL relativa: si Vite lo pre-empaqueta, se pierde
  optimizeDeps: { exclude: ['maplibre-gl'] },
  build: {
    chunkSizeWarningLimit: 1500,
    // Librerías grandes en trozos propios: cambian poco, así el navegador las guarda en
    // caché entre versiones y solo se bajan en la página que las usa (el mapa, aparte)
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            // La ayuda de Vite para cargas diferidas va con React, no dentro de deck.gl
            { name: 'react', test: /preload-helper|[\\/]node_modules[\\/](react|react-dom|react-router|react-router-dom|scheduler)[\\/]/, priority: 30 },
            { name: 'maplibre', test: /[\\/]node_modules[\\/](maplibre-gl|react-map-gl|@vis\.gl)[\\/]/, priority: 20 },
            { name: 'deckgl', test: /[\\/]node_modules[\\/]@(deck|luma|loaders|math|probe)\.gl[\\/]/, priority: 20 },
            { name: 'graficas', test: /[\\/]node_modules[\\/](recharts|d3-[^\\/]+|victory-vendor)[\\/]/, priority: 10 },
          ],
        },
      },
    },
  },
})
