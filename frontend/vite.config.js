import { defineConfig, loadEnv } from 'vite'
import { dirname } from 'path'
import { fileURLToPath } from 'url'
import react from '@vitejs/plugin-react'

const rootDir = dirname(fileURLToPath(import.meta.url))

export default defineConfig(({ mode }) => {
  // 支持 .env/.env.local 中配置 VITE_HMR_*，方便走反向代理时覆盖 HMR 端口/host
  const env = loadEnv(mode, process.cwd(), '')
  const hmrHost = env.VITE_HMR_HOST
  const hmrClientPort = env.VITE_HMR_CLIENT_PORT
  const hmrProtocol = env.VITE_HMR_PROTOCOL
  const hmr =
    hmrHost || hmrClientPort || hmrProtocol
      ? {
          host: hmrHost || undefined,
          clientPort: hmrClientPort ? Number(hmrClientPort) : undefined,
          protocol: hmrProtocol || undefined
        }
      : undefined

  return {
    root: rootDir,
    plugins: [react()],
    server: {
      port: 5173,
      host: true, // ✅ 保留，允许局域网访问前端页面，这个配置是对的
      hmr,
      watch: {
        ignored: ['**/*.log', '**/*.bak', '**/*.save']
      },
      proxy: {
        '/api': {
          target: 'http://127.0.0.1:8000', // 【修改这里】比如 http://192.168.1.105:8000
          changeOrigin: true, // ✅ 保留，解决跨域核心配置
          // rewrite: (path) => path.replace(/^\/api/, '') // ✅ 新增必加！去掉/api前缀
        }
      }
    }
  }
})
