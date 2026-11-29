import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// Vite 配置：https://vitejs.dev/config/
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    strictPort: true, // 端口被占用时直接报错，避免静默漂移（5174/5175）
    host: true,
    // API 请求与就绪检查使用同一个后端。
    proxy: {
      '^/(api/|health/ready$)': {
        target: process.env.VITE_API_TARGET || 'http://127.0.0.1:8084',
        changeOrigin: true,
        timeout: 600000,
        proxyTimeout: 600000,
      },
    },
  },
  build: {
    outDir: 'dist',
    chunkSizeWarningLimit: 1500,
  },
})
