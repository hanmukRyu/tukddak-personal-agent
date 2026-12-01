import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// API_PORT 로 백엔드 포트를, WEB_PORT 로 화면 포트를 바꿀 수 있다(외부 데모가 8787 을 쓰는 동안 따로 시험할 때).
const api = `http://localhost:${process.env.API_PORT ?? 8787}`

export default defineConfig({
  plugins: [react()],
  server: {
    port: Number(process.env.WEB_PORT ?? 5173),
    proxy: { '/api': api, '/demo': api },
  },
})
