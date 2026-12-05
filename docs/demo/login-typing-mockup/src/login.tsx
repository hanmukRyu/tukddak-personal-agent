/** 로그인 화면(로그인하지 않았을 때의 대화 화면)과 인사를 한 글자씩 쓰는 움직임.
    마크업과 클래스 이름은 frontend/src/Login.tsx 를, 쓰는 빠르기는 useTypedLines 를 그대로 따른다.
    구현하기 전에 그린 것이다. 그때 useTypedLines 는 frontend/src/Chat.tsx 에 있었고, 실제 앱에 넣으면서 frontend/src/typed.ts 로 옮겼다. */
import { useEffect, useRef, useState, type CSSProperties, type ReactNode, type Ref } from 'react'
import { Mascot } from '@app/Mascot'
import { Icon } from '@app/ui'

export const LINES = [
  '안녕하세요, 선생님. 뚝딱이에요.',
  '일정과 기억을 선생님 것으로 이어 두려면 먼저 로그인이 필요해요. 쓰시던 뚝딱 계정 그대로 들어오시면 돼요.',
]

/** now: 지금(움직임 없음). after: 인사를 다 쓴 뒤에 카드가 올라온다(안 1). with: 카드는 처음부터 있고 인사만 쓴다(안 2). */
export type Mode = 'now' | 'after' | 'with'
export type Shown = { line: number; chars: number; done: boolean }
export const DONE: Shown = { line: 0, chars: 0, done: true }

// 로그인한 뒤의 첫인사와 같은 값이다: 말풍선마다 점 세 개 0.52초, 글자 0.03초, 띄어쓰기 0.012초, 쉼표와 마침표 뒤 0.17초.
const DOTS = 520
const wait = (ch: string) => (ch === ' ' ? 12 : /[.,?!]/.test(ch) ? 170 : 30)

/** 그 모양이 화면에 서는 때(ms). 다 쓴 때는 at(DONE). */
export function at(s: Shown): number {
  let t = 0
  for (let line = 0; line < LINES.length; line++) {
    const text = [...LINES[line]]
    t += DOTS
    if (!s.done && line === s.line) {
      if (s.chars === 0) return t - DOTS
      return t + text.slice(0, s.chars - 1).reduce((sum, ch) => sum + wait(ch), 0)
    }
    t += text.reduce((sum, ch) => sum + wait(ch), 0)
  }
  return t
}

/** run 이 바뀌면 처음부터 다시 쓴다. on 이 꺼져 있으면(지금 화면, 아직 화면에 들어오지 않았다) 쓰지 않는다. */
export function useTyped(run: number, on: boolean, typed: boolean) {
  const reduce = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
  const still = !typed || reduce
  const [shown, setShown] = useState<Shown>(still ? DONE : { line: 0, chars: 0, done: false })
  const [took, setTook] = useState<{ ms: number; skipped: boolean } | null>(null)
  const timer = useRef(0)
  const began = useRef(0)
  useEffect(() => {
    setTook(null)
    if (still) return setShown(DONE)
    setShown({ line: 0, chars: 0, done: false })
    if (!on) return
    began.current = performance.now()
    let line = 0, chars = 0
    const tick = () => {
      const text = [...LINES[line]]
      if (chars < text.length) {
        chars += 1
        setShown({ line, chars, done: false })
        timer.current = window.setTimeout(tick, wait(text[chars - 1]))
      } else if (line + 1 < LINES.length) {
        line += 1; chars = 0
        setShown({ line, chars, done: false })
        timer.current = window.setTimeout(tick, DOTS)
      } else {
        setShown(DONE)
        setTook({ ms: performance.now() - began.current, skipped: false })
      }
    }
    timer.current = window.setTimeout(tick, DOTS)
    return () => clearTimeout(timer.current)
  }, [run, on, still])
  const skip = () => {
    if (shown.done || !on) return
    clearTimeout(timer.current)
    setShown(DONE)
    setTook({ ms: performance.now() - began.current, skipped: true })
  }
  return { shown, took, skip }
}

/** 화면에 절반 넘게 들어온 적이 있는가. 아래쪽 화면이 보기도 전에 다 써 버리지 않게 한다. */
export function useSeen<T extends Element>() {
  const ref = useRef<T>(null)
  const [seen, setSeen] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el || seen) return
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) setSeen(true) }, { threshold: 0.5 })
    io.observe(el)
    return () => io.disconnect()
  }, [seen])
  return { ref, seen }
}

const Dots = () => <span className="dots" aria-label="쓰는 중"><span /><span /><span /></span>

const PROVIDERS: { key: string; label: string; glyph: ReactNode }[] = [
  { key: 'kakao', label: '카카오로 계속하기', glyph: <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 4C7 4 3 7.100 3 11c0 2.500 1.700 4.700 4.200 5.900l-.9 3.400c-.1.300.3.600.6.400l4-2.700c.4 0 .7.100 1.100.100 5 0 9-3.100 9-7s-4-7.100-9-7.100z" /></svg> },
  { key: 'naver', label: '네이버로 계속하기', glyph: 'N' },
  { key: 'google', label: 'Google로 계속하기', glyph: 'G' },
]

/** 로그인 화면 한 장. shown 이 그리는 순간을 정한다. frozen: 멈춘 그림(카드가 올라오는 움직임을 넣지 않는다). */
export function LoginPhone({ mode, shown, onSkip, frozen = false, width, height = 720, boxRef }: {
  mode: Mode; shown: Shown; onSkip?: () => void; frozen?: boolean; width?: number; height?: number; boxRef?: Ref<HTMLDivElement>
}) {
  const typing = mode !== 'now' && !shown.done
  const parts = shown.done
    ? LINES.map((text) => ({ text, caret: false, dots: false }))
    : LINES.slice(0, shown.line + 1).map((text, i) => i < shown.line
      ? { text, caret: false, dots: false }
      : { text: [...text].slice(0, shown.chars).join(''), caret: shown.chars > 0, dots: shown.chars === 0 })
  const card = mode === 'after' ? (shown.done ? (frozen ? '' : ' in') : ' wait') : ''
  return (
    <div className={`phone${typing ? ' is-typing' : ''}`} data-mode={mode} ref={boxRef} style={{ width, '--h': `${height}px` } as CSSProperties}>
      <div className="app" data-tab="chat" onClick={typing ? onSkip : undefined}>
        <header className="top login-top">
          <span className="who">
            <span className="face"><Mascot size={46} state="idle" /></span>
            <span className="name-tag">뚝딱</span>
          </span>
        </header>
        <div className="chat">
          <div className="msgs login-msgs">
            <div className="msg assistant">
              <div className="bubbles type-stack">
                <div className="type-ghost" aria-hidden="true">{LINES.map((text) => <div key={text} className="bubble">{text}</div>)}</div>
                <div className="type-live" aria-live="polite">
                  {parts.map((p, i) => (
                    <div key={i} className="bubble">
                      {p.dots ? <Dots /> : <>{p.text}{p.caret && <span className="caret" aria-hidden="true" />}</>}
                    </div>
                  ))}
                </div>
              </div>
              <div className={`card login-card${card}`}>
                <div className="card-title">
                  <span className="box"><Icon name="lock" size={19} /></span>
                  <div><b>뚝딱 계정으로 로그인</b><small className="muted">처음이시면 같은 버튼으로 가입돼요</small></div>
                </div>
                <div className="providers">
                  {PROVIDERS.map((p) => (
                    <button key={p.key} type="button" className={`provider ${p.key}`} tabIndex={-1}><span className="glyph">{p.glyph}</span>{p.label}</button>
                  ))}
                </div>
                <button type="button" className="text-btn" tabIndex={-1}>이메일로 로그인</button>
                <small className="login-legal">계속하면 뚝딱의 <a>이용약관</a>과 <a>개인정보처리방침</a>에 동의하게 돼요.</small>
              </div>
            </div>
          </div>
          <div className="composer login-composer" aria-hidden="true">
            <span>로그인하면 대화를 시작할 수 있어요</span>
            <span className="send"><Icon name="send" size={20} /></span>
          </div>
        </div>
      </div>
    </div>
  )
}
