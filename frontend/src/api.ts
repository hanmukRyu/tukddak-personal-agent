export type Json = any // eslint-disable-line @typescript-eslint/no-explicit-any

/** 세션이 끝났으면(401) 로그인 화면으로 돌아가게 알린다. */
function seen(r: Response): Response {
  if (r.status === 401) window.dispatchEvent(new Event('pa-auth-expired'))
  return r
}

export async function get<T = Json>(path: string): Promise<T> {
  const r = seen(await fetch(path))
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`)
  return r.json()
}

export async function send<T = Json>(path: string, method = 'POST', body?: unknown): Promise<T> {
  const r = seen(await fetch(path, {
    method,
    headers: body ? { 'content-type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  }))
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`)
  return r.json()
}

/** SSE 응답을 읽어 이벤트마다 콜백을 부른다. */
async function readEvents(r: Response, onEvent: (ev: Json) => void) {
  const reader = r.body!.getReader()
  const dec = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += dec.decode(value, { stream: true })
    let i
    while ((i = buf.indexOf('\n\n')) >= 0) {
      const chunk = buf.slice(0, i)
      buf = buf.slice(i + 2)
      const line = chunk.split('\n').find((l) => l.startsWith('data: '))
      if (line) onEvent(JSON.parse(line.slice(6)))
    }
  }
}

/** /api/chat 의 SSE 를 읽어 이벤트마다 콜백을 부른다. */
export async function streamChat(threadId: number | null, text: string, onEvent: (ev: Json) => void) {
  const r = seen(await fetch('/api/chat', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ thread_id: threadId, text }),
  }))
  if (!r.ok || !r.body) throw new Error(`${r.status}`)
  await readEvents(r, onEvent)
}

/** 오래 걸리는 일을 시키고 그 진행(SSE)을 읽는다. 시작하지 못했으면 서버가 준 까닭을 담아 던진다. */
export async function streamPost(path: string, onEvent: (ev: Json) => void, body?: unknown) {
  const r = seen(await fetch(path, {
    method: 'POST',
    headers: body === undefined ? undefined : { 'content-type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  }))
  if (!r.ok || !r.body) throw new Error(`${r.status} ${await r.text()}`)
  await readEvents(r, onEvent)
}

export const stripMem = (t: string) => t.replace(/\[\[mem:[\d,\s]*\]\]/g, '').replace(/\[\[mem:[\d,\s]*$/, '')

export function fmtTime(iso: string) {
  const d = new Date(iso)
  const wd = '일월화수목금토'[d.getDay()]
  return `${d.getMonth() + 1}/${d.getDate()}(${wd}) ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

const pad = (n: number) => String(n).padStart(2, '0')

/** "오후 7:20" */
export function fmtClock(iso: string) {
  const d = new Date(iso)
  const h = d.getHours()
  return `${h < 12 ? '오전' : '오후'} ${h % 12 === 0 ? 12 : h % 12}:${pad(d.getMinutes())}`
}

/** "12/2(수)" */
export function fmtDay(iso: string) {
  const d = new Date(iso)
  return `${d.getMonth() + 1}/${d.getDate()}(${'일월화수목금토'[d.getDay()]})`
}

/** 대화 속 날짜 구분선: "오늘 오후 7:20", "어제 오전 9:05", "12/2(수) 오후 3:00" */
export function fmtStamp(iso: string, nowIso?: string) {
  const d = new Date(iso)
  const now = nowIso ? new Date(nowIso) : new Date()
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime()
  const diff = Math.round((day(now) - day(d)) / 86400000)
  const head = diff === 0 ? '오늘' : diff === 1 ? '어제' : fmtDay(iso)
  return `${head} ${fmtClock(iso)}`
}

/** 이름 뒤에 붙는 말을 받침에 맞춰 고른다: josa('뚝딱', '이', '가') → '뚝딱이', josa('모아', '이', '가') → '모아가'. */
export function josa(word: string, withFinal: string, without: string) {
  const w = word.trim()
  const c = w.charCodeAt(w.length - 1)
  const final = c >= 0xac00 && c <= 0xd7a3 ? (c - 0xac00) % 28 !== 0 : false
  return w + (final ? withFinal : without)
}

export const sameDay = (a: string, b: string) => new Date(a).toDateString() === new Date(b).toDateString()
