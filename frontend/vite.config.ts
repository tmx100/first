import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发环境：Vite 运行在 5173，/api 与 /static 代理到 FastAPI（8000）
export default defineConfig({
  plugins: [vue()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/static': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
  build: {
    chunkSizeWarningLimit: 2500,
  },
})
