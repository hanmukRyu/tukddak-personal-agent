/** 앱 틀: 위쪽 캐릭터와 이름표, 아래 탭 네 개(대화 · 둘러보기 · 맡긴 일 · 나), 대화 목록 서랍, 알림. */
import { useCallback, useEffect, useRef, useState } from 'react'
import { fmtDay, get, send, streamChat, type FirstScreen, type Json } from './api'
import { Chat, type Live, type Msg } from './Chat'
import { Explore } from './Explore'
import { Inbox } from './Inbox'
import { Me, type MePage } from './Me'
import { themeVars } from './theme'
import { Icon, RoundBtn } from './ui'
import { Mascot, type MascotState } from './Mascot'
import { usePoll } from './hooks'
import './App.css'

type Tab = 'chat' | 'explore' | 'inbox' | 'me'

const TABS: { key: Tab; label: string; icon: string }[] = [
  { key: 'chat', label: '대화', icon: 'chat' },
  { key: 'explore', label: '둘러보기', icon: 'compass' },
  { key: 'inbox', label: '맡긴 일', icon: 'tray' },
  { key: 'me', label: '나', icon: 'person' },
]

export default function App() {
  const [status] = usePoll<Json>('/api/status', 10000, null)
  const [settings, reloadSettings] = usePoll<Json>('/api/settings', 8000, null)
  const [threads, reloadThreads] = usePoll<Json[]>('/api/threads', 5000, [])
  const [approvals, reloadApprovals] = usePoll<Json[]>('/api/approvals', 2000, [])
  const [tasks, reloadTasks] = usePoll<Json[]>('/api/tasks', 2000, [])
  const [cards, reloadCards] = usePoll<Json[]>('/api/cards', 3000, [])
  const [notifications, reloadNotifications] = usePoll<Json[]>('/api/notifications', 2000, [])
  const [handoffs, reloadHandoffs] = usePoll<Json[]>('/api/handoffs', 3000, [])
  const [calendar, reloadCalendar] = usePoll<Json>('/api/calendar?days=7', 4000, null)
  const [memories, reloadMemories] = usePoll<Json[]>('/api/memories', 3000, [])
  const [notes, reloadNotes] = usePoll<Json[]>('/api/notes', 4000, [])

  const [tab, setTab] = useState<Tab>('chat')
  const [mePage, setMePage] = useState<MePage>(null)
  const [drawer, setDrawer] = useState(false)
  const [threadId, setThreadId] = useState<number | null>(null)
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [busy, setBusy] = useState(false)
  const [live, setLive] = useState<Live>(null)
  const [toast, setToast] = useState<Json | null>(null)
  const lastNote = useRef<number>(0)
  const [typing, setTyping] = useState(false)
  const [flash, setFlash] = useState<'done' | 'fail' | null>(null)      // 일이 끝났거나 잘 안 됐을 때 캐릭터가 잠깐 짓는 표정
  const flashTimer = useRef(0)
  const taskStatus = useRef<Record<number, string>>({})

  const showFlash = useCallback((f: 'done' | 'fail') => {
    setFlash(f)
    clearTimeout(flashTimer.current)
    flashTimer.current = window.setTimeout(() => setFlash(null), 2800)
  }, [])
  useEffect(() => () => clearTimeout(flashTimer.current), [])
  // 맡긴 일이 끝나는 순간(진행 중이던 일이 다 됐거나 실패로 바뀔 때)에 표정을 짓는다. 그만둔 일에는 짓지 않는다.
  useEffect(() => {
    for (const t of tasks) {
      const was = taskStatus.current[t.id]
      if (['queued', 'running'].includes(was) && t.status === 'done') showFlash('done')
      else if (['queued', 'running'].includes(was) && t.status === 'failed') showFlash('fail')
      taskStatus.current[t.id] = t.status
    }
  }, [tasks, showFlash])

  const loadMsgs = useCallback((tid: number | null) => {
    if (!tid) return setMsgs([])
    get<Msg[]>(`/api/threads/${tid}/messages`).then(setMsgs).catch(() => {})
  }, [])

  useEffect(() => { loadMsgs(threadId) }, [threadId, loadMsgs])
  useEffect(() => {
    if (busy || !threadId) return
    const t = setInterval(() => loadMsgs(threadId), 3000)
    return () => clearInterval(t)
  }, [busy, threadId, loadMsgs])

  // 새 알림은 화면 위쪽에 잠깐 띄운다(웹 데모의 '푸시').
  useEffect(() => {
    if (!notifications.length) return
    const top = notifications[0]
    // 지금 보고 있는 대화에서 생긴 일은 대화 안의 카드가 이미 보여 주므로 따로 띄우지 않는다.
    const here = tab === 'chat' && top.ref?.thread_id != null && top.ref.thread_id === threadId
    if (lastNote.current && top.id > lastNote.current && !here) setToast(top)
    lastNote.current = Math.max(lastNote.current, top.id)
  }, [notifications]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(null), 6000)
    return () => clearTimeout(t)
  }, [toast])

  const reloadAll = () => {
    reloadThreads(); reloadApprovals(); reloadTasks(); reloadCalendar(); reloadMemories(); reloadNotes(); reloadSettings(); reloadHandoffs()
  }

  async function submit(text: string, from: number | null = threadId, files: Json[] = [], firstScreen?: FirstScreen) {
    if ((!text.trim() && !files.length) || busy) return
    setBusy(true)
    setMsgs((m) => [...(from ? m : []), { role: 'user', content: text, meta: files.length ? { attachments: files } : undefined }])
    setLive({ parts: [] })
    let tid = from
    let did = 0, asked = false, failed = false      // 이번 답에서 해낸 일(읽기만 한 것은 빼고), 승인을 물은 일, 마지막 도구가 잘 안 됐는지
    try {
      await streamChat(from, text, (ev) => {
        if (ev.type === 'attachments') {      // 서버가 다 읽은 자료(읽은 결과가 칩에 붙는다)
          setMsgs((m) => m.map((x, i) => (i === m.length - 1 && x.role === 'user' ? { ...x, meta: { ...x.meta, attachments: ev.items } } : x)))
          return
        }
        if (ev.type === 'thread') {
          tid = ev.thread_id
          if (!from) setThreadId(ev.thread_id)
        } else if (ev.type === 'text') {
          // 글자는 마지막 문단에 이어 붙이고, 도구 호출 뒤에 오는 글자는 새 문단으로 시작한다.
          setLive((l) => {
            const parts = [...(l?.parts ?? [])]
            const last = parts[parts.length - 1]
            if (last && 'text' in last) parts[parts.length - 1] = { text: last.text + ev.delta }
            else parts.push({ text: ev.delta })
            return { parts }
          })
        } else if (ev.type === 'tool_start') setLive((l) => ({ parts: l?.parts ?? [], working: true }))
        // 찾아보는 동안의 단계는 한 줄씩 쌓아 보여 주고, 도구가 끝나면 그 결과 줄(과정 보기)로 바뀐다.
        else if (ev.type === 'progress') setLive((l) => ({ parts: l?.parts ?? [], working: true, steps: [...(l?.steps ?? []), ev.text] }))
        else if (ev.type === 'tool' || ev.type === 'approval') {
          if (ev.type === 'approval') asked = true
          else {
            failed = ev.status === 'error'      // 다시 해서 됐으면 실패가 아니다
            // 찾아보기만 한 것(T0)과 이제 막 맡긴 일(끝나면 그때 표정을 짓는다)은 '다 됐어요'로 치지 않는다.
            if (!failed && ev.tier && ev.tier !== 'T0' && ev.card?.kind !== 'task') did++
          }
          setLive((l) => ({ parts: [...(l?.parts ?? []), { tool: ev }], working: true }))
        }
      }, files.map((f) => f.id), firstScreen)
      if (failed) showFlash('fail')
      else if (did && !asked) showFlash('done')
    } catch (e) {
      showFlash('fail')
      setToast({ title: '연결이 잠깐 끊겼어요', body: '조금 뒤에 다시 보내 주세요.', kind: 'error', detail: String(e) })
    } finally {
      setLive(null)
      setBusy(false)
      loadMsgs(tid)
      reloadAll()
    }
  }

  const newChat = () => { setThreadId(null); setMsgs([]); setTab('chat'); setDrawer(false) }
  const openThread = (id: number) => { setThreadId(id); setTab('chat'); setDrawer(false) }
  // 뚝딱 담당이 남긴 정리(kind='usage')는 한 번 열어 볼 때까지 첫 화면에 길을 보여 준다. 열어 봤는지는 이 기기에만 적어 둔다.
  const [seen, setSeen] = useState<number[]>(() => { try { return JSON.parse(localStorage.getItem('pa-seen-usage') ?? '[]') } catch { return [] } })
  const markSeen = (id: number) => setSeen((s) => {
    if (s.includes(id)) return s
    const next = [...s, id].slice(-20)
    try { localStorage.setItem('pa-seen-usage', JSON.stringify(next)) } catch { /* 저장소를 못 쓰면 이번 화면에서만 기억한다 */ }
    return next
  })
  // 열어 봤다고 적는 것은 뚝딱 담당의 대화뿐이다(다른 대화까지 적으면 목록이 밀려 이미 본 안내가 다시 뜬다)
  const openKind = threads.find((t) => t.id === threadId)?.kind
  useEffect(() => { if (threadId != null && openKind === 'usage') markSeen(threadId) }, [threadId, openKind])  // eslint-disable-line react-hooks/exhaustive-deps
  const fresh = threads.find((t) => t.kind === 'usage' && !seen.includes(t.id) && Date.now() - new Date(t.updated_at).getTime() < 7 * 86400000)
  /** 새 대화를 열고 바로 한마디를 보낸다(제안 수락, 맡겨 볼 일 누르기). */
  const ask = (prompt: string) => { setThreadId(null); setMsgs([]); setTab('chat'); submit(prompt, null) }
  const go = (t: Tab) => { setTab(t); if (t === 'me') setMePage(null) }

  const openToast = () => {
    const n = toast
    setToast(null)
    if (!n) return
    const tid = n.ref?.thread_id
    if (['approval', 'approval_done', 'approval_failed', 'task_done', 'briefing', 'handoff', 'usage'].includes(n.kind) && tid) openThread(tid)
    else if (['approval', 'task_done', 'handoff'].includes(n.kind)) setTab('inbox')
    else if (n.kind === 'card') setTab('explore')
    else if (n.kind === 'memory') { setTab('me'); setMePage('memory') }
  }

  const name: string = settings?.persona_name ?? '…'
  const color: string | undefined = settings?.persona_color
  const thread = threads.find((t) => t.id === threadId)
  const waiting = approvals.filter((a) => a.status === 'pending').length + handoffs.filter((h) => h.status === 'open').length
  const running = tasks.filter((t) => ['queued', 'running'].includes(t.status)).length
  const newCards = cards.filter((c) => c.status === 'new').length
  const badge: Record<Tab, number> = { chat: 0, explore: newCards, inbox: waiting, me: 0 }
  const sub = tab === 'me' && mePage !== null
  const look: string | undefined = settings?.persona_look
  // 캐릭터가 지금 하고 있는 일. 답하는 동안에는 그 단계를, 쉬는 동안에는 기다리는 승인, 방금 끝난 일, 돌고 있는 일, 선생님의 입력 순으로 본다.
  const lastPart = live?.parts[live.parts.length - 1]
  const mood: MascotState = busy ? (live?.working ? 'work' : lastPart && 'text' in lastPart ? 'speak' : 'think')
    : flash === 'fail' ? 'fail' : waiting > 0 ? 'ask' : flash ?? (running > 0 ? 'work' : typing ? 'listen' : 'idle')

  return (
    <div className="stage" style={themeVars(color)}>
      <div className="app" data-tab={tab}>
        {!sub && (
          <header className="top">
            <RoundBtn icon="menu" label="대화 목록" onClick={() => setDrawer(true)} />
            <button type="button" className="who" onClick={() => { setTab('me'); setMePage('persona') }} aria-label={`${name} 캐릭터 설정`}>
              <span className="face"><Mascot look={look} color={color} size={46} state={mood} /></span>
              <span className="name-tag">{name}</span>
            </button>
            {tab === 'chat' ? <RoundBtn icon="plus" label="새 대화" onClick={newChat} /> : <span className="round-gap" />}
            {settings?.time_offset_minutes ? <span className="clock-chip">데모 시계 {status ? `${fmtDay(status.now_kst)}` : ''}</span> : null}
          </header>
        )}

        {toast && (
          <button type="button" className="toast" onClick={openToast}>
            <b>{toast.title}</b>
            <span>{toast.body}</span>
          </button>
        )}

        <main className="view">
          {tab === 'chat' && (
            <Chat
              name={name} now={status?.now_kst} tainted={thread?.tainted} tukddak={status?.tukddak?.connected}
              note={fresh ? { title: fresh.title === '뚝딱 사용 기록 정리' ? '뚝딱 기록을 정리해 뒀어요' : '선생님, 반가워요! 인사 남겨 뒀어요', onOpen: () => openThread(fresh.id) }
                : status?.usage?.running ? { title: '뚝딱 기록을 정리하고 있어요', sub: '끝나면 여기서 알려 드릴게요. 그동안 평소처럼 쓰셔도 돼요.' } : null}
              msgs={msgs} live={live} busy={busy} empty={!threadId && msgs.length === 0}
              data={{ approvals, tasks, handoffs, notes }}
              onSend={(t, files, firstScreen) => submit(t, threadId, files, firstScreen)}
              onChange={() => { reloadAll(); loadMsgs(threadId) }}
              onTyping={setTyping}
            />
          )}
          {tab === 'explore' && <Explore cards={cards} reload={reloadCards} onAsk={ask} onOpenThread={(id) => { openThread(id); reloadAll() }} />}
          {tab === 'inbox' && <Inbox name={name} approvals={approvals} tasks={tasks} handoffs={handoffs} calendar={calendar} notes={notes} reload={reloadAll} openThread={openThread} />}
          {tab === 'me' && (
            <Me
              page={mePage} setPage={setMePage} settings={settings} status={status} memories={memories} notifications={notifications}
              reloadSettings={reloadSettings} reloadMemories={reloadMemories} reloadNotifications={reloadNotifications}
              onReset={() => { setThreadId(null); setMsgs([]); reloadAll(); reloadCards(); reloadNotifications() }}
            />
          )}
        </main>

        {!sub && (
          <nav className="tabbar" aria-label="화면 이동">
            {TABS.map((t) => (
              <button key={t.key} type="button" className={tab === t.key ? 'on' : ''} aria-label={t.label} title={t.label} onClick={() => go(t.key)}>
                <Icon name={tab === t.key ? `${t.icon}Fill` : t.icon} size={25} />
                {badge[t.key] > 0 && <span className="dot">{badge[t.key]}</span>}
                {t.key === 'inbox' && badge.inbox === 0 && running > 0 && <span className="dot run" />}
              </button>
            ))}
          </nav>
        )}

        {drawer && (
          <div className="drawer-wrap" onClick={() => setDrawer(false)}>
            <aside className="drawer" onClick={(e) => e.stopPropagation()}>
              <div className="drawer-head">
                <h2>대화</h2>
                <RoundBtn icon="close" label="닫기" onClick={() => setDrawer(false)} />
              </div>
              <button type="button" className="pill black block new-chat" onClick={newChat}>새 대화</button>
              <ul className="threads">
                {threads.length === 0 && <li className="empty">아직 나눈 대화가 없어요.</li>}
                {threads.map((t) => (
                  <li key={t.id}>
                    <button type="button" className={`thread ${t.id === threadId ? 'on' : ''}`} onClick={() => openThread(t.id)}>
                      <span className="t-icon"><Icon name={t.kind === 'briefing' ? 'sun' : t.kind === 'usage' ? 'note' : 'chat'} size={17} /></span>
                      <span className="t-title">{t.title}</span>
                      {t.tainted && <span className="taint" title="웹에서 읽은 내용이 섞인 대화예요. 남에게 닿는 일과 기억은 한 번 더 확인받아요.">웹</span>}
                      <small>{fmtDay(t.updated_at)}</small>
                    </button>
                  </li>
                ))}
              </ul>
              {threadId && thread?.kind !== 'briefing' && (
                <button type="button" className="text-btn end-chat" onClick={() => {
                  setDrawer(false)
                  setToast({ title: '대화를 마무리할게요', body: '이 대화에서 기억할 것을 정리하고 있어요.' })
                  send(`/api/threads/${threadId}/end`).then(reloadMemories)
                }}>지금 대화 마무리하고 기억 정리하기</button>
              )}
            </aside>
          </div>
        )}
      </div>
    </div>
  )
}
