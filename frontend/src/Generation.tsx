/** 뚝딱에서 만든 자료(변형문제, 워크북, 동형모의고사): 결과 카드와, 휴대폰에서 문항을 넘겨 보는 화면. */
import { useEffect, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { get, streamPost, type Json } from './api'
import { Icon } from './ui'
import { holdFor } from './fresh'
import { SchoolPaperButton } from './MockExam'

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

type Format = 'pdf' | 'hwpx'
const FILE_LABEL: Record<Format, string> = { pdf: 'PDF', hwpx: '한글 파일' }

/** 파일 받기(PDF, 한글). 서버가 뚝딱의 내보내기를 실행해 파일을 만든 뒤(10~20초) 그 주소로 가서 받는다. 만드는 동안 지금 하는 일과 걸린 시간을 보여 준다.
 *  파일은 서버가 첨부로 내주므로 화면은 넘어가지 않는다. 브라우저 안에서 만든 파일을 저장하는 방식은 앱 안 브라우저에서 자주 막혀서 쓰지 않는다. */
export function FileButton({ taskId, draftId, format, className = 'pill white', label, options }: {
  /** 뚝딱에서 만든 자료의 맡긴 일 번호. 대화에서 글로 써 드린 자료는 이것 대신 draftId 로 받는다(PDF 만). */
  taskId?: number; draftId?: number; format: Format; className?: string; label?: string
  /** 이번 파일에만 다르게 할 설정(표지, 정답지, 판형, 글자 크기, 표지 제목 …). 없으면 뚝딱이 그 자료에 쓰는 설정 그대로다. */
  options?: Record<string, boolean | number | string>
}) {
  const [state, setState] = useState<'idle' | 'making' | 'done' | 'error'>('idle')
  const [note, setNote] = useState('')
  const [sec, setSec] = useState(0)
  useEffect(() => {
    if (state !== 'making') return
    const started = Date.now()
    const t = window.setInterval(() => setSec(Math.round((Date.now() - started) / 1000)), 1000)
    return () => window.clearInterval(t)
  }, [state])
  const name = FILE_LABEL[format]
  const go = async () => {
    if (state === 'making') return
    setState('making'); setSec(0); setNote(draftId ? 'PDF 로 옮기는 중' : '뚝딱에 부탁하는 중')
    const fail = (message: string) => { setNote(message); setState('error') }
    try {
      let finished = false
      await streamPost(draftId ? `/api/drafts/${draftId}/pdf` : `/api/generations/${taskId}/${format}`, (ev) => {
        if (ev.step) setNote(ev.step)
        if (ev.error) { finished = true; fail(ev.error) }
        if (ev.done) {
          finished = true
          setNote(`${ev.pages ? `${ev.pages}쪽 · ` : ''}내려받기를 시작했어요`)
          setState('done')
          holdFor(15_000)      // 내려받기가 시작될 때까지 화면을 새로 고치지 않는다(새로 고치면 막 시작한 내려받기가 끊긴다)
          window.location.assign(ev.url)
        }
      }, options)
      if (!finished) fail(`${name}을 받아 오다가 연결이 끊겼어요. 다시 눌러 주세요.`)
    } catch (e) {
      const m = /\{"detail":"([^"]+)"/.exec(String(e))
      fail(m ? m[1] : `${name}을 만들지 못했어요. 잠시 뒤에 다시 해 주세요.`)
    }
  }
  return (
    <>
      <button type="button" className={className} disabled={state === 'making'} data-format={format} onClick={go}>
        {state === 'making' ? `${name} 만드는 중…` : label ?? `${name} 받기`}
      </button>
      {state === 'making' && <small className="muted file-note" role="status" data-state="making">{name} · {note} ({sec}초)</small>}
      {state === 'done' && <small className="muted file-note" role="status" data-state="done">{name} · {note}</small>}
      {state === 'error' && <small className="err file-note" role="alert" data-state="error">{note}</small>}
    </>
  )
}

/** 대화에서 파일을 부탁했을 때 붙는 받기 카드. */
export function FileCard({ c }: { c: Json }) {
  return (
    <div className="card done-card file-card">
      <div className="card-title">
        <span className="box"><Icon name="note" size={18} /></span>
        <div><b>{c.title}</b><small className="muted">{c.sub}</small></div>
      </div>
      <div className="card-actions solo">
        {c.draft_id
          ? <FileButton draftId={c.draft_id} format="pdf" className="pill black" />
          : <FileButton taskId={c.task_id} format={c.format === 'hwpx' ? 'hwpx' : 'pdf'} options={c.options} className="pill black" />}
      </div>
    </div>
  )
}

/** 다 만든 자료의 결과 카드: 몇 개가 됐는지, 첫 문항, 문항 넘겨 보기, 파일 받기(PDF, 한글), 뚝딱에서 열기.
 *  한글 파일은 변형문제와 동형모의고사에 있다(뚝딱이 워크북을 한글 파일로 내보내지 않는다).
 *  동형모의고사는 뚝딱이 학교 시험지 양식으로 짠 PDF 를 만들어 두었을 때 그것을 받는 단추가 하나 더 붙는다. */
export function GenResultCard({ o, taskId }: { o: Json; taskId: number }) {
  const [viewing, setViewing] = useState(false)
  if (!o) return null
  const made: number = o.made ?? 0
  const material: string = o.material ?? o.kind
  const hwpx = material === 'variant' || material === 'mock'
  const sub = made > 0
    ? `${made}${o.unit}${hwpx ? ' · 정답과 해설 포함' : ''}${o.missing > 0 ? ` · ${o.missing}${o.unit}은 만들지 못했어요` : ''}`
    : '만들어진 자료가 없어요'
  return (
    <div className={`card done-card gen-result ${made ? '' : 'undone'}`}>
      <div className="card-title">
        <span className={`check ${made ? '' : 'off'}`}><Icon name={made ? 'check' : 'close'} size={15} /></span>
        <div><b>{o.title}</b><small className="muted">{sub}</small></div>
      </div>
      {o.reasons?.length > 0 && <small className="muted reasons">{o.reasons.join(' ')}</small>}
      {made > 0 && <ReviewNote r={o.review} unit={o.unit} />}
      {made > 0 && o.first && <div className="card-detail"><Question q={o.first} short /></div>}
      {(o.charged > 0 || o.refunded > 0) && (
        <small className="muted">크레딧 {Number(o.net).toLocaleString()} 사용{o.refunded > 0 ? ` (${Number(o.refunded).toLocaleString()} 환불)` : ''}{o.balance != null ? ` · 남은 크레딧 ${Number(o.balance).toLocaleString()}` : ''}</small>
      )}
      {made > 0 && (
        <div className="card-actions files">
          <FileButton taskId={taskId} format="pdf" />
          {hwpx && <FileButton taskId={taskId} format="hwpx" />}
          {material === 'mock' && !o.items_edited && <SchoolPaperButton taskId={taskId} />}{/* 문항을 고친 뒤에는 그 PDF 가 옛 문항이다 */}
          <button type="button" className="pill black" onClick={() => setViewing(true)}>문항 넘겨 보기</button>
        </div>
      )}
      {made > 0 && o.url && <a className="text-btn open-web" href={o.url} target="_blank" rel="noreferrer">뚝딱에서 열기 (PC)</a>}
      {viewing && <Viewer taskId={taskId} title={o.title} url={o.url} hwpx={hwpx} onClose={() => setViewing(false)} />}
    </div>
  )
}

/** 만든 문항을 풀어 본 결과: 선생님이 한 번 봐야 할 문항과 그 까닭. 틀렸다고 하지 않고 확인해 달라고 한다(풀어 본 쪽도 틀릴 수 있다).
 *  보류가 없으면 몇 문항을 풀어 봤는지만 적는다. 풀어 보지 않은 문항이 있으면 그것도 적는다(다 봤다고 읽히지 않게). */
export function ReviewNote({ r, unit }: { r?: Json; unit: string }) {
  if (!r) return null
  const held: Json[] = r.held ?? []
  const rest: number = (r.skipped ?? 0) + (r.unsure ?? 0)
  if (held.length === 0) {
    if (!r.solved) return null
    return <small className="muted review-line">객관식 {r.solved}{unit}을 풀어 봤고 정답표와 다른 답은 없었어요{rest > 0 ? ` · ${rest}${unit}은 풀어 보지 않았어요` : ''}</small>
  }
  return (
    <div className="review-held" role="note">
      <b>{held.length}{unit}은 한 번 확인해 주세요</b>
      <ul>{held.slice(0, 6).map((h) => <li key={h.no}><span>{h.no}번</span>{h.why}</li>)}</ul>
      {held.length > 6 && <small className="muted">그 밖에 {held.length - 6}{unit}이 더 있어요. 문항 넘겨 보기에서 볼 수 있어요.</small>}
      <small className="muted">정답표와 견줘 풀어 본 결과예요. 틀렸다는 뜻은 아니에요{rest > 0 ? ` · ${rest}${unit}은 풀어 보지 않았어요` : ''}</small>
    </div>
  )
}

/** 문항을 한 장씩 넘겨 본다. 뚝딱 웹의 문제지 화면은 휴대폰에서 열리지 않아서 이 앱 안에 둔다. */
function Viewer({ taskId, title, url, hwpx, onClose }: { taskId: number; title: string; url?: string; hwpx: boolean; onClose: () => void }) {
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
        {q?.check?.state === 'held' && (
          <div className="review-held" role="note">
            <b>한 번 확인해 주세요</b>
            <p>{q.check.why}</p>
            {q.check.note && <small className="muted">{q.check.note}</small>}
          </div>
        )}
        {q && <Question q={q} answer={answer} />}
        {q?.check?.state === 'ok' && <small className="muted review-line">풀어 보니 정답표와 같은 답이 나왔어요</small>}
        {q && (q.answer || q.explanation) && (
          <button type="button" className="text-btn" onClick={() => setAnswer(!answer)}>{answer ? '정답과 해설 접기' : '정답과 해설 보기'}</button>
        )}
      </div>
      <footer>
        <button type="button" className="pill white" disabled={!items || i === 0} onClick={() => go(-1)}>이전</button>
        {items && items.length > 0 ? (
          <span className="viewer-files">
            <FileButton taskId={taskId} format="pdf" className="text-btn" />
            {hwpx && <FileButton taskId={taskId} format="hwpx" className="text-btn" />}
          </span>
        ) : url && <a className="text-btn" href={url} target="_blank" rel="noreferrer">뚝딱에서 열기</a>}
        <button type="button" className="pill black" disabled={!items || i >= items.length - 1} onClick={() => go(1)}>다음</button>
      </footer>
    </div>,
    host,
  )
}
