/** 나: 캐릭터, 기억, 연결, 루틴과 알림, 활동 기록, 데모 도구. 설정은 모두 여기 아래에 있다. */
import { useEffect, useState } from 'react'
import { DESK } from './shell'
import { fmtClock, fmtDay, get, send, type Json } from './api'
import { LOOKS, THEMES, lookOf, type ColorKey, type LookKey } from './theme'
import { Empty, Icon, SubPage, Switch } from './ui'
import { Mascot, type MascotState } from './Mascot'
import { usePoll } from './hooks'
import { useAuth } from './Login'
import { LiveView } from './Live'
import { sealLogin } from './seal'
import { useHold } from './fresh'

export type MePage = null | 'persona' | 'memory' | 'connections' | 'routines' | 'audit' | 'demo'

type Props = {
  page: MePage
  setPage: (p: MePage) => void
  settings: Json
  status: Json
  memories: Json[]
  notifications: Json[]
  reloadSettings: () => void
  reloadMemories: () => void
  reloadNotifications: () => void
  onReset: () => void
}

export function Me(props: Props) {
  const { setPage, settings, status, memories } = props
  const page = DESK ? props.page ?? 'persona' : props.page      // 넓은 창에서는 옆 칸이 비지 않게 캐릭터 화면을 먼저 연다
  const [conn, reloadConn] = usePoll<Json>('/api/connections', 15000, null)
  const [routines, reloadRoutines] = usePoll<Json[]>('/api/routines', 5000, [])
  const { user, logout } = useAuth()
  if (!settings) return null
  const back = () => setPage(null)
  const pane = page === 'persona' ? <Persona settings={settings} defaults={status?.defaults} reload={props.reloadSettings} onBack={back} />
    : page === 'memory' ? <Memories items={memories} enabled={settings.memory_enabled} reload={() => { props.reloadMemories(); props.reloadSettings() }} onBack={back} />
    : page === 'connections' ? <Connections data={conn} reload={reloadConn} onBack={back} />
    : page === 'routines' ? <Routines settings={settings} routines={routines} notifications={props.notifications} reload={() => { reloadRoutines(); props.reloadSettings(); props.reloadNotifications() }} onBack={back} />
    : page === 'audit' ? <Audit onBack={back} />
    : page === 'demo' ? <DemoTools settings={settings} status={status} routine={routines[0]} reload={props.reloadSettings} onReset={props.onReset} onBack={back} />
    : null
  if (pane && !DESK) return pane

  const connected = conn?.items.filter((i: Json) => i.status === 'connected').length
  const routine = routines[0]
  const unread = props.notifications.filter((n) => !n.read_at).length
  const menu = (
    <div className="page me">
      <div className="page-head"><h1>나</h1></div>
      <button type="button" className={DESK && page === 'persona' ? 'profile on' : 'profile'} onClick={() => setPage('persona')}>
        <span className="profile-face"><Mascot look={settings.persona_look} color={settings.persona_color} size={56} /></span>
        <span className="text"><small>캐릭터 · 이름, 모양, 색, 말투</small><b>{settings.persona_name}</b><span>{settings.persona_tone}</span></span>
        <Icon name="chevron" size={18} />
      </button>
      <ul className="menu">
        <Row icon="brain" label="기억" value={settings.memory_enabled ? `${memories.length}개` : '꺼짐'} on={DESK && page === 'memory'} onClick={() => setPage('memory')} />
        <Row icon="link" label="연결" value={connected != null ? `${connected}개 연결됨` : ''} on={DESK && page === 'connections'} onClick={() => setPage('connections')} />
        <Row icon="bell" label="루틴과 알림" value={`${routine?.enabled ? `브리핑 ${routine.time_of_day}` : '브리핑 꺼짐'}${unread ? ` · 새 알림 ${unread}` : ''}`} on={DESK && page === 'routines'} onClick={() => setPage('routines')} />
        <Row icon="shield" label="활동 기록" value="한 일 전부" on={DESK && page === 'audit'} onClick={() => setPage('audit')} />
      </ul>
      <ul className="menu">
        <Row icon="wrench" label="데모 도구" value={settings.time_offset_minutes ? `시계 +${fmtOffset(settings.time_offset_minutes)}` : '시계 · 초기화'} on={DESK && page === 'demo'} onClick={() => setPage('demo')} />
      </ul>
      {user && (
        <ul className="menu">
          <Row icon="logout" label="로그아웃" value={user.email} onClick={logout} />
        </ul>
      )}
      <p className="hint center">전화, 메일, 결제는 아직 준비 중이에요.</p>
    </div>
  )
  // 넓은 창에서는 목록을 왼쪽에 두고 고른 화면을 옆 칸에 연다. 휴대폰 화면에서는 전처럼 목록에서 들어갔다가 뒤로 나온다.
  return DESK ? <div className="split me-split" data-page={page ?? ''}>{menu}<div className="split-body">{pane}</div></div> : menu
}

function fmtOffset(min: number) {
  const d = Math.floor(min / 1440), h = Math.floor((min % 1440) / 60), m = min % 60
  return [d ? `${d}일` : '', h ? `${h}시간` : '', m ? `${m}분` : ''].filter(Boolean).join(' ')
}

function Row({ icon, label, value, on = false, onClick }: { icon: string; label: string; value?: string; on?: boolean; onClick: () => void }) {
  return (
    <li>
      <button type="button" className={on ? 'on' : undefined} onClick={onClick}>
        <span className="box"><Icon name={icon} size={18} /></span>
        <b>{label}</b>
        <span className="value">{value}</span>
        <Icon name="chevron" size={16} />
      </button>
    </li>
  )
}

// ---------------------------------------------------------------- 캐릭터

/** 캐릭터 화면에서 큰 캐릭터를 누를 때마다 보여 주는 상황별 움직임. */
const MOODS: [MascotState, string][] = [['idle', '쉬는 중'], ['listen', '듣는 중'], ['think', '생각하는 중'], ['work', '일하는 중'], ['ask', '물어보는 중'], ['speak', '말하는 중'], ['done', '다 됐을 때'], ['fail', '잘 안 됐을 때']]

const TONE_PRESETS: { label: string; tone: string }[] = [
  { label: '편한 반말 친구', tone: '친구처럼 편한 반말로 말한다. 다정하고 장난기가 조금 있다. 한두 문장씩 짧게 말하고, 결과부터 숫자와 함께 말한다. 먼저 챙길 때는 "~할까?"로 묻는다.' },
  { label: '차분한 존댓말', tone: '차분하고 정중한 존댓말(합니다체와 해요체를 섞어)로 말한다. 군더더기 없이 두세 문장으로 말하고, 감탄이나 느낌표, 이모지는 쓰지 않는다. 결과와 근거를 먼저 말한다.' },
]

function Persona({ settings, defaults, reload, onBack }: { settings: Json; defaults?: Json; reload: () => void; onBack: () => void }) {
  const [name, setName] = useState<string>(settings.persona_name)
  const [tone, setTone] = useState<string>(settings.persona_tone)
  const [saved, setSaved] = useState(false)
  const [mood, setMood] = useState(0)
  const look = lookOf(settings.persona_look)
  useEffect(() => { setName(settings.persona_name); setTone(settings.persona_tone) }, [settings.persona_name, settings.persona_tone])
  const dirty = name.trim() !== settings.persona_name || tone.trim() !== settings.persona_tone
  useHold(dirty)      // 고치고 아직 저장하지 않은 이름과 말투가 있으면 화면을 새로 고치지 않는다(말투는 버튼으로도 고른다)
  const save = async () => {
    await send('/api/settings', 'PUT', { persona_name: name.trim() || settings.persona_name, persona_tone: tone.trim() || settings.persona_tone })
    reload()
    setSaved(true)
    setTimeout(() => setSaved(false), 2000)
  }
  const presets = [...(defaults?.tone ? [{ label: '뚝딱 조교', tone: defaults.tone as string }] : []), ...TONE_PRESETS]
  return (
    <SubPage title="캐릭터" onBack={onBack}>
      <div className="persona-face">
        <button type="button" className="profile-face big" aria-label="상황별 움직임 보기" onClick={() => setMood((m) => (m + 1) % MOODS.length)}>
          <Mascot look={look} color={settings.persona_color} size={92} state={MOODS[mood][0]} />
        </button>
        <span className="name-tag">{name || '이름'}</span>
        <small className="muted">{MOODS[mood][1]} · 누르면 다른 상황의 움직임을 보여 줘요</small>
      </div>
      <label className="field"><span>이름</span><input value={name} maxLength={20} onChange={(e) => setName(e.target.value)} /></label>
      <div className="field">
        <span>모양</span>
        <div className="looks">
          {(Object.keys(LOOKS) as LookKey[]).map((k) => (
            <button key={k} type="button" className={look === k ? 'on' : ''} aria-pressed={look === k}
              onClick={() => send('/api/settings', 'PUT', { persona_look: k }).then(reload)}>
              <Mascot look={k} color={settings.persona_color} size={54} flat />
              <b>{LOOKS[k].label}</b>
              <small>{LOOKS[k].hint}</small>
            </button>
          ))}
        </div>
      </div>
      <div className="field">
        <span>색</span>
        <div className="swatches">
          {(Object.keys(THEMES) as ColorKey[]).map((k) => (
            <button key={k} type="button" aria-label={THEMES[k].label} title={THEMES[k].label} className={settings.persona_color === k ? 'on' : ''} style={{ background: THEMES[k].main }}
              onClick={() => send('/api/settings', 'PUT', { persona_color: k }).then(reload)} />
          ))}
        </div>
        <small className="muted">색을 고르면 캐릭터와 내 말풍선, 배경이 함께 바뀌어요.</small>
      </div>
      <label className="field">
        <span>말투</span>
        <textarea value={tone} rows={5} maxLength={300} onChange={(e) => setTone(e.target.value)} />
      </label>
      <div className="chips wrap">
        {presets.map((p) => <button key={p.label} type="button" className={tone.trim() === p.tone ? 'on' : ''} onClick={() => setTone(p.tone)}>{p.label}</button>)}
      </div>
      <small className="muted">대화에서 "이제 반말로 해 줘", "이름을 콩이로 바꿔 줘", "도장 모양으로 바꿔 줘"라고 하셔도 바뀌어요.</small>
      <div className="card-actions solo"><button type="button" className="pill black" disabled={!dirty} onClick={save}>{saved ? '저장했어요' : '저장'}</button></div>
    </SubPage>
  )
}

// ---------------------------------------------------------------- 기억

const KIND: Record<string, string> = { profile: '나', person: '주변 사람', preference: '좋아하는 것·싫어하는 것', fact: '요즘 상황', goal: '목표', todo: '할 일', episode: '있었던 일·다가오는 일' }
const KIND_ORDER = ['profile', 'person', 'preference', 'goal', 'todo', 'episode', 'fact']
const PROV: Record<string, string> = { user_said: '직접 말씀하신 것', inferred: '대화에서 알게 된 것', user_edited: '직접 고치신 것', usage: '뚝딱 사용 기록에서 정리한 것' }

function Memories({ items, enabled, reload, onBack }: { items: Json[]; enabled: boolean; reload: () => void; onBack: () => void }) {
  const [edit, setEdit] = useState<{ id: number; text: string } | null>(null)
  const [add, setAdd] = useState('')
  const [showOld, setShowOld] = useState(false)
  const [old, setOld] = useState<Json[]>([])
  useEffect(() => { if (showOld) get<Json[]>('/api/memories?include_invalid=true').then((r) => setOld(r.filter((m) => m.invalidated_at))) }, [showOld, items])
  // 뚝딱 담당이 사용 기록에서 정리한 줄은 대화에서 알게 된 기억과 섞지 않고 따로 모아 보여 준다.
  const usage = items.filter((m) => m.provenance === 'usage')
  const talk = items.filter((m) => m.provenance !== 'usage')
  const groups: (readonly [string, Json[]])[] = KIND_ORDER.map((k) => [k, talk.filter((m) => m.kind === k)] as const).filter(([, v]) => v.length)
  const rest = talk.filter((m) => !KIND_ORDER.includes(m.kind))
  if (rest.length) groups.push(['etc', rest])
  if (usage.length) groups.push(['usage', usage])
  const [tidying, setTidying] = useState(false)
  const tidy = async () => {
    setTidying(true)
    await send('/api/usage/refresh').catch(() => {})
    for (const ms of [3000, 7000, 12000]) setTimeout(reload, ms)
    setTimeout(() => setTidying(false), 12000)
  }
  const meta = (m: Json) => [m.meta?.person, m.meta?.due ? `마감 ${m.meta.due}` : '', m.meta?.status === 'done' ? '끝냄' : '', m.meta?.event_on ? `${m.meta.event_on}` : '',
    m.meta?.follow_up_on && !m.meta?.followed_up ? `${m.meta.follow_up_on} 이후에 여쭤볼게요` : '', PROV[m.provenance] ?? ''].filter(Boolean).join(' · ')
  return (
    <SubPage title="기억" onBack={onBack}>
      <div className="setting-row">
        <div><b>기억하기</b><small className="muted">{enabled ? '대화에서 알게 된 것을 기억해 뒀다가 챙겨요.' : '꺼 두셨어요. 새로 기억하지 않고, 기억을 꺼내 쓰지도 않아요.'}</small></div>
        <Switch on={!!enabled} label="기억하기" onChange={(v) => send('/api/settings', 'PUT', { memory_enabled: v }).then(reload)} />
      </div>
      <form className="inline-form" onSubmit={(e) => { e.preventDefault(); if (add.trim()) send('/api/memories', 'POST', { content: add, kind: 'preference' }).then(() => { setAdd(''); reload() }) }}>
        <input value={add} onChange={(e) => setAdd(e.target.value)} placeholder="직접 알려 주기 (예: 나는 고수를 못 먹어)" />
        <button className="pill black" disabled={!add.trim()}>추가</button>
      </form>
      {items.length === 0 && <Empty>아직 기억하는 것이 없어요. 대화를 나누면 여기에 쌓여요.</Empty>}
      {groups.map(([k, list]) => (
        <section key={k}>
          <h3 className="section">{k === 'usage' ? '뚝딱 사용 습관' : KIND[k] ?? '그 밖에'}</h3>
          {k === 'usage' && (
            <p className="hint">뚝딱에서 자료를 만드신 기록을 보고 정리한 거예요. 자료를 만드실 때 이 조합으로 먼저 잡아요. 다르면 고치거나 지워 주세요. 고치신 것은 다시 덮어쓰지 않아요.{' '}
              <button type="button" className="text-btn" disabled={tidying} onClick={tidy}>{tidying ? '다시 정리하는 중…' : '지금 다시 정리'}</button></p>
          )}
          <ul className="mem-list">
            {list.map((m) => (
              <li key={m.id}>
                {edit?.id === m.id ? (
                  <form className="inline-form" onSubmit={(e) => { e.preventDefault(); send(`/api/memories/${m.id}`, 'PATCH', { content: edit!.text, kind: m.kind }).then(() => { setEdit(null); reload() }) }}>
                    <input value={edit!.text} onChange={(e) => setEdit({ id: m.id, text: e.target.value })} autoFocus />
                    <button className="pill black">저장</button>
                  </form>
                ) : (
                  <>
                    <p>{m.content}</p>
                    <div className="mem-meta">
                      <small>{meta(m)}</small>
                      <span>
                        <button type="button" className="text-btn" onClick={() => setEdit({ id: m.id, text: m.content })}>고치기</button>
                        <button type="button" className="text-btn danger" onClick={() => send(`/api/memories/${m.id}`, 'DELETE').then(reload)}>지우기</button>
                      </span>
                    </div>
                  </>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
      <button type="button" className="text-btn section" onClick={() => setShowOld(!showOld)}>바뀌어서 더는 쓰지 않는 기억 {showOld ? '접기' : '보기'}</button>
      {showOld && (old.length === 0 ? <Empty>없어요.</Empty> : <ul className="mem-list old">{old.map((m) => <li key={m.id}><p><s>{m.content}</s></p><small>{m.invalidated_reason}</small></li>)}</ul>)}
    </SubPage>
  )
}

// ---------------------------------------------------------------- 연결

/**
 * 계정을 맡기는 칸(네이버부터). 아이디와 비밀번호는 이 화면에서 암호화해서 보낸다(seal.ts 의 sealLogin). 서버와 비서는 열어 볼 수 없다.
 * 맡기면 바로 한 번 로그인해 본다. 사이트가 캡차나 추가 인증을 물으면 비서가 쓰는 브라우저를 여기에 띄워 직접 하시게 한다.
 * 끊으면 맡긴 비밀번호와 로그인 상태를 지운다.
 */
function SiteLogin({ item, reload }: { item: Json; reload: () => void }) {
  const [id, setId] = useState('')
  const [pw, setPw] = useState('')
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')
  const [live, setLive] = useState<string | null>(null)
  const [asking, setAsking] = useState(false)
  const [again, setAgain] = useState(false)
  const connected = item.status === 'connected'
  const after = (r: Json) => {
    setLive(r.status === 'needs_human' ? r.live : null)
    setMsg(r.status === 'ok' ? '' : r.message ?? '')
    if (r.status === 'ok') { setPw(''); setAgain(false) }
    reload()
  }
  const failed = (e: unknown) => {
    const m = /"detail":"([^"]+)"/.exec(String(e))
    setMsg(m ? m[1] : '잘 안 됐어요. 잠시 뒤에 다시 해 주세요.')
  }
  const connect = async () => {
    setBusy('로그인해 보는 중…'); setMsg('')
    try {
      if (!window.isSecureContext || !crypto.subtle) throw new Error('"detail":"이 주소에서는 비밀번호를 암호화할 수 없어요. https 주소로 열어 주세요."')
      const sealed = await sealLogin(item.id, id.trim(), pw)
      setPw('')
      after(await send(`/api/site-logins/${item.id}`, 'POST', sealed))
    } catch (e) { failed(e) }
    setBusy('')
  }
  const retry = async () => {
    setBusy('로그인해 보는 중…'); setMsg('')
    try { after(await send(`/api/site-logins/${item.id}/login`)) } catch (e) { failed(e) }
    setBusy('')
  }
  const drop = async () => {
    setBusy('끊는 중…')
    try { await send(`/api/site-logins/${item.id}`, 'DELETE'); setAsking(false); setMsg(''); setLive(null) } catch (e) { failed(e) }
    setBusy('')
    reload()
  }
  const state = item.login_status === 'ok' ? '로그인돼 있어요.' : item.login_status === 'needs_human' ? `${item.name}가 추가 확인을 요청했어요. 직접 확인해 주셔야 해요.`
    : item.login_status === 'bad_credentials' ? '아이디나 비밀번호가 맞지 않았어요. 다시 맡겨 주세요.' : '아직 로그인해 보지 않았어요.'
  const form = (
    <>
      <label className="field"><span>{item.name} 아이디</span><input value={id} onChange={(e) => setId(e.target.value)} autoComplete="off" autoCapitalize="off" spellCheck={false} /></label>
      <label className="field"><span>비밀번호</span><input type="password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="off" /></label>
      <p>비밀번호는 이 화면에서 암호화해서 보내요. 서버에는 암호문만 남고, 비서(AI)는 볼 수 없어요. 로그인 칸을 채울 때만 쓰여요.</p>
      <div className="card-actions">
        {again && <button type="button" className="pill white" onClick={() => setAgain(false)}>취소</button>}
        <button type="button" className="pill black" disabled={!!busy || !id.trim() || !pw} onClick={connect}>{busy || '연결하기'}</button>
      </div>
    </>
  )
  return (
    <div className="site-login">
      {!connected || again ? form : (
        <>
          <p><b>{item.label}</b> 계정이 연결돼 있어요. {state}</p>
          {asking ? (
            <>
              <p>끊으면 맡겨 두신 비밀번호와 로그인 상태를 지워요. 다시 쓰려면 새로 연결해야 해요.</p>
              <div className="card-actions">
                <button type="button" className="pill white" onClick={() => setAsking(false)}>그대로 두기</button>
                <button type="button" className="pill danger" disabled={!!busy} onClick={drop}>{busy || '끊기'}</button>
              </div>
            </>
          ) : (
            <div className="card-actions">
              <button type="button" className="pill white" onClick={() => setAsking(true)}>연결 끊기</button>
              {item.login_status === 'bad_credentials'
                ? <button type="button" className="pill black" onClick={() => setAgain(true)}>다시 맡기기</button>
                : item.login_status !== 'ok' && <button type="button" className="pill black" disabled={!!busy} onClick={retry}>{busy || '로그인해 보기'}</button>}
            </div>
          )}
        </>
      )}
      {msg && <div className="warn-line">{msg}</div>}
      {live && (
        <LiveView
          live={live} title={`${item.name} 추가 확인`} doneLabel="확인했어요" hint={`${item.name}가 로그인하는 데 추가 확인을 요청했어요. 아래 화면에서 직접 확인해 주세요.`}
          onDone={async () => { try { after(await send(`/api/site-logins/${item.id}/done`, 'POST', { live })) } catch (e) { failed(e); setLive(null) } }}
          onClose={() => { send(`/api/live/${live}`, 'DELETE').catch(() => {}); setLive(null); reload() }}   // 닫으면 그 브라우저도 닫는다(다시 하려면 '로그인해 보기')
        />
      )}
    </div>
  )
}

function Connections({ data, reload, onBack }: { data: Json; reload: () => void; onBack: () => void }) {
  const [cat, setCat] = useState('전체')
  const [q, setQ] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const items: Json[] = (data?.items ?? []).filter((i: Json) => (cat === '전체' || i.category === cat) && (!q.trim() || `${i.name} ${i.desc}`.toLowerCase().includes(q.trim().toLowerCase())))
  const used = new Set((data?.items ?? []).map((i: Json) => i.category))
  const cats: string[] = (data?.categories ?? ['전체']).filter((c: string) => c === '전체' || used.has(c))
  return (
    <SubPage
      title="앱 및 서비스 연결하기"
      onBack={onBack}
      footer={<div className="search-bar"><Icon name="search" size={18} /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="앱 또는 서비스 검색" /></div>}
    >
      <div className="chips scroll">
        {cats.map((c) => <button key={c} type="button" className={cat === c ? 'on' : ''} onClick={() => setCat(c)}>{c}</button>)}
      </div>
      <ul className="services">
        {items.map((i) => {
          const body = (
            <>
              <span className="tile" style={{ background: i.tile }}>{i.mark}</span>
              <span className="text"><b>{i.name}</b><span>{i.desc}</span></span>
              {i.status === 'connected' && <span className="ok" aria-label="연결됨"><Icon name="check" size={14} /></span>}
              {i.status === 'soon' && <span className="soon">준비 중</span>}
            </>
          )
          return (
            <li key={i.id} className={`st-${i.status}`}>
              {i.status === 'linkable' ? (
                <button type="button" className="service" onClick={() => setOpen(open === i.id ? null : i.id)}>{body}<span className="add" aria-label="연결하기"><Icon name="plus" size={18} /></span></button>
              ) : i.status === 'connected' ? (
                <button type="button" className="service" onClick={() => setOpen(open === i.id ? null : i.id)}>{body}</button>
              ) : i.status === 'available' ? (
                <a className="service" href={i.connect_url}>{body}<span className="add" aria-label="연결하기"><Icon name="plus" size={18} /></span></a>
              ) : (
                <div className="service">{body}</div>
              )}
              {open === i.id && i.note && <p className="service-note">{i.note}</p>}
              {open === i.id && i.kind === 'site_login' && i.status !== 'soon' && <SiteLogin item={i} reload={reload} />}
            </li>
          )
        })}
      </ul>
      {items.length === 0 && <Empty>찾으시는 서비스가 없어요.</Empty>}
      <p className="hint center">체크 표시가 있는 것만 지금 쓸 수 있어요. '준비 중'인 서비스는 아직 연결할 수 없어요.</p>
    </SubPage>
  )
}

// ---------------------------------------------------------------- 루틴과 알림

function Routines({ settings, routines, notifications, reload, onBack }: { settings: Json; routines: Json[]; notifications: Json[]; reload: () => void; onBack: () => void }) {
  const r = routines[0]
  const unread = notifications.filter((n) => !n.read_at).length
  const cap = settings.proactive_daily_cap as number
  const setCap = (n: number) => send('/api/settings', 'PUT', { proactive_daily_cap: Math.max(0, Math.min(10, n)) }).then(reload)
  return (
    <SubPage title="루틴과 알림" onBack={onBack}>
      <h3 className="section">아침 브리핑</h3>
      {r && (
        <>
          <div className="setting-row">
            <div><b>매일 아침 브리핑 받기</b><small className="muted">{r.enabled ? `매일 ${r.time_of_day}에 오늘 일정과 챙길 점을 보내 드려요.` : '켜 두시면 정한 시각에 오늘 일정과 챙길 점을 보내 드려요.'}</small></div>
            <Switch on={r.enabled} label="아침 브리핑" onChange={(v) => send(`/api/routines/${r.id}`, 'PUT', { enabled: v }).then(reload)} />
          </div>
          <div className="setting-row">
            <div><b>보내는 시각</b><small className="muted">마지막으로 보낸 날: {r.last_run_date ?? '아직 없어요'}</small></div>
            <input type="time" value={r.time_of_day} onChange={(e) => e.target.value && send(`/api/routines/${r.id}`, 'PUT', { time_of_day: e.target.value }).then(reload)} />
          </div>
        </>
      )}
      <h3 className="section">먼저 건네는 제안</h3>
      <div className="setting-row">
        <div><b>하루에 최대 {cap}개</b><small className="muted">{cap === 0 ? '먼저 제안하지 않아요.' : '정말 도움이 될 때만 둘러보기에 올려요.'}</small></div>
        <div className="stepper">
          <button type="button" aria-label="줄이기" disabled={cap <= 0} onClick={() => setCap(cap - 1)}>−</button>
          <span>{cap}</span>
          <button type="button" aria-label="늘리기" disabled={cap >= 10} onClick={() => setCap(cap + 1)}>+</button>
        </div>
      </div>
      <div className="section-head">
        <h3 className="section">알림</h3>
        {unread > 0 && <button type="button" className="text-btn" onClick={() => send('/api/notifications/read').then(reload)}>모두 읽음으로</button>}
      </div>
      {notifications.length === 0 && <Empty>아직 보낸 알림이 없어요.</Empty>}
      <ul className="notis">
        {notifications.slice(0, 20).map((n) => (
          <li key={n.id} className={n.read_at ? '' : 'new'}>
            <b>{n.title}</b>
            <span>{n.body}</span>
            <small>{fmtDay(n.created_at)} {fmtClock(n.created_at)}</small>
          </li>
        ))}
      </ul>
    </SubPage>
  )
}

// ---------------------------------------------------------------- 활동 기록

const TIER_KO: Record<string, string> = { T0: '조회', T1: '내 것 바꾸기', T2: '확인받는 일', T3: '확인받는 일' }
const OUTCOME_KO: Record<string, string> = {
  ok: '했어요', approval_required: '확인을 요청했어요', approved_done: '승인받고 했어요', approved_failed: '승인받았지만 못 했어요', rejected: '거절하셨어요',
  error: '오류가 났어요', invalid_args: '다시 시도했어요', undone: '되돌렸어요', undo_failed: '되돌리지 못했어요',
}
const TOOL_KO: Record<string, string> = {
  memory_remember: '기억하기', memory_update: '기억 고치기', memory_forget: '기억 지우기', persona_update: '캐릭터 바꾸기', calendar_list: '일정 보기',
  calendar_add_event: '일정 넣기', calendar_update_event: '일정 바꾸기', calendar_invite: '초대 보내기', calendar_cancel_event: '일정 지우기', web_search: '웹 검색', web_lookup: '웹에서 찾아보기', lookup_search: '검색(찾아보기 중)', lookup_open: '페이지 열기(찾아보기 중)',
  web_fetch: '웹페이지 읽기', task_start_research: '조사 맡기', note_save: '메모 저장', note_get: '메모 꺼내기', routine_morning_briefing: '아침 브리핑 설정', briefing_today: '오늘 일정 모으기', link_preview: '링크 미리보기 받기',
}

function Audit({ onBack }: { onBack: () => void }) {
  const [rows] = usePoll<Json[]>('/api/audit', 4000, [])
  return (
    <SubPage title="활동 기록" onBack={onBack}>
      <p className="hint">{`제가 한 일은 하나도 빠짐없이 여기 남아요. 이 기록은 고치거나 지울 수 없어요.`}</p>
      {rows.length === 0 && <Empty>아직 한 일이 없어요.</Empty>}
      <ul className="audit">
        {rows.map((r) => (
          <li key={r.id}>
            <div><b>{TOOL_KO[r.tool] ?? r.tool}</b><span className={`o-${r.outcome}`}>{OUTCOME_KO[r.outcome] ?? r.outcome}</span></div>
            <small>{fmtDay(r.created_at)} {fmtClock(r.created_at)} · {TIER_KO[r.tier] ?? r.tier}{r.tainted ? ' · 웹 내용을 읽은 대화' : ''}</small>
          </li>
        ))}
      </ul>
    </SubPage>
  )
}

// ---------------------------------------------------------------- 데모 도구

function DemoTools({ settings, status, routine, reload, onReset, onBack }: { settings: Json; status: Json; routine?: Json; reload: () => void; onReset: () => void; onBack: () => void }) {
  const [confirm, setConfirm] = useState(false)
  const [msg, setMsg] = useState('')
  const say = (t: string) => { setMsg(t); setTimeout(() => setMsg(''), 3500) }
  const advance = (q: string, label: string) => send(`/api/demo/advance?${q}`).then(() => { reload(); say(`시계를 ${label} 뒤로 옮겼어요.`) })
  const offset = settings.time_offset_minutes as number
  const hhmm = routine?.time_of_day ?? '08:00'
  return (
    <SubPage title="데모 도구" onBack={onBack}>
      <p className="hint">시연할 때만 쓰는 도구예요. 실제 제품에는 없는 화면이에요.</p>
      <h3 className="section">데모 시계</h3>
      <div className="setting-row">
        <div><b>{status ? `${fmtDay(status.now_kst)} ${fmtClock(status.now_kst)}` : ''}</b><small className="muted">{offset ? `실제보다 ${fmtOffset(offset)} 앞서 있어요.` : '실제 시각과 같아요.'}</small></div>
      </div>
      <div className="chips wrap">
        <button type="button" onClick={() => send(`/api/demo/jump-to/${hhmm}`).then(() => { reload(); say(`브리핑 시각(${hhmm}) 30초 전으로 옮겼어요. 브리핑이 켜져 있으면 곧 도착해요.`) })}>브리핑 시각 직전으로</button>
        <button type="button" onClick={() => advance('days=1', '하루')}>하루 뒤로</button>
        <button type="button" onClick={() => advance('days=3', '사흘')}>사흘 뒤로</button>
        <button type="button" disabled={!offset} onClick={() => send('/api/demo/reset-clock').then(() => { reload(); say('시계를 되돌렸어요.') })}>시계 되돌리기</button>
      </div>
      {routine && <div className="chips wrap"><button type="button" onClick={() => send(`/api/routines/${routine.id}/run-now`).then(() => say('아침 브리핑을 쓰고 있어요. 곧 대화에 도착해요.'))}>지금 아침 브리핑 받기</button></div>}
      {msg && <p className="hint ok-text">{msg}</p>}

      <h3 className="section">지금 이어져 있는 것</h3>
      {status && (
        <ul className="plain">
          <li><b>대화 모델</b><span>{status.llm.fake ? '가짜(규칙 몇 개짜리 시험용)' : status.llm.name}</span></li>
          <li><b>캘린더</b><span>{status.calendar.fake ? '가짜(이 기기의 데모용)' : status.calendar.name}</span></li>
          <li><b>웹 조회</b><span>{status.browser.fake ? '가짜(시험용)' : '실제 웹'}</span></li>
        </ul>
      )}

      <h3 className="section">처음부터 다시</h3>
      <p className="hint">대화, 기억, 일정, 맡긴 일, 활동 기록을 모두 지우고 처음 상태로 돌려요. 되돌릴 수 없어요.</p>
      <div className="card-actions solo">
        {confirm ? (
          <>
            <button type="button" className="pill white" onClick={() => setConfirm(false)}>그만두기</button>
            <button type="button" className="pill danger" onClick={() => send('/api/demo/reset', 'POST', {}).then(() => { setConfirm(false); onReset(); say('처음 상태로 돌렸어요.') })}>네, 모두 지워 주세요</button>
          </>
        ) : (
          <button type="button" className="pill white" onClick={() => setConfirm(true)}>모두 지우고 처음부터</button>
        )}
      </div>

      <details className="registry">
        <summary>도구 등록부 (개발자용)</summary>
        <ul className="plain small">
          {status?.tools.map((t: Json) => <li key={t.name}><b>{t.name}@{t.version}</b><span>{t.tier} · {t.tier_label} · {t.hash}</span></li>)}
        </ul>
      </details>
    </SubPage>
  )
}
