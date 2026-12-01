/** 뚝딱에서 만든 자료(변형문제, 워크북): 결과 카드와, 휴대폰에서 문항을 넘겨 보는 화면. */
import { useEffect, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { get, type Json } from './api'
import { Icon } from './ui'

const CIRCLED = '①②③④⑤⑥⑦⑧⑨⑩'

/** 뚝딱의 지문에는 밑줄(<u>)과 굵은 글씨(<b>)만 올 수 있다. 그 둘만 살리고 나머지는 글자로 보여 준다(HTML 로 넣지 않는다). */
function Marked({ text }: { text: string }) {
  const out: ReactNode[] = []
  const re = /<(u|b)>([\s\S]*?)<\/\1>/g
  let last = 0
  for (let m = re.exec(text); m; m = re.exec(text)) {
    if (m.index > last) out.push(text.slice(last, m.index))
    out.push(m[1] === 'u' ? <u key={m.index}>{m[2]}</u> : <b key={m.index}>{m[2]}</b>)
    last = m.index + m[0].length
  }
  if (last < text.length) out.push(text.slice(last))
  return <>{out}</>
}

/** 문항 하나. short 면 카드 안의 맛보기(지문 앞부분만). */
export function Question({ q, short = false, answer = false }: { q: Json; short?: boolean; answer?: boolean }) {
  const passage: string = short && q.passage?.length > 220 ? `${q.passage.slice(0, 220)}…` : q.passage ?? ''
  const lines: string[] = short ? (q.lines ?? []).slice(0, 4) : q.lines ?? []
  return (
    <div className="question">
      <p className="q-head"><b>{q.no}.</b> {q.instruction || q.type}</p>
      {passage && <p className="q-passage"><Marked text={passage} /></p>}
      {q.passage_sub && !short && <p className="q-passage sub"><Marked text={q.passage_sub} /></p>}
      {q.word_bank?.length > 0 && !short && <p className="q-box">〈보기〉 {q.word_bank.join(' / ')}</p>}
      {q.condition && !short && <p className="q-box">〈조건〉 {q.condition}</p>}
      {q.choices?.length > 0 && (
        <ol className="q-choices">{q.choices.map((c: string, i: number) => <li key={i}><span>{CIRCLED[i] ?? `${i + 1}.`}</span><Marked text={c} /></li>)}</ol>
      )}
      {lines.length > 0 && <ul className="q-lines">{lines.map((l, i) => <li key={i}>{l}</li>)}</ul>}
      {answer && (q.answer || q.explanation) && (
        <div className="q-answer">
          {q.answer && <p><b>정답</b> {q.choices?.length && /^\d+$/.test(q.answer) ? CIRCLED[Number(q.answer) - 1] ?? q.answer : q.answer}</p>}
          {q.explanation && <p>{q.explanation}</p>}
        </div>
      )}
    </div>
  )
}

/** 다 만든 자료의 결과 카드: 몇 개가 됐는지, 첫 문항, 뚝딱에서 열기와 문항 넘겨 보기. */
export function GenResultCard({ o, taskId }: { o: Json; taskId: number }) {
  const [viewing, setViewing] = useState(false)
  if (!o) return null
  const made: number = o.made ?? 0
  const sub = made > 0
    ? `${made}${o.unit}${(o.material ?? o.kind) === 'variant' ? ' · 정답과 해설 포함' : ''}${o.missing > 0 ? ` · ${o.missing}${o.unit}은 만들지 못했어요` : ''}`
    : '만들어진 자료가 없어요'
  return (
    <div className={`card done-card gen-result ${made ? '' : 'undone'}`}>
      <div className="card-title">
        <span className={`check ${made ? '' : 'off'}`}><Icon name={made ? 'check' : 'close'} size={15} /></span>
        <div><b>{o.title}</b><small className="muted">{sub}</small></div>
      </div>
      {o.reasons?.length > 0 && <small className="muted reasons">{o.reasons.join(' ')}</small>}
      {made > 0 && o.first && <div className="card-detail"><Question q={o.first} short /></div>}
      {(o.charged > 0 || o.refunded > 0) && (
        <small className="muted">크레딧 {Number(o.net).toLocaleString()} 사용{o.refunded > 0 ? ` (${Number(o.refunded).toLocaleString()} 환불)` : ''}{o.balance != null ? ` · 남은 크레딧 ${Number(o.balance).toLocaleString()}` : ''}</small>
      )}
      {made > 0 && (
        <div className="card-actions">
          {o.url && <a className="pill white" href={o.url} target="_blank" rel="noreferrer">뚝딱에서 열기</a>}
          <button type="button" className="pill black" onClick={() => setViewing(true)}>문항 넘겨 보기</button>
        </div>
      )}
      {viewing && <Viewer taskId={taskId} title={o.title} url={o.url} onClose={() => setViewing(false)} />}
    </div>
  )
}

/** 문항을 한 장씩 넘겨 본다. 뚝딱 웹의 문제지 화면은 휴대폰에서 열리지 않아서 이 앱 안에 둔다. */
function Viewer({ taskId, title, url, onClose }: { taskId: number; title: string; url?: string; onClose: () => void }) {
  const [items, setItems] = useState<Json[] | null>(null)
  const [error, setError] = useState('')
  const [i, setI] = useState(0)
  const [answer, setAnswer] = useState(false)
  useEffect(() => {
    get(`/api/generations/${taskId}/items`).then((d) => setItems(d.items)).catch((e) => {
      const m = /\{"detail":"([^"]+)"/.exec(String(e))
      setError(m ? m[1] : '문항을 읽어 오지 못했어요. 잠시 뒤에 다시 열어 주세요.')
    })
  }, [taskId])
  const host = document.querySelector('.app')
  if (!host) return null
  const q = items?.[i]
  const go = (d: number) => { setI((n) => Math.min(Math.max(n + d, 0), (items?.length ?? 1) - 1)); setAnswer(false) }
  return createPortal(
    <div className="viewer" role="dialog" aria-label="문항 넘겨 보기">
      <header>
        <button type="button" className="round-btn" aria-label="닫기" onClick={onClose}><Icon name="close" /></button>
        <div><b>{title}</b><small className="muted">{items ? `${items.length ? i + 1 : 0} / ${items.length}` : '불러오는 중…'}{q?.type ? ` · ${q.type}` : ''}</small></div>
      </header>
      <div className="viewer-body">
        {error && <p className="empty">{error}</p>}
        {items && items.length === 0 && !error && <p className="empty">볼 수 있는 문항이 없어요.</p>}
        {q && <Question q={q} answer={answer} />}
        {q && (q.answer || q.explanation) && (
          <button type="button" className="text-btn" onClick={() => setAnswer(!answer)}>{answer ? '정답과 해설 접기' : '정답과 해설 보기'}</button>
        )}
      </div>
      <footer>
        <button type="button" className="pill white" disabled={!items || i === 0} onClick={() => go(-1)}>이전</button>
        {url && <a className="text-btn" href={url} target="_blank" rel="noreferrer">뚝딱에서 열기</a>}
        <button type="button" className="pill black" disabled={!items || i >= items.length - 1} onClick={() => go(1)}>다음</button>
      </footer>
    </div>,
    host,
  )
}
