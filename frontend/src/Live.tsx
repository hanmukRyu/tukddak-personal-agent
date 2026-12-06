/** 비서가 쓰는 브라우저를 우리 화면 안에서 직접 조작하는 화면. */
import { useEffect, useRef, useState, type FormEvent, type MouseEvent, type WheelEvent } from 'react'
import { createPortal } from 'react-dom'
import { get, send, type Json } from './api'
import { Icon } from './ui'
import { useHold } from './fresh'

const KEYS: [string, string][] = [['Backspace', '지우기'], ['Enter', 'Enter'], ['Tab', '다음 칸']]

/**
 * 비서가 쓰던 브라우저의 화면을 보여 주고, 누르기·글자·키·내리기를 그 브라우저에 옮긴다.
 * 캡차, 2단계 인증, 새 기기 등록처럼 선생님이 직접 해야 하는 일을 여기서 한다. 끝나면 '다 했어요'를 누른다.
 */
export function LiveView({ live, title, hint, doneLabel = '다 했어요', onDone, onClose }: {
  live: string; title: string; hint?: string; doneLabel?: string; onDone: () => Promise<void> | void; onClose: () => void
}) {
  const [src, setSrc] = useState('')
  const [where, setWhere] = useState('')
  const [gone, setGone] = useState(false)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  useHold()      // 선생님이 이 창에서 직접 하고 있는 일은 화면을 새로 고치면 끊긴다
  const [secret, setSecret] = useState(false)      // 브라우저에서 고른 칸이 비밀번호 칸이다. 넣는 글자를 가려서 보여 준다
  const img = useRef<HTMLImageElement>(null)
  const last = useRef('')
  const wheel = useRef(0)

  useEffect(() => {
    let stop = false
    const tick = async () => {
      while (!stop) {
        try {
          const r = await fetch(`/api/live/${live}/frame?t=${Date.now()}`)
          if (r.status === 404) { setGone(true); return }
          if (r.ok) {
            const url = URL.createObjectURL(await r.blob())
            if (last.current) URL.revokeObjectURL(last.current)
            last.current = url
            setSrc(url)
          }
        } catch { /* 잠깐 끊겼으면 다음 차례에 다시 받는다 */ }
        await new Promise((ok) => setTimeout(ok, 350))
      }
    }
    tick()
    const t = setInterval(() => { get(`/api/live/${live}`).then((s) => { setWhere(s.url ? new URL(s.url).hostname : ''); setSecret(!!s.secret) }).catch(() => {}) }, 2500)
    return () => { stop = true; clearInterval(t); if (last.current) URL.revokeObjectURL(last.current) }
  }, [live])

  const input = (ev: Json) => send(`/api/live/${live}/input`, 'POST', ev).then((r: Json) => { if (r.ok) setSecret(!!r.secret) }).catch(() => {})
  const click = (e: MouseEvent<HTMLImageElement>) => {
    const el = img.current
    if (!el || !el.naturalWidth) return
    const box = el.getBoundingClientRect()
    const k = el.naturalWidth / box.width
    input({ type: 'click', x: (e.clientX - box.left) * k, y: (e.clientY - box.top) * k })
  }
  const onWheel = (e: WheelEvent) => {
    const now = Date.now()
    if (now - wheel.current < 200) return
    wheel.current = now
    input({ type: 'scroll', dy: e.deltaY > 0 ? 400 : -400 })
  }
  const type = (e: FormEvent) => {
    e.preventDefault()
    if (text) { input({ type: 'text', text }); setText('') } else input({ type: 'key', key: 'Enter' })
  }
  const done = async () => { setBusy(true); try { await onDone() } finally { setBusy(false) } }

  const host = document.querySelector('.app')
  if (!host) return null
  return createPortal(
    <div className="viewer live" role="dialog" aria-label={title}>
      <header>
        <button type="button" className="round-btn" aria-label="닫기" onClick={onClose}><Icon name="close" /></button>
        <div><b>{title}</b><small className="muted">{where || '비서가 쓰는 브라우저'}</small></div>
      </header>
      <div className="live-body">
        {hint && <p className="hint">{hint}</p>}
        {gone ? <p className="empty">기다리는 동안 브라우저가 닫혔어요. 닫고 한 번 더 시켜 주세요.</p> : (
          <div className="live-screen" onWheel={onWheel}>
            {src ? <img ref={img} src={src} alt="비서가 쓰는 브라우저 화면" onClick={click} draggable={false} /> : <p className="empty">화면을 불러오는 중…</p>}
          </div>
        )}
      </div>
      {!gone && (
        <div className="live-keys">
          <form className="inline-form" onSubmit={type}>
            {/* 여기에 친 글자는 화면에서 고른 칸으로 들어간다. 이 앱의 대화나 기록에는 남지 않는다. */}
            <input type={secret ? 'password' : 'text'} value={text} onChange={(e) => setText(e.target.value)} placeholder={secret ? '비밀번호 칸이에요. 넣는 글자를 가려요' : '화면의 칸을 누른 뒤 여기에 쓰세요'} autoComplete="off" autoCapitalize="off" aria-label="화면에 넣을 글자" />
            <button type="submit" className="pill white">넣기</button>
          </form>
          <div className="chips">
            {KEYS.map(([k, label]) => <button key={k} type="button" onClick={() => input({ type: 'key', key: k })}>{label}</button>)}
            <button type="button" onClick={() => input({ type: 'scroll', dy: -400 })}>위로</button>
            <button type="button" onClick={() => input({ type: 'scroll', dy: 400 })}>아래로</button>
            <button type="button" onClick={() => input({ type: 'back' })}>앞 화면</button>
          </div>
        </div>
      )}
      <footer>
        <small className="muted">여기서 하신 일은 비서가 그대로 이어받아요.</small>
        <button type="button" className="pill black" disabled={busy || gone} onClick={done}>{busy ? '확인하는 중…' : doneLabel}</button>
      </footer>
    </div>,
    host,
  )
}
