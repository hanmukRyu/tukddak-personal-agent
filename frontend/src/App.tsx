/** 앱 틀: 위쪽 캐릭터와 이름표, 아래 탭 네 개(대화 · 둘러보기 · 맡긴 일 · 나), 알림.
    선생님마다 채팅은 하나다. 새 대화를 여는 길도 대화 목록도 없고, 들어오면 그 채팅이 이어진다(이야기가 바뀌는 것은 서버가 가린다). */
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { fmtDay, get, streamChat, type FirstScreen, type Json } from './api'
import { Chat, type Hello, type Live, type Msg } from './Chat'
import { Explore } from './Explore'
import { CalendarList, Inbox, Work } from './Inbox'
import { Me, type MePage } from './Me'
import { themeVars } from './theme'
import { Icon } from './ui'
import { Mascot, type MascotState } from './Mascot'
import { usePoll } from './hooks'
import { heldCount, jobTag, runningJobs } from './jobs'
import { ChargeHost, chargeToast, useChargeReturn } from './Charge'
import { useHold } from './fresh'
import { DESK, macState } from './shell'
import { MacChip, MacPage, NotesPane, Rail, Week } from './Desk'
import './App.css'

// cal · notes · mac 은 맥 앱의 창에만 있다(왼쪽 줄). 휴대폰 화면에서는 일정과 메모가 맡긴 일 안에 있다.
type Tab = 'chat' | 'explore' | 'inbox' | 'cal' | 'notes' | 'mac' | 'me'

/** 채팅 한 쪽: 메시지(번호순), 그보다 앞에 더 있는지, 지금 이야기의 상태, 메시지 속 카드가 가리키는 것들의 지금 상태. */
type Refs = { approvals: Json[]; tasks: Json[]; handoffs: Json[]; undone?: string[] }      // undone: 메시지 속 '되돌리기'가 붙은 일 가운데 이미 없어진 것
type Timeline = { messages: Msg[]; more: boolean; state?: { tainted: boolean }; refs?: Refs }
const NO_REFS: Refs = { approvals: [], tasks: [], handoffs: [], undone: [] }
const PAGE = 60
/** 자주 읽는 최근 목록에, 오래된 메시지의 카드가 가리키는 것을 더한다(최근 목록에 없으면 카드가 옛 상태로 굳어 보인다). */
const withRefs = (fresh: Json[], refs: Json[]) => [...fresh, ...refs.filter((r) => !fresh.some((f) => f.id === r.id))]

const TABS: { key: Tab; label: string; icon: string }[] = [
  { key: 'chat', label: '대화', icon: 'chat' },
  { key: 'explore', label: '둘러보기', icon: 'compass' },
  { key: 'inbox', label: '맡긴 일', icon: 'tray' },
  { key: 'me', label: '나', icon: 'person' },
]

export default function App() {
  const [status] = usePoll<Json>('/api/status', 10000, null)
  const [settings, reloadSettings] = usePoll<Json>('/api/settings', 8000, null)
  const [approvals, reloadApprovals] = usePoll<Json[]>('/api/approvals', 2000, [])
  const [tasks, reloadTasks] = usePoll<Json[]>('/api/tasks', 2000, [])
  const [cards, reloadCards] = usePoll<Json[]>('/api/cards', 3000, [])
  const [notifications, reloadNotifications] = usePoll<Json[]>('/api/notifications', 2000, [])
  const [handoffs, reloadHandoffs] = usePoll<Json[]>('/api/handoffs', 3000, [])
  const [calendar, reloadCalendar] = usePoll<Json>('/api/calendar?days=7', 4000, null)
  const [memories, reloadMemories] = usePoll<Json[]>('/api/memories', 3000, [])
  const [notes, reloadNotes] = usePoll<Json[]>('/api/notes', 4000, [])
  const [mac] = usePoll<Json>(DESK ? '/api/mac' : null, 5000, null)      // 맥 앱의 창에서만 읽는다

  const [tab, setTab] = useState<Tab>('chat')
  const [mePage, setMePage] = useState<MePage>(null)
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [chat, setChat] = useState<{ loaded: boolean; more: boolean; tainted: boolean; refs: Refs }>({ loaded: false, more: false, tainted: false, refs: NO_REFS })
  const olderMore = useRef<boolean | null>(null)      // 위로 올려 본 적이 있으면, 그보다 앞에 더 있는지
  // 방금 보낸 말은 서버 번호를 받기 전에 먼저 그린다. 번호를 받은 뒤에도 같은 열쇠로 그려야 그 말풍선이 새로 만들어지지 않는다
  // (새로 만들어지면 그사이 열어 둔 보낸 자료 창이 닫힌다).
  const sentKey = useRef<string | null>(null)
  const sentId = useRef<number | null>(null)      // 방금 보낸 말이 서버에서 받은 번호(답을 받는 동안만)
  const keys = useRef(new Map<number, string>())
  // 메시지 속 카드가 가리키는 확인·작업·넘기기의 지금 상태. 위로 올려 읽은 쪽의 것도 모아 둔다(끝부분만 다시 읽어도 사라지지 않게).
  const refs = useRef({ approvals: new Map<number, Json>(), tasks: new Map<number, Json>(), handoffs: new Map<number, Json>(), undone: new Set<string>() })
  const keepRefs = (r?: Refs): Refs => {
    for (const k of ['approvals', 'tasks', 'handoffs'] as const) for (const x of r?.[k] ?? []) refs.current[k].set(x.id, x)
    for (const key of r?.undone ?? []) refs.current.undone.add(key)
    return { approvals: [...refs.current.approvals.values()], tasks: [...refs.current.tasks.values()], handoffs: [...refs.current.handoffs.values()],
      undone: [...refs.current.undone] }
  }
  const [jump, setJump] = useState<number | null>(null)      // '대화에서 보기'로 찾아갈 이야기(그 이야기의 마지막 메시지로 간다)
  const [busy, setBusy] = useState(false)
  const [live, setLive] = useState<Live>(null)
  const [toast, setToast] = useState<Json | null>(null)
  useHold(!!toast)      // 알림이 떠 있는 동안에는 화면을 새로 고치지 않는다(결제 결과처럼 이 알림으로만 알리는 것이 있다)
  const lastNote = useRef<number>(0)
  const [typing, setTyping] = useState(false)
  const [flash, setFlash] = useState<'done' | 'fail' | null>(null)      // 일이 끝났거나 잘 안 됐을 때 캐릭터가 잠깐 짓는 표정
  const flashTimer = useRef(0)
  const taskStatus = useRef<Record<number, string>>({})
  const approvalStatus = useRef<Record<number, string>>({})

  const showFlash = useCallback((f: 'done' | 'fail') => {
    setFlash(f)
    clearTimeout(flashTimer.current)
    flashTimer.current = window.setTimeout(() => setFlash(null), 2800)
  }, [])
  useEffect(() => () => clearTimeout(flashTimer.current), [])
  // 맡긴 일이 끝나는 순간(진행 중이던 일이 다 됐거나 실패로 바뀔 때)에 표정을 짓는다. 그만둔 일에는 짓지 않는다.
  useLayoutEffect(() => {
    for (const t of tasks) {
      const was = taskStatus.current[t.id]
      if (['queued', 'running'].includes(was) && t.status === 'done') showFlash('done')
      else if (['queued', 'running'].includes(was) && t.status === 'failed') showFlash('fail')
      taskStatus.current[t.id] = t.status
    }
  }, [tasks, showFlash])
  // 승인한 일이 끝나는 순간에도 표정을 짓는다. 작업 카드로 넘어간 일(자료 만들기, 기출 분석, 조사)은 이제 막 맡긴 것이라 '다 됐어요'로 치지 않는다(끝나면 위에서 짓는다).
  // 화면을 그리기 전에 정한다: 일하는 자세에서 곧바로 끝난 표정으로 넘어가고, 그 사이에 쉬는 자세가 한 번 끼지 않게.
  useLayoutEffect(() => {
    for (const a of approvals) {
      const was = approvalStatus.current[a.id]
      const handed = a.result?.watch_generation ?? a.result?.watch_exam_setup ?? a.result?.task_id
      if (['pending', 'executing'].includes(was) && a.status === 'done' && !handed) showFlash('done')
      else if (['pending', 'executing'].includes(was) && a.status === 'failed') showFlash('fail')
      approvalStatus.current[a.id] = a.status
    }
  }, [approvals, showFlash])

  // 채팅의 끝부분을 읽는다. 위로 올려 보느라 더 읽어 둔 앞부분은 그대로 두고, 끝부분만 새것으로 바꾼다.
  // 답을 받는 동안에도 읽는다(뒤에서 끝난 일의 알림이 그때 온다). 그때는 보낸 말이 받은 번호(sentId)로 자리를 잡는다:
  // 서버는 그 말을 받은 때에 번호를 주고 한참 뒤에 적는다. 아직 적히지 않았어도 그 번호 자리에 세워야, 그 뒤에 온 알림이 그 말 아래에 선다.
  const loadMsgs = useCallback((sent = false) => {
    get<Timeline>(`/api/chat/messages?limit=${PAGE}`).then((r) => {
      if (sent && sentKey.current) {      // 방금 보낸 말이 번호를 받았다
        const mine = [...r.messages].reverse().find((m) => m.role === 'user')
        if (mine?.id != null && !keys.current.has(mine.id)) keys.current.set(mine.id, sentKey.current)
        sentKey.current = null
        sentId.current = null
      }
      const mineId = sent ? null : sentId.current
      // 답을 받는 중이면 이번 답은 아직 화면이 쓰고 있다(live). 서버에 막 적힌 그 답을 함께 그리면 잠깐 두 번 보인다.
      const latest = r.messages.filter((m) => !(mineId != null && m.role === 'assistant' && m.id! > mineId))
        .map((m) => (m.id != null && keys.current.has(m.id) ? { ...m, key: keys.current.get(m.id) } : m))
      setMsgs((prev) => {
        // 방금 보낸 말은 답이 끝나 다시 읽을 때까지 남긴다. 보내기 직전에 떠난 읽기가 늦게 돌아와 그 말풍선을 지우지 않게 한다.
        // 그 말이 번호를 받았으면(placed) 서버에 적히기 전에도 그 번호 자리에, 아직 못 받았으면(unsent) 맨 끝에 둔다.
        const have = new Set(latest.map((m) => m.id))
        const pending = sent ? null : sentKey.current
        const placed = prev.filter((m) => pending != null && m.key === pending && m.id != null && !have.has(m.id))
        const unsent = sent ? [] : prev.filter((m) => m.id == null)
        if (!latest.length) { olderMore.current = null; return [...placed, ...unsent] }
        const first = latest[0].id!
        const older = prev.filter((m) => m.id != null && m.id < first && !placed.includes(m))
        if (!older.length) olderMore.current = null
        const tail = placed.length ? [...latest, ...placed].sort((a, b) => a.id! - b.id!) : latest
        return [...older, ...tail, ...unsent]
      })
      if (!r.messages.length) for (const m of Object.values(refs.current)) m.clear()
      setChat({ loaded: true, more: r.more, tainted: !!r.state?.tainted, refs: keepRefs(r.refs) })
    }).catch(() => {})
  }, [])
  const loadOlder = useCallback(async () => {
    const first = msgs.find((m) => m.id != null)?.id
    if (first == null) return
    const r = await get<Timeline>(`/api/chat/messages?limit=${PAGE}&before=${first}`).catch(() => null)
    if (!r) return
    olderMore.current = r.more
    setMsgs((prev) => [...r.messages.filter((m) => !prev.some((x) => x.id === m.id)), ...prev])
    setChat((c) => ({ ...c, refs: keepRefs(r.refs) }))
  }, [msgs])

  useEffect(() => { loadMsgs() }, [loadMsgs])
  useEffect(() => {
    // 답을 받는 동안에도 읽는다. 다만 보낸 말이 아직 번호를 받지 못했으면 건너뛴다(그 말이 서버에 적혀 오면 같은 말이 둘로 보인다).
    const t = setInterval(() => { if (!busy || sentId.current != null) loadMsgs() }, 3000)
    return () => clearInterval(t)
  }, [busy, loadMsgs])

  // 새 알림은 화면 위쪽에 잠깐 띄운다(웹 데모의 '푸시').
  useEffect(() => {
    if (!notifications.length) return
    const top = notifications[0]
    // 채팅에서 생긴 일은 채팅을 보고 있으면 그 안의 카드가 이미 보여 주므로 따로 띄우지 않는다.
    const here = tab === 'chat' && top.ref?.thread_id != null
    const charge = String(top.kind).startsWith('charge')      // 결제 결과는 돌아온 화면이 바로 알린다(아래 useChargeReturn)
    if (lastNote.current && top.id > lastNote.current && !here && !charge) setToast(top)
    lastNote.current = Math.max(lastNote.current, top.id)
  }, [notifications]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(null), 6000)
    return () => clearTimeout(t)
  }, [toast])

  const reloadAll = () => {
    reloadApprovals(); reloadTasks(); reloadCalendar(); reloadMemories(); reloadNotes(); reloadSettings(); reloadHandoffs()
  }

  /** thread 는 고르는 카드의 선택지를 누를 때만 준다: 그 카드가 있는 이야기에서 답해야 "이 자료"가 맞는다. */
  async function submit(text: string, files: Json[] = [], firstScreen?: FirstScreen, thread?: number) {
    if ((!text.trim() && !files.length) || busy) return
    setBusy(true)
    sentKey.current = `sent-${Date.now()}`
    sentId.current = null
    setMsgs((m) => [...m, { key: sentKey.current!, role: 'user', content: text, meta: files.length ? { attachments: files } : undefined }])
    setLive({ parts: [] })
    let did = 0, asked = false, failed = false      // 이번 답에서 해낸 일(읽기만 한 것은 빼고), 승인을 물은 일, 마지막 도구가 잘 안 됐는지
    try {
      await streamChat(text, (ev) => {
        if (ev.type === 'thread') {      // 서버가 이 말을 받아 자리(번호)를 잡았다. 그 뒤에 오는 알림은 이 말 아래에 선다
          if (ev.message_id != null && sentKey.current) {
            const key = sentKey.current
            sentId.current = ev.message_id
            keys.current.set(ev.message_id, key)
            setMsgs((m) => m.map((x) => (x.key === key ? { ...x, id: ev.message_id } : x)))
          }
          return
        }
        if (ev.type === 'attachments') {      // 서버가 다 읽은 자료(읽은 결과가 칩에 붙는다)
          setMsgs((m) => m.map((x) => (x.key === sentKey.current ? { ...x, meta: { ...x.meta, attachments: ev.items } } : x)))
          return
        }
        if (ev.type === 'text') {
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
      }, files.map((f) => f.id), firstScreen, thread)
      if (failed) showFlash('fail')
      else if (did && !asked) showFlash('done')
    } catch (e) {
      showFlash('fail')
      setToast({ title: '연결이 잠깐 끊겼어요', body: '조금 뒤에 다시 보내 주세요.', kind: 'error', detail: String(e) })
    } finally {
      setLive(null)
      setBusy(false)
      loadMsgs(true)
      reloadAll()
    }
  }

  /** 채팅으로 가서 바로 한마디를 보낸다(제안 수락, 맡겨 볼 일 누르기). 새 이야기인지는 서버가 가린다. */
  const ask = (prompt: string) => { setTab('chat'); submit(prompt) }
  /** 채팅으로 간다. thread 를 주면 그 이야기의 마지막 메시지가 보이게 한다. */
  const goChat = (thread?: number) => { setTab('chat'); setJump(thread ?? null); loadMsgs() }
  const go = (t: Tab) => { setTab(t); if (t === 'me') setMePage(DESK ? 'persona' : null) }
  // 토스에서 결제를 마치고 돌아왔으면 승인을 맡기고, 결과를 대화(충전 카드)와 위쪽 알림으로 보여 준다.
  const paying = useChargeReturn((r) => {
    const note = chargeToast(r)
    if (note) setToast({ ...note, kind: 'charge' })
    goChat()
    reloadApprovals()
  })

  const openToast = () => {
    const n = toast
    setToast(null)
    if (!n) return
    const tid = n.ref?.thread_id
    if (['approval', 'approval_done', 'approval_failed', 'task_done', 'briefing', 'handoff', 'usage'].includes(n.kind) && tid) goChat(tid)
    else if (['approval', 'task_done', 'handoff'].includes(n.kind)) setTab('inbox')
    else if (n.kind === 'card') setTab('explore')
    else if (n.kind === 'memory') { setTab('me'); setMePage('memory') }
  }

  const name: string = settings?.persona_name ?? '…'
  // 뚝딱 담당의 첫인사(서버가 대화에 남긴다)가 있는가. 화면의 첫 인사가 같은 소개를 되풀이하지 않게 Chat 에 알린다.
  // 읽어 온 메시지에 있거나 서버가 있다고 하면 said. 사용 기록을 정리하는 중이거나 아직 상태를 모르면 wait(곧 올 수 있다). 아니면 null.
  // 뚝딱 담당이 남긴 글이 첫인사가 아니라 사용 기록을 정리한 글이면(state=history) 정리가 끝난 것이고 첫인사는 오지 않는다.
  const usageNote = msgs.find((m) => m.meta?.kind === 'usage_summary')
  const hello: Hello = (usageNote && usageNote.meta?.state !== 'history') || status?.usage?.hello ? 'said'
    : !usageNote && (!status || status.usage?.running) ? 'wait' : null
  const color: string | undefined = settings?.persona_color
  const waiting = approvals.filter((a) => a.status === 'pending').length + handoffs.filter((h) => h.status === 'open').length
    + tasks.filter((t) => heldCount(t) > 0).length      // 만든 문항 가운데 한 번 봐 달라고 한 것이 있는 자료
  // 뒤에서 도는 일(승인받아 실행 중인 일, 작업 카드, 기록 정리). 캐릭터의 자세, 이름표 아래 꼬리표, 맡긴 일 탭의 점이 이것 하나를 본다.
  // 기록 정리는 정리한 글이 대화에 오면 끝난 것이다(상태는 10초에 한 번 읽어서, 그것만 보면 글이 온 뒤에도 꼬리표가 남는다).
  const jobs = runningJobs(approvals, tasks, !!status?.usage?.running && !usageNote)
  const tag = jobTag(jobs)
  const running = jobs.filter((j) => j.key !== 'usage').length      // 맡긴 일 화면의 '하는 중'에 보이는 것
  const newCards = cards.filter((c) => c.status === 'new').length
  const badge: Partial<Record<Tab, number>> = { explore: newCards, inbox: waiting }
  const sub = !DESK && tab === 'me' && mePage !== null      // 넓은 창에서는 하위 화면이 옆 칸에 열린다. 왼쪽 줄은 그대로 있다
  const look: string | undefined = settings?.persona_look
  // 캐릭터가 지금 하고 있는 일. 답하는 동안에는 그 단계를, 쉬는 동안에는 기다리는 승인, 방금 끝난 일, 돌고 있는 일, 선생님의 입력 순으로 본다.
  // 답하는 동안에도 뒤에서 도는 일은 꼬리표가 계속 가리킨다.
  const lastPart = live?.parts[live.parts.length - 1]
  const mood: MascotState = busy ? (live?.working ? 'work' : lastPart && 'text' in lastPart ? 'speak' : 'think')
    : flash === 'fail' ? 'fail' : waiting > 0 ? 'ask' : flash ?? (jobs.length > 0 ? 'work' : typing ? 'listen' : 'idle')

  // 넓은 창에서는 캐릭터가 대화 위에만 선다. 다른 화면은 제목이 그 자리를 쓴다.
  const body = (
    <>
        {!sub && (!DESK || tab === 'chat') && (
          <header className="top">
            <span className="round-gap" />
            <button type="button" className="who" onClick={() => { setTab('me'); setMePage('persona') }} aria-label={`${name} 캐릭터 설정`}>
              <span className="face"><Mascot look={look} color={color} size={46} state={mood} /></span>
              <span className="name-tag">{name}</span>
              {tag && <span className="doing-tag" role="status"><i />{tag}</span>}
            </button>
            <span className="round-gap" />
            {settings?.time_offset_minutes ? <span className="clock-chip">데모 시계 {status ? `${fmtDay(status.now_kst)}` : ''}</span> : null}
          </header>
        )}
        {DESK && tab !== 'mac' && mac && <MacChip mac={macState(mac)} onClick={() => go('mac')} />}      {/* 서버의 답을 받기 전에는 '연결 안 됨'이라고 띄우지 않는다 */}

        {toast && (
          <button type="button" className="toast" onClick={openToast}>
            <b>{toast.title}</b>
            <span>{toast.body}</span>
          </button>
        )}

        {paying && <div className="charge-wait" role="status"><span className="spin" />결제를 확인하고 있어요…</div>}
        <ChargeHost />

        <main className="view">
          {tab === 'chat' && (
            <Chat
              name={name} now={status?.now_kst} tainted={chat.tainted} tukddak={status?.tukddak?.connected}
              note={status?.usage?.running ? { title: '뚝딱 기록을 정리하고 있어요', sub: '끝나면 여기서 알려 드릴게요. 그동안 평소처럼 쓰셔도 돼요.' } : null}
              hello={hello}
              msgs={msgs} live={live} busy={busy} loaded={chat.loaded} more={olderMore.current ?? chat.more} onOlder={loadOlder}
              jump={jump} onJumped={() => setJump(null)}
              data={{ approvals: withRefs(approvals, chat.refs.approvals), tasks: withRefs(tasks, chat.refs.tasks), handoffs: withRefs(handoffs, chat.refs.handoffs), notes, undone: chat.refs.undone }}
              onSend={(t, files, firstScreen, thread) => submit(t, files, firstScreen, thread)}
              onChange={() => { reloadAll(); loadMsgs() }}
              onTyping={setTyping}
            />
          )}
          {tab === 'explore' && <Explore cards={cards} reload={reloadCards} onAsk={ask} onOpenThread={(id) => { goChat(id); reloadAll() }} />}
          {tab === 'inbox' && !DESK && <Inbox name={name} approvals={approvals} tasks={tasks} handoffs={handoffs} calendar={calendar} notes={notes} reload={reloadAll} openThread={goChat} />}
          {tab === 'inbox' && DESK && (
            <div className="page inbox">
              <div className="page-head"><h1>맡긴 일</h1></div>
              <Work name={name} approvals={approvals} tasks={tasks} handoffs={handoffs} reload={reloadAll} openThread={goChat} lanes />
            </div>
          )}
          {tab === 'cal' && (calendar ? <Week data={calendar} name={name} now={status?.now_kst} /> : <div className="page"><CalendarList data={calendar} name={name} /></div>)}
          {tab === 'notes' && <NotesPane items={notes} reload={reloadNotes} />}
          {tab === 'mac' && <MacPage mac={mac} />}
          {tab === 'me' && (
            <Me
              page={mePage} setPage={setMePage} settings={settings} status={status} memories={memories} notifications={notifications}
              reloadSettings={reloadSettings} reloadMemories={reloadMemories} reloadNotifications={reloadNotifications}
              onReset={() => { setMsgs([]); loadMsgs(); reloadAll(); reloadCards(); reloadNotifications() }}
            />
          )}
        </main>

        {!sub && !DESK && (
          <nav className="tabbar" aria-label="화면 이동">
            {TABS.map((t) => (
              <button key={t.key} type="button" className={tab === t.key ? 'on' : ''} aria-label={t.label} title={t.label} onClick={() => go(t.key)}>
                <Icon name={tab === t.key ? `${t.icon}Fill` : t.icon} size={25} />
                {(badge[t.key] ?? 0) > 0 && <span className="dot">{badge[t.key]}</span>}
                {t.key === 'inbox' && !badge.inbox && running > 0 && <span className="dot run" />}
              </button>
            ))}
          </nav>
        )}
    </>
  )

  return (
    <div className="stage" style={themeVars(color)}>
      {DESK ? (
        <div className="app desk" data-tab={tab}>
          <Rail tab={tab} go={go} badge={badge} running={running} mac={macState(mac)} />
          <div className="main">{body}</div>
        </div>
      ) : <div className="app" data-tab={tab}>{body}</div>}
    </div>
  )
}
