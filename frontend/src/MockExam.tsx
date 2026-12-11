/** 동형모의고사: 확인 카드 안에서 유형별 문항 수와 난이도를 고치는 주문서, 결과 카드의 학교 시험지 양식 PDF 단추. */
import { useEffect, useState } from 'react'
import { get, send, type Json } from './api'
import { useHold } from './fresh'

/** 서버가 돌려준 오류에서 선생님께 보일 말만 꺼낸다. */
function detailOf(e: unknown, fallback: string): string {
  const m = /^\d+ (.*)$/s.exec(String((e as Error)?.message ?? ''))
  try { return (JSON.parse(m?.[1] ?? '').detail as string) || fallback } catch { return fallback }
}

/**
 * 확인 카드의 '바꾸기'. 유형마다 문항 수를 더하고 빼고, 난이도를 고른다. 합계와 크레딧은 고치는 대로 바로 보인다.
 * '고친 대로 다시 보기'를 누르면 서버가 고친 값으로 카드를 다시 준비해 대화에 띄운다(크레딧은 서버가 다시 계산한다). 여기서는 아무것도 차감되지 않는다.
 */
export function MockFixForm({ a, onClose, onChange }: { a: Json; onClose: () => void; onChange: () => void }) {
  const form = a.form as { types: Json[]; difficulty: string; levels: string[]; rate: number; balance: number; max: number }
  const [counts, setCounts] = useState<number[]>(() => form.types.map((t) => t.count))
  const [level, setLevel] = useState(form.difficulty)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  useHold()      // 고치던 것은 화면에만 있다. 창이 열려 있는 동안에는 화면을 새로 고치지 않는다
  const total = counts.reduce((x, y) => x + y, 0)
  const credits = total * form.rate
  const changed = level !== form.difficulty || counts.some((n, i) => n !== form.types[i].count)
  const short = form.rate > 0 && credits > form.balance
  const bump = (i: number, d: number) => setCounts((cur) => cur.map((n, k) => (k === i ? Math.max(0, Math.min(form.max, n + d)) : n)))
  const submit = async () => {
    setBusy(true); setErr('')
    try {
      await send(`/api/approvals/${a.id}/mock-fix`, 'POST', { types: form.types.map((t, i) => ({ type_id: t.type_id, count: counts[i] })), difficulty: level })
      onChange()
      onClose()
    } catch (e) { setErr(detailOf(e, '고친 값으로 다시 준비하지 못했어요. 대화로 말씀해 주세요.')) }
    setBusy(false)
  }
  const cancel = async () => {
    setBusy(true)
    try {
      await send(`/api/approvals/${a.id}/reject?declined=true`)
    } catch (e) {      // 닫지 못했다. 칸을 잠근 채 두지 않고 다시 누를 수 있게 한다
      setErr(detailOf(e, '카드를 닫지 못했어요. 한 번 더 눌러 주세요.'))
      setBusy(false)
    }
    onChange()
  }
  return (
    <div className="card-detail setup-fix mock-fix">
      <b className="h">유형별 문항 수</b>
      <ul className="mock-types">
        {form.types.map((t, i) => (
          <li key={t.type_id} className={counts[i] ? '' : 'zero'}>
            <span className="name">{t.label}<small className="muted">기출 {t.observed}문항</small></span>
            <span className="stepper">
              <button type="button" aria-label={`${t.label} 한 문항 줄이기`} disabled={busy || counts[i] <= 0} onClick={() => bump(i, -1)}>−</button>
              <b aria-label={`${t.label} 문항 수`}>{counts[i]}</b>
              <button type="button" aria-label={`${t.label} 한 문항 늘리기`} disabled={busy || total >= form.max} onClick={() => bump(i, 1)}>＋</button>
            </span>
          </li>
        ))}
      </ul>
      <b className="h">난이도</b>
      <div className="seg">{form.levels.map((l) => <button key={l} type="button" className={level === l ? 'on' : ''} aria-pressed={level === l} disabled={busy} onClick={() => setLevel(l)}>{l}</button>)}</div>
      <div className={`mock-total ${short || total < 1 ? 'bad' : ''}`} role="status">
        모두 {total}문항{form.rate > 0 ? ` · ${credits.toLocaleString()}크레딧 · ${short ? `잔액이 ${(credits - form.balance).toLocaleString()}크레딧 모자라요` : `남는 크레딧 ${(form.balance - credits).toLocaleString()}`}` : ''}
      </div>
      {err && <div className="warn-line" role="alert">{err}</div>}
      <small className="muted">말로 고쳐도 돼요. 예: “어법 2문항 줄이고 빈칸 2문항 늘려 줘”. 한 번에 {form.max}문항까지 만들어요.</small>
      <div className="card-actions">
        <button type="button" className="pill white" disabled={busy} onClick={onClose}>닫기</button>
        <button type="button" className="pill black" disabled={busy || !changed || total < 1 || total > form.max || short} onClick={submit}>{busy ? '다시 준비하는 중…' : '고친 대로 다시 보기'}</button>
      </div>
      <button type="button" className="text-btn" disabled={busy} onClick={cancel}>이번에는 만들지 않을게요</button>
    </div>
  )
}

/**
 * 결과 카드의 '학교 시험지 양식 PDF 받기'. 뚝딱이 그 학교 시험지의 양식으로 짠 PDF 를 만들어 두었을 때만 보인다.
 * 그 PDF 는 만들기가 끝나고 몇 분 뒤에 생기므로, 아직이면 조금씩 다시 물어본다. 없으면 아무것도 보이지 않는다.
 */
export function SchoolPaperButton({ taskId }: { taskId: number }) {
  const [paper, setPaper] = useState<Json | null>(null)
  useEffect(() => {
    let alive = true
    let tries = 0
    let timer = 0
    const ask = () => get<Json>(`/api/mock-exams/${taskId}/school-paper`).then((p) => {
      if (!alive) return
      setPaper(p)
      if (p.status === 'waiting' && (tries += 1) < 12) timer = window.setTimeout(ask, 30000)
    }).catch(() => {})
    ask()
    return () => { alive = false; window.clearTimeout(timer) }
  }, [taskId])
  if (paper?.status !== 'ready') return null
  // 뚝딱의 주소를 바로 걸지 않는다. 누른 때에 서버가 다시 확인한다(문항을 고친 뒤에는 이 PDF 가 옛 문항이다)
  return <a className="pill white school-paper" href={`/api/mock-exams/${taskId}/school-paper/file`} target="_blank" rel="noreferrer">학교 시험지 양식 PDF 받기{paper.pages ? ` (${paper.pages}쪽)` : ''}</a>
}
