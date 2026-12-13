import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  base: '/static/',
  plugins: [react(), tailwindcss()],
  // Сборка лежит в репозитории: серверу Node не нужен
  build: { outDir: '../webapp', emptyOutDir: true, assetsDir: 'assets' },
})
