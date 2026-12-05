/** 승인한 일의 진행 표시. "뚝딱 자료함에 넣을까요?" 카드에서 승인을 누른 뒤의 화면을 상태와 안에 따라 그린다.
 *  카드의 틀과 문구는 frontend/src/Chat.tsx 의 ApprovalCard, TaskCard, EventMessage 를 따랐다. 새로 그린 것은 진행 줄(Doing), 꼬리표, 뚝딱의 한마디다. */
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Icon, Rows } from '@app/ui'
import { Bot, Composer, Line, Phone, Say, Stamp, Typing, User, type MascotState } from './phone'

/** 진행 표시의 자리. now: 지금 화면. card: 카드 안. follow: 카드 아래에 진행 카드. tag: 카드 안 + 캐릭터 꼬리표. */
export type Place = 'now' | 'card' | 'follow' | 'tag'
/** 뚝딱이 건네는 말의 자리. bubble: 말풍선. card: 카드 안의 줄. none: 말하지 않는다. */
export type Speech = 'bubble' | 'card' | 'none'
export type Phase = 'pending' | 'pressed' | 'running' | 'done' | 'failed'
export type Opt = { place: Place; speech: Speech }

const ROWS: [string, string][] = [
  ['묶음 이름', '수능특강 영어 3강'],
  ['지문', '2개\n· The concept of resilience …\n· When we examine how habits …'],
  ['크레딧', '들지 않아요'],
]
const DOING = '뚝딱이 자료함에 넣는 중…'
const DOING_SUB = '지문을 분석하고 있어요 · 1분쯤 걸려요'
export const TAG = '자료함에 넣는 중'
export const SPEECH = '네, 자료함에 넣을게요. 1분쯤 걸려요. 그동안 다른 것을 부탁하셔도 돼요. 다 되면 여기서 알려 드릴게요.'
const SPEECH_IN_CARD = '그동안 다른 것을 부탁하셔도 돼요. 다 되면 여기서 알려 드릴게요.'

/** 진행 줄: 돌아가는 표시, 무엇을 하는지, 얼마나 걸리는지, 흐르는 막대. 실행 중인 승인에는 %가 없어서 막대는 채워지지 않고 흐른다. */
export function Doing({ head = DOING, sub = DOING_SUB, say }: { head?: string; sub?: string; say?: string | null }) {
  return (
    <div className="doing" role="status">
      <div className="doing-head">
        <span className="box"><span className="spin" aria-hidden="true" /></span>
        <div><b>{head}</b><small>{sub}</small></div>
      </div>
      <div className="bar flow"><div /></div>
      {say && <small>{say}</small>}
    </div>
  )
}

function RegisterCard({ phase, opt, onApprove }: { phase: Phase; opt: Opt; onApprove?: () => void }) {
  const running = phase === 'pressed' || phase === 'running'
  const status = phase === 'pending' ? 'pending' : running ? 'executing' : phase
  const inCard = opt.place === 'card' || opt.place === 'tag'
  return (
    <>
      <div className={`card approval ${status}`}>
        <div className="card-title"><span className="q">?</span><b>뚝딱 자료함에 넣을까요?</b></div>
        <Rows rows={ROWS} />
        {phase === 'pending' && <small className="muted">뚝딱이 지문을 분석하느라 1분쯤 걸려요.</small>}
        {phase === 'pending' ? (
          <>
            <div className="card-actions">
              <button type="button" className="pill white" tabIndex={onApprove ? 0 : -1}>취소</button>
              <button type="button" className="pill black" tabIndex={onApprove ? 0 : -1} onClick={onApprove}>넣기</button>
            </div>
            <small className="muted center">오후 1:35까지 눌러 주세요</small>
          </>
        ) : running && opt.place === 'now' ? <div className="state gray">하고 있어요…</div>
          : running && inCard ? <Doing say={opt.speech === 'card' ? SPEECH_IN_CARD : null} />
          : phase === 'failed' ? <div className="state red">승인하셨지만 끝내지 못했어요</div>
          : <div className="state green"><Icon name="check" size={14} />승인했어요</div>}
      </div>
      {running && opt.place === 'follow' && (
        <div className="card task-card running">
          <div className="card-title">
            <span className="box"><Icon name="monitor" size={18} /></span>
            <div><b>{DOING}</b><small className="blue">{DOING_SUB}</small></div>
          </div>
          <div className="card-body">수능특강 영어 3강 · 지문 2개</div>
          <div className="bar flow"><div /></div>
          {opt.speech === 'card' && <small className="muted">{SPEECH_IN_CARD}</small>}
        </div>
      )}
    </>
  )
}

/** 승인 카드가 있는 채팅. after 는 승인 뒤에 이어진 대화(선생님의 다른 부탁과 그 답). */
export function RegisterChat({ phase, opt, after, onApprove }: { phase: Phase; opt: Opt; after?: ReactNode; onApprove?: () => void }) {
  return (
    <>
      <Stamp>오늘</Stamp>
      <User>방금 보낸 지문 두 개, 뚝딱 자료함에 넣어 줘</User>
      <Bot>
        <div className="bubbles"><Say>자료함에 넣을 준비를 했어요. 아래에서 확인해 주세요.</Say></div>
        <div className="cards"><RegisterCard phase={phase} opt={opt} onApprove={onApprove} /></div>
      </Bot>
      {opt.speech === 'bubble' && opt.place !== 'now' && phase !== 'pending' && phase !== 'pressed' && <Bot><div className="bubbles"><Say>{SPEECH}</Say></div></Bot>}
      {after}
      {phase === 'done' && (
        <>
          <Line tone="green">자료함에 넣었어요 · 오후 1:06</Line>
          <Bot><div className="bubbles"><Say>뚝딱 자료함에 '수능특강 영어 3강' 묶음으로 지문 2개를 넣었어요. 이제 이 지문으로 변형문제나 워크북을 만들 수 있어요.</Say></div></Bot>
        </>
      )}
      {phase === 'failed' && (
        <>
          <Line tone="red">승인하신 일을 끝내지 못했어요 · 오후 1:06</Line>
          <Bot><div className="bubbles"><Say>뚝딱이 지문을 분석하다가 멈췄어요. 자료함에는 들어가지 않았어요. 잠시 뒤에 다시 말씀해 주세요.</Say></div></Bot>
        </>
      )}
    </>
  )
}

/** 캐릭터의 자세와 꼬리표. 뚝딱이 답하는 중(chatting)이면 자세는 채팅을 따르고, 꼬리표는 뒤에서 도는 일을 계속 가리킨다. */
export function look(phase: Phase, opt: Opt, chatting = false): { mood: MascotState; tag: string | null } {
  const running = phase === 'pressed' || phase === 'running'
  const tag = running && opt.place === 'tag' ? TAG : null
  if (chatting) return { mood: 'think', tag }
  if (phase === 'done') return { mood: opt.place === 'now' ? 'idle' : 'done', tag: null }
  if (phase === 'failed') return { mood: opt.place === 'now' ? 'idle' : 'fail', tag: null }
  return { mood: running && opt.place !== 'now' ? 'work' : phase === 'pending' ? 'ask' : 'idle', tag }
}

/** 상태 하나를 그린 화면(누를 수 없다). */
export function RegisterShot({ phase, opt, after, chatting = false, height = 700 }: { phase: Phase; opt: Opt; after?: ReactNode; chatting?: boolean; height?: number }) {
  const l = look(phase, opt, chatting)
  return <Phone mood={l.mood} tag={l.tag} height={height}><RegisterChat phase={phase} opt={opt} after={after} /></Phone>
}

export const OtherAsk = ({ typing = false }: { typing?: boolean }) => (
  <>
    <User>내일 3교시 끝나고 학부모 상담 일정 넣어 줘</User>
    {typing ? <Typing /> : <Bot><div className="bubbles"><Say>내일 오전 11시 30분에 학부모 상담으로 넣어 뒀어요.</Say></div></Bot>}
  </>
)

// ---------------------------------------------------------------- 직접 눌러 보는 화면

const RUN_MS = 16000      // 실제로는 1분쯤 걸린다. 여기서는 줄였다
const PLACES: [Place, string][] = [['now', '지금'], ['card', '안 1 카드 안'], ['follow', '안 2 진행 카드'], ['tag', '안 3 카드 안 + 꼬리표']]
const SPEECHES: [Speech, string][] = [['bubble', '말풍선'], ['card', '카드 안의 줄'], ['none', '말하지 않음']]
type Turn = { who: 'user' | 'bot'; text: string }

export function TryIt() {
  const [opt, setOpt] = useState<Opt>({ place: 'tag', speech: 'bubble' })
  const [fail, setFail] = useState(false)
  const [phase, setPhase] = useState<Phase>('pending')
  const [turns, setTurns] = useState<Turn[]>([])
  const [busy, setBusy] = useState(false)
  const [input, setInput] = useState('')
  const [flash, setFlash] = useState<MascotState | null>(null)
  const [blank, setBlank] = useState(false)      // 새로 고치는 동안 잠깐 빈 화면
  const timers = useRef<number[]>([])
  const failRef = useRef(fail)
  failRef.current = fail
  const later = (ms: number, fn: () => void) => { timers.current.push(window.setTimeout(fn, ms)) }
  const clear = () => { timers.current.forEach(clearTimeout); timers.current = [] }
  useEffect(() => clear, [])

  const reset = () => { clear(); setPhase('pending'); setTurns([]); setBusy(false); setInput(''); setFlash(null) }
  const approve = () => {
    setPhase('pressed')
    later(900, () => setPhase('running'))
    later(RUN_MS, () => {
      const end = failRef.current ? 'failed' : 'done'
      setPhase(end)
      setFlash(end === 'done' ? 'done' : 'fail')
      later(2800, () => setFlash(null))
    })
  }
  const send = () => {
    const text = input.trim()
    if (!text || busy) return
    setInput('')
    setTurns((t) => [...t, { who: 'user', text }])
    setBusy(true)
    later(1800, () => { setTurns((t) => [...t, { who: 'bot', text: '네, 그것도 바로 해 둘게요. (목업이라 답은 정해 둔 글이에요.)' }]); setBusy(false) })
  }
  const refresh = () => { setBlank(true); window.setTimeout(() => setBlank(false), 500) }

  const running = phase === 'pressed' || phase === 'running'
  const base = look(phase, opt)
  const quiet = opt.place === 'now'
  const mood: MascotState = busy ? 'think' : flash && !quiet ? flash : running ? base.mood : phase === 'pending' ? 'ask' : input.trim() ? 'listen' : 'idle'
  return (
    <div className="try">
      <div className="try-controls">
        <div><h4>진행 표시의 자리</h4><div className="seg">{PLACES.map(([k, label]) => <button key={k} type="button" aria-pressed={opt.place === k} onClick={() => setOpt({ ...opt, place: k })}>{label}</button>)}</div></div>
        <div><h4>뚝딱의 말</h4><div className="seg">{SPEECHES.map(([k, label]) => <button key={k} type="button" aria-pressed={opt.speech === k} disabled={opt.place === 'now'} onClick={() => setOpt({ ...opt, speech: k })}>{label}</button>)}</div></div>
        <div><h4>끝나는 모습</h4><div className="seg">
          <button type="button" aria-pressed={!fail} onClick={() => setFail(false)}>잘 끝남</button>
          <button type="button" aria-pressed={fail} onClick={() => setFail(true)}>실패</button>
        </div></div>
        <div className="try-buttons">
          <button type="button" className="ghost" onClick={refresh}>화면 새로 고치기</button>
          <button type="button" className="ghost" onClick={reset}>처음으로</button>
        </div>
        <p className="try-status" role="status">
          {phase === 'pending' ? "휴대폰 안의 '넣기'를 눌러 보세요." : running ? `실행 중이에요. 입력창에 다른 부탁을 써서 보내 보세요. ${RUN_MS / 1000}초 뒤에 끝나요(실제로는 1분쯤).` : '끝났어요. 처음으로를 누르면 다시 해 볼 수 있어요.'}
        </p>
      </div>
      <Phone mood={mood} tag={base.tag} height={720} composer={<Composer value={input} onChange={setInput} onSend={send} busy={busy} />}>
        {blank ? <div className="line gray">읽는 중…</div> : (
          <RegisterChat phase={phase} opt={opt} onApprove={approve}
            after={<>{turns.map((t, i) => (t.who === 'user' ? <User key={i}>{t.text}</User> : <Bot key={i}><div className="bubbles"><Say>{t.text}</Say></div></Bot>))}{busy && <Typing />}</>} />
        )}
      </Phone>
    </div>
  )
}

// ---------------------------------------------------------------- 몇 초 만에 끝나는 일

const QUICK_ROWS: [string, string][] = [['일정', '학부모 상담'], ['때', '12월 10일(목) 오후 4:00'], ['참석자', '1명']]

export function QuickShot({ phase }: { phase: 'pressed' | 'done' }) {
  return (
    <Phone mood={phase === 'pressed' ? 'work' : 'done'} height={640}>
      <Stamp>오늘</Stamp>
      <User>목요일 학부모 상담 일정 지워 줘</User>
      <Bot>
        <div className="bubbles"><Say>참석자가 있는 일정이라 먼저 확인받을게요.</Say></div>
        <div className="cards">
          <div className={`card approval ${phase === 'pressed' ? 'executing' : 'done'}`}>
            <div className="card-title"><span className="q">?</span><b>이 일정을 지울까요?</b></div>
            <Rows rows={QUICK_ROWS} />
            {phase === 'pressed'
              ? <div className="state gray"><span className="spin sm" aria-hidden="true" />일정을 지우고 있어요…</div>
              : <div className="state green"><Icon name="check" size={14} />승인했어요</div>}
          </div>
        </div>
      </Bot>
      {phase === 'done' && <Line tone="green">일정을 지웠어요 · 오후 1:05</Line>}
    </Phone>
  )
}

// ---------------------------------------------------------------- 뒤에서 도는 일 세 가지

/** 지금 있는 것: 기록 정리 안내(Chat.tsx 의 welcome-note). */
export const UsageNote = () => (
  <div className="welcome-note pending" role="status">
    <span className="box"><span className="spin" aria-hidden="true" /></span>
    <span><b>뚝딱 기록을 정리하고 있어요</b><small>끝나면 여기서 알려 드릴게요. 그동안 평소처럼 쓰셔도 돼요.</small></span>
  </div>
)

/** 지금 있는 것: 작업 카드(Chat.tsx 의 TaskCard, 자료 만들기). */
export const MakingCard = () => (
  <div className="card task-card running">
    <div className="card-title">
      <span className="box"><Icon name="monitor" size={18} /></span>
      <div><b>뚝딱이 만드는 중…</b><small className="blue">10문항 중 4문항 · 35%</small></div>
    </div>
    <div className="card-body">한빛고등학교 2학년 변형문제 10문항</div>
    <div className="bar"><div style={{ width: '35%' }} /></div>
    <div className="card-actions"><button type="button" className="pill white" tabIndex={-1}>그만하기</button></div>
  </div>
)

/** 새로 그린 것: 승인 카드 안의 진행 줄. */
export const ApprovalDoing = () => (
  <div className="card approval executing">
    <div className="card-title"><span className="q">?</span><b>뚝딱 자료함에 넣을까요?</b></div>
    <Rows rows={ROWS.slice(0, 1)} />
    <Doing />
  </div>
)
