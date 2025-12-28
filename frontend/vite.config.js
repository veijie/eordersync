import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true, // ✅ 保留，允许局域网访问前端页面，这个配置是对的
    proxy: {
      '/api': {
        target: 'http://192.168.1.19:8000', // 【修改这里】比如 http://192.168.1.105:8000
        changeOrigin: true, // ✅ 保留，解决跨域核心配置
        // rewrite: (path) => path.replace(/^\/api/, '') // ✅ 新增必加！去掉/api前缀
      }
    }
  }
})