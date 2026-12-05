// 목업 페이지(index.html)를 만든다. 앱의 실제 스타일(frontend/src/App.css)과 캐릭터(Mascot)를 그대로 가져다 쓴다.
// 쓰는 법: frontend 에서 npm ci 를 한 뒤, 저장소 맨 위에서  node docs/demo/first-screen-starters-mockup/build.mjs
// 결과는 한 파일이다(스타일과 스크립트를 안에 넣는다). 브라우저에서 파일을 바로 열면 된다.
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const front = path.resolve(here, '../../../frontend')
const nm = (p) => path.join(front, 'node_modules', p)
const load = (p) => import(pathToFileURL(nm(p)).href)

const { build } = await load('vite/dist/node/index.js')
const react = (await load('@vitejs/plugin-react/dist/index.js')).default
const out = fs.mkdtempSync(path.join(os.tmpdir(), 'first-screen-starters-mockup-'))

await build({
  configFile: false,
  root: path.join(here, 'src'),
  logLevel: 'warn',
  plugins: [react()],
  define: { 'process.env.NODE_ENV': '"production"' },
  resolve: {
    alias: [
      // 목업 소스는 frontend 밖에 있어서, 패키지를 frontend/node_modules 에서 찾게 한다.
      { find: /^react$/, replacement: nm('react/index.js') },
      { find: /^react\/jsx-runtime$/, replacement: nm('react/jsx-runtime.js') },
      { find: /^react-dom\/client$/, replacement: nm('react-dom/client.js') },
      { find: /^react-dom$/, replacement: nm('react-dom/index.js') },
      // 3D 도장(three.js)은 목업에 쓰지 않는다. 받지 않게 빈 것으로 바꾼다.
      { find: /^\.\/mascotStamp$/, replacement: path.join(here, '../usage-card-mockup/src/noStamp.ts') },
      { find: '@app', replacement: path.join(front, 'src') },
    ],
  },
  build: {
    outDir: out,
    emptyOutDir: true,
    cssCodeSplit: false,
    lib: { entry: path.join(here, 'src/main.tsx'), formats: ['iife'], name: 'FirstScreenStartersMockup', fileName: () => 'mockup.js', cssFileName: 'mockup' },
  },
})

const js = fs.readFileSync(path.join(out, 'mockup.js'), 'utf8').replaceAll('</script', '<\\/script')
const cssFile = fs.readdirSync(out).find((f) => f.endsWith('.css'))
const css = fs.readFileSync(path.join(out, cssFile), 'utf8')
const html = `<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>뚝딱비서: 첫 화면의 제안을 선생님 기록에서 고르기 목업</title>
<style>
${css}
</style>
</head>
<body>
<div id="root"></div>
<script>
${js}
</script>
</body>
</html>
`
fs.writeFileSync(path.join(here, 'index.html'), html)
fs.rmSync(out, { recursive: true, force: true })
console.log(`index.html ${(html.length / 1024).toFixed(0)}KB`)
