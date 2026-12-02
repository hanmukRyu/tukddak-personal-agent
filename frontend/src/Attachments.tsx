/** 선생님이 보내는 자료(사진, PDF, 한글 파일): 올리기 버튼, 올리는 중·읽는 중을 보여 주는 칩, 보낸 자료, 자료로 한 일의 카드. */
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { get, send, shrinkImage, uploadFile, type Json } from './api'
import { Icon } from './ui'

export type Pending = {
  key: string
  name: string
  state: 'uploading' | 'reading' | 'ready' | 'failed'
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

/** 고른 파일을 올리고 서버가 다 읽을 때까지 지켜본다. 보내면 비운다. */
export function useAttachments() {
  const [items, setItems] = useState<Pending[]>([])
  const alive = useRef(true)
  useEffect(() => () => { alive.current = false }, [])
  const patch = useCallback((key: string, p: Partial<Pending>) => {
    if (alive.current) setItems((all) => all.map((it) => (it.key === key ? { ...it, ...p } : it)))
  }, [])

  const add = useCallback(async (files: File[]) => {
    const room = MAX_FILES - items.length
    const picked = files.slice(0, Math.max(0, room))
    const fresh: Pending[] = picked.map((f, i) => ({
      key: `${Date.now()}-${i}-${f.name}`, name: f.name || '사진.jpg', state: 'uploading', progress: 0,
      image: f.type.startsWith('image/') ? URL.createObjectURL(f) : undefined,
    }))
    if (files.length > picked.length) {
      fresh.push({ key: `over-${Date.now()}`, name: `${files.length - picked.length}개는 못 넣었어요`, state: 'failed', progress: 0,
        error: `한 번에 ${MAX_FILES}개까지 보낼 수 있어요. 나머지는 다음 메시지로 보내 주세요.` })
    }
    setItems((all) => [...all, ...fresh])
    await Promise.all(picked.map(async (f, i) => {
      const key = fresh[i].key
      try {
        const body = await shrinkImage(f)
        const made = await uploadFile(body, f.name || '사진.jpg', (r) => patch(key, { progress: r }))
        patch(key, { id: made.id, kind: made.kind, state: 'reading', progress: 1 })
        for (let n = 0; n < 220 && alive.current; n++) {      // 서버가 읽는 동안 지켜본다(보통 5~20초)
          await new Promise((r) => setTimeout(r, 800))
          const now = await get<Json>(`/api/attachments/${made.id}`)
          if (now.status === 'ready') return patch(key, { state: 'ready', summary: now.summary, note: now.note })
          if (now.status !== 'reading') return patch(key, { state: 'failed', error: now.error || '읽지 못했어요. 다시 보내 주세요.' })
        }
      } catch (e) {
        patch(key, { state: 'failed', error: e instanceof Error ? e.message : '올리지 못했어요. 다시 보내 주세요.' })
      }
    }))
  }, [items.length, patch])

  const remove = useCallback((key: string) => setItems((all) => {
    const it = all.find((x) => x.key === key)
    if (it?.image) URL.revokeObjectURL(it.image)
    if (it?.id) send(`/api/attachments/${it.id}`, 'DELETE').catch(() => {})      // 보내지 않기로 한 자료는 서버에서도 지운다
    return all.filter((x) => x.key !== key)
  }), [])

  const clear = useCallback(() => setItems((all) => { all.forEach((it) => it.image && URL.revokeObjectURL(it.image)); return [] }), [])
  const uploading = items.some((it) => it.state === 'uploading')
  const sendable = items.filter((it) => it.id && it.state !== 'failed')
  return { items, add, remove, clear, uploading, sendable }
}

/** 입력창 왼쪽의 올리기 버튼. 누르면 '사진 찍기'와 '사진·파일 고르기'가 나온다. */
export function AttachButton({ onFiles, disabled }: { onFiles: (files: File[]) => void; disabled?: boolean }) {
  const [open, setOpen] = useState(false)
  const camera = useRef<HTMLInputElement>(null)
  const picker = useRef<HTMLInputElement>(null)
  const take = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? [])
    e.target.value = ''      // 같은 파일을 다시 고를 수 있게
    setOpen(false)
    if (files.length) onFiles(files)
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
            <button type="button" role="menuitem" onClick={() => camera.current?.click()}><Icon name="camera" size={20} />사진 찍기</button>
            <button type="button" role="menuitem" onClick={() => picker.current?.click()}><Icon name="clip" size={20} />사진·파일 고르기</button>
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
          <button type="button" aria-label={`${it.name} 빼기`} onClick={() => onRemove(it.key)}><Icon name="close" size={16} /></button>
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
  const remove = async () => {
    await send(`/api/attachments/${f.id}`, 'DELETE').catch(() => {})
    onChange?.()
    onClose()
  }
  return createPortal(
    <div className="sheet-back" onClick={onClose}>
      <div className="file-sheet" role="dialog" aria-label={f.name} onClick={(e) => e.stopPropagation()}>
        {f.has_preview && <img src={`/api/attachments/${f.id}/preview`} alt="" />}
        <b>{f.name}</b>
        <small className="muted">{f.status === 'failed' ? f.error : [f.kind_label, f.summary, f.note].filter(Boolean).join(' · ')}</small>
        <small className="muted">올린 원본은 일주일 뒤에 지워져요. 지금 지우면 읽어 둔 내용도 함께 지워요.</small>
        {asking ? (
          <div className="card-actions">
            <button type="button" className="pill white" onClick={() => setAsking(false)}>그대로 두기</button>
            <button type="button" className="pill danger" onClick={remove}>지우기</button>
          </div>
        ) : (
          <div className="card-actions">
            <button type="button" className="pill white" onClick={() => setAsking(true)}>자료 지우기</button>
            <button type="button" className="pill black" onClick={onClose}>닫기</button>
          </div>
        )}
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
      <div className="choices">
        {(c.options as Json[]).map((o) => (
          <button key={o.key} type="button" data-choice={o.key} disabled={disabled || !onPick} onClick={() => onPick?.(o.prompt)}>{o.label}</button>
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
