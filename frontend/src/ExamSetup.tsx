import { useEffect, useState } from 'react'
import { get, send, type Json } from './api'
import { Icon } from './ui'
import { useHold } from './fresh'

/** 서버가 돌려준 오류에서 선생님께 보일 말만 꺼낸다. */
function detailOf(e: unknown, fallback: string): string {
  const m = /^\d+ (.*)$/s.exec(String((e as Error)?.message ?? ''))
  try { return (JSON.parse(m?.[1] ?? '').detail as string) || fallback } catch { return fallback }
}

const LEVELS = ['상', '중', '하']

/**
 * 기출 분석을 기억해 둔 학교·학년 세팅. 분석이 끝나면 선생님이 누르지 않아도 이미 기억돼 있고, 이 카드는 그것을 보여 준다.
 * 난이도와 유형을 눌러 고치면 바로 저장되고, 다음에 만들 때부터 쓰인다. '기억에서 지우기'를 누르면 평소 조합으로 돌아간다.
 */
export function ExamSetupCard({ id, onPick }: { id: number; onPick?: (text: string) => void }) {
  const [s, setS] = useState<Json | null>(null)
  const [state, setState] = useState<'loading' | 'ok' | 'gone' | 'error'>('loading')
  const [saving, setSaving] = useState(false)
  const [note, setNote] = useState('')
  useEffect(() => {
    let alive = true
    get<Json>(`/api/exam-setups/${id}`)
      .then((v) => { if (alive) { setS(v); setState('ok') } })
      .catch((e) => { if (alive) setState(String(e).includes('404') ? 'gone' : 'error') })
    return () => { alive = false }
  }, [id])
  if (state === 'loading') return <div className="card setup-card"><small className="muted">기억해 둔 세팅을 불러오는 중…</small></div>
  if (state === 'error') return <div className="card setup-card"><small className="muted">세팅을 불러오지 못했어요. 잠시 뒤에 다시 열어 주세요.</small></div>
  if (state === 'gone' || !s) {
    return (
      <div className="card done-card undone">
        <div className="card-title"><span className="check"><Icon name="close" size={15} /></span><b>기억에서 지웠어요</b></div>
        <small className="muted">다음에 만들 때는 평소 조합으로 잡아요. 뚝딱에 올린 기출과 폴더는 그대로 있어요.</small>
      </div>
    )
  }
  const types: Json[] = s.types
  const on: number[] = types.filter((t) => t.on).map((t) => t.type_id)
  // 누를 때마다 서버의 지금 값을 다시 읽고 거기에 이번에 누른 것만 얹는다. 이 카드가 뜬 뒤에 말로 고쳤거나 다른 카드에서 고친 것을 옛 값으로 덮어쓰지 않는다.
  const save = async (change: (now: Json) => { type_ids?: number[]; difficulties?: string[] } | string) => {
    setSaving(true); setNote('')
    try {
      const now = await get<Json>(`/api/exam-setups/${id}`)
      const body = change(now)
      if (typeof body === 'string') { setS(now); setNote(body) } else setS(await send<Json>(`/api/exam-setups/${id}`, 'PATCH', body))
    } catch (e) {
      if (String(e).includes('404')) setState('gone')
      else setNote(detailOf(e, '저장하지 못했어요. 잠시 뒤에 다시 눌러 주세요.'))
    }
    setSaving(false)
  }
  const toggleType = (t: Json) => save((now) => {
    const cur: number[] = (now.types as Json[]).filter((x) => x.on).map((x) => x.type_id)
    const next = t.on ? cur.filter((i) => i !== t.type_id) : cur.includes(t.type_id) ? cur : [...cur, t.type_id]
    return next.length ? { type_ids: next } : '유형은 하나 이상 켜 두어야 해요.'
  })
  const toggleLevel = (d: string) => save((now) => {
    const cur: string[] = now.difficulties
    const want = !s.difficulties.includes(d)
    const next = LEVELS.filter((x) => (x === d ? want : cur.includes(x)))
    return next.length ? { difficulties: next } : '난이도는 하나 이상 켜 두어야 해요.'
  })
  const forget = async () => {
    setSaving(true)
    try { await send(`/api/exam-setups/${id}`, 'DELETE'); setState('gone') } catch { setNote('지우지 못했어요. 잠시 뒤에 다시 눌러 주세요.') }
    setSaving(false)
  }
  // 한 번 나온 유형은 따로 모아 꺼 둔 채 보여 준다. 근거가 약해 모두 켠 세팅(weak)에서는 나누지 않는다.
  const once = (t: Json) => !s.weak && t.count === 1
  const main = types.filter((t) => !once(t))
  const rare = types.filter(once)
  const chip = (t: Json) => (
    <button key={t.type_id} type="button" className={`${t.on ? 'on' : 'off'} ${t.open_ended ? 'oe' : ''}`} aria-pressed={t.on} disabled={saving} onClick={() => toggleType(t)}>
      {t.label}{t.count > 0 && <i>{t.count}</i>}
    </button>
  )
  return (
    <div className="card setup-card" data-setup={id}>
      <div className="card-title">
        <span className="check"><Icon name="check" size={15} /></span>
        <div><b>{s.folder} 세팅으로 기억했어요</b><small className="muted">{s.basis}{s.edited ? ' · 고친 값이 있어요' : ''}</small></div>
      </div>
      {(s.warnings as string[]).map((w, i) => <div key={i} className="warn-line">{w}</div>)}
      <div className="card-detail setup-part">
        <b className="h">난이도</b>
        <div className="seg">
          {LEVELS.map((d) => <button key={d} type="button" className={s.difficulties.includes(d) ? 'on' : ''} aria-pressed={s.difficulties.includes(d)} disabled={saving} onClick={() => toggleLevel(d)}>{d}</button>)}
        </div>
        <ul className="basis">{(s.why_difficulty as string[]).map((w, i) => <li key={i}>{w}</li>)}</ul>
      </div>
      <div className="card-detail setup-part">
        <b className="h">문제 유형 {on.length}가지</b>
        <div className="tchips">{main.map(chip)}</div>
        {rare.length > 0 && (
          <>
            <b className="h">한 번 나온 유형 (꺼 둠)</b>
            <div className="tchips">{rare.map(chip)}</div>
          </>
        )}
        <ul className="basis">{(s.why_types as string[]).map((w, i) => <li key={i}>{w}</li>)}</ul>
        <small className="muted">파란 테두리는 서술형이에요. 숫자는 이 기출에 나온 문항 수예요.</small>
      </div>
      {note && <small role="alert" className="muted">{note}</small>}
      <div className="card-actions">
        <button type="button" className="pill white" disabled={saving} onClick={forget}>기억에서 지우기</button>
        {s.weak && onPick && <button type="button" className="pill black" disabled={saving} onClick={() => onPick('기출 한 부 더 올릴게')}>한 부 더 올리기</button>}
      </div>
    </div>
  )
}

const EXAMS: [number, string][] = [[1, '중간'], [1, '기말'], [2, '중간'], [2, '기말']]

/** 기출 확인 카드의 '고치기'. 고친 값으로 서버가 카드를 다시 준비해 대화에 띄운다. 학교는 뚝딱의 학교 목록에서 다시 찾는다. */
export function SetupFixForm({ a, onClose, onChange }: { a: Json; onClose: () => void; onChange: () => void }) {
  const row = (k: string): string => ((a.rows as [string, string][] | undefined)?.find(([key]) => key === k)?.[1] ?? '')
  const school0 = row('학교').split('\n')[0]
  const grade0 = Number(/([1-3])학년/.exec(row('학년'))?.[1] ?? 0)
  const sem0 = Number(/([12])학기/.exec(row('시험'))?.[1] ?? 0)
  const exam0 = /중간|기말/.exec(row('시험'))?.[0] ?? ''
  const [school, setSchool] = useState(school0)
  const [grade, setGrade] = useState(grade0)
  const [sem, setSem] = useState(sem0)
  const [exam, setExam] = useState(exam0)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  useHold()      // 고치던 것은 화면에만 있다. 창이 열려 있는 동안에는 화면을 새로 고치지 않는다
  const changed = school.trim() !== school0 || grade !== grade0 || sem !== sem0 || exam !== exam0
  const submit = async () => {
    setBusy(true); setErr('')
    try {
      await send(`/api/approvals/${a.id}/fix`, 'POST', {
        ...(school.trim() && school.trim() !== school0 ? { school: school.trim() } : {}),
        ...(grade && grade !== grade0 ? { grade } : {}), ...(sem && sem !== sem0 ? { semester: sem } : {}), ...(exam && exam !== exam0 ? { exam } : {}),
      })
      onChange()
      onClose()
    } catch (e) { setErr(detailOf(e, '고친 값으로 다시 준비하지 못했어요. 대화로 말씀해 주세요.')) }
    setBusy(false)
  }
  const cancel = async () => {
    setBusy(true)
    try { await send(`/api/approvals/${a.id}/reject?declined=true`) } catch (e) { console.warn(String(e)) }
    onChange()
  }
  return (
    <div className="card-detail setup-fix">
      <b className="h">읽은 내용 고치기</b>
      <label className="field"><span>학교</span>
        <input value={school} onChange={(e) => setSchool(e.target.value)} placeholder="학교 이름" aria-label="학교" />
        <small className="muted">뚝딱의 학교 목록에서 찾아요</small>
      </label>
      <div className="field"><span>학년</span>
        <div className="seg">{[1, 2, 3].map((g) => <button key={g} type="button" className={grade === g ? 'on' : ''} aria-pressed={grade === g} onClick={() => setGrade(g)}>{g}학년</button>)}</div>
      </div>
      <div className="field"><span>시험</span>
        <div className="seg">{EXAMS.map(([n, e]) => <button key={`${n}${e}`} type="button" className={sem === n && exam === e ? 'on' : ''} aria-pressed={sem === n && exam === e} onClick={() => { setSem(n); setExam(e) }}>{n}학기 {e}</button>)}</div>
      </div>
      {err && <div className="warn-line" role="alert">{err}</div>}
      <small className="muted">말로 고쳐도 돼요. 예: “2학년이 아니라 1학년이야”.</small>
      <div className="card-actions">
        <button type="button" className="pill white" disabled={busy} onClick={onClose}>닫기</button>
        <button type="button" className="pill black" disabled={busy || !changed} onClick={submit}>{busy ? '다시 준비하는 중…' : '고친 대로 다시 보기'}</button>
      </div>
      <button type="button" className="text-btn" disabled={busy} onClick={cancel}>이 시험지로는 세팅하지 않을게요</button>
    </div>
  )
}
