/** 선생님이 보내는 자료(사진, PDF, 한글 파일): 올리기 버튼, 올리는 중·읽는 중을 보여 주는 칩, 보낸 자료, 자료로 한 일의 카드. */
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { get, send, shrinkImage, uploadFile, type Json } from './api'
import { Icon } from './ui'
import { hold } from './fresh'

export type Pending = {
  key: string
  name: string
  state: 'uploading' | 'reading' | 'ready' | 'failed' | 'removing' | 'removeFailed'
  progress: number          // 올라간 비율(0~1)
  id?: number               // 서버가 준 자료 번호
  kind?: string
  summary?: string          // 읽고 난 뒤의 한 줄("문제 3개 (21~23번)")
  note?: string
  error?: string            // 받지 못한 까닭과 대신 보낼 것
  image?: string            // 올리는 동안 보여 줄 그림(브라우저 안의 주소)
}

const MAX_FILES = 10
const ACCEPT = 'image/*,.pdf,.hwpx,.hwp,.txt'
const DELETE_ERROR = '자료를 지우지 못했어요. 다시 시도해 주세요.'

type Draft = { item: Pending; cancelled?: boolean; deleting?: boolean }

/** 고른 파일을 올리고 서버가 다 읽을 때까지 지켜본다. 보낸 파일은 삭제하지 않고 입력창에서만 비운다. */
export function useAttachments() {
  const [items, setItems] = useState<Pending[]>([])
  const drafts = useRef(new Map<string, Draft>())
  const nextKey = useRef(0)
  const alive = useRef(false)

  const sync = useCallback(() => {
    if (alive.current) setItems(Array.from(drafts.current.values(), (d) => d.item))
  }, [])
  const patch = useCallback((draft: Draft, fields: Partial<Pending>) => {
    draft.item = { ...draft.item, ...fields }
    sync()
  }, [sync])
  const forget = useCallback((draft: Draft) => {
    if (!drafts.current.delete(draft.item.key)) return
    if (draft.item.image) URL.revokeObjectURL(draft.item.image)
    sync()
  }, [sync])

  const discard = useCallback(async (draft: Draft) => {
    const { id, state, image } = draft.item
    if (draft.deleting) return
    draft.cancelled = true
    if (!id && state === 'failed') return forget(draft)
    if (image) URL.revokeObjectURL(image)
    patch(draft, { state: 'removing', image: undefined })
    if (!id) return  // POST가 이미 시작됐다면 응답에서 받은 ID로 지운다.
    draft.deleting = true
    try {
      await send(`/api/attachments/${id}`, 'DELETE')
      forget(draft)
    } catch (e) {
      if (alive.current) patch(draft, { state: 'removeFailed' })
      else {
        console.warn('화면을 떠난 뒤 미발송 자료를 지우지 못했어요.', id, e)
        forget(draft)
      }
    } finally {
      draft.deleting = false
    }
  }, [forget, patch])

  useEffect(() => {
    alive.current = true
    const current = drafts.current
    return () => {
      alive.current = false
      for (const draft of current.values()) void discard(draft)
    }
  }, [discard])

  const add = useCallback(async (files: File[]) => {
    const room = Math.max(0, MAX_FILES - drafts.current.size)
    const picked = files.slice(0, room)
    const put = (item: Omit<Pending, 'key'>): Draft => {
      const key = String(nextKey.current++)
      const draft = { item: { ...item, key } }
      drafts.current.set(key, draft)
      return draft
    }
    const fresh = picked.map((f) => put({
      name: f.name || '사진.jpg', state: 'uploading', progress: 0,
      image: f.type.startsWith('image/') ? URL.createObjectURL(f) : undefined,
    }))
    if (files.length > picked.length) {
      put({ name: `${files.length - picked.length}개는 못 넣었어요`, state: 'failed', progress: 0,
        error: `한 번에 ${MAX_FILES}개까지 보낼 수 있어요. 나머지는 다음 메시지로 보내 주세요.` })
    }
    sync()
    await Promise.all(picked.map(async (f, i) => {
      const draft = fresh[i]
      const active = () => !draft.cancelled && drafts.current.has(draft.item.key)
      try {
        const body = await shrinkImage(f)
        if (!active()) return forget(draft)
        const made = await uploadFile(body, draft.item.name, (r) => {
          if (active()) patch(draft, { progress: r })
        })
        if (draft.cancelled) {
          patch(draft, { id: made.id })
          return discard(draft)
        }
        patch(draft, { id: made.id, kind: made.kind, state: 'reading', progress: 1 })
        for (let n = 0; n < 220 && active(); n++) {      // 서버가 읽는 동안 지켜본다(보통 5~20초)
          await new Promise((r) => setTimeout(r, 800))
          if (!active()) return
          const now = await get<Json>(`/api/attachments/${made.id}`)
          if (!active()) return
          if (now.status === 'ready') return patch(draft, { state: 'ready', summary: now.summary, note: now.note })
          if (now.status !== 'reading') return patch(draft, { state: 'failed', error: now.error || '읽지 못했어요. 다시 보내 주세요.' })
        }
      } catch (e) {
        if (active()) patch(draft, { state: 'failed', error: e instanceof Error ? e.message : '올리지 못했어요. 다시 보내 주세요.' })
        else if (!draft.item.id) forget(draft)
      }
    }))
  }, [discard, forget, patch, sync])

  const remove = useCallback((key: string) => {
    const draft = drafts.current.get(key)
    if (draft) void discard(draft)
  }, [discard])

  const clear = useCallback(() => {
    for (const it of items) {
      const draft = drafts.current.get(it.key)
      if (!draft || draft.cancelled) continue  // 미발송 파일의 삭제와 재시도는 계속 유지한다.
      if (it.id && it.state === 'failed') void discard(draft)
      else forget(draft)
    }
  }, [discard, forget, items])
  const uploading = items.some((it) => it.state === 'uploading')
  const sendable = items.filter((it) => it.id && (it.state === 'ready' || it.state === 'reading'))
  return { items, add, remove, clear, uploading, sendable }
}

/** 입력창 왼쪽의 올리기 버튼. 누르면 '사진 찍기'와 '사진·파일 고르기'가 나온다. */
export function AttachButton({ onFiles, disabled }: { onFiles: (files: File[]) => void; disabled?: boolean }) {
  const [open, setOpen] = useState(false)
  const camera = useRef<HTMLInputElement>(null)
  const picker = useRef<HTMLInputElement>(null)
  // 카메라나 파일 고르는 창이 떠 있는 동안에는 화면을 새로 고치지 않는다. 휴대폰에서는 그동안 화면이 가려진 것으로 보여서, 새로 고치면 찍은 사진이 돌아올 곳이 없다
  const choosing = useRef<(() => void) | null>(null)
  const chosen = () => { choosing.current?.(); choosing.current = null }
  const choose = (input: HTMLInputElement | null) => { chosen(); choosing.current = hold(); input?.click() }
  useEffect(() => {
    const inputs = [camera.current, picker.current]
    inputs.forEach((el) => el?.addEventListener('cancel', chosen))      // 고르지 않고 닫았다
    return () => { inputs.forEach((el) => el?.removeEventListener('cancel', chosen)); chosen() }
  }, [])
  const take = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? [])
    e.target.value = ''      // 같은 파일을 다시 고를 수 있게
    setOpen(false)
    if (files.length) onFiles(files)
    chosen()
  }
  return (
    <div className="attach">
      <button type="button" className="attach-btn" aria-label="사진이나 파일 보내기" aria-expanded={open} disabled={disabled} onClick={() => setOpen(!open)}>
        <Icon name="plus" size={22} />
      </button>
      {open && (
        <>
          <button type="button" className="attach-shade" aria-label="닫기" onClick={() => setOpen(false)} />
          <div className="attach-menu" role="menu">
            <button type="button" role="menuitem" onClick={() => choose(camera.current)}><Icon name="camera" size={20} />사진 찍기</button>
            <button type="button" role="menuitem" onClick={() => choose(picker.current)}><Icon name="clip" size={20} />사진·파일 고르기</button>
            <small>사진, PDF, 한글 파일(HWPX)을 읽어요. 주소는 그대로 붙여 넣으면 돼요.</small>
          </div>
        </>
      )}
      <input ref={camera} type="file" accept="image/*" capture="environment" hidden data-attach="camera" onChange={take} />
      <input ref={picker} type="file" accept={ACCEPT} multiple hidden data-attach="files" onChange={take} />
    </div>
  )
}

const STATE_TEXT = (it: Pending) =>
  it.state === 'uploading' ? `올리는 중 ${Math.round(it.progress * 100)}%`
    : it.state === 'reading' ? '읽는 중…'
      : it.state === 'ready' ? (it.summary || '읽었어요')
        : it.state === 'removing' ? '빼는 중…'
          : it.state === 'removeFailed' ? DELETE_ERROR
            : (it.error ?? '읽지 못했어요')

/** 보내기 전의 자료들. 올리는 중, 읽는 중, 읽은 결과, 못 읽은 까닭이 칩마다 보인다. */
export function AttachTray({ items, onRemove }: { items: Pending[]; onRemove: (key: string) => void }) {
  if (!items.length) return null
  return (
    <div className="attach-tray" aria-live="polite">
      {items.map((it) => (
        <div key={it.key} className="attach-chip" data-state={it.state}>
          {it.image ? <img src={it.image} alt="" /> : <span className="file-ico"><Icon name="note" size={18} /></span>}
          <div>
            <b>{it.name}</b>
            <small>{STATE_TEXT(it)}{it.state === 'ready' && it.note ? ` · ${it.note}` : ''}</small>
            {it.state === 'uploading' && <i className="attach-bar"><i style={{ width: `${Math.round(it.progress * 100)}%` }} /></i>}
          </div>
          <button type="button" disabled={it.state === 'removing'}
            aria-label={`${it.name} ${it.state === 'removeFailed' ? '삭제 다시 시도' : '빼기'}`}
            title={it.state === 'removeFailed' ? '삭제 다시 시도' : undefined}
            onClick={() => onRemove(it.key)}>
            <Icon name={it.state === 'removeFailed' ? 'refresh' : 'close'} size={16} />
          </button>
        </div>
      ))}
    </div>
  )
}

/** 보낸 말 위에 붙는 자료들. 누르면 크게 보고 지울 수 있다. */
export function SentFiles({ files, onChange }: { files: Json[]; onChange?: () => void }) {
  const [open, setOpen] = useState<Json | null>(null)
  if (!files?.length) return null
  return (
    <div className="sent-files">
      {files.map((f) => (
        f.status === 'deleted'
          ? <span key={f.id} className="sent-file gone">지운 자료</span>
          : (
            <button key={f.id} type="button" className={f.has_preview ? 'sent-thumb' : 'sent-file'} aria-label={`${f.name} 보기`} onClick={() => setOpen(f)}>
              {f.has_preview ? <img src={`/api/attachments/${f.id}/preview`} alt="" loading="lazy" /> : <><Icon name={f.kind === 'url' ? 'globe' : 'note'} size={16} /><span>{f.name}</span></>}
            </button>
          )
      ))}
      {open && <FileSheet f={open} onClose={() => setOpen(null)} onChange={onChange} />}
    </div>
  )
}

function FileSheet({ f, onClose, onChange }: { f: Json; onClose: () => void; onChange?: () => void }) {
  const [asking, setAsking] = useState(false)
  const [deletion, setDeletion] = useState<'idle' | 'deleting' | 'failed'>('idle')
  const remove = async () => {
    if (deletion === 'deleting') return
    setDeletion('deleting')
    try {
      await send(`/api/attachments/${f.id}`, 'DELETE')
    } catch {
      setDeletion('failed')
      return
    }
    onChange?.()
    onClose()
  }
  return createPortal(
    <div className="sheet-back" onClick={deletion === 'deleting' ? undefined : onClose}>
      <div className="file-sheet" role="dialog" aria-label={f.name} onClick={(e) => e.stopPropagation()}>
        {f.has_preview && <img src={`/api/attachments/${f.id}/preview`} alt="" />}
        <b>{f.name}</b>
        <small className="muted">{f.status === 'failed' ? f.error : [f.kind_label, f.summary, f.note].filter(Boolean).join(' · ')}</small>
        <small className="muted">올린 원본은 일주일 뒤에 지워져요. 지금 지우면 읽어 둔 내용도 함께 지워요.</small>
        {asking ? (
          <div className="card-actions">
            <button type="button" className="pill white" disabled={deletion === 'deleting'}
              onClick={() => { setAsking(false); setDeletion('idle') }}>그대로 두기</button>
            <button type="button" className="pill danger" disabled={deletion === 'deleting'} onClick={remove}>
              {deletion === 'deleting' ? '지우는 중…' : deletion === 'failed' ? '다시 지우기' : '지우기'}
            </button>
          </div>
        ) : (
          <div className="card-actions">
            <button type="button" className="pill white" onClick={() => setAsking(true)}>자료 지우기</button>
            <button type="button" className="pill black" onClick={onClose}>닫기</button>
          </div>
        )}
        {deletion === 'failed' && <small role="alert" className="muted">{DELETE_ERROR}</small>}
      </div>
    </div>,
    document.body,
  )
}

/** 자료로 무엇을 할지 고르는 카드. 누르면 그 말을 대신 보낸다. */
export function ChoicesCard({ c, onPick, disabled }: { c: Json; onPick?: (text: string) => void; disabled?: boolean }) {
  return (
    <div className="card choices-card">
      <div className="card-title"><span className="q">?</span><b>{c.title}</b></div>
      {/* 무엇을 두고 고르는지 적은 목록(예: 뚝딱에 올려 둔 기출). 시험지에서 못 읽은 줄은 흐리게, 알릴 것은 눈에 띄게 적는다 */}
      {(c.items as Json[] | undefined)?.length ? (
        <ol className="card-detail choice-items">
          {(c.items as Json[]).map((it, i) => (
            <li key={i}>
              <span className="n">{i + 1}</span>
              <div><b className={it.dim ? 'dim' : undefined}>{it.title}</b>{it.sub && <small>{it.sub}</small>}{it.warn && <em>{it.warn}</em>}</div>
            </li>
          ))}
        </ol>
      ) : null}
      <div className="choices">
        {(c.options as Json[]).map((o) => (
          <button key={o.key} type="button" data-choice={o.key} disabled={disabled || !onPick} onClick={() => onPick?.(o.prompt)}>{o.label}{o.sub && <small>{o.sub}</small>}</button>
        ))}
      </div>
    </div>
  )
}

/** 밑줄(<u>)과 굵은 글씨(<b>)만 살려서 보여 준다(HTML 로 넣지 않는다). */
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

/** 자료로 한 일의 결과(정답과 풀이, 해석본). 펼쳐서 보고 복사한다. */
export function WorkCard({ c }: { c: Json }) {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState<string | null>(null)
  const [state, setState] = useState<'' | 'loading' | 'error' | 'copied'>('')
  const load = async () => {
    if (text !== null) return text
    setState('loading')
    try {
      const w = await get<Json>(`/api/works/${c.work_id}`)
      setText(w.content)
      setState('')
      return w.content as string
    } catch {
      setState('error')
      return null
    }
  }
  const toggle = async () => { if (!open) await load(); setOpen(!open) }
  const copy = async () => {
    const t = await load()
    if (!t) return
    try {
      await navigator.clipboard.writeText(t.replace(/<\/?[ub]>/g, ''))
      setState('copied')
      setTimeout(() => setState(''), 1800)
    } catch { setState('error') }
  }
  return (
    <div className="card work-card">
      <div className="card-title">
        <span className="check"><Icon name="check" size={15} /></span>
        <div><b>{c.title}</b><small className="muted">{c.sub}</small></div>
      </div>
      {open && text && (
        <div className="card-detail work-text">
          {text.split(/\n{2,}/).map((para, i) => <p key={i}><Marked text={para} /></p>)}
        </div>
      )}
      <div className="card-actions">
        <button type="button" className="pill white" onClick={copy}>{state === 'copied' ? '복사했어요' : '복사'}</button>
        <button type="button" className="pill black" onClick={toggle}>{state === 'loading' ? '불러오는 중…' : open ? '접기' : c.open ?? '보기'}</button>
      </div>
      {state === 'error' && <small className="muted center">불러오지 못했어요. 잠시 뒤에 다시 눌러 주세요.</small>}
    </div>
  )
}
