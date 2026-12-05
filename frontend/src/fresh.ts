/** 열어 둔 화면을 새로 배포된 화면으로 바꾼다.
 *
 *  배포하면 서버는 곧바로 새것이 되지만, 브라우저가 받아 둔 화면은 예전 것 그대로다. 서버는 API 응답마다 지금 내주는 화면의
 *  빌드 번호를 싣고(backend/app/webbuild.py), 화면은 자기 번호(빌드할 때 index.html 에 적힌 것)와 다르면 새로 고친다.
 *
 *  새로 고치면 화면에만 있던 것이 사라진다. 그래서 잃을 것이 없고 선생님이 화면을 쓰고 있지 않을 때만 한다.
 *  - 잃을 것: 보내는 중인 요청(답을 받는 중, 파일을 올리는 중, 결제 승인), 쓰다 만 글, 붙여 두고 아직 보내지 않은 파일,
 *    열어 둔 창(고치기, 충전과 결제, 직접 조작하는 브라우저, 카메라와 파일 고르기), 화면 위쪽에 떠 있는 알림, 막 시작한 내려받기.
 *  - 쓰고 있지 않을 때: 화면이 가려져 있거나, 연 뒤로 만진 적이 없거나, 마지막으로 만진 지 QUIET_MS 가 지났다. */
import { useEffect } from 'react'

const HEADER = 'x-web-build'
const DONE = 'pa-reloaded-for'      // 이 창이 어느 번호를 받으려고 몇 번, 마지막으로 언제 새로 고쳤는가("번호 횟수 시각")
const TRIES = 3                     // 새로 고쳐도 예전 화면이 오면(배포가 넘어가는 중, 중간의 캐시) 이만큼까지만 다시 해 본다
const AGAIN_MS = 5 * 60_000         // 다시 해 보기까지 두는 틈
const QUIET_MS = 30_000
const RETRY_MS = 5_000
const SETTLE_MS = 1_000      // 잡아 둔 것이 풀린 뒤 이만큼은 더 기다린다. 끝난 일의 결과(알림, 카드)가 화면에 서고 제 몫을 잡을 틈이다
const TOUCH = ['pointerdown', 'keydown', 'wheel', 'touchstart']      // scroll 은 넣지 않는다. 새 말풍선이 오면 화면이 스스로 내려가는데, 그것은 선생님이 만진 것이 아니다
const TEXT = new Set(['text', 'search', 'email', 'password', 'url', 'tel', 'number'])

const mine = document.querySelector('meta[name="build"]')?.getAttribute('content') || null      // 개발 서버의 화면에는 번호가 없다
let next: string | null = null      // 서버가 지금 내주는 화면의 번호(내 것과 다를 때만)
let touched = 0                     // 마지막으로 화면을 만진 때. 0 이면 연 뒤로 만진 적이 없다
let released = 0                    // 잡아 둔 것이 마지막으로 풀린 때
let watching = false
const holds = new Set<symbol>()
const typed = new Set<HTMLInputElement | HTMLTextAreaElement>()

/** 쓰다 만 글이 있는가. 선생님이 손으로 쓴 칸만 본다(처음부터 값이 든 칸은 치지 않는다). */
function unsent(): boolean {
  for (const el of typed) {
    if (!el.isConnected) typed.delete(el)
    else if (el.value !== '') return true
  }
  return false
}

/** 밖에 다녀온 주소다(소셜 로그인, 토스 결제). 한 번만 쓸 수 있는 값이 주소에 실려 있고, 그 일을 맡은 코드가 값을 읽고 나서 주소를 비운다.
 *  그 전에 새로 고치면 값을 읽은 뒤 요청을 보내다 끊길 수 있다. 이 앱의 주소에는 평소 붙는 것이 없으니, 무엇이든 붙어 있으면 기다린다. */
const returning = () => window.location.search !== '' || window.location.hash !== ''

function ready(): boolean {
  if (!next || holds.size || Date.now() - released < SETTLE_MS || unsent() || returning()) return false
  return document.visibilityState === 'hidden' || !touched || Date.now() - touched >= QUIET_MS
}

function refresh() {
  if (!ready()) return
  try {
    const [build, tries, at] = (sessionStorage.getItem(DONE) ?? '').split(' ')
    const tried = build === next ? Number(tries) || 0 : 0
    if (tried >= TRIES || (tried > 0 && Date.now() - Number(at) < AGAIN_MS)) return
    sessionStorage.setItem(DONE, `${next} ${tried + 1} ${Date.now()}`)
  } catch {
    return      // 적어 둘 곳이 없으면 되풀이를 막을 수 없다. 선생님이 직접 새로 고칠 때까지 둔다
  }
  window.location.reload()
}

/** 서버의 응답에서 지금 내주는 화면의 번호를 읽는다. */
export function sawBuild(r: Response): Response {
  const theirs = r.headers.get(HEADER)
  if (!mine || !theirs) return r
  if (theirs === mine) {      // 서버가 내 화면을 내주고 있다(새 화면을 기다리는 사이에 배포를 되돌렸을 수도 있다)
    next = null
    return r
  }
  if (!watching) {      // 새 화면이 있다는 것을 처음 알았다. 지금 못 바꾸면 바꿔도 될 때까지 살핀다
    watching = true
    window.setInterval(refresh, RETRY_MS)
    document.addEventListener('visibilitychange', refresh)
  }
  next = theirs
  refresh()
  return r
}

/** 새로 고치면 잃을 것이 있는 동안 잡아 둔다. 돌려받은 함수를 부르면 놓는다. */
export function hold(): () => void {
  const key = Symbol()
  holds.add(key)
  return () => {
    if (!holds.delete(key)) return
    released = Date.now()
    if (next) window.setTimeout(refresh, SETTLE_MS)
  }
}

/** 지금부터 ms 동안 잡아 둔다. 시작만 시켜 두고 끝을 알 수 없는 일(파일 내려받기)에 쓴다. */
export function holdFor(ms: number) {
  window.setTimeout(hold(), ms)
}

/** 요청을 보내고 답을 다 받을 때까지 잡아 둔다. */
export async function during<T>(work: () => Promise<T>): Promise<T> {
  const done = hold()
  try {
    return await work()
  } finally {
    done()
  }
}

/** 이 화면 조각이 떠 있는 동안(on 이 참인 동안) 잡아 둔다. */
export function useHold(on = true) {
  useEffect(() => (on ? hold() : undefined), [on])
}

if (mine) {
  for (const name of TOUCH) window.addEventListener(name, () => { touched = Date.now() }, { capture: true, passive: true })
  document.addEventListener('input', (e) => {
    const el = e.target
    if (el instanceof HTMLTextAreaElement || (el instanceof HTMLInputElement && TEXT.has(el.type))) typed.add(el)      // 글을 쓰는 칸만 본다(시각, 체크 같은 칸은 누르는 대로 저장된다)
  }, true)
}
