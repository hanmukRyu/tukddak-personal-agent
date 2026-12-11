/** 대화 화면: 하나로 이어지는 채팅의 말풍선, 대화 속 카드(한 일·확인·진행 중인 일), 들어왔을 때의 인사와 제안, 입력창. */
import { Fragment, useEffect, useLayoutEffect, useRef, useState, type DragEvent as ReactDragEvent, type ReactNode } from 'react'
import { fmtClock, fmtDay, fmtStamp, get, josa, sameDay, send, stripMem, type FirstScreen, type Json } from './api'
import { forgetTypedGreetings, useTypedLines, welcomeAt } from './typed'
import { Doing, Icon, Markdown, Rows, Spin } from './ui'
import { UsageCard } from './UsageCard'
import { FileCard, GenResultCard, Question } from './Generation'
import { DESK } from './shell'
import { AttachButton, AttachTray, ChoicesCard, SentFiles, useAttachments, WorkCard } from './Attachments'
import { ExamSetupCard, SetupFixForm } from './ExamSetup'
import { MockFixForm } from './MockExam'
import { LiveView } from './Live'
import { ChargeDone, CreditShopCard, CreditShortCard } from './Charge'
import { useHold } from './fresh'
import { ShowCard } from './ShowCard'

export type Msg = { id?: number; key?: string; thread_id?: number; role: 'user' | 'assistant' | 'event'; content: string; meta?: Json; created_at?: string }
/** 답을 이루는 조각. 말한 순서대로 놓인다: 문단(말풍선) 또는 도구 호출. */
export type Part = { text: string } | { tool: Json }
export type Live = { parts: Part[]; working?: boolean; steps?: string[] } | null   // working: 도구를 부르는 중(글자가 아직 안 오는 동안). steps: 그 도구가 알려 온 진행 상황

export type ChatData = { approvals: Json[]; tasks: Json[]; handoffs: Json[]; notes: Json[]; undone?: string[] }      // undone: 이미 되돌린 일("종류:번호")

type Props = {
  name: string
  now?: string
  tainted?: boolean      // 지금 이야기에 웹이나 보낸 자료에서 읽은 내용이 섞여 있다
  tukddak?: boolean      // 뚝딱에 이어져 있다(대화에서 변형문제와 워크북, 동형모의고사를 만들 수 있다)
  // 인사 아래에 보여 줄 한 줄: 뚝딱 담당이 지금 사용 기록을 정리하는 중일 때
  note?: { title: string; sub?: string } | null
  // 뚝딱 담당의 첫인사(서버가 대화에 남기는 메시지). said: 대화에 있다. wait: 곧 올 수 있다(사용 기록을 정리하는 중이거나 아직 모른다). null: 없다.
  // 처음 온 선생님에게 화면이 쓰는 인사는 이것을 보고 정한다: 있으면 제 소개를 다시 하지 않고, 올 수 있는 동안은 쓰지 않고 기다린다.
  hello?: Hello
  msgs: Msg[]
  live: Live
  busy: boolean
  loaded: boolean        // 채팅을 한 번 읽어 왔다(그 전에는 비어 있는지 알 수 없다)
  more: boolean          // 지금 보이는 것보다 앞의 이야기가 더 있다
  onOlder: () => Promise<void>
  jump: number | null    // 이 이야기의 마지막 메시지가 보이게 한다('대화에서 보기')
  onJumped: () => void
  data: ChatData
  // files: 함께 보내는 자료(이미 올려 둔 것). firstScreen: 인사와 제안이 떠 있는 동안 보낸 말일 때. thread: 고르는 카드의 선택지를 눌렀을 때 그 카드가 있는 이야기
  onSend: (text: string, files?: Json[], firstScreen?: FirstScreen, thread?: number) => void
  onChange: () => void
  onTyping?: (typing: boolean) => void    // 입력창에 글을 쓰는 동안 true(캐릭터가 듣는 자세를 한다)
}

/** 인사와 제안을 언제 띄우는가(서버가 정한다): first 는 아직 한마디도 안 한 선생님, back 은 마지막으로 말한 지 한 시간이 넘어 돌아온 선생님. 이야기하는 중에는 띄우지 않는다. */
type WelcomeMode = 'first' | 'back' | null
export type Hello = 'said' | 'wait' | null

/** 인사와 함께 뜨는 제안 하나. 첫 화면 담당(backend/app/starter.py)이 선생님의 기억에서 골라 둔 것이고, 많아야 세 개다.
    source 가 intro 인 것은 글이 정해져 있는 기본 문구다. 서버가 이 선생님의 상태에 맞는 줄만 보낸다(일정이 있을 때만 일정 버튼).
    그래서 세 개보다 적거나 하나도 없을 수 있다(그때는 인사만 뜬다). */
type Starter = { id: number | null; type: string; text: string; hint?: string; lead?: string; source?: string }
const HELLO_WAIT_MS = 8000      // 뚝딱 담당의 첫인사를 기다리는 시간의 끝. 새 선생님의 정리는 몇 초면 끝난다
const SEEN_MS = 2000      // 제안이 이만큼 화면에 떠 있어야 '보였다'고 알린다(잠깐 스친 것을 안 누른 것으로 세지 않게)

type StarterBatch = { items: Starter[]; view: { current: number | null } }
const starterBatch = (items: Starter[]): StarterBatch => ({ items, view: { current: null } })
const sameStarter = (a: Starter, b: Starter) =>
  a.id === b.id && a.text === b.text && a.hint === b.hint && a.lead === b.lead && a.type === b.type && a.source === b.source

/** 골라 둔 제안과 지금 띄울지를 읽고, 다시 고르는 중이거나 탭으로 돌아왔을 때 갱신한다.
    글을 쓰거나 이미 본 목록에는 새 버튼만 추가하지 않는다. 서버가 뺀 버튼은 이때도 철회한다. */
function useStarters(on: boolean, typing: { current: boolean }) {
  const [batch, setBatch] = useState(() => starterBatch([]))
  const [loaded, setLoaded] = useState(false)      // 첫 응답이 왔다(인사를 이때 쓰기 시작한다)
  const [mode, setMode] = useState<WelcomeMode>(null)
  const dismissed = useRef(false)      // 선생님이 말을 보냈다. 다시 들어오거나 탭으로 돌아올 때까지는 늦게 온 응답으로 인사를 되살리지 않는다
  const current = useRef(batch)
  const again = useRef(() => {})      // 지금 다시 읽는다(뚝딱 담당의 첫인사가 도착했다: 그 뒤에 서버가 버튼을 다시 고른다)
  useEffect(() => {
    const replace = (items: Starter[]) => {
      const next = starterBatch(items)
      current.current = next
      setBatch(next)
    }
    if (!on) {
      if (current.current.items.length) replace([])
      return
    }
    let dead = false
    let latest = 0
    let timer = 0
    const load = (n: number) => {
      const request = ++latest
      get<{ items: Starter[]; pending: boolean; welcome?: WelcomeMode }>('/api/starters').then((r) => {
        if (dead || request !== latest || dismissed.current) return
        setMode(r.welcome ?? null)
        const { items, view } = current.current
        const free = n === 0 || (!typing.current && (view.current === null || items.every((i) => i.source === 'intro')))
        const removed = items.some((i) => !r.items.some((next) => sameStarter(i, next)))
        const changed = items.length !== r.items.length || items.some((i, index) => !sameStarter(i, r.items[index]))
        if (changed && (free || removed)) replace(r.items)
        if (r.pending && n < 3) timer = window.setTimeout(() => load(n + 1), [3000, 5000, 8000][n])
      }).catch(() => {}).finally(() => { if (!dead) setLoaded(true) })
    }
    load(0)
    const back = () => {
      if (document.visibilityState !== 'visible') return
      clearTimeout(timer)
      dismissed.current = false
      load(1)
    }
    again.current = () => { clearTimeout(timer); load(1) }
    document.addEventListener('visibilitychange', back)
    return () => { dead = true; clearTimeout(timer); again.current = () => {}; document.removeEventListener('visibilitychange', back) }
  }, [on, typing])
  /** 선생님이 말을 보냈다. 인사와 제안을 거둔다(다시 들어오거나 한참 뒤에 돌아올 때까지). */
  const hide = () => {
    dismissed.current = true
    forgetTypedGreetings()
    setMode(null)
    const next = starterBatch([])
    current.current = next
    setBatch(next)
  }
  return { batch, current, loaded, mode, hide, again }
}

export function Chat({ name, now, tainted, tukddak, note, hello, msgs, live, busy, loaded, more, onOlder, jump, onJumped, data, onSend, onChange, onTyping }: Props) {
  const [input, setInput] = useState('')
  // 글자를 칠 때마다 '쓰는 중'으로 알리고, 1.5초 동안 멈추거나 입력창이 비면 거둔다.
  useEffect(() => {
    if (!onTyping) return
    if (!input.trim()) return onTyping(false)
    onTyping(true)
    const t = setTimeout(() => onTyping(false), 1500)
    return () => clearTimeout(t)
  }, [input, onTyping])
  useEffect(() => () => onTyping?.(false), [onTyping])      // 쓰다가 다른 탭으로 가면 화면이 사라지므로 여기서 거둔다
  const bottom = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLTextAreaElement>(null)

  const liveSize = live ? live.parts.length + (live.steps?.length ?? 0) + live.parts.reduce((n, p) => n + ('text' in p ? p.text.length : 0), 0) : 0
  const cardCount = msgs.reduce((n, m) => n + (m.meta?.links?.length ?? 0), 0)
  const empty = loaded && msgs.length === 0
  const lastKey = msgs.length ? msgs[msgs.length - 1].id ?? `new${msgs.length}` : null
  const firstKey = msgs.length ? msgs[0].id ?? null : null
  const opened = useRef(false)      // 채팅을 열고 맨 아래로 한 번 내려갔다

  // 선택지는 “이 자료”를 보내므로, 서버가 가리키는 최신 첨부보다 오래된 카드는 실행하지 않는다.
  const latestAttachment = msgs.reduce((last, m, i) => m.role === 'user' && m.meta?.attachments?.length ? i : last, -1)
  const files = useAttachments()
  useHold(files.items.length > 0)      // 붙여 두고 아직 보내지 않은 파일이 있으면 화면을 새로 고치지 않는다
  const typed = useRef(false)
  typed.current = !!input.trim()
  const starters = useStarters(true, typed)

  // 처음 온 선생님의 인사는 띄울 때의 자리에 선다. 그 뒤에 온 글(뚝딱 사용 기록을 정리한 글 등)은 인사 아래, 진행 카드가 있던 자리에 선다.
  // 인사는 저장된 글이 아니라서, 늘 마지막 메시지 아래에만 그리면 나중에 온 글이 먼저 있던 인사 위로 올라간다.
  // 뚝딱 담당의 첫인사가 대화에 있으면(said) 옮기지 않는다. 그 인사가 곧 인사이고, 화면이 그 아래에 놓는 것은 안내와 버튼뿐이라서
  // 늘 맨 아래에 둔다(그 인사의 카드로 만든 결과가 카드 바로 아래에 이어진다).
  const [greetedAt, setGreetedAt] = useState(welcomeAt.get)
  const after = (m: Msg) => hello !== 'said' && greetedAt !== null && (m.id ?? Infinity) > greetedAt
  // 다른 탭에 갔다 왔거나 새로 고쳤을 때: 제안을 다시 읽어 오기 전에도 인사가 서 있던 자리를 안다.
  // 기다렸다가 그리면 그 뒤에 온 글이 잠깐 맨 위에 혼자 섰다가 인사 아래로 내려간다.
  const standing = !starters.loaded && !live && msgs.some(after)
  const welcome: WelcomeMode = loaded ? (standing ? 'first' : starters.mode) : null
  const newest = msgs.reduce((n, m) => Math.max(n, m.id ?? 0), 0)
  useEffect(() => {
    if (welcome !== 'first' || greetedAt !== null) return
    welcomeAt.set(newest)
    setGreetedAt(newest)
  }, [welcome, greetedAt, newest])
  const cameLater = (m: Msg) => welcome === 'first' && !live && after(m)
  const onTop = loaded && !msgs.some((m) => !cameLater(m))      // 인사가 채팅의 맨 위다(빈 채팅이거나, 있는 글이 모두 인사 뒤에 왔다)
  const openedEmpty = useRef(false)       // 빈 채팅으로 열었다(인사가 화면의 전부였다)

  useEffect(() => {
    const box = bottom.current?.parentElement
    if (!box) return
    // 빈 채팅은 인사가 보이게 맨 위에 둔다. 화면이 짧을 때 맨 아래로 내리면 인사가 헤더 밑으로 잘려 들어간다.
    if (empty) { openedEmpty.current = true; box.scrollTo({ top: 0 }); return }
    if (!msgs.length) return
    if (!opened.current) {
      opened.current = true
      // 빈 채팅의 인사 아래로 첫 글이 도착했을 때는 보던 자리를 옮기지 않는다(진행 카드가 있던 자리에 그 글이 선다).
      // 글이 이미 있는 채팅을 열 때는 여느 때처럼 맨 아래로 간다. 그 뒤에 오는 글도 여느 때처럼 따라간다.
      if (!(openedEmpty.current && onTop)) bottom.current?.scrollIntoView({ block: 'end' })
      return
    }
    // 위로 올려 지난 이야기를 읽는 중이면 새 알림이 와도 끌어내리지 않는다. 답을 받는 중에는 따라 내려간다.
    if (!busy && box.scrollHeight - box.scrollTop - box.clientHeight > 700) return
    bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [lastKey, liveSize, cardCount, empty]) // eslint-disable-line react-hooks/exhaustive-deps
  // 앞의 이야기를 더 읽어 와도 보던 자리가 그대로 있게 한다.
  const keep = useRef<{ height: number; top: number } | null>(null)
  const older = async () => {
    const box = bottom.current?.parentElement
    if (box) keep.current = { height: box.scrollHeight, top: box.scrollTop }
    await onOlder()
  }
  useLayoutEffect(() => {
    const box = bottom.current?.parentElement
    if (box && keep.current) box.scrollTop = box.scrollHeight - keep.current.height + keep.current.top
    keep.current = null
  }, [firstKey])
  // '대화에서 보기': 그 이야기의 마지막 메시지로 간다(읽어 둔 범위 안에 있을 때).
  useEffect(() => {
    if (jump == null || !msgs.length) return
    const at = [...(bottom.current?.parentElement?.querySelectorAll<HTMLElement>(`[data-thread="${jump}"]`) ?? [])].pop()
    at?.scrollIntoView({ block: 'center' })
    onJumped()
  }, [jump, msgs.length]) // eslint-disable-line react-hooks/exhaustive-deps

  // 입력창 높이를 내용에 맞춘다(최대 다섯 줄쯤).
  useEffect(() => {
    const el = box.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 120)}px`
  }, [input])

  // 어디서 보냈든(제안 카드 수락, 고르는 카드) 말이 나가면 인사와 제안을 거둔다.
  // 인사가 섰던 자리도 함께 잊는다. 그 말이 서버에 닿지 못해 인사가 다시 뜨면 그것은 새 인사다.
  const hideWelcome = () => { starters.hide(); setGreetedAt(null) }
  const reloadStarters = starters.again
  // 화면을 연 뒤에 첫인사가 도착했을 때만 다시 읽는다. 이미 있던 인사라면 처음 읽은 것으로 충분하다.
  const helloWas = useRef(hello)
  useEffect(() => {
    if (hello === 'said' && helloWas.current !== 'said') reloadStarters.current()
    helloWas.current = hello
  }, [hello, reloadStarters])
  useEffect(() => { if (busy) hideWelcome() }, [busy]) // eslint-disable-line react-hooks/exhaustive-deps
  const submit = () => {
    if (busy || files.uploading) return
    const sending = files.sendable
    if (!input.trim() && !sending.length) return
    // 인사와 제안이 떠 있는 동안 직접 써서 보내는 말이다. 제안을 보고도 누르지 않은 것인지 서버가 가릴 수 있게, 보였다고 적어 둔 번호를 함께 보낸다.
    onSend(input, sending.map((f) => ({ id: f.id, name: f.name, kind: f.kind, status: f.state, summary: f.summary, has_preview: !!f.image })),
      welcome ? { view: starters.current.current.view.current, picked: null, lead: leadOf(starters.current.current.items) } : undefined)
    hideWelcome()
    setInput('')
    files.clear()
  }

  const rows = msgs.map((m, i) => {
    const prev = msgs[i - 1]
    const stamp = m.created_at && (!prev?.created_at || !sameDay(prev.created_at, m.created_at)) ? fmtStamp(m.created_at, now) : null
    return {
      later: cameLater(m), usage: m.meta?.kind === 'usage_summary',
      node: (
        <div key={m.key ?? m.id ?? `l${i}`} className="msg-wrap" data-thread={m.thread_id}>
          {stamp && <div className="stamp">{stamp}</div>}
          <Message m={m} name={name} data={data} onChange={onChange} onPick={busy || i < latestAttachment ? undefined : (t) => onSend(t, undefined, undefined, m.thread_id)} />
        </div>
      ),
    }
  })
  const later = rows.filter((r) => r.later)
  // 화면을 연 뒤에 뚝딱 사용 기록 카드가 도착했다. 서버는 그 기록으로 버튼을 다시 고르는 중이다(문항 수, 학교, 시험일). 다시 읽고, 고르는 동안 조금 더 기다린다.
  // 다시 읽지 않으면 처음 로그인한 선생님의 화면에 기록을 정리하기 전의 버튼(5문항)이 남는다.
  const landed = later.some((r) => r.usage)
  const landedWas = useRef(landed)
  useEffect(() => {
    if (landed && !landedWas.current) reloadStarters.current()
    landedWas.current = landed
  }, [landed, reloadStarters])

  // 인사와 제안은 입력창 바로 위(인사를 띄울 때의 마지막 메시지 아래)에 선다. 빈 채팅에서는 그것이 화면의 전부다.
  // 자리를 하나로 둬서, 인사를 쓰는 동안 뚝딱 담당의 첫인사나 브리핑이 위에 도착해도 인사를 처음부터 다시 쓰지 않는다.
  // 처음 온 선생님의 인사 뒤에 온 글(later)은 인사와 제안 사이에 선다.
  const greeting = welcome && (
    <Welcome mode={welcome} top={onTop} name={name} now={now} tukddak={tukddak} note={note} hello={hello} batch={starters.batch} loaded={starters.loaded}
      later={later.map((r) => r.node)} landed={landed}
      onPick={(s) => {
        if (starters.current.current !== starters.batch) return
        onSend(s.text, undefined, { view: starters.batch.view.current, picked: s.id, lead: leadOf(starters.batch.items) })
        hideWelcome()
      }} />
  )

  // 넓은 창(맥 앱)에서는 파일을 대화 위에 끌어다 놓아도 자료로 올린다. 붙여 넣기, 더하기 단추와 같은 길(files.add)이다.
  const drop = DESK ? {
    onDragOver: (e: ReactDragEvent) => { if (e.dataTransfer.types.includes('Files')) e.preventDefault() },
    onDrop: (e: ReactDragEvent) => {
      const dropped = Array.from(e.dataTransfer.files)
      if (!dropped.length) return
      e.preventDefault()
      if (!busy) files.add(dropped)
    },
  } : {}

  return (
    <div className="chat" {...drop}>
      <div className="msgs">
        {more && <button type="button" className="text-btn older" onClick={older}>앞의 이야기 더 보기</button>}
        {rows.filter((r) => !r.later).map((r) => r.node)}
        {live && (
          <div className="msg assistant">
            <Parts parts={live.parts} name={name} data={data} onChange={onChange} />
            {live.steps && live.steps.length > 0 && <Steps steps={live.steps} running />}
            {(live.parts.length === 0 || live.working || 'tool' in live.parts[live.parts.length - 1]) && (
              <div className="bubble typing" aria-label="답을 쓰는 중"><i /><i /><i /></div>
            )}
          </div>
        )}
        {tainted && !live && !welcome && (
          <div className="line gray">지금 이야기에는 웹이나 보내 주신 자료에서 읽은 내용이 섞여 있어요. 남에게 닿는 일과 기억은 한 번 더 확인받아요.</div>
        )}
        {welcome && !live && greeting}
        <div ref={bottom} className="bottom-pad" />
      </div>
      <form className="composer" data-busy={busy ? '1' : '0'} onSubmit={(e) => { e.preventDefault(); submit() }}>
        <AttachTray items={files.items} onRemove={files.remove} />
        <AttachButton onFiles={files.add} disabled={busy} />
        <textarea
          ref={box}
          rows={1}
          value={input}
          placeholder={files.items.length ? '무엇을 할지 적어 주세요(비워도 돼요)' : '메시지 보내기'}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit() }
          }}
          onPaste={(e) => {      // 화면 캡처나 복사한 사진을 붙여 넣으면 자료로 올린다. 글은 그대로 입력창에 들어간다
            const pasted = Array.from(e.clipboardData?.files ?? [])
            if (pasted.length) { e.preventDefault(); files.add(pasted) }
          }}
        />
        <button className="send" aria-label="보내기" disabled={busy || files.uploading || (!input.trim() && !files.sendable.length)}><Icon name="send" size={20} /></button>
      </form>
    </div>
  )
}

// 화면이 보여 주는 뚝딱의 한마디는 맨 앞의 것 하나다. 그 한마디를 가진 제안의 id(없으면 null).
function leadOf(items: Starter[]): number | null {
  return items.find((s) => s.lead)?.id ?? null
}

// 돌아온 선생님께 건네는 인사. 때에 맞춰, 바로 일할 준비가 된 조교의 말투로 맞는다(싹싹하게).
// "다시 오셨네요"처럼 돌아왔다는 사실을 짚는 말은 쓰지 않는다(방금 나눈 대화 바로 밑에 뜨면 어색하다).
// 이름이 뚝딱일 때만 이름을 살린 말("뚝딱 해 둘게요")을 쓴다. 선생님이 이름을 바꿨으면 "바로"라고 한다.
// asks: 바로 뒤에 뚝딱이 건네는 한마디(챙길 일, 맞춤 제안)가 이어지는가. 저녁 인사의 "하나만 끝내 둘까요?"는 건넬 일이 있을 때만 말이 된다.
function backGreeting(hour: number, name: string, asks: boolean): string {
  const quick = name === '뚝딱' ? '뚝딱' : '바로'
  if (hour >= 5 && hour < 11) return `좋은 아침이에요, 선생님! 오늘도 ${quick} 도울게요.`
  if (hour >= 11 && hour < 17) return `선생님, 오셨어요! 말씀만 하세요. ${quick} 해 둘게요.`
  if (hour >= 17 && hour < 22) return asks ? `선생님, 퇴근 전에 하나만 ${quick} 끝내 둘까요?` : `선생님, 오셨어요! 퇴근 전에 맡기실 일 있으면 ${quick} 해 둘게요.`
  return `선생님, 늦게까지 고생 많으세요! 얼른 ${quick} 끝내 둘게요.`
}

function Welcome({ mode, top, name, now, tukddak, note, hello, batch, loaded, later, landed, onPick }: {
  mode: 'first' | 'back'; top: boolean; name: string; now?: string; tukddak?: boolean; note?: Props['note']; hello?: Hello; batch: StarterBatch; loaded: boolean
  later: ReactNode[]      // 이 인사 뒤에 온 글. 인사와 제안 사이에 선다
  landed: boolean         // 그 가운데 뚝딱 담당의 글이 있다(진행 카드가 알려 주겠다고 한 것이 왔다)
  onPick: (s: Starter) => void
}) {
  // 맨 위 맞춤 제안이 가져온 한마디가 있으면 그것으로 말을 건다. 첫 응답을 1.2초까지만 기다린다.
  const lead = batch.items.find((s) => s.lead)?.lead      // 맞춤 제안이 앞에 오므로 그 한마디가 먼저다. 없으면 챙길 일(기본 문구 자리에 실린다)의 한마디
  const [late, setLate] = useState(false)
  useEffect(() => { const t = setTimeout(() => setLate(true), 1200); return () => clearTimeout(t) }, [])
  // 첫인사를 기다리는 것은 HELLO_WAIT_MS 까지만. 상태를 읽지 못했거나 정리가 오래 걸리면(오래 써 온 선생님의 기록) 더 기다리지 않고 소개와 버튼을 내놓는다.
  const [waited, setWaited] = useState(false)
  useEffect(() => { const t = setTimeout(() => setWaited(true), HELLO_WAIT_MS); return () => clearTimeout(t) }, [])
  // 처음 온 선생님에게는 누구인지와 하는 일을 소개하고, 돌아온 선생님에게는 짧게 맞는다.
  const hour = (now ? new Date(now) : new Date()).getHours()
  // 인사는 쓰기 시작할 때 정한 것으로 둔다. 뒤늦게 한마디가 도착해도 이미 쓴 인사를 다른 문장으로 바꾸지 않는다.
  const greeting = useRef<string | null>(null)
  if (greeting.current === null && (loaded || late)) greeting.current = backGreeting(hour, name, Boolean(lead))
  // 처음 온 선생님: 뚝딱 담당의 첫인사가 대화에 있으면(said) 누구인지와 하는 일을 다시 소개하지 않는다. 같은 인사를 두 번 하게 된다.
  // 그 인사가 곧 올 수 있는 동안(wait)에는 쓰지 않고 기다린다. 먼저 써 버리면 뒤에 도착한 인사와 겹친다. 오지 않는 것으로 정해지거나 기다릴 만큼 기다렸으면 그때 소개한다.
  const said = mode === 'first' && hello === 'said'
  const hold = mode === 'first' && hello === 'wait' && !waited
  // 비서를 처음 연 선생님에게 건네는 한마디(시험일을 여쭙는 말 등)는 소개를 대신하지 않고, 버튼 바로 위에 따로 선다(ask).
  // 인사에 넣으면, 인사 뒤에 온 긴 글(뚝딱 사용 기록 카드)이 그 말과 버튼 사이에 끼어 여쭙는 말과 답하는 버튼이 멀어진다.
  const ask = mode === 'first' && !said ? lead : undefined
  const lines = hold ? [] : mode === 'first'
    ? said ? (lead ? [lead] : []) : [`안녕하세요, 선생님. ${josa(name, '이에요', '예요')}.`, tukddak
      ? '변형문제와 워크북, 동형모의고사 만들기, 일정 챙기기, 웹에서 찾아보고 비교하기를 맡겨 주세요. 말씀해 주신 건 기억해 뒀다가 먼저 챙길게요.'
      : '일정 챙기기, 웹에서 찾아보고 비교하기, 아침 브리핑을 맡겨 주세요. 말씀해 주신 건 기억해 뒀다가 먼저 챙길게요.']
    : [greeting.current ?? backGreeting(hour, name, Boolean(lead)), ...(lead ? [lead] : [])]
  // 자료를 보내면 해 주는 일의 안내는 인사가 아니라 참고 글이다. 한 글자씩 쓰지 않고, 인사를 다 쓴 뒤에 한 번에 보인다.
  // 뚝딱 담당의 첫인사 뒤에 건네는 한마디가 있을 때만 뺀다. 소개를 쓰는 화면에서는 여쭙는 말이 늦게 도착해도 그대로 둔다(나왔다가 사라지지 않게).
  const camera = mode === 'first' && !(said && lead) && !hold
  const [settled] = useState(later.length > 0)
  const typed = useTypedLines(lines, (loaded || late) && !hold, settled)
  // 인사 뒤에 온 글은 인사를 다 쓴 다음에 보인다. 쓰는 도중에(또는 첫인사를 기다리는 동안에) 끼어들면 쓰는 만큼 아래로 밀린다.
  const arrived = typed.done && !hold && later.length > 0
  // 이어지는 채팅의 맨 아래에 설 때는, 인사가 써지고 제안이 나타나는 만큼 따라 내려가 가려지지 않게 한다.
  const shown = typed.parts.length + (typed.done ? 1 + batch.items.length : 0)
  useEffect(() => {
    if (top && !later.length) return
    // 선생님이 맨 아래 가까이 있을 때만 따라 내려간다. 위로 올려 읽는 중이거나 '대화에서 보기'로 다른 자리에 가 있으면 끌어내리지 않는다.
    const box = document.querySelector<HTMLElement>('.chat .msgs')
    if (box && box.scrollHeight - box.scrollTop - box.clientHeight < 500) document.querySelector('.chat .bottom-pad')?.scrollIntoView({ block: 'end' })
  }, [top, shown]) // eslint-disable-line react-hooks/exhaustive-deps
  const list = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const buttons = list.current?.querySelectorAll<HTMLButtonElement>('button[data-starter-id]')
    if (!buttons?.length) return
    const states = new Map(Array.from(buttons, (button) => [
      button, { id: Number(button.dataset.starterId), inView: false, since: null as number | null, seen: false },
    ]))
    let active = true
    let sending = false
    let timer = 0
    const pending = new Set<number>()
    const check = () => {
      clearTimeout(timer)
      if (!active) return
      const visible = document.visibilityState === 'visible'
      const now = performance.now()
      let next = Infinity
      for (const state of states.values()) {
        if (state.seen) continue
        if (!visible || !state.inView) { state.since = null; continue }
        state.since ??= now
        const remaining = SEEN_MS - (now - state.since)
        if (remaining > 0) {
          next = Math.min(next, remaining)
        } else {
          state.seen = true
          pending.add(state.id)
        }
      }
      if (next !== Infinity) timer = window.setTimeout(check, Math.ceil(next))
      if (sending || !pending.size) return
      const ids = [...pending]
      pending.clear()
      sending = true
      // 뒤늦게 보인 버튼은 같은 노출에 합친다. 목록마다 응답을 따로 보관해 이전 목록의 응답으로 덮어쓰지 않는다.
      send<{ view: number | null }>('/api/starters/seen', 'POST', {
        ids, view: batch.view.current ?? undefined,
      }).then((r) => {
        if (active) batch.view.current = r.view
      }).catch(() => {}).finally(() => {
        sending = false
        check()
      })
    }
    const observe = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        const state = states.get(entry.target as HTMLButtonElement)
        if (state) {
          state.inView = entry.isIntersecting && entry.intersectionRatio >= 0.5
          if (!state.inView) state.since = null
        }
      }
      check()
    }, { threshold: [0.5] })
    states.forEach((_, button) => observe.observe(button))
    document.addEventListener('visibilitychange', check)
    return () => {
      active = false
      clearTimeout(timer)
      observe.disconnect()
      document.removeEventListener('visibilitychange', check)
    }
  }, [batch, typed.done, hold, arrived])      // hold: 움직임을 줄인 화면은 처음부터 done 이라, 기다림이 끝나 버튼이 나타나는 때를 이것으로 안다. arrived: 버튼이 아래 묶음으로 옮겨 새로 그려진다
  // 제안 쪽 묶음. 진행 카드는 알려 주겠다고 한 글이 그 자리에 보이면 거둔다(서버의 '정리하는 중'은 몇 초 늦게 꺼진다).
  // 그 글이 왔는데 인사를 쓰느라 아직 보이지 않는 동안에는, 서버의 표시가 먼저 꺼져도 카드를 남긴다(카드도 글도 없는 틈이 생기지 않게).
  const lastNote = useRef(note)
  if (note) lastNote.current = note
  const card = arrived && landed ? null : note ?? (landed ? lastNote.current : null)
  const rest = (
    <>
      {card && (
        <div className="welcome-note pending" role="status">
          <span className="box"><Spin /></span>
          <span><b>{card.title}</b><small>{card.sub}</small></span>
        </div>
      )}
      {typed.done && !hold && ask && batch.items.length > 0 && (
        <div className="msg assistant welcome-talk welcome-ask"><div className="bubbles"><div className="bubble">{ask}</div></div></div>
      )}
      {typed.done && !hold && batch.items.length > 0 && (
        <div className="starters" ref={list}>
          {batch.items.map((s) => (
            <button key={s.id ?? s.text} type="button" data-type={s.type} data-starter-id={s.id ?? undefined} onClick={() => onPick(s)}>
              {s.hint && <small>{s.hint}</small>}
              {s.text}
            </button>
          ))}
        </div>
      )}
      {typed.done && !hold && mode === 'first' && <small>전화와 메일, 결제는 아직 못 해요.</small>}
    </>
  )
  // 인사 뒤에 온 글이 있으면 묶음을 둘로 나눠 그 사이에 둔다: 인사, 그 뒤에 온 글, 제안. 없으면 지금까지처럼 한 묶음이다.
  const side = top ? '' : ' back'
  return (
    <>
    <div key="talk" className={'welcome' + side + (arrived ? ' lead' : '')}>
      <div className="msg assistant welcome-talk" aria-live="polite">
        <div className="bubbles">
          {/* 뚝딱 담당의 첫인사를 기다리는 동안: 곧 말을 건넨다는 것만 보인다(점 세 개). 인사가 도착하거나 오지 않는 것으로 정해지면 이어서 쓴다 */}
          {hold && <div className="bubble"><span className="dots" aria-label="쓰는 중"><span /><span /><span /></span></div>}
          {!hold && typed.parts.map((p, i) => (
            <div key={i} className="bubble">
              {p.dots
                ? <span className="dots" aria-label="쓰는 중"><span /><span /><span /></span>
                : <>{p.text}{p.typing && <span className="caret" aria-hidden="true" />}</>}
            </div>
          ))}
          {camera && typed.done && (
            <div className="bubble soft">
              <Icon name="camera" size={15} />시험지나 교재 사진, PDF, 한글 파일, 주소를 보내 주시면 풀이, 해석본, 출처 찾기{tukddak ? ', 자료함에 넣기' : ''}를 해 드려요.
            </div>
          )}
        </div>
      </div>
      {!arrived && rest}
    </div>
    {arrived && <div key="later" className={'welcome-later' + side}>{later}</div>}
    {arrived && <div key="rest" className={'welcome rest' + side}>{rest}</div>}
    </>
  )
}

function Message({ m, name, data, onChange, onPick }: { m: Msg; name: string; data: ChatData; onChange: () => void; onPick?: (text: string) => void }) {
  if (m.role === 'user') {
    return (
      <div className="msg user">
        <SentFiles files={m.meta?.attachments ?? []} onChange={onChange} />
        {m.content.trim() && <div className={`bubble ${m.content.length > 600 ? 'long' : ''}`}>{m.content}</div>}
      </div>
    )
  }
  if (m.role === 'event') return <EventMessage m={m} data={data} onChange={onChange} name={name} onPick={onPick} />
  // 뚝딱 사용 기록을 정리한 글: 서버가 카드의 값을 실어 줬으면 글 대신 카드로 보인다(첫 문단은 뚝딱의 말로 남긴다).
  // 카드의 값이 없는 예전 글은 아래에서 글 그대로 보인다. 그날의 값이 남아 있지 않아, 지금 값으로 다시 그리면 그날의 숫자가 아니게 된다.
  if (m.meta?.kind === 'usage_summary' && m.meta?.card?.v === 1) {
    return (
      <div className="msg assistant">
        <div className="bubbles"><div className="bubble">{m.content.split('\n\n')[0]}</div></div>
        <div className="cards"><UsageCard d={m.meta.card} /></div>
      </div>
    )
  }
  const tools: Json[] = m.meta?.tools ?? []
  const used: Json[] = m.meta?.used_memories ?? []
  // 말한 순서가 기록돼 있으면 그대로, 없으면(예전 대화·브리핑) 도구 줄 → 글 순서로 보여 준다.
  const stored: Json[] | undefined = m.meta?.parts
  const parts: Part[] = stored?.length
    ? stored.map((p) => ('text' in p ? { text: p.text as string } : { tool: tools[p.tool] })).filter((p) => 'text' in p || p.tool)
    : [...tools.map((t) => ({ tool: t })), { text: m.content }]
  return (
    <div className="msg assistant">
      <Parts parts={parts} links={m.meta?.links ?? []} name={name} data={data} onChange={onChange} onPick={onPick} ordered={!!stored?.length} />
      {used.length > 0 && <UsedMemories used={used} />}
    </div>
  )
}

const isBareUrl = (s: string) => /^https?:\/\/\S+$/.test(s)

/** 빈 줄로 나뉜 문단마다 말풍선 하나. 목록은 바로 앞 문단(안내하는 말)과 한 말풍선에 둔다.
    주소만 있는 줄은 따로 둔다: 미리보기 카드가 있으면 카드가 그 자리를 대신하고, 없으면 앞 말풍선에 붙는다. */
function paragraphs(text: string): string[] {
  const isList = (s: string) => /^\s*([-*•]|\d+[.)]|[①-⑳])\s/.test(s)
  const out: string[] = []
  for (const chunk of stripMem(text).split(/\n{2,}/).map((c) => c.trim()).filter(Boolean)) {
    const lines = chunk.split('\n')
    const tail = lines[lines.length - 1].trim()
    if (lines.length > 1 && isBareUrl(tail)) {          // "…볼 수 있어요!\nhttps://…"처럼 주소가 문단 끝줄에 붙은 경우
      out.push(lines.slice(0, -1).join('\n').trim(), tail)
    } else if (out.length && isList(chunk) && !isBareUrl(out[out.length - 1])) out[out.length - 1] += `\n\n${chunk}`
    else out.push(chunk)
  }
  return out
}

/** 문단은 말풍선으로, 조회는 회색 한 줄로, 이미 해 둔 일의 카드는 카드로, 일어난 순서대로 놓는다. 링크 미리보기 카드는 그 링크가 나온 문단 바로 아래에 놓고,
    확인·고르기·진행·파일 카드는 맨 아래에 모은다. */
const DONE_KINDS = ['calendar', 'memory', 'note', 'routine']      // 이미 해 둔 일의 카드: 일정 넣기·고치기, 기억, 메모, 루틴

function Parts({ parts, links = [], name, data, onChange, onPick, ordered = true }: {
  parts: Part[]; links?: Json[]; name: string; data: ChatData; onChange: () => void; onPick?: (text: string) => void; ordered?: boolean
}) {
  const isCard = (t: Json) => t.type === 'approval' || t.card
  // 이미 해 둔 일의 카드(캘린더에 넣었어요, 기억해 둘게요, 메모)는 일이 일어난 자리에 놓는다: 먼저 했고, 그다음에 말했다.
  // 선생님이 눌러야 하는 카드(확인, 고르기, 직접 해 주세요)와 열어 보는 카드(진행, 파일, 풀이·해석본)는 답 아래에 모은다(답이 "아래에서 확인해 주세요"라고 가리킨다).
  // 그 밖의 카드(출처 찾기 결과 등)도 답 아래에 둔다. 말한 순서가 기록되지 않은 예전 답(ordered 가 아님)은 순서를 알 수 없으니 예전처럼 모두 답 아래에 둔다.
  const isDone = (t: Json) => ordered && t.type !== 'approval' && DONE_KINDS.includes(t.card?.kind)
  const cards = parts.filter((p): p is { tool: Json } => 'tool' in p && isCard(p.tool) && !isDone(p.tool)).map((p) => p.tool)
  const placed = new Set<string>()
  const cardFor = (chunk: string) => links.filter((l) => chunk.includes(l.url) && !placed.has(l.url)).map((l) => { placed.add(l.url); return <LinkCard key={l.url} link={l} /> })
  const body = parts.map((p, i) => {
    if (!('text' in p)) {
      if (isDone(p.tool)) return <ToolCards key={i} tools={[p.tool]} name={name} data={data} onChange={onChange} onPick={onPick} />
      return isCard(p.tool) ? null : <ToolLines key={i} tools={[p.tool]} />
    }
    const items: ReactNode[] = []
    let bubbles: string[] = []
    const flush = () => { if (bubbles.length) items.push(<div key={`b${items.length}`} className="bubbles">{bubbles.map((t, j) => <div key={j} className="bubble"><Markdown>{t}</Markdown></div>)}</div>); bubbles = [] }
    for (const chunk of paragraphs(p.text)) {
      const previewed = links.some((l) => chunk.includes(l.url))
      if (isBareUrl(chunk) && previewed) { flush(); items.push(...cardFor(chunk)); continue }   // 카드가 주소 줄을 대신한다
      if (isBareUrl(chunk) && bubbles.length) bubbles[bubbles.length - 1] += `\n\n${chunk}`
      else bubbles.push(chunk)
      if (previewed) { flush(); items.push(...cardFor(chunk)) }
    }
    flush()
    return <Fragment key={i}>{items}</Fragment>
  })
  return (
    <>
      {body}
      {links.filter((l) => !placed.has(l.url)).map((l) => <LinkCard key={l.url} link={l} />)}
      <ToolCards tools={cards} name={name} data={data} onChange={onChange} onPick={onPick} />
    </>
  )
}

/** 답에 들어간 링크의 미리보기. 그림은 서버가 받아 둔 것을 우리 주소로 내준다. */
function LinkCard({ link }: { link: Json }) {
  return (
    <a className="link-card" href={link.url} target="_blank" rel="noreferrer">
      {link.has_image && (
        <img src={`/api/link-previews/image?url=${encodeURIComponent(link.url)}`} alt="" loading="lazy"
          // 상품 사진처럼 세로가 긴 그림은 잘리지 않게 정사각형 틀에 통째로 보여 준다.
          onLoad={(e) => {
            const i = e.currentTarget
            if (i.naturalHeight >= i.naturalWidth * 0.9) i.classList.add('tall')
            // 그림이 뜨면서 카드가 길어지므로, 마지막 답의 카드면 아래까지 다시 내려 준다.
            if (!i.closest('.msg-wrap')?.nextElementSibling?.classList.contains('msg-wrap')) document.querySelector('.bottom-pad')?.scrollIntoView({ behavior: 'smooth', block: 'end' })
          }} />
      )}
      <span className="link-meta">
        <Icon name="globe" size={22} />
        <span><b>{link.title}</b><small>{link.site}</small></span>
      </span>
    </a>
  )
}

function UsedMemories({ used }: { used: Json[] }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="used">
      <button type="button" onClick={() => setOpen(!open)}><Icon name="brain" size={14} /> 기억 {used.length}개를 참고했어요</button>
      {open && <ul>{used.map((u) => <li key={u.id}>{u.content}</li>)}</ul>}
    </div>
  )
}

/** 찾아보는 동안의 단계. 진행 중에는 한 줄씩 늘어나고 마지막 줄이 깜빡인다. */
function Steps({ steps, running = false }: { steps: string[]; running?: boolean }) {
  return (
    <div className={`tool-lines steps ${running ? 'running' : ''}`}>
      {steps.map((t, i) => (
        <div key={i} className={running && i === steps.length - 1 ? 'now' : ''}>
          {running && i === steps.length - 1 ? <i className="pulse" /> : <Icon name="check" size={13} />}<span>{t}</span>
        </div>
      ))}
    </div>
  )
}

/** 카드가 없는 도구 호출(조회, 사소한 변경)은 말풍선 위에 회색 한 줄로 보여 준다. 찾아본 과정이 있으면 눌러서 펼친다. */
function ToolLines({ tools }: { tools: Json[] }) {
  const [open, setOpen] = useState(false)
  // 보여 주는 카드는 값이 틀리면 모델이 고쳐서 다시 부른다. 그 사이의 일은 선생님이 볼 것이 아니다(붙은 카드만 보인다)
  const lines = tools.filter((t) => t.type === 'tool' && !t.card && t.name !== 'show_card')
  if (!lines.length) return null
  const icon = (t: Json) => (t.status === 'error' ? 'close' : /^material_/.test(t.name) ? 'note' : /^web_/.test(t.name) ? 'globe' : /^calendar_/.test(t.name) || t.name === 'briefing_today' ? 'calendar' : /^note_/.test(t.name) ? 'note' : /^memory_/.test(t.name) ? 'brain' : 'check')
  return (
    <div className="tool-lines">
      {lines.map((t, i) => {
        const steps: string[] = t.steps ?? []
        // 못 한 일의 줄에는 도구가 선생님께 보일 말로 적어 준 한 줄만 붙는다(없으면 '잘 안 됐어요'만. 까닭은 답이 말한다). 모델에게 주는 안내는 서버가 싣지 않는다(gateway._failed)
        const text = t.status === 'error' ? (t.summary ? `잘 안 됐어요: ${t.summary}` : '잘 안 됐어요') : t.summary
        if (!steps.length) return <div key={i} className={t.status === 'error' ? 'err' : ''}><Icon name={icon(t)} size={14} /><span>{text}</span></div>
        return (
          <Fragment key={i}>
            <button type="button" className="steps-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
              <Icon name={icon(t)} size={14} /><span>{text}</span><small>{open ? '접기' : '과정 보기'}</small>
            </button>
            {open && <Steps steps={steps} />}
          </Fragment>
        )
      })}
    </div>
  )
}

/** 승인한 카드가 시작한, 뚝딱에서 도는 일(자료 만들기, 기출 분석). 진행 카드로 이어 보여 준다. */
function watchedTask(a: Json | undefined, data: ChatData): Json | null {
  const id = a?.result?.watch_generation ?? a?.result?.watch_exam_setup
  return id ? data.tasks.find((x) => x.id === id) ?? null : null
}

function ToolCards({ tools, name, data, onChange, onPick }: { tools: Json[]; name: string; data: ChatData; onChange: () => void; onPick?: (text: string) => void }) {
  const cards = tools.filter((t) => t.type === 'approval' || t.card)
  if (!cards.length) return null
  return (
    <div className="cards">
      {cards.map((t, i) => {
        if (t.type === 'approval') {
          const a = data.approvals.find((x) => x.id === t.approval.id) ?? t.approval
          // 뚝딱에 맡긴 자료와 기출 분석은 승인한 카드 바로 아래에 진행 카드가 이어진다.
          const watching = watchedTask(a, data)
          return (
            <Fragment key={i}>
              <ApprovalCard a={a} name={name} onChange={onChange} />
              {watching && <TaskCard task={watching} title={watching.title} name={name} onChange={onChange} inChat />}
            </Fragment>
          )
        }
        if (t.card.kind === 'task') return <TaskCard key={i} task={data.tasks.find((x) => x.id === t.card.task_id)} title={t.card.title} name={name} onChange={onChange} inChat />
        if (t.card.kind === 'handoff') return <HandoffCard key={i} h={data.handoffs.find((x) => x.id === t.card.handoff_id) ?? { id: t.card.handoff_id, status: 'open', url: t.card.url, reason: t.card.body }} onChange={onChange} />
        if (t.card.kind === 'approval') return <ApprovalCard key={i} a={data.approvals.find((x) => x.id === t.card.approval.id) ?? t.card.approval} name={name} onChange={onChange} />      // 웹 담당이 마지막 단추 앞에서 띄운 확인 카드
        if (t.card.kind === 'file') return <FileCard key={i} c={t.card} />
        if (t.card.kind === 'choices') return <ChoicesCard key={i} c={t.card} onPick={onPick} />
        if (t.card.kind === 'work') return <WorkCard key={i} c={t.card} />
        if (t.card.kind === 'credit_short') return <CreditShortCard key={i} c={t.card} />
        if (t.card.kind === 'credit_shop') return <CreditShopCard key={i} c={t.card} />
        if (t.card.kind === 'show') return <ShowCard key={i} c={t.card} />
        return <DoneCard key={i} t={t} notes={data.notes} onChange={onChange} undoneBefore={!!t.undo && !!data.undone?.includes(`${t.undo.kind}:${t.undo.id}`)} />
      })}
    </div>
  )
}

/** 비서가 바로 해 둔 일(일정 넣기, 기억, 메모, 루틴). 되돌릴 수 있으면 되돌리기 버튼이 붙는다. */
/** 이번에 화면에서 되돌린 일. 카드가 새로 그려져도(답을 다 받은 뒤, 다시 읽은 뒤) 되돌린 것으로 남게 여기에 적어 둔다. 다시 들어왔을 때는 서버가 알려 준다(undoneBefore). */
const UNDONE = new Set<string>()

function DoneCard({ t, notes, onChange, undoneBefore = false }: { t: Json; notes: Json[]; onChange: () => void; undoneBefore?: boolean }) {
  const undoKey = t.undo ? `${t.undo.kind}:${t.undo.id}` : ''
  const [undone, setUndone] = useState(() => UNDONE.has(undoKey))
  const [open, setOpen] = useState(false)
  const c = t.card
  const note = c.kind === 'note' ? notes.find((n) => n.id === c.note_id) : null
  const gone = undone || undoneBefore
  const undo = async () => {
    const u = t.undo
    const path = u.kind === 'memory' ? `/api/memories/${u.id}/undo` : u.kind === 'note' ? `/api/notes/${u.id}/undo` : `/api/calendar/events/${u.id}/undo`
    await send(path)
    UNDONE.add(undoKey)
    setUndone(true)
    onChange()
  }
  return (
    <div className={`card done-card ${gone ? 'undone' : ''}`}>
      <div className="card-title">
        <span className="check"><Icon name={gone ? 'close' : 'check'} size={15} /></span>
        <b>{gone ? '되돌렸어요' : c.title}</b>
      </div>
      {c.kind === 'note' && <div className="card-body">{c.name}</div>}
      {c.body && <div className="card-body">{c.body}</div>}
      <Rows rows={c.rows} />
      {open && note && <div className="card-detail"><Markdown>{note.content}</Markdown></div>}
      {!gone && (t.undo || note) && (
        <div className="card-actions">
          {t.undo && <button type="button" className="pill white" onClick={undo}>되돌리기</button>}
          {note && <button type="button" className="pill black" onClick={() => setOpen(!open)}>{open ? '접기' : '메모 보기'}</button>}
        </div>
      )}
    </div>
  )
}

/** 확인 카드에서 펼쳐 보는 것: 자료함에 들어갈 지문 전체와, 웹에서 읽어 온 글이면 읽어 온 곳.
    선생님이 누르기 전에 자기 교재의 글과 같은지 볼 수 있어야 한다(웹의 글은 일부만 실렸거나 다른 판일 수 있다). 지문은 펼칠 때 받아 온다. */
function ApprovalDetail({ a }: { a: Json }) {
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState<Json[] | null>(null)
  const [state, setState] = useState<'' | 'loading' | 'error'>('')
  const toggle = async () => {
    if (open) return setOpen(false)
    if (items === null) {
      setState('loading')
      try {
        setItems((await get<Json>(`/api/approvals/${a.id}/detail`)).items)
        setState('')
      } catch {
        return setState('error')
      }
    }
    setOpen(true)
  }
  const sources: Json[] = a.detail.sources ?? []
  return (
    <div className="approval-detail">
      {sources.map((s, i) => (
        <a key={i} className="source-link" href={s.url} target="_blank" rel="noreferrer noopener">
          <Icon name="globe" size={15} /><span>{sources.length > 1 ? s.name : '읽어 온 페이지 열기'}</span><small>{s.site}</small>
        </a>
      ))}
      {open && items && (
        <div className="card-detail work-text passages">
          {items.map((it, i) => (
            <section key={i}>
              <small className="muted">{items.length > 1 ? `지문 ${i + 1}` : '지문'}{it.number ? ` · ${it.number}번` : ''}{it.source ? ` · ${it.source.site}` : ''} · {it.text.length.toLocaleString()}자</small>
              <p>{it.text}</p>
            </section>
          ))}
        </div>
      )}
      <button type="button" className="pill white block" onClick={toggle}>
        {state === 'loading' ? '불러오는 중…' : state === 'error' ? '지문을 불러오지 못했어요. 다시 눌러 주세요' : open ? '지문 접기' : a.detail.open ?? '전체 보기'}
      </button>
    </div>
  )
}

const APPROVAL_STATE: Record<string, [string, string]> = {
  executing: ['gray', '하고 있어요…'],      // 실행 중이라는 표시가 끝난 뒤에도(서버가 멈췄다) 남아 있는 승인. 돌고 있는 동안에는 아래 진행 줄과 상태 줄이 대신한다
  done: ['green', '승인했어요'],
  failed: ['red', '승인하셨지만 끝내지 못했어요'],
  rejected: ['gray', '거절했어요'],
  expired: ['gray', '시간이 지나 닫혔어요. 필요하면 다시 말씀해 주세요'],
}

/** 남에게 닿는 일은 이 카드의 버튼을 눌러야만 실행된다.
    승인한 일은 서버가 뒤에서 돌린다(그동안 선생님은 다른 것을 부탁할 수 있다). 도는 동안 이 카드가 무엇을 하고 있는지 보인다:
    오래 걸리는 일(서버가 그렇다고 적어 뒀거나 몇 초를 넘겼다)은 진행 줄로, 금방 끝나는 일은 상태 줄에 돌아가는 표시로. */
export function ApprovalCard({ a, name, onChange, plain = false }: { a: Json; name: string; onChange: () => void; plain?: boolean }) {
  const [sent, setSent] = useState(false)
  const [pressed, setPressed] = useState(false)      // 승인을 눌렀다. 서버의 상태가 바뀌어 오기 전에도 곧바로 실행 중으로 보인다
  const [fixing, setFixing] = useState(false)
  const setup = a.tool === 'tukddak_exam_setup'      // 기출 확인 카드: 왼쪽 버튼은 닫지 않고 고치는 칸을 연다
  const mock = a.tool === 'tukddak_mock_exam' && !!a.form      // 동형모의고사 확인 카드: 왼쪽 버튼은 유형별 문항 수와 난이도를 고치는 주문서를 연다
  const act = async (what: 'approve' | 'reject') => {
    setSent(true)
    if (what === 'approve') setPressed(true)
    try { await send(`/api/approvals/${a.id}/${what}`) } catch (e) { console.warn(String(e)); setPressed(false) }
    setTimeout(() => { onChange(); setSent(false) }, 400)
  }
  const status: string = a.status === 'pending' && pressed ? 'executing' : a.status
  const running = status === 'executing' && (a.running || a.status === 'pending')
  const slow = running && (!!a.long || a.slow)
  // 왼쪽 버튼이 '바꾸기'인 카드(자료 만들기)는 닫은 것을 거절이라고 하지 않는다.
  const state: [string, string] | undefined = a.status === 'rejected' && a.labels ? ['gray', setup || a.tool === 'tukddak_mock_exam' || a.above ? '닫았어요' : '바꾸려고 닫았어요']
    : setup && a.status === 'done' ? ['green', '확인했어요'] : APPROVAL_STATE[status]
  return (
    <>
    {/* 크레딧이 모자라 줄인 구성의 확인 카드다. 그 위에 얼마나 모자란지와 충전하는 길을 먼저 보인다(대화 안에서만. 받은 일 목록에는 확인 카드만 둔다).
        아직 누르지 않은 카드 위에만 둔다. 만들었거나 닫은 카드 위에 남기면 지난 잔액으로 충전을 권하게 된다. */}
    {!plain && a.above?.kind === 'credit_short' && status === 'pending' && <CreditShortCard c={a.above} />}
    <div className={`card approval ${status} ${a.tool === 'web_submit' ? 'long' : ''}`}>
      <div className="card-title">
        <span className="q">?</span>
        <b>{a.title ?? '이대로 진행할까요?'}</b>
      </div>
      {a.rows?.length ? <Rows rows={a.rows} /> : <div className="card-body">{a.preview}</div>}
      {a.detail?.kind === 'question' && status === 'pending' && (
        /* 문항 하나를 바꾸는 카드: 새 문항을 통째로 보여 준다(발문, 지문, 선지, 정답, 해설). 읽어 보고 누를 수 있어야 한다 */
        <div className="card-detail new-item"><Question q={a.detail.question} answer /></div>
      )}
      {a.detail && a.detail.kind !== 'question' && status === 'pending' && <ApprovalDetail a={a} />}
      {a.note && status === 'pending' && <small className="muted">{a.note}</small>}
      {a.tainted && status === 'pending' && <div className="warn-line">웹이나 보내 주신 자료에서 읽은 내용이 섞인 대화에서 나온 요청이에요. 부탁하신 일이 맞는지 봐 주세요.</div>}
      {status === 'pending' && fixing ? (
        mock ? <MockFixForm a={a} onClose={() => setFixing(false)} onChange={onChange} /> : <SetupFixForm a={a} onClose={() => setFixing(false)} onChange={onChange} />
      ) : status === 'pending' ? (
        <>
          <div className="card-actions">
            <button type="button" className="pill white" disabled={sent} onClick={() => (setup || mock ? setFixing(true) : act('reject'))}>{a.labels?.[0] ?? '거절'}</button>
            <button type="button" className="pill black" disabled={sent} onClick={() => act('approve')}>{a.labels?.[1] ?? '승인'}</button>
          </div>
          <small className="muted center">{new Date(a.expires_at).toDateString() === new Date().toDateString() ? '' : `${fmtDay(a.expires_at)} `}{fmtClock(a.expires_at)}까지 눌러 주세요</small>
        </>
      ) : slow ? (
        <Doing head={`${josa(name, '이', '가')} ${a.doing ?? '하는 중'}…`} sub={a.long ? `${a.long.detail} · ${a.long.takes}` : '생각보다 조금 더 걸리고 있어요'} />
      ) : running ? (
        <div className="state gray"><Spin small />{a.doing ? `${a.doing}이에요…` : '하고 있어요…'}</div>
      ) : (
        state && <div className={`state ${state[0]}`}>{state[0] === 'green' && <Icon name="check" size={14} />}{state[1]}</div>
      )}
    </div>
    </>
  )
}

/** 몇 분 걸리는 조사. 진행 상황이 카드에서 바로 보인다. */
export function TaskCard({ task, title, name, onChange, inChat }: { task?: Json; title: string; name: string; onChange: () => void; inChat?: boolean }) {
  const [open, setOpen] = useState(false)
  const status = task?.status ?? 'queued'
  const running = ['queued', 'running'].includes(status)
  const steps: Json[] = task?.steps ?? []
  const last = steps[steps.length - 1]?.text
  const making = task?.kind === 'generation'      // 뚝딱에서 자료를 만드는 일
  const exam = task?.kind === 'exam_setup'        // 뚝딱에서 기출을 분석하는 일
  const asking = exam && running && task?.input?.phase === 'consent'      // 일부만 읽혀서 선생님의 답을 기다리는 중
  // 끝난 기출 분석은 대화에 남는 알림(기억한 세팅 카드, 못 끝낸 까닭)이 대신한다.
  if (exam && inChat && (status === 'done' || status === 'failed')) return null
  // 끝난 자료는 결과 카드가 대신한다: 대화 안에서는 바로 아래에 따라오고, 맡긴 일에서는 이 자리에 보여 준다.
  if (making && !running && inChat) return null
  if (making && !running && task?.outcome) return <GenResultCard o={task.outcome} taskId={task.id} />
  // 대화 안에서는 끝난 조사의 결과가 바로 아래 말풍선과 카드로 따라오므로, 진행 카드는 한 줄로 접는다.
  if (inChat && status === 'done') return <div className="line green"><Icon name="check" size={14} />다 알아봤어요</div>
  const head = making
    ? (running ? `${josa(name, '이', '가')} 만드는 중…` : status === 'cancelled' ? '그만뒀어요' : '끝까지 만들지 못했어요')
    : exam ? (asking ? '답을 기다리고 있어요' : running ? '기출 분석 중' : status === 'done' ? '기출 분석이 끝났어요' : status === 'cancelled' ? '그만뒀어요' : '끝까지 분석하지 못했어요')
    : running ? `${josa(name, '이', '가')} 알아보는 중…` : status === 'done' ? '다 알아봤어요' : status === 'cancelled' ? '그만뒀어요' : '끝까지 알아보지 못했어요'
  return (
    <div className={`card task-card ${status}`}>
      {running ? (
        <Doing icon="monitor" head={head} sub={asking ? '일부만 읽혔어요. 어떻게 할지 알려 주세요' : `${last ?? '곧 시작해요'} · ${task?.progress ?? 0}%`} percent={task?.progress ?? 3}>
          <div className="card-body">{task?.title ?? title}</div>
        </Doing>
      ) : (
        <div className="card-title">
          <span className={`check ${status !== 'done' ? 'off' : ''}`}><Icon name={status === 'done' ? 'check' : 'close'} size={15} /></span>
          <div><b>{head}</b><small className="muted">{task?.title ?? title}</small></div>
        </div>
      )}
      {open && task?.result && <div className="card-detail"><Markdown>{task.result}</Markdown></div>}
      <div className="card-actions">
        {running && task && <button type="button" className="pill white" onClick={() => send(`/api/tasks/${task.id}/cancel`).then(onChange)}>그만하기</button>}
        {task?.result && !inChat && <button type="button" className="pill black" onClick={() => setOpen(!open)}>{open ? '접기' : '결과 보기'}</button>}
      </div>
    </div>
  )
}

/** 로그인·결제처럼 비서가 대신하지 않는 화면은 사용자에게 넘긴다. */
/**
 * 선생님이 직접 해야 하는 화면(캡차, 추가 인증, 맡기지 않은 사이트의 로그인)에서 비서가 멈추고 띄우는 카드.
 * '화면 열기'를 누르면 비서가 쓰던 브라우저가 이 앱 안에 뜬다. 거기서 직접 하고 '다 했어요'를 누르면 비서가 그 화면에서 이어서 한다.
 * (예전에는 주소를 선생님의 브라우저 새 탭으로 열었다. 그러면 거기서 로그인해도 비서 쪽 브라우저에는 남는 것이 없었다.)
 */
export function HandoffCard({ h, onChange }: { h: Json; onChange: () => void }) {
  const open = h.status === 'open'
  const [live, setLive] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const show = async () => {
    setBusy(true); setErr('')
    try {
      const r: Json = await send(`/api/handoffs/${h.id}/open`)
      if (r.live) setLive(r.live)
      else setErr(r.message ?? '화면을 열지 못했어요.')
    } catch { setErr('화면을 열지 못했어요. 잠시 뒤에 다시 눌러 주세요.') }
    setBusy(false)
  }
  const done = async () => {
    if (busy) return      // 두 번 눌러도 한 번만 보낸다
    setBusy(true)
    try { await send(`/api/handoffs/${h.id}/done`) } catch (e) { console.warn(String(e)) }
    setBusy(false)
    setLive(null)
    onChange()
  }
  let host = ''
  try { host = new URL(h.url).hostname } catch { host = h.url }
  return (
    <div className={`card handoff ${open ? '' : 'closed'}`}>
      <div className="card-title">
        <span className="box"><Icon name="hand" size={18} /></span>
        <div>
          <b>{open ? '여기는 직접 해 주세요' : '직접 하셨다고 알려 주셨어요'}</b>
          <small className="muted">{host}</small>
        </div>
      </div>
      <div className="card-body">{h.reason}</div>
      {err && <div className="warn-line">{err} {/^https?:/.test(h.url) && <a href={h.url} target="_blank" rel="noreferrer">내 브라우저에서 직접 열기</a>}</div>}
      {open && (
        <>
          <div className="card-actions">
            <button type="button" className="pill white" disabled={busy} onClick={done}>다 했어요</button>
            <button type="button" className="pill black" disabled={busy} onClick={show}>{busy ? '여는 중…' : '화면 열기'}</button>
          </div>
          <small className="muted center">비서가 쓰는 브라우저가 이 앱 안에 떠요. 거기서 직접 하시면 비서가 이어서 해요.</small>
        </>
      )}
      {live && <LiveView live={live} title="직접 해 주세요" hint={h.reason} onDone={done} onClose={() => setLive(null)} />}
    </div>
  )
}

/** 앱이 대화에 남긴 알림: 승인 결과는 한 줄로, 끝난 조사는 말풍선과 카드로. */
function EventMessage({ m, data, onChange, name, onPick }: { m: Msg; data: ChatData; onChange: () => void; name: string; onPick?: (text: string) => void }) {
  const kind: string | undefined = m.meta?.kind ?? (m.meta?.task_id ? 'task_done' : m.content.startsWith('승인한 작업을 실행') ? 'approval_done' : m.content.startsWith('승인을 거절') ? 'approval_rejected' : undefined)
  const at = m.created_at ? ` · ${fmtClock(m.created_at)}` : ''
  if (kind === 'approval_done') {
    // 읽는 일을 승인받아 끝냈으면 비서가 그 결과로 대화를 이어 간다. 그동안 쓰는 중임을 보여 준다(서버가 멈춰 표시가 남아도 3분 뒤에는 거둔다).
    const continuing = m.meta?.followup === 'running' && !!m.created_at && Date.now() - Date.parse(m.created_at) < 180000
    return (
      <>
        <div className="line green"><Icon name="check" size={14} />{m.meta?.done_text ?? '승인하신 일을 끝냈어요'}{at}</div>
        {continuing && <div className="msg assistant"><div className="bubble"><span className="dots" aria-label="이어서 쓰는 중"><span /><span /><span /></span></div></div>}
      </>
    )
  }
  // 오래 걸리는 일을 승인받아 시작하면서 뚝딱이 남긴 한마디(무엇을 하는지, 얼마나 걸리는지, 그동안 다른 것을 부탁해도 된다는 것)
  if (kind === 'approval_started') return <div className="msg assistant"><div className="bubble"><p>{m.meta?.say ?? m.content}</p></div></div>
  if (kind === 'approval_rejected') return <div className="line gray">거절하셔서 하지 않았어요{at}</div>
  if (kind === 'approval_failed') {
    return (
      <>
        <div className="line red">승인하신 일을 끝내지 못했어요{at}</div>
        {m.meta?.reason && <div className="msg assistant"><div className="bubble"><p>{m.meta.reason}</p></div></div>}
      </>
    )
  }
  if (kind === 'approval_changed') return <div className="msg assistant"><div className="bubble"><p>{m.content}</p></div></div>
  if (kind === 'registered') {      // 뒤에서 끝난 일을 알리는 한마디. 크레딧이 모자라 이어 가지 못했으면 얼마나 모자란지와 충전하는 길이 카드로 붙는다
    return (
      <div className="msg assistant">
        <div className="bubble"><p>{m.meta?.headline}</p></div>
        {m.meta?.card?.kind === 'credit_short' && <div className="cards"><CreditShortCard c={m.meta.card} /></div>}
      </div>
    )
  }
  if (kind === 'charge_done') return <ChargeDone meta={m.meta ?? {}} />
  if (kind === 'web_report') {      // 웹 담당이 멈췄다가(직접 하기, 승인) 이어서 한 일의 결과. 또 멈췄으면 그 카드가 함께 온다
    return (
      <div className="msg assistant">
        <div className="bubble"><Markdown>{m.meta?.headline ?? m.content}</Markdown></div>
        {m.meta?.tools?.length > 0 && <ToolCards tools={m.meta.tools} name={name} data={data} onChange={onChange} />}
      </div>
    )
  }
  if (kind === 'approval_next') {      // 자료함에 넣은 뒤 이어서 띄운 만들기 확인 카드
    const a = data.approvals.find((x) => x.id === m.meta?.approval_id) ?? m.meta?.approval
    const watching = watchedTask(a, data)
    return (
      <div className="msg assistant">
        <div className="bubble"><p>{m.meta?.headline}</p></div>
        <div className="cards">
          {a && <ApprovalCard a={a} name={name} onChange={onChange} />}
          {watching && <TaskCard task={watching} title={watching.title} name={name} onChange={onChange} inChat />}
        </div>
      </div>
    )
  }
  if (kind === 'exam_setup_done') {      // 기출 분석이 끝났다: 먼저 기억했다는 것을 알리고, 기억한 세팅을 보여 준 뒤에 이어서 할 일을 권한다
    return (
      <div className="msg assistant">
        <div className="line green"><Icon name="check" size={14} />기출 분석이 끝났어요{at}</div>
        <div className="tool-lines"><div><Icon name="brain" size={14} /><span>분석 결과를 기억해 뒀어요</span></div></div>
        <div className="bubble"><p>{m.meta?.headline}</p></div>
        <div className="cards"><ExamSetupCard id={m.meta?.setup_id} onPick={onPick} /></div>
        {m.meta?.card?.options?.length > 0 && (
          <>
            <div className="bubble"><p>{m.meta?.next_headline}</p></div>
            <div className="cards"><ChoicesCard c={m.meta.card} onPick={onPick} /></div>
          </>
        )}
      </div>
    )
  }
  if (kind === 'mock_note') {      // 동형모의고사를 이어서 준비하다가 여쭤볼 것이 생겼다(범위가 없음, 크레딧이 모자람)
    return (
      <div className="msg assistant">
        <div className="bubble"><p>{m.meta?.headline}</p></div>
        {m.meta?.card && <div className="cards"><ChoicesCard c={m.meta.card} onPick={onPick} /></div>}
      </div>
    )
  }
  if (kind === 'exam_setup_partial') {   // 일부만 읽혔다: 읽힌 문항으로 갈지 선생님이 정한다. 이미 정했으면 버튼을 잠근다
    const task = data.tasks.find((t) => t.id === m.meta?.task_id)
    const waiting = !!task && task.status === 'running' && task.input?.phase === 'consent'
    return (
      <div className="msg assistant">
        <div className="bubble"><p>{m.meta?.headline}</p></div>
        {m.meta?.card && <div className="cards"><ChoicesCard c={m.meta.card} onPick={onPick} disabled={!waiting} /></div>}
      </div>
    )
  }
  if (kind === 'exam_setup_failed') {
    return (
      <div className="msg assistant">
        <div className="line red">기출 분석을 끝내지 못했어요{at}</div>
        <div className="bubble"><p>{m.meta?.headline ?? m.content}</p></div>
      </div>
    )
  }
  if (kind === 'generation_lost') return <div className="msg assistant"><div className="bubble"><p>{m.content}</p></div></div>
  if (kind === 'generation_done') {
    // 문항을 고친 자료는 맡긴 일의 지금 결과로 그린다. 이 메시지가 최근 것이 아니면 화면은 처음 읽은 값을 들고 있다(App 의 loadMsgs).
    const now = data.tasks.find((t) => t.id === m.meta?.task_id)?.outcome
    const o = now?.items_edited ? { ...m.meta, first: now.first, review: now.review, headline: now.headline, items_edited: true } : m.meta
    return (
      <div className="msg assistant">
        <div className={`line ${m.meta?.made ? 'green' : 'gray'}`}>{m.meta?.made ? <Icon name="check" size={14} /> : null}{m.meta?.status === 'cancelled' ? '그만뒀어요' : m.meta?.made ? '다 만들었어요' : '만들지 못했어요'}{at}</div>
        <div className="bubble"><p>{o?.headline}</p></div>
        <div className="cards"><GenResultCard o={o} taskId={m.meta?.task_id} /></div>
      </div>
    )
  }
  if (kind === 'task_done') {
    const task = data.tasks.find((t) => t.id === m.meta?.task_id)
    const headline: string = m.meta?.headline || '다 알아봤어요. 결과를 정리해 뒀어요.'
    return (
      <div className="msg assistant">
        <div className="bubble"><p>{headline}</p></div>
        <div className="cards"><ResultCard title={m.meta?.title ?? task?.title ?? '조사 결과'} result={task?.result ?? m.content} /></div>
      </div>
    )
  }
  return <div className="msg assistant"><div className="bubble soft"><Markdown>{m.content}</Markdown></div></div>
}

function ResultCard({ title, result }: { title: string; result: string }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="card done-card">
      <div className="card-title"><span className="check"><Icon name="check" size={15} /></span><b>조사 완료</b></div>
      <div className="card-body">{title}</div>
      {open && <div className="card-detail"><Markdown>{result}</Markdown></div>}
      <div className="card-actions"><button type="button" className="pill black" onClick={() => setOpen(!open)}>{open ? '접기' : '결과 보기'}</button></div>
    </div>
  )
}
