/** 맥 앱의 창에서만 쓰는 화면 조각: 왼쪽 줄, 위쪽 꼬리표, 일정(한 주), 메모(목록과 내용), 이 맥.
    켜는 조건은 shell.ts 에 있다. 브라우저로 들어온 화면에서는 이 파일의 것이 하나도 그려지지 않는다. */
import { useState } from 'react'
import { fmtClock, fmtDay, josa, type Json } from './api'
import { macState, openAppSettings, type MacState } from './shell'
import { Empty, Icon, Markdown } from './ui'

export type DeskTab = 'chat' | 'explore' | 'inbox' | 'cal' | 'notes' | 'mac' | 'me'

const MAC_LABEL: Record<MacState, string> = { on: '이 맥 연결됨', paused: '이 맥 잠시 멈춤', off: '이 맥 연결이 끊겼어요', none: '이 맥 연결 안 됨' }

const RAIL: { key: DeskTab; label: string; icon: string }[] = [
  { key: 'chat', label: '대화', icon: 'chat' },
  { key: 'explore', label: '둘러보기', icon: 'compass' },
  { key: 'inbox', label: '맡긴 일', icon: 'tray' },
  { key: 'cal', label: '일정', icon: 'calendar' },
  { key: 'notes', label: '메모', icon: 'note' },
]

/** 왼쪽 줄. 휴대폰 화면의 아래 탭 네 개를 펼친 것이다(일정과 메모는 맡긴 일 안에 있던 것). 맨 위는 창의 신호등 단추 자리다. */
export function Rail({ tab, go, badge, running, mac }: { tab: DeskTab; go: (t: DeskTab) => void; badge: Partial<Record<DeskTab, number>>; running: number; mac: MacState }) {
  const item = (key: DeskTab, label: string, icon: string) => (
    <button key={key} type="button" className={tab === key ? 'on' : ''} aria-current={tab === key ? 'page' : undefined} onClick={() => go(key)}>
      <Icon name={icon} size={22} />
      <span>{label}</span>
      {(badge[key] ?? 0) > 0 && <span className="dot">{badge[key]}</span>}
      {key === 'inbox' && !badge.inbox && running > 0 && <span className="dot run" />}
      {key === 'mac' && <i className={`lamp ${mac}`} />}
    </button>
  )
  return (
    <nav className="rail" aria-label="화면 이동">
      <div className="rail-top" />
      {RAIL.map((r) => item(r.key, r.label, r.icon))}
      <hr />
      {item('mac', '이 맥', 'monitor')}
      <span className="grow" />
      {item('me', '나', 'person')}
    </nav>
  )
}

/** 오른쪽 위 꼬리표: 이 맥이 지금 연결돼 있는지. 누르면 '이 맥' 화면으로 간다. */
export function MacChip({ mac, onClick }: { mac: MacState; onClick: () => void }) {
  return <button type="button" className="mac-chip" onClick={onClick}><i className={`lamp ${mac}`} />{MAC_LABEL[mac]}</button>
}

const day0 = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate())

/** 그날 칸에 드는 일정인가. 며칠에 걸친 일정은 걸친 날마다 든다(오늘보다 앞서 시작해 아직 끝나지 않은 일정이 빠지지 않게). */
const onDay = (e: Json, d: Date, next: Date) => {
  const s = new Date(e.start), en = new Date(e.end)
  return day0(s).getTime() === d.getTime() || (s < next && en > d)
}
/** 그날 칸에 적을 시각. 그날 안에서 시작하고 끝나면 둘 다, 걸친 날에는 그날에 해당하는 쪽만 적는다. */
const dayTime = (e: Json, d: Date, next: Date) => {
  const s = new Date(e.start), en = new Date(e.end)
  if (e.all_day) return '하루 종일'
  if (day0(s).getTime() === d.getTime() && en <= next) return `${fmtClock(e.start)}–${fmtClock(e.end)}`
  return s > d ? `${fmtClock(e.start)}부터` : en < next ? `${fmtClock(e.end)}까지` : '하루 종일'
}

/** 일정: 오늘부터 7일을 한 줄로 본다. 일정이 없는 날도 칸은 있다. */
export function Week({ data, name, now }: { data: Json; name: string; now?: string }) {
  if (!data) return null
  const start = day0(now ? new Date(now) : new Date())
  const days = Array.from({ length: 7 }, (_, i) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + i))
  const events: Json[] = data.events ?? []
  return (
    <div className="page desk-cal">
      <div className="page-head"><h1>일정</h1><span className="hint">{data.fake ? '데모용 캘린더예요. 실제 캘린더와는 이어져 있지 않아요.' : data.source} 앞으로 7일을 보여 드려요.</span></div>
      {data.error && <p className="err">{data.error}</p>}
      <div className="week">
        {days.map((d, i) => {
          const next = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1)
          const evs = events.filter((e) => onDay(e, d, next))
          return (
            <section key={i} className={i === 0 ? 'day today' : 'day'}>
              <h3><em>{d.getDate()}</em>{'일월화수목금토'[d.getDay()]}{i === 0 ? ' · 오늘' : ''}</h3>
              {evs.map((e) => (
                <div key={e.id} className={e.created_by_agent ? 'ev agent' : 'ev'}>
                  <time>{dayTime(e, d, next)}</time>
                  <b>{e.summary}</b>
                  {(e.location || e.attendees?.length > 0) && <small>{[e.location, ...(e.attendees ?? [])].filter(Boolean).join(' · ')}</small>}
                  {e.created_by_agent && <small className="by">{josa(name, '이', '가')} 넣었어요</small>}
                </div>
              ))}
            </section>
          )
        })}
      </div>
    </div>
  )
}

/** 메모: 왼쪽에 목록, 오른쪽에 고른 메모. */
export function NotesPane({ items, reload }: { items: Json[]; reload: () => void }) {
  const [picked, setPicked] = useState<number | null>(null)
  const note = items.find((n) => n.id === picked) ?? items[0]
  return (
    <div className="split">
      <div className="split-list">
        <h1>메모</h1>
        {items.length === 0 && <p className="hint">아직 정리해 둔 메모가 없어요.</p>}
        <ul>
          {items.map((n) => (
            <li key={n.id}>
              <button type="button" className={n.id === note?.id ? 'on' : ''} onClick={() => setPicked(n.id)}>
                <span className="box"><Icon name="note" size={18} /></span>
                <span className="text"><b>{n.title}</b><small>{fmtDay(n.updated_at)} {fmtClock(n.updated_at)}</small></span>
              </button>
            </li>
          ))}
        </ul>
      </div>
      <div className="split-body">
        {note ? (
          <article>
            <h2>{note.title}</h2>
            <Markdown>{note.content}</Markdown>
            <div className="card-actions"><button type="button" className="pill white" onClick={() => fetch(`/api/notes/${note.id}`, { method: 'DELETE' }).then(reload)}>지우기</button></div>
          </article>
        ) : <Empty>정리해 드린 목록과 계획이 여기 남아요. 대화에서 "그 목록 다시 보여 줘"라고 하시면 꺼내 드려요.</Empty>}
        <p className="hint">여기에는 제가 정리해 드린 메모만 모여요. 이 맥의 메모 앱에 있는 글은 모아 두지 않고, 부탁하실 때만 찾아 읽어요.</p>
      </div>
    </div>
  )
}

const DID: Record<string, string> = {
  mac_files_search: '파일을 찾았어요', mac_file_read: '파일을 읽었어요', mac_notes_search: '메모를 찾았어요', mac_note_read: '메모를 읽었어요',
  calendar_list: '일정을 읽었어요', calendar_add_event: '일정을 넣었어요', calendar_update_event: '일정을 바꿨어요', calendar_cancel_event: '일정을 지웠어요',
}
const TRIED: Record<string, string> = {
  mac_files_search: '파일 찾기', mac_file_read: '파일 읽기', mac_notes_search: '메모 찾기', mac_note_read: '메모 읽기',
  calendar_list: '일정 읽기', calendar_add_event: '일정 넣기', calendar_update_event: '일정 바꾸기', calendar_cancel_event: '일정 지우기',
}
const OUTCOME: Record<string, string> = {
  approval_required: '확인을 여쭸어요', approved_failed: '승인받았지만 못 했어요', rejected: '하지 않기로 하셨어요', error: '하지 못했어요',
  invalid_args: '다시 시도했어요', undone: '되돌렸어요', undo_failed: '되돌리지 못했어요',
}
const did = (r: Json) => ['ok', 'approved_done'].includes(r.outcome) ? DID[r.tool] ?? r.tool : `${TRIED[r.tool] ?? r.tool} · ${OUTCOME[r.outcome] ?? r.outcome}`

/** 이 맥: 무엇을 허락해 뒀는지와 맥에서 한 일. 허락을 바꾸는 것은 맥 앱의 설정 창에서 한다(폴더를 고르는 창은 맥 앱만 띄울 수 있고,
    이 화면이 스스로 허락을 넓힐 수 없어야 한다). */
export function MacPage({ mac }: { mac: Json | null }) {
  const state = macState(mac)
  if (!mac) return (      // 아직 서버의 답을 받지 못했다. '연결되지 않았다'고 먼저 말하지 않는다
    <div className="page desk-mac">
      <div className="page-head"><h1>이 맥</h1><span className="hint">제가 이 컴퓨터에서 볼 수 있는 곳은 선생님이 정해요.</span></div>
      <div className="mac-banner"><i className="lamp" /><span>연결을 확인하고 있어요.</span></div>
    </div>
  )
  const folders: string[] = mac?.folders ?? []
  const recent: Json[] = mac?.recent ?? []
  const onOff = (on: boolean) => <span className={on ? 'onoff on' : 'onoff'}>{on ? '켜짐' : '꺼짐'}</span>
  return (
    <div className="page desk-mac">
      <div className="page-head"><h1>이 맥</h1><span className="hint">제가 이 컴퓨터에서 볼 수 있는 곳은 선생님이 정해요.</span></div>
      <div className={`mac-banner ${state}`}>
        <i className={`lamp ${state}`} />
        <span>
          {state === 'on' && <><b>연결됐어요.</b> 허락하신 폴더 밖의 파일은 보지 못해요. 파일과 메모는 읽기만 하고, 고치거나 지우지 않아요.</>}
          {state === 'paused' && <><b>잠시 멈춰 있어요.</b> 다시 켜실 때까지 이 맥의 파일, 메모, 캘린더를 보지 않아요.</>}
          {state === 'off' && <><b>연결이 끊겼어요.</b> 잠시 뒤에 다시 이어져요. 계속 이렇게 보이면 맥 앱의 설정을 열어 봐 주세요.</>}
          {state === 'none' && <><b>아직 연결되지 않았어요.</b> 로그인하고 잠시 기다리시면 이어져요. 계속 이렇게 보이면 맥 앱의 설정을 열어 봐 주세요.</>}
        </span>
      </div>
      <div className="mac-cols">
        <section className="panel">
          <h3>허락해 둔 것</h3>
          <ul className="settings">
            {folders.map((f) => <li key={f}><span className="box"><Icon name="folder" size={18} /></span><div><b>{f}</b><small>폴더</small></div>{onOff(true)}</li>)}
            {folders.length === 0 && <li><span className="box"><Icon name="folder" size={18} /></span><div><b>폴더</b><small>아직 허락한 폴더가 없어요</small></div>{onOff(false)}</li>}
            <li><span className="box"><Icon name="note" size={18} /></span><div><b>메모 앱</b><small>부탁하실 때 메모를 찾아 읽어요</small></div>{onOff(!!mac?.notes)}</li>
            <li><span className="box"><Icon name="calendar" size={18} /></span><div><b>캘린더</b><small>일정을 읽고, 넣고, 옮겨요</small></div>{onOff(!!mac?.calendar)}</li>
          </ul>
          <button type="button" className="pill white" onClick={openAppSettings}><Icon name="wrench" size={17} />맥 앱 설정 열기</button>
          <p className="hint">폴더를 더하거나 빼기, 메모 앱과 캘린더 켜고 끄기, 연결 끊기는 맥 앱의 설정 창에서 해요.</p>
        </section>
        <section className="panel">
          <h3>이 맥에서 한 일</h3>
          {recent.length === 0 && <p className="hint">아직 이 맥에서 한 일이 없어요. 대화에서 "문서 폴더에서 3과 본문 찾아 줘"처럼 말씀해 보세요.</p>}
          <ul className="log">
            {recent.map((r) => <li key={r.id}><time>{fmtDay(r.created_at)} {fmtClock(r.created_at)}</time><span>{did(r)}</span></li>)}
          </ul>
          {recent.length > 0 && <p className="hint">제가 한 일 전부는 나 › 활동 기록에 있어요.</p>}
        </section>
      </div>
    </div>
  )
}
