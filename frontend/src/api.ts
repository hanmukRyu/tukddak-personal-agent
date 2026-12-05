import { during, hold, sawBuild } from './fresh'

export type Json = any // eslint-disable-line @typescript-eslint/no-explicit-any

/** 세션이 끝났으면(401) 로그인 화면으로 돌아가게 알린다. 서버가 내주는 화면이 새것으로 바뀌었는지도 여기서 본다. */
function seen(r: Response): Response {
  if (r.status === 401) window.dispatchEvent(new Event('pa-auth-expired'))
  return sawBuild(r)
}

export async function get<T = Json>(path: string): Promise<T> {
  const r = seen(await fetch(path))
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`)
  return r.json()
}

// 읽기(get)가 아닌 요청은 답을 다 받을 때까지 화면을 새로 고치지 않게 잡아 둔다(during). 보내는 도중에 끊기면 일이 반만 된다.
export function send<T = Json>(path: string, method = 'POST', body?: unknown): Promise<T> {
  return during(async () => {
    const r = seen(await fetch(path, {
      method,
      headers: body ? { 'content-type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    }))
    if (!r.ok) throw new Error(`${r.status} ${await r.text()}`)
    return r.json()
  })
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

/** 인사와 제안이 떠 있는 동안 보낸 말일 때 함께 알리는 것: 제안이 보였다고 적어 둔 번호(view)와 누른 제안(picked). */
// lead: 화면이 그때 보여 주던 뚝딱의 한마디가 어느 제안의 것인가(그 제안의 id). 서버가 그 한마디를 대화에 남길 때 쓴다
export type FirstScreen = { view: number | null; picked: number | null; lead?: number | null }

/** /api/chat 의 SSE 를 읽어 이벤트마다 콜백을 부른다. 채팅은 하나라서 어느 대화인지 보내지 않는다(어느 이야기에 이어지는지는 서버가 가린다). */
export function streamChat(text: string, onEvent: (ev: Json) => void, attachments: number[] = [], firstScreen?: FirstScreen, threadId?: number) {
  return during(async () => {
    const r = seen(await fetch('/api/chat', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ text, attachments, first_screen: firstScreen, thread_id: threadId }),
    }))
    if (!r.ok || !r.body) throw new Error(`${r.status}`)
    await readEvents(r, onEvent)
  })
}

/** 오래 걸리는 일을 시키고 그 진행(SSE)을 읽는다. 시작하지 못했으면 서버가 준 까닭을 담아 던진다. */
export function streamPost(path: string, onEvent: (ev: Json) => void, body?: unknown) {
  return during(async () => {
    const r = seen(await fetch(path, {
      method: 'POST',
      headers: body === undefined ? undefined : { 'content-type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    }))
    if (!r.ok || !r.body) throw new Error(`${r.status} ${await r.text()}`)
    await readEvents(r, onEvent)
  })
}

/** 휴대폰 사진은 몇 MB 씩 된다. 올리기 전에 긴 변을 2200px 로 줄이고 바로 세워 JPEG 로 만든다(글자를 읽기에는 충분하다).
 *  브라우저가 열지 못하는 사진(HEIC 등)은 그대로 올려서 서버가 까닭을 알려 주게 한다. */
export async function shrinkImage(file: File, side = 2200): Promise<Blob> {
  if (!file.type.startsWith('image/') || file.type === 'image/gif') return file
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' })
    const scale = Math.min(1, side / Math.max(bmp.width, bmp.height))
    if (scale === 1 && file.size < 1_500_000 && /jpe?g|png/.test(file.type)) return file
    const c = document.createElement('canvas')
    c.width = Math.round(bmp.width * scale)
    c.height = Math.round(bmp.height * scale)
    c.getContext('2d')!.drawImage(bmp, 0, 0, c.width, c.height)
    const out = await new Promise<Blob | null>((ok) => c.toBlob(ok, 'image/jpeg', 0.86))
    return out ?? file
  } catch {
    return file
  }
}

/** 파일 하나를 올린다. 올라가는 만큼 onProgress(0~1)를 부르고, 서버가 받지 못하는 파일이면 서버가 준 까닭을 담아 던진다. */
export function uploadFile(body: Blob, name: string, onProgress: (ratio: number) => void): Promise<Json> {
  const done = hold()      // 올리는 동안에는 화면을 새로 고치지 않는다
  return new Promise<Json>((ok, fail) => {
    const x = new XMLHttpRequest()
    x.open('POST', `/api/attachments?name=${encodeURIComponent(name)}`)
    x.setRequestHeader('content-type', body.type || 'application/octet-stream')
    x.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(e.loaded / e.total) }
    x.onload = () => {
      if (x.status === 401) window.dispatchEvent(new Event('pa-auth-expired'))
      let data: Json = null
      try { data = JSON.parse(x.responseText) } catch { /* 글자가 아닌 답 */ }
      if (x.status >= 200 && x.status < 300 && data) ok(data)
      else fail(new Error(typeof data?.detail === 'string' ? data.detail : '올리지 못했어요. 잠시 뒤에 다시 보내 주세요.'))
    }
    x.onerror = () => fail(new Error('연결이 끊겨 올리지 못했어요. 다시 보내 주세요.'))
    x.send(body)
  }).finally(done)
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
