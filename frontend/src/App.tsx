import { useCallback, useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { fmtTime, get, send, streamChat, stripMem, type Json } from './api'
import './App.css'

const Markdown = ({ children }: { children: string }) => <ReactMarkdown remarkPlugins={[remarkGfm]} components={{ img: ({ alt }) => <span className="muted">[이미지: {alt}]</span> }}>{children}</ReactMarkdown>

type Msg = { id?: number; role: 'user' | 'assistant' | 'event'; content: string; meta?: Json }
type Tab = 'approvals' | 'tasks' | 'cards' | 'calendar' | 'memory' | 'notes' | 'settings' | 'audit'

function usePoll<T>(path: string, ms: number, init: T): [T, () => void] {
  const [data, setData] = useState<T>(init)
  const load = useCallback(() => {
    get<T>(path).then(setData).catch(() => {})
  }, [path])
  useEffect(() => {
    load()
    const t = setInterval(load, ms)
    return () => clearInterval(t)
  }, [load, ms])
  return [data, load]
}

const TIER_CLASS: Record<string, string> = { T0: 't0', T1: 't1', T2: 't2', T3: 't3' }

export default function App() {
  const [status] = usePoll<Json>('/api/status', 10000, null)
  const [settings, reloadSettings] = usePoll<Json>('/api/settings', 10000, null)
  const [threads, reloadThreads] = usePoll<Json[]>('/api/threads', 5000, [])
  const [approvals, reloadApprovals] = usePoll<Json[]>('/api/approvals', 2000, [])
  const [tasks, reloadTasks] = usePoll<Json[]>('/api/tasks', 2000, [])
  const [cards, reloadCards] = usePoll<Json[]>('/api/cards', 3000, [])
  const [notes, reloadNotes] = usePoll<Json[]>('/api/notifications', 2000, [])
  const [handoffs, reloadHandoffs] = usePoll<Json[]>('/api/handoffs', 3000, [])
  const [calendar, reloadCalendar] = usePoll<Json>('/api/calendar?days=7', 4000, null)
  const [memories, reloadMemories] = usePoll<Json[]>('/api/memories', 3000, [])
  const [noteList, reloadNotes2] = usePoll<Json[]>('/api/notes', 4000, [])

  const [threadId, setThreadId] = useState<number | null>(null)
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [live, setLive] = useState<{ text: string; tools: Json[] } | null>(null)
  const [tab, setTab] = useState<Tab>('approvals')
  const [toast, setToast] = useState<Json | null>(null)
  const [view, setView] = useState<'threads' | 'chat' | 'panel'>('chat')   // 좁은 화면에서 보여 줄 영역
  const lastNote = useRef<number>(0)
  const bottom = useRef<HTMLDivElement>(null)

  const loadMsgs = useCallback(
    (tid: number | null) => {
      if (!tid) {
        setMsgs([])
        return
      }
      get<Msg[]>(`/api/threads/${tid}/messages`).then(setMsgs).catch(() => {})
    },
    [],
  )

  useEffect(() => {
    loadMsgs(threadId)
  }, [threadId, loadMsgs])
  useEffect(() => {
    if (busy || !threadId) return
    const t = setInterval(() => loadMsgs(threadId), 3000)
    return () => clearInterval(t)
  }, [busy, threadId, loadMsgs])
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth' })
  }, [msgs, live])

  // 새 알림은 화면 위쪽 토스트로 보여 준다(웹 데모의 '푸시').
  useEffect(() => {
    if (!notes.length) return
    const top = notes[0]
    if (lastNote.current && top.id > lastNote.current) setToast(top)
    lastNote.current = Math.max(lastNote.current, top.id)
  }, [notes])
  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(null), 6000)
    return () => clearTimeout(t)
  }, [toast])

  async function submit(text: string) {
    if (!text.trim() || busy) return
    setInput('')
    setBusy(true)
    setMsgs((m) => [...m, { role: 'user', content: text }])
    setLive({ text: '', tools: [] })
    let tid = threadId
    try {
      await streamChat(threadId, text, (ev) => {
        if (ev.type === 'thread') {
          tid = ev.thread_id
          if (!threadId) setThreadId(ev.thread_id)
        } else if (ev.type === 'text') setLive((l) => ({ text: (l?.text ?? '') + ev.delta, tools: l?.tools ?? [] }))
        else if (ev.type === 'tool' || ev.type === 'approval')
          setLive((l) => ({ text: l?.text ?? '', tools: [...(l?.tools ?? []), ev] }))
      })
    } finally {
      setLive(null)
      setBusy(false)
      loadMsgs(tid)
      reloadThreads()
      reloadApprovals()
      reloadTasks()
      reloadCalendar()
      reloadMemories()
      reloadNotes2()
      reloadSettings()
    }
  }

  const pendingCount = approvals.filter((a) => a.status === 'pending').length
  const runningCount = tasks.filter((t) => ['queued', 'running'].includes(t.status)).length
  const newCards = cards.filter((c) => c.status === 'new').length
  const unread = notes.filter((n) => !n.read_at).length

  return (
    <div className="app" data-view={view}>
      <header className="top">
        <div className="brand">
          <span className="avatar">{(settings?.persona_name ?? '모')[0]}</span>
          <div>
            <b>{settings?.persona_name ?? '…'}</b>
            <small>개인 비서 데모</small>
          </div>
        </div>
        <div className="badges">
          {status && (
            <>
              <Badge fake={status.llm.fake} label={`모델 ${status.llm.name}`} />
              <Badge fake={status.calendar.fake} label={status.calendar.name} />
              <Badge fake={status.browser.fake} label={`웹 ${status.browser.name}`} />
            </>
          )}
          {settings?.time_offset_minutes ? (
            <span className="badge warn">데모 시계 +{settings.time_offset_minutes}분</span>
          ) : null}
          <button className="bell" onClick={() => send('/api/notifications/read').then(reloadNotes)} title="알림 모두 읽음">
            🔔 {unread > 0 && <span className="dot">{unread}</span>}
          </button>
        </div>
      </header>

      {toast && (
        <div className="toast" onClick={() => { setToast(null); if (['approval', 'card', 'task_done', 'handoff'].includes(toast.kind)) setView('panel') }}>
          <b>{toast.title}</b>
          <span>{toast.body}</span>
        </div>
      )}

      <aside className="threads">
        <button className="primary block" onClick={() => { setThreadId(null); setMsgs([]); setView('chat') }}>+ 새 대화</button>
        {threads.map((t) => (
          <button key={t.id} className={`thread ${t.id === threadId ? 'on' : ''}`} onClick={() => { setThreadId(t.id); setView('chat') }}>
            {t.kind === 'briefing' ? '☀️ ' : ''}{t.title}
            {t.tainted && <span className="taint" title="외부(웹) 내용을 읽은 대화: 쓰기 행동의 승인 단계가 올라갑니다">웹</span>}
          </button>
        ))}
      </aside>

      <main className="chat">
        <div className="msgs">
          {!threadId && msgs.length === 0 && <Welcome name={settings?.persona_name} onPick={submit} />}
          {msgs.map((m, i) => (
            <Message key={m.id ?? `l${i}`} m={m} approvals={approvals} onChange={() => { reloadApprovals(); reloadCalendar(); reloadMemories(); loadMsgs(threadId) }} />
          ))}
          {live && (
            <div className="msg assistant">
              <ToolChips tools={live.tools} approvals={approvals} onChange={reloadApprovals} />
              <div className="bubble">{live.text ? <Markdown>{stripMem(live.text)}</Markdown> : <span className="typing">생각 중…</span>}</div>
            </div>
          )}
          <div ref={bottom} />
        </div>
        <form className="composer" onSubmit={(e) => { e.preventDefault(); submit(input) }}>
          <textarea
            value={input}
            placeholder="무엇을 도와드릴까요?"
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(input) }
            }}
          />
          <div className="composer-actions">
            {threadId && (
              <button type="button" className="ghost" onClick={() => send(`/api/threads/${threadId}/end`).then(() => setToast({ title: '대화를 마쳤어요', body: '이 대화에서 기억할 것을 정리하고 있어요.' }))}>
                대화 마치기
              </button>
            )}
            <button className="primary" disabled={busy || !input.trim()}>{busy ? '…' : '보내기'}</button>
          </div>
        </form>
      </main>

      <section className="side">
        <nav className="tabs">
          <TabBtn t="approvals" cur={tab} set={setTab} label="승인" n={pendingCount} hot />
          <TabBtn t="tasks" cur={tab} set={setTab} label="작업" n={runningCount} />
          <TabBtn t="cards" cur={tab} set={setTab} label="제안" n={newCards} />
          <TabBtn t="calendar" cur={tab} set={setTab} label="일정" />
          <TabBtn t="memory" cur={tab} set={setTab} label="기억" n={memories.length} />
          <TabBtn t="notes" cur={tab} set={setTab} label="메모" n={noteList.length} />
          <TabBtn t="settings" cur={tab} set={setTab} label="설정" />
          <TabBtn t="audit" cur={tab} set={setTab} label="기록" />
        </nav>
        <div className="panel">
          {tab === 'approvals' && <Approvals items={approvals} handoffs={handoffs} reload={() => { reloadApprovals(); reloadHandoffs() }} />}
          {tab === 'tasks' && <Tasks items={tasks} reload={reloadTasks} />}
          {tab === 'cards' && <Cards items={cards} reload={reloadCards} onAsk={(p) => { setThreadId(null); setMsgs([]); setView('chat'); setTimeout(() => submit(p), 50) }} />}
          {tab === 'calendar' && <CalendarView data={calendar} reload={reloadCalendar} />}
          {tab === 'memory' && <Memories items={memories} enabled={settings?.memory_enabled} reload={reloadMemories} />}
          {tab === 'notes' && <Notes items={noteList} reload={reloadNotes2} />}
          {tab === 'settings' && <SettingsView settings={settings} status={status} reload={reloadSettings} />}
          {tab === 'audit' && <Audit />}
        </div>
      </section>

      <nav className="mobile-nav">
        <button className={view === 'threads' ? 'on' : ''} onClick={() => setView('threads')}>대화 목록</button>
        <button className={view === 'chat' ? 'on' : ''} onClick={() => setView('chat')}>대화</button>
        <button className={view === 'panel' ? 'on' : ''} onClick={() => setView('panel')}>
          챙김{pendingCount + newCards + runningCount > 0 && <span className="count hot">{pendingCount + newCards + runningCount}</span>}
        </button>
      </nav>
    </div>
  )
}

function Badge({ fake, label }: { fake: boolean; label: string }) {
  return <span className={`badge ${fake ? 'fake' : 'real'}`} title={fake ? '가짜 어댑터로 동작 중' : '실제 연동'}>{fake ? '가짜 · ' : ''}{label}</span>
}

function TabBtn({ t, cur, set, label, n, hot }: { t: Tab; cur: Tab; set: (t: Tab) => void; label: string; n?: number; hot?: boolean }) {
  return (
    <button className={`tab ${cur === t ? 'on' : ''}`} onClick={() => set(t)}>
      {label}{n ? <span className={`count ${hot ? 'hot' : ''}`}>{n}</span> : null}
    </button>
  )
}

function Welcome({ name, onPick }: { name?: string; onPick: (t: string) => void }) {
  const examples = [
    '안녕! 오늘 처음 써 보는데, 넌 뭘 할 수 있어?',
    '내일 오후 3시에 치과 잡아줘',
    '지수는 채식주의자고 민호는 갑각류 알레르기가 있어',
    '올해 안에 10km 마라톤 완주가 목표야',
    '다음 달 제주 2박 3일 숙소 후보 조사해 줘. 조용한 곳, 1박 20만 원 이하',
    '매일 아침 8시에 그날 일정 브리핑 해 줘',
    `이 레시피로 장보기 목록 만들어 줘: ${location.origin}/demo/pages/recipe`,
  ]
  return (
    <div className="welcome">
      <h2>안녕하세요, {name ?? '비서'}예요.</h2>
      <p>일정 관리, 웹 조사·비교, 브리핑, 그리고 당신에 대한 기억을 맡아요. 전화와 이메일은 아직 못 해요.</p>
      <div className="examples">
        {examples.map((e) => <button key={e} onClick={() => onPick(e)}>{e}</button>)}
      </div>
    </div>
  )
}

function Message({ m, approvals, onChange }: { m: Msg; approvals: Json[]; onChange: () => void }) {
  if (m.role === 'user') return <div className="msg user"><div className="bubble">{m.content}</div></div>
  if (m.role === 'event') return <div className="msg event"><div className="bubble"><Markdown>{m.content}</Markdown></div></div>
  const used = m.meta?.used_memories ?? []
  return (
    <div className="msg assistant">
      <ToolChips tools={m.meta?.tools ?? []} approvals={approvals} onChange={onChange} />
      <div className="bubble"><Markdown>{stripMem(m.content)}</Markdown></div>
      {used.length > 0 && (
        <div className="used">참고한 기억: {used.map((u: Json) => <span key={u.id}>#{u.id} {u.content}</span>)}</div>
      )}
    </div>
  )
}

function ToolChips({ tools, approvals, onChange }: { tools: Json[]; approvals: Json[]; onChange: () => void }) {
  const [undone, setUndone] = useState<Record<string, boolean>>({})
  if (!tools.length) return null
  return (
    <div className="tools">
      {tools.map((t, i) => {
        if (t.type === 'approval') {
          const live = approvals.find((a) => a.id === t.approval.id) ?? t.approval
          return <ApprovalCard key={i} a={live} onChange={onChange} compact />
        }
        const key = `${t.undo?.kind}-${t.undo?.id}`
        return (
          <div key={i} className={`chip ${t.status === 'error' ? 'err' : ''}`}>
            <span className={`tier ${TIER_CLASS[t.tier] ?? ''}`}>{t.tier ?? '!'}</span>
            <span>{t.summary}</span>
            {t.undo && !undone[key] && (
              <button className="link" onClick={async () => {
                const path = t.undo.kind === 'memory' ? `/api/memories/${t.undo.id}/undo` : t.undo.kind === 'note' ? `/api/notes/${t.undo.id}/undo` : `/api/calendar/events/${t.undo.id}/undo`
                await send(path); setUndone((u) => ({ ...u, [key]: true })); onChange()
              }}>되돌리기</button>
            )}
            {undone[key] && <span className="muted">되돌렸어요</span>}
          </div>
        )
      })}
    </div>
  )
}

const STATUS_KO: Record<string, string> = {
  pending: '승인 대기', executing: '실행 중', done: '실행 완료', failed: '실패', rejected: '거절함', expired: '만료됨',
  queued: '대기', running: '진행 중', cancelled: '중지됨', new: '새 제안', accepted: '수락', dismissed: '닫음', stopped: '그만 받기',
}

function ApprovalCard({ a, onChange, compact }: { a: Json; onChange: () => void; compact?: boolean }) {
  const act = async (what: 'approve' | 'reject') => {
    try { await send(`/api/approvals/${a.id}/${what}`) } catch (e) { alertless(String(e)) }
    setTimeout(onChange, 300)
  }
  return (
    <div className={`approval ${a.status} ${compact ? 'compact' : ''}`}>
      <div className="row">
        <span className={`tier ${TIER_CLASS[a.tier]}`}>{a.tier}</span>
        <b>{a.tier_label}</b>
        <span className={`status s-${a.status}`}>{STATUS_KO[a.status] ?? a.status}</span>
      </div>
      <div className="preview">{a.preview}</div>
      {a.tainted && <div className="warn-line">⚠︎ 이 요청은 웹 내용을 읽은 대화에서 나왔어요. 내가 원한 일인지 확인하세요.</div>}
      {a.status === 'pending' && (
        <div className="row actions">
          <button className="primary" onClick={() => act('approve')}>승인</button>
          <button className="ghost" onClick={() => act('reject')}>거절</button>
          <small className="muted">만료 {fmtTime(a.expires_at)}</small>
        </div>
      )}
    </div>
  )
}

function alertless(msg: string) { console.warn(msg) }

function Approvals({ items, handoffs, reload }: { items: Json[]; handoffs: Json[]; reload: () => void }) {
  const open = handoffs.filter((h) => h.status === 'open')
  return (
    <div>
      <h3>승인 카드</h3>
      <p className="hint">남에게 닿는 행동(T2)과 돈·되돌릴 수 없는 행동(T3)은 여기서 승인해야 실행돼요.</p>
      {open.length > 0 && <h4>직접 해 주세요</h4>}
      {open.map((h) => (
        <div key={h.id} className="card handoff">
          <b>{h.reason}</b>
          <a href={h.url} target="_blank" rel="noreferrer">{h.url}</a>
          <button className="ghost" onClick={() => send(`/api/handoffs/${h.id}/done`).then(reload)}>다 했어요</button>
        </div>
      ))}
      {items.length === 0 && <p className="muted">아직 없어요.</p>}
      {items.map((a) => <ApprovalCard key={a.id} a={a} onChange={reload} />)}
    </div>
  )
}

function Tasks({ items, reload }: { items: Json[]; reload: () => void }) {
  return (
    <div>
      <h3>작업 카드</h3>
      <p className="hint">몇 분 걸리는 일은 백그라운드에서 돌아요. 서버가 재시작돼도 마지막 단계부터 이어져요.</p>
      {items.length === 0 && <p className="muted">아직 없어요.</p>}
      {items.map((t) => (
        <div key={t.id} className={`card task ${t.status}`}>
          <div className="row"><b>#{t.id} {t.title}</b><span className={`status s-${t.status}`}>{STATUS_KO[t.status]}</span></div>
          <div className="bar"><div style={{ width: `${t.progress}%` }} /></div>
          <ol className="steps">{(t.steps ?? []).slice(-6).map((s: Json, i: number) => <li key={i}><small>{s.at}</small> {s.text}</li>)}</ol>
          {['queued', 'running'].includes(t.status) && <button className="ghost" onClick={() => send(`/api/tasks/${t.id}/cancel`).then(reload)}>중지</button>}
          {t.result && <details><summary>결과 보기</summary><Markdown>{t.result}</Markdown></details>}
        </div>
      ))}
    </div>
  )
}

function Cards({ items, reload, onAsk }: { items: Json[]; reload: () => void; onAsk: (p: string) => void }) {
  const act = (id: number, a: string) => send(`/api/cards/${id}/${a}`).then(reload)
  return (
    <div>
      <h3>먼저 건네는 제안</h3>
      <p className="hint">일정과 기억을 대조해 정말 도움이 될 때만 만들어요(하루 상한 있음). 한 시간마다 자동으로 살펴봐요.</p>
      <button className="ghost" onClick={() => send('/api/cards/generate').then(() => setTimeout(reload, 4000))}>지금 살펴보기</button>
      {items.length === 0 && <p className="muted">아직 없어요.</p>}
      {items.map((c) => (
        <div key={c.id} className={`card proactive ${c.status}`}>
          <div className="row"><b>{c.title}</b><span className={`status s-${c.status}`}>{STATUS_KO[c.status]}</span></div>
          <p>{c.body}</p>
          {c.detail && <details open={c.status === 'new'}><summary>미리 찾아본 것</summary><Markdown>{c.detail}</Markdown></details>}
          {c.status === 'new' && (
            <div className="row actions">
              <button className="primary" onClick={() => { act(c.id, 'accept'); if (c.suggested_prompt) onAsk(c.suggested_prompt) }}>좋아요, 해 줘</button>
              <button className="ghost" onClick={() => act(c.id, 'dismiss')}>닫기</button>
              <button className="link" onClick={() => act(c.id, 'stop')}>이런 제안 그만</button>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

function CalendarView({ data, reload }: { data: Json; reload: () => void }) {
  if (!data) return null
  const byDay: Record<string, Json[]> = {}
  for (const e of data.events) {
    const k = fmtTime(e.start).split(' ')[0]
    ;(byDay[k] ??= []).push(e)
  }
  return (
    <div>
      <h3>일정 <small className="muted">({data.source})</small></h3>
      {data.error && <p className="err">{data.error}</p>}
      {Object.entries(byDay).map(([day, evs]) => (
        <div key={day} className="day">
          <h4>{day}</h4>
          {evs.map((e) => (
            <div key={e.id} className={`cal-event ${e.created_by_agent ? 'agent' : ''}`}>
              <span>{fmtTime(e.start).split(' ')[1]}–{fmtTime(e.end).split(' ')[1]}</span>
              <b>{e.summary}</b>
              {e.attendees?.length > 0 && <small>👥 {e.attendees.join(', ')}</small>}
              {e.created_by_agent && <small className="muted">비서가 추가</small>}
            </div>
          ))}
        </div>
      ))}
      <button className="link" onClick={reload}>새로고침</button>
    </div>
  )
}

function Memories({ items, enabled, reload }: { items: Json[]; enabled: boolean; reload: () => void }) {
  const [edit, setEdit] = useState<{ id: number; text: string } | null>(null)
  const [add, setAdd] = useState('')
  const [showOld, setShowOld] = useState(false)
  const [old, setOld] = useState<Json[]>([])
  useEffect(() => { if (showOld) get<Json[]>('/api/memories?include_invalid=true').then((r) => setOld(r.filter((m) => m.invalidated_at))) }, [showOld, items])
  const KIND: Record<string, string> = { profile: '프로필', person: '사람', preference: '선호', fact: '상황', goal: '목표', todo: '할 일', episode: '있었던 일' }
  const PROV: Record<string, string> = { user_said: '직접 말함', inferred: '대화에서 추정', user_edited: '직접 고침' }
  return (
    <div>
      <h3>기억하는 것</h3>
      <label className="switch">
        <input type="checkbox" checked={!!enabled} onChange={(e) => send('/api/settings', 'PUT', { memory_enabled: e.target.checked }).then(reload)} />
        기억 기능 {enabled ? '켜짐' : '꺼짐'}
      </label>
      <form className="row" onSubmit={(e) => { e.preventDefault(); if (add.trim()) send('/api/memories', 'POST', { content: add, kind: 'preference' }).then(() => { setAdd(''); reload() }) }}>
        <input value={add} onChange={(e) => setAdd(e.target.value)} placeholder="직접 추가하기" />
        <button className="ghost">추가</button>
      </form>
      {items.length === 0 && <p className="muted">아직 없어요.</p>}
      {items.map((m) => (
        <div key={m.id} className="card mem">
          {edit?.id === m.id ? (
            <form className="row" onSubmit={(e) => { e.preventDefault(); send(`/api/memories/${m.id}`, 'PATCH', { content: edit!.text, kind: m.kind }).then(() => { setEdit(null); reload() }) }}>
              <input value={edit!.text} onChange={(e) => setEdit({ id: m.id, text: e.target.value })} autoFocus />
              <button className="primary">저장</button>
            </form>
          ) : (
            <>
              <div>#{m.id} {m.content}</div>
              <div className="row meta">
                <small>{KIND[m.kind] ?? m.kind}{m.meta?.person ? ` · ${m.meta.person}` : ''}{m.meta?.due ? ` · 마감 ${m.meta.due}` : ''}{m.meta?.status === 'done' ? ' · 완료' : ''}{m.meta?.follow_up_on && !m.meta?.followed_up ? ` · ${m.meta.follow_up_on} 이후 안부` : ''} · {PROV[m.provenance] ?? m.provenance}</small>
                <button className="link" onClick={() => setEdit({ id: m.id, text: m.content })}>고치기</button>
                <button className="link danger" onClick={() => send(`/api/memories/${m.id}`, 'DELETE').then(reload)}>지우기</button>
              </div>
            </>
          )}
        </div>
      ))}
      <label className="switch"><input type="checkbox" checked={showOld} onChange={(e) => setShowOld(e.target.checked)} /> 무효가 된 옛 기억 보기</label>
      {showOld && old.map((m) => <div key={m.id} className="card mem old">#{m.id} <s>{m.content}</s> <small>{m.invalidated_reason}</small></div>)}
    </div>
  )
}

function Notes({ items, reload }: { items: Json[]; reload: () => void }) {
  return (
    <div>
      <h3>메모·목록</h3>
      <p className="hint">비서가 정리해 준 목록과 계획이 여기 남아요. 대화에서 "그 목록 다시 보여 줘"라고 하면 꺼내 줘요.</p>
      {items.length === 0 && <p className="muted">아직 없어요.</p>}
      {items.map((n) => (
        <div key={n.id} className="card">
          <div className="row"><b>{n.title}</b><small className="muted" style={{ marginLeft: 'auto' }}>{fmtTime(n.updated_at)}</small></div>
          <Markdown>{n.content}</Markdown>
          <button className="link danger" onClick={() => fetch(`/api/notes/${n.id}`, { method: 'DELETE' }).then(reload)}>지우기</button>
        </div>
      ))}
    </div>
  )
}

function SettingsView({ settings, status, reload }: { settings: Json; status: Json; reload: () => void }) {
  const [name, setName] = useState('')
  const [tone, setTone] = useState('')
  const [routines, reloadRoutines] = usePoll<Json[]>('/api/routines', 5000, [])
  useEffect(() => { if (settings) { setName(settings.persona_name); setTone(settings.persona_tone) } }, [settings?.persona_name, settings?.persona_tone]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!settings) return null
  const r = routines[0]
  return (
    <div className="settings">
      <h3>캐릭터</h3>
      <label>이름 <input value={name} onChange={(e) => setName(e.target.value)} /></label>
      <label>말투 <textarea value={tone} onChange={(e) => setTone(e.target.value)} /></label>
      <button className="primary" onClick={() => send('/api/settings', 'PUT', { persona_name: name, persona_tone: tone }).then(reload)}>저장</button>

      <h3>아침 브리핑 루틴</h3>
      {r && (
        <>
          <label className="switch">
            <input type="checkbox" checked={r.enabled} onChange={(e) => send(`/api/routines/${r.id}`, 'PUT', { enabled: e.target.checked }).then(reloadRoutines)} />
            {r.enabled ? '켜짐' : '꺼짐(기본값)'}
          </label>
          <label>시각 <input type="time" value={r.time_of_day} onChange={(e) => send(`/api/routines/${r.id}`, 'PUT', { time_of_day: e.target.value }).then(reloadRoutines)} /></label>
          <small className="muted">마지막 실행: {r.last_run_date ?? '없음'}</small>
          <div className="row actions">
            <button className="ghost" onClick={() => send(`/api/routines/${r.id}/run-now`)}>지금 한 번 실행</button>
            <button className="ghost" onClick={() => send(`/api/demo/jump-to/${r.time_of_day}`).then(reload)}>데모 시계를 {r.time_of_day} 직전으로</button>
            <button className="link" onClick={() => send('/api/demo/reset-clock').then(reload)}>시계 되돌리기</button>
          </div>
        </>
      )}

      <h3>선제 제안</h3>
      <label>하루 상한 <input type="number" min={0} max={10} value={settings.proactive_daily_cap} onChange={(e) => send('/api/settings', 'PUT', { proactive_daily_cap: Number(e.target.value) }).then(reload)} /></label>

      <h3>연동</h3>
      {status && (
        <ul className="plain">
          <li>모델: {status.llm.name} (보조 {status.llm.small_model})</li>
          <li>캘린더: {status.calendar.name} {status.calendar.google_configured && <a href="/api/google/login">구글 연결하기</a>}</li>
          <li>웹: {status.browser.name}</li>
        </ul>
      )}
      <h3>도구 등록부</h3>
      <table className="tools-table"><tbody>
        {status?.tools.map((t: Json) => (
          <tr key={t.name}><td><span className={`tier ${TIER_CLASS[t.tier]}`}>{t.tier}</span></td><td>{t.name}@{t.version}</td><td><small className="muted">{t.hash}</small></td></tr>
        ))}
      </tbody></table>
    </div>
  )
}

function Audit() {
  const [rows] = usePoll<Json[]>('/api/audit', 4000, [])
  return (
    <div>
      <h3>활동 기록</h3>
      <p className="hint">모든 도구 호출이 지울 수 없는 기록으로 남아요.</p>
      <table className="audit"><tbody>
        {rows.map((r) => (
          <tr key={r.id}>
            <td><small>{fmtTime(r.created_at)}</small></td>
            <td><span className={`tier ${TIER_CLASS[r.tier]}`}>{r.tier}</span></td>
            <td>{r.tool}</td>
            <td className={`o-${r.outcome}`}>{r.outcome}{r.tainted ? ' · 웹' : ''}</td>
          </tr>
        ))}
      </tbody></table>
    </div>
  )
}
