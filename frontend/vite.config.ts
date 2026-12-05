import { createHash } from 'node:crypto'
import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'

/** 빌드한 화면의 번호를 index.html 에 적는다. 서버가 이 번호를 API 응답마다 알리고, 열어 둔 화면은 자기 번호와 다르면 새로 고친다(src/fresh.ts).
 *  번호는 index.html 의 내용에서 낸다. index.html 이 가리키는 파일 이름에 내용의 해시가 들어 있어서, 화면이 달라졌을 때만 번호가 바뀐다. */
function buildId(): Plugin {
  return {
    name: 'build-id',
    apply: 'build',
    transformIndexHtml: {
      order: 'post',
      handler: (html) => [{ tag: 'meta', attrs: { name: 'build', content: createHash('sha256').update(html).digest('hex').slice(0, 12) }, injectTo: 'head' }],
    },
  }
}

// API_PORT 로 백엔드 포트를, WEB_PORT 로 화면 포트를 바꿀 수 있다(외부 데모가 8787 을 쓰는 동안 따로 시험할 때).
const api = `http://localhost:${process.env.API_PORT ?? 8787}`

export default defineConfig({
  plugins: [react(), buildId()],
  server: {
    port: Number(process.env.WEB_PORT ?? 5173),
    proxy: { '/api': api, '/demo': api },
  },
})
