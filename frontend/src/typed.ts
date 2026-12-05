import { useEffect, useRef, useState } from 'react'

// 이 화면을 연 뒤로 끝까지 써 보인 인사. 다른 탭에 갔다 오면 채팅 화면이 새로 그려지는데, 이미 다 읽은 인사를 처음부터 다시 쓰지 않는다.
// 선생님이 말을 보내 인사를 거뒀거나, 로그아웃했거나, 새로 로그인했으면 비운다. 그다음에 뜨는 인사는 새 인사다.
export const typedOnce = new Set<string>()

// 처음 온 선생님의 인사가 채팅의 어디에 섰는가: 인사를 띄울 때 이미 와 있던 마지막 메시지의 번호(하나도 없었으면 0).
// 그 뒤에 온 글(뚝딱 사용 기록을 정리한 글 등)은 인사 아래에 선다. 인사가 먼저 있었고 그 글이 나중에 왔으니 화면에서도 그 순서다.
// 다른 탭에 갔다 오거나 화면을 새로 고쳐도 같은 자리에 서도록 이 창의 저장소에 둔다. 창을 닫았다가 다시 들어오면 새 인사라서, 이미 와 있는 글 아래에 선다.
const AT = 'welcome.at'
const stored = (): number | null => {
  try {
    const v = sessionStorage.getItem(AT)
    return v !== null && Number.isFinite(Number(v)) ? Number(v) : null
  } catch { return null }      // 저장소를 못 쓰는 브라우저. 이 화면을 연 동안만 기억한다
}
let at = stored()
export const welcomeAt = {
  get: () => at,
  set: (id: number) => {
    at = id
    try { sessionStorage.setItem(AT, String(id)) } catch { /* 위와 같다 */ }
  },
}

export const forgetTypedGreetings = () => {
  typedOnce.clear()
  at = null
  try { sessionStorage.removeItem(AT) } catch { /* 위와 같다 */ }
}

// 이 창에 들어온 선생님이 지난번과 다르면 지난 선생님의 인사 자리를 잊는다. 다른 창에서 계정을 바꾼 뒤 이 창을 새로 고치면,
// 로그인과 로그아웃을 거치지 않고 다른 선생님으로 들어온다. 누구인지는 견줄 수 있는 짧은 값으로만 남긴다(메일 주소를 적지 않는다).
const WHO = 'welcome.who'
export const greetingsFor = (who: string) => {
  let h = 5381
  for (const ch of who) h = ((h * 33) ^ ch.codePointAt(0)!) >>> 0
  const mark = h.toString(36)
  try {
    if (sessionStorage.getItem(WHO) !== mark) forgetTypedGreetings()
    sessionStorage.setItem(WHO, mark)
  } catch { /* 위와 같다 */ }
}

// 로그인 화면의 인사를 이 창에서 이미 써 보였는가, 또는 이 창에서 로그인한 적이 있는가. 그러면 로그인 화면이 다시 떠도 인사를 다시 쓰지 않는다
// (로그아웃해서 돌아왔다, 카카오 화면에 갔다가 뒤로 왔다, 쓰는 도중에 로그인이 끝났다). 창을 닫았다가 다시 열면 처음부터 쓴다.
// 로그아웃할 때 비우는 위의 것들과 달리 이것은 남긴다. 방금까지 쓰던 선생님에게 인사를 4초 동안 다시 써 보일 까닭이 없다.
const GREETED = 'login.greeted'
let greeted = false
export const loginGreeted = {
  get: () => {
    if (greeted) return true
    try { return sessionStorage.getItem(GREETED) === '1' } catch { return false }
  },
  set: () => {
    greeted = true
    try { sessionStorage.setItem(GREETED, '1') } catch { /* 저장소를 못 쓰는 브라우저. 이 화면을 연 동안만 기억한다 */ }
  },
}

/** 인사를 뚝딱의 말풍선으로 한 글자씩 쓴다. 쓰는 동안에는 점 세 개, 다 쓰면 done. 채팅의 첫인사와 로그인 화면의 인사가 함께 쓴다.
    다 쓴 뒤에 글이 바뀌면(맞춤 제안이 늦게 왔다) 다시 쓰지 않고 바로 바꾼다. 움직임을 줄인 화면에서는 곧바로 다 보인다.
    같은 인사를 이미 끝까지 써 보였으면(다른 탭에 갔다 돌아왔다) 다시 쓰지 않고 곧바로 다 보인다.
    instant: 이 인사 뒤에 온 글이 이미 아래에 있다(인사를 본 뒤에 화면을 새로 고쳤다). 그때도 다시 쓰지 않는다. */
export function useTypedLines(lines: string[], start: boolean, instant = false) {
  const reduce = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
  const [shown, setShown] = useState<{ line: number; chars: number; done: boolean }>({ line: 0, chars: 0, done: reduce || instant })
  const script = useRef<string[] | null>(null)
  const timer = useRef(0)
  const key = lines.join('\n')
  // 쓰기 시작할 차례에 이미 써 보인 인사면 '다 쓴 것'으로 굳힌다. 굳혀 두어야 그 뒤에 글이 바뀌어도(맞춤 제안이 늦게 왔다) 바로 바꿔 보인다.
  // 그때그때 견줘 보기만 하면, 바뀐 글은 처음 보는 글인데 쓰기를 시작할 계기는 이미 지나가 점 세 개에서 멈춘다.
  if (start && !shown.done && !script.current && typedOnce.has(key)) setShown({ line: 0, chars: 0, done: true })
  useEffect(() => { if (shown.done) typedOnce.add(key) }, [shown.done, key])
  useEffect(() => {
    if (!start || script.current || shown.done) return
    script.current = lines
    let line = 0, chars = 0
    const tick = () => {
      const text = [...(script.current![line] ?? '')]
      if (chars < text.length) {
        chars += 1
        const ch = text[chars - 1]
        setShown({ line, chars, done: false })
        timer.current = window.setTimeout(tick, ch === ' ' ? 12 : /[.,?!]/.test(ch) ? 170 : 30)
      } else if (line + 1 < script.current!.length) {
        line += 1; chars = 0
        setShown({ line, chars, done: false })
        timer.current = window.setTimeout(tick, 520)        // 다음 말풍선의 점 세 개
      } else {
        setShown({ line, chars, done: true })
      }
    }
    timer.current = window.setTimeout(tick, 520)
    // 쓰다가 거둘 때는 대본도 비운다. 개발 화면(StrictMode)은 처음 붙을 때 효과를 한 번 거뒀다가 다시 거는데,
    // 대본이 남아 있으면 다시 걸 때 '이미 쓰는 중'으로 보고 건너뛰어 점 세 개에서 멈춘다(인사도 버튼도 안 나온다).
    return () => { clearTimeout(timer.current); script.current = null }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [start])
  // 쓰는 도중에 그만 쓰고 바로 다 보인다(로그인 화면에서 화면을 눌렀다).
  const skip = () => { clearTimeout(timer.current); setShown((s) => (s.done ? s : { ...s, done: true })) }
  if (shown.done) return { parts: lines.map((text) => ({ text, typing: false, dots: false })), done: true, skip }
  const fixed = script.current ?? lines
  return {
    done: false, skip,
    parts: fixed.slice(0, shown.line + 1).map((text, i) => i < shown.line
      ? { text, typing: false, dots: false }
      : { text: [...text].slice(0, shown.chars).join(''), typing: shown.chars > 0, dots: shown.chars === 0 }),
  }
}
