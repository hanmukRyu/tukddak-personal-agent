/** 맡긴 일: 확인이 필요한 일, 하는 중인 일, 끝난 일을 모아 본다. 일정과 메모도 여기서 본다. */
import { Fragment, useState, type ReactNode } from 'react'
import { fmtClock, fmtDay, josa, send, type Json } from './api'
import { heldCount } from './jobs'
import { ApprovalCard, HandoffCard, TaskCard } from './Chat'
import { Empty, Icon, Markdown } from './ui'

type Seg = 'work' | 'calendar' | 'notes'

type Props = {
  name: string
  approvals: Json[]
  tasks: Json[]
  handoffs: Json[]
  calendar: Json
  notes: Json[]
  reload: () => void
  openThread: (id: number) => void
}

export function Inbox({ name, approvals, tasks, handoffs, calendar, notes, reload, openThread }: Props) {
  const [seg, setSeg] = useState<Seg>('work')
  const waiting = approvals.filter((a) => a.status === 'pending').length + handoffs.filter((h) => h.status === 'open').length
    + tasks.filter((t) => heldCount(t) > 0).length
  return (
    <div className="page inbox">
      <div className="page-head"><h1>맡긴 일</h1></div>
      <div className="chips">
        <button type="button" className={seg === 'work' ? 'on' : ''} onClick={() => setSeg('work')}>진행{waiting > 0 && <i>{waiting}</i>}</button>
        <button type="button" className={seg === 'calendar' ? 'on' : ''} onClick={() => setSeg('calendar')}>일정</button>
        <button type="button" className={seg === 'notes' ? 'on' : ''} onClick={() => setSeg('notes')}>메모{notes.length > 0 && <i className="quiet">{notes.length}</i>}</button>
      </div>
      {seg === 'work' && <Work name={name} approvals={approvals} tasks={tasks} handoffs={handoffs} reload={reload} openThread={openThread} />}
      {seg === 'calendar' && <CalendarList data={calendar} name={name} />}
      {seg === 'notes' && <NoteList items={notes} reload={reload} />}
    </div>
  )
}

/** lanes 를 주면 세 묶음을 나란히 선 칸으로 그린다(맥 앱의 넓은 창). 주지 않으면 전처럼 위에서 아래로 잇는다. */
export function Work({ name, approvals, tasks, handoffs, reload, openThread, lanes = false }: Omit<Props, 'calendar' | 'notes'> & { lanes?: boolean }) {
  const pending = approvals.filter((a) => a.status === 'pending')
  const openHandoffs = handoffs.filter((h) => h.status === 'open')
  const running = tasks.filter((t) => ['queued', 'running'].includes(t.status))
  // 만든 문항을 풀어 보니 한 번 봐야 할 문항이 있었다. 선생님이 봤다고 할 때까지 '확인이 필요해요'에 둔다
  const toReview = tasks.filter((t) => !['queued', 'running'].includes(t.status) && heldCount(t) > 0)
  const doneTasks = tasks.filter((t) => !['queued', 'running'].includes(t.status) && !toReview.includes(t))
  const seen = (id: number) => send(`/api/generations/${id}/review/seen`).then(reload)
  const doing = approvals.filter((a) => a.status === 'executing' && a.running)      // 승인받아 지금 뒤에서 하고 있는 일
  const decided = approvals.filter((a) => a.status !== 'pending' && !doing.includes(a))
  const goto = (tid?: number) => tid ? <button type="button" className="text-btn" onClick={() => openThread(tid)}>대화에서 보기</button> : null
  const groups: [string, ReactNode[]][] = [
    ['확인이 필요해요', [
      ...pending.map((a) => <div key={`a${a.id}`} className="stack"><ApprovalCard a={a} name={name} onChange={reload} plain />{goto(a.thread_id)}</div>),
      ...openHandoffs.map((h) => <div key={`h${h.id}`} className="stack"><HandoffCard h={h} onChange={reload} />{goto(h.thread_id)}</div>),
      ...toReview.map((t) => (
        <div key={`r${t.id}`} className="stack">
          <TaskCard task={t} title={t.title} name={name} onChange={reload} />
          <button type="button" className="text-btn" onClick={() => seen(t.id)}>확인했어요</button>
        </div>
      )),
    ]],
    ['하는 중', [
      ...doing.map((a) => <div key={`a${a.id}`} className="stack"><ApprovalCard a={a} name={name} onChange={reload} plain />{goto(a.thread_id)}</div>),
      ...running.map((t) => <div key={t.id} className="stack"><TaskCard task={t} title={t.title} name={name} onChange={reload} />{goto(t.thread_id)}</div>),
    ]],
    ['끝난 일', [
      ...doneTasks.map((t) => <div key={t.id} className="stack"><TaskCard task={t} title={t.title} name={name} onChange={reload} /></div>),
      ...decided.map((a) => <div key={`d${a.id}`} className="stack"><ApprovalCard a={a} name={name} onChange={reload} plain /></div>),
    ]],
  ]
  if (lanes) return (
    <div className="lanes">
      {groups.map(([title, items], i) => (
        <section key={title} className="lane">
          <h3 className="section">{title}{items.length > 0 && <i className={i === 0 ? '' : 'quiet'}>{items.length}</i>}</h3>
          {items.length > 0 ? items : <p className="lane-empty">{['확인을 기다리는 일이 없어요.', '지금 하고 있는 일이 없어요.', '아직 끝난 일이 없어요.'][i]}</p>}
        </section>
      ))}
    </div>
  )
  return (
    <>
      {groups.every(([, items]) => items.length === 0) && <Empty>아직 맡겨 둔 일이 없어요. 대화에서 부탁하시면 여기에 모여요.</Empty>}
      {groups.map(([title, items]) => items.length > 0 && <Fragment key={title}><h3 className="section">{title}</h3>{items}</Fragment>)}
    </>
  )
}

export function CalendarList({ data, name }: { data: Json; name: string }) {
  if (!data) return null
  const byDay: Record<string, Json[]> = {}
  for (const e of data.events) (byDay[fmtDay(e.start)] ??= []).push(e)
  const days = Object.entries(byDay)
  return (
    <>
      <p className="hint">{data.fake ? '데모용 캘린더예요. 실제 캘린더와는 이어져 있지 않아요.' : data.source} 앞으로 7일을 보여 드려요.</p>
      {data.error && <p className="err">{data.error}</p>}
      {days.length === 0 && <Empty>앞으로 7일 동안 잡힌 일정이 없어요.</Empty>}
      {days.map(([day, evs]) => (
        <section key={day} className="day">
          <h3 className="section">{day}</h3>
          <ul className="events">
            {evs.map((e) => (
              <li key={e.id} className={e.created_by_agent ? 'agent' : ''}>
                <time>{fmtClock(e.start)}</time>
                <div>
                  <b>{e.summary}</b>
                  <small>
                    {fmtClock(e.start)}–{fmtClock(e.end)}{e.location ? ` · ${e.location}` : ''}
                    {e.attendees?.length > 0 ? ` · ${e.attendees.join(', ')}` : ''}
                  </small>
                  {e.created_by_agent && <small className="by">{josa(name, '이', '가')} 넣었어요</small>}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  )
}

export function NoteList({ items, reload }: { items: Json[]; reload: () => void }) {
  const [open, setOpen] = useState<number | null>(null)
  return (
    <>
      <p className="hint">정리해 드린 목록과 계획이 여기 남아요. 대화에서 "그 목록 다시 보여 줘"라고 하시면 꺼내 드려요.</p>
      {items.length === 0 && <Empty>아직 정리해 둔 메모가 없어요.</Empty>}
      {items.map((n) => (
        <div key={n.id} className="card note-card">
          <button type="button" className="card-title as-btn" onClick={() => setOpen(open === n.id ? null : n.id)}>
            <span className="box"><Icon name="note" size={18} /></span>
            <div><b>{n.title}</b><small className="muted">{fmtDay(n.updated_at)} {fmtClock(n.updated_at)}</small></div>
            <Icon name={open === n.id ? 'down' : 'chevron'} size={18} />
          </button>
          {open === n.id && (
            <>
              <div className="card-detail"><Markdown>{n.content}</Markdown></div>
              <div className="card-actions"><button type="button" className="pill white" onClick={() => fetch(`/api/notes/${n.id}`, { method: 'DELETE' }).then(reload)}>지우기</button></div>
            </>
          )}
        </div>
      ))}
    </>
  )
}
