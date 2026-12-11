/** 화면 곳곳에서 같이 쓰는 작은 부품: 아이콘, 마크다운, 카드 틀. 캐릭터는 Mascot.tsx 에 있다. */
import { type ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

function shortUrl(u: string) {
  const s = u.replace(/^https?:\/\/(www\.)?/, '')
  return s.length > 32 ? `${s.slice(0, 30)}…` : s
}

export const Markdown = ({ children }: { children: string }) => (
  <div className="md">
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        img: ({ alt }) => <span className="muted">[이미지: {alt}]</span>,
        // 주소를 그대로 적은 링크는 길어지면 말풍선을 여러 줄 차지하므로, 사이트 이름과 경로 앞부분만 보여 준다.
        a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer">{typeof children === 'string' && /^https?:\/\//.test(children) ? shortUrl(children) : children}</a>,
      }}
    >
      {children}
    </ReactMarkdown>
  </div>
)

const P = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.9, strokeLinecap: 'round', strokeLinejoin: 'round' } as const

const ICONS: Record<string, ReactNode> = {
  menu: <><path {...P} d="M6 9.5h12M6 14.5h12" /></>,
  lock: <><rect {...P} x="5.5" y="11" width="13" height="8.5" rx="2.5" /><path {...P} d="M8.5 11V8.5a3.5 3.5 0 0 1 7 0V11" /></>,
  logout: <><path {...P} d="M10 5.5H7a1.5 1.5 0 0 0-1.5 1.5v10A1.5 1.5 0 0 0 7 18.5h3" /><path {...P} d="M14 8.5l3.500 3.500-3.500 3.500M17.5 12H10" /></>,
  back: <path {...P} d="M14.5 5.5 8 12l6.5 6.5" />,
  plus: <path {...P} d="M12 5.5v13M5.5 12h13" />,
  close: <path {...P} d="M6.5 6.5l11 11M17.5 6.5l-11 11" />,
  chat: <path {...P} d="M12 4.5c4.7 0 8 3 8 6.9s-3.3 6.9-8 6.9c-.9 0-1.8-.1-2.6-.3L5.5 19.8l.9-3.3C4.9 15.2 4 13.4 4 11.4c0-3.9 3.3-6.9 8-6.9z" />,
  chatFill: <path fill="currentColor" d="M12 4.5c4.7 0 8 3 8 6.9s-3.3 6.9-8 6.9c-.9 0-1.8-.1-2.6-.3L5.5 19.8l.9-3.3C4.9 15.2 4 13.4 4 11.4c0-3.9 3.3-6.9 8-6.9z" />,
  compass: <><circle {...P} cx="12" cy="12" r="8" /><path {...P} d="M15.2 8.8l-1.7 4.7-4.7 1.7 1.7-4.7z" /></>,
  compassFill: <><circle fill="currentColor" cx="12" cy="12" r="8.9" /><path fill="#fff" d="M15.7 8.3l-2 5.4-5.4 2 2-5.4z" /></>,
  tray: <><rect {...P} x="4" y="6" width="16" height="12.5" rx="3.5" /><path {...P} d="M4.5 12.5h4.2a3.3 3.3 0 0 0 6.6 0h4.2" /></>,
  trayFill: <><rect fill="currentColor" x="3.2" y="5.2" width="17.6" height="14.1" rx="4" /><path fill="none" stroke="#fff" strokeWidth="1.9" strokeLinecap="round" d="M4 12.5h4.7a3.3 3.3 0 0 0 6.6 0H20" /></>,
  person: <><circle {...P} cx="12" cy="8.5" r="3.5" /><path {...P} d="M5.5 19.5c.6-3.4 3.2-5 6.5-5s5.9 1.6 6.5 5z" /></>,
  personFill: <><circle fill="currentColor" cx="12" cy="8.3" r="4.2" /><path fill="currentColor" d="M4.6 20.3c.5-4.1 3.5-6.3 7.4-6.3s6.9 2.2 7.4 6.3z" /></>,
  send: <path {...P} strokeWidth={2.3} d="M12 18.5v-13M6.5 11 12 5.5 17.5 11" />,
  check: <path {...P} strokeWidth={2.3} d="M6.5 12.5l3.7 3.7 7.3-8" />,
  chevron: <path {...P} d="M9.5 6l6 6-6 6" />,
  down: <path {...P} d="M6.5 9.5l5.5 5.5 5.5-5.5" />,
  refresh: <><path {...P} d="M18.5 12a6.5 6.5 0 1 1-2-4.7" /><path {...P} d="M18.8 5v3.7H15" /></>,
  search: <><circle {...P} cx="11" cy="11" r="5.5" /><path {...P} d="M15.3 15.3 19 19" /></>,
  globe: <><circle {...P} cx="12" cy="12" r="8" /><path {...P} d="M4 12h16M12 4c2.5 2.3 3.5 5 3.5 8s-1 5.7-3.5 8c-2.5-2.3-3.5-5-3.5-8s1-5.7 3.5-8z" /></>,
  calendar: <><rect {...P} x="4.5" y="6" width="15" height="13.5" rx="3" /><path {...P} d="M4.5 10.5h15M8.5 4v3.5M15.5 4v3.5" /></>,
  note: <><rect {...P} x="5.5" y="4.5" width="13" height="15" rx="3" /><path {...P} d="M9 9.5h6M9 13h6M9 16.5h3" /></>,
  brain: <><path {...P} d="M12 5.5v13" /><path {...P} d="M12 7a3 3 0 0 0-5.6-1.2A3.2 3.2 0 0 0 4.5 11a3.3 3.3 0 0 0 1.3 5.2A3.2 3.2 0 0 0 12 17" /><path {...P} d="M12 7a3 3 0 0 1 5.6-1.2A3.2 3.2 0 0 1 19.5 11a3.3 3.3 0 0 1-1.3 5.2A3.2 3.2 0 0 1 12 17" /></>,
  monitor: <><rect {...P} x="4" y="5.5" width="16" height="10.5" rx="2.5" /><path {...P} d="M9 19.5h6M12 16v3.5" /></>,
  link: <><path {...P} d="M10 14a4 4 0 0 0 5.7 0l2.5-2.5a4 4 0 0 0-5.7-5.7L11.5 6.8" /><path {...P} d="M14 10a4 4 0 0 0-5.7 0L5.8 12.5a4 4 0 0 0 5.7 5.7l1-1" /></>,
  bell: <><path {...P} d="M6.5 16.5V11a5.5 5.5 0 0 1 11 0v5.5l1.5 1.5h-14z" /><path {...P} d="M10 20a2.2 2.2 0 0 0 4 0" /></>,
  list: <path {...P} d="M9 7h10M9 12h10M9 17h10M5 7h.01M5 12h.01M5 17h.01" />,
  wrench: <path {...P} d="M14.5 6.5a4 4 0 0 0-5.2 5.2L4.5 16.5l3 3 4.8-4.8a4 4 0 0 0 5.2-5.2l-2.6 2.6-2.4-.6-.6-2.4z" />,
  shield: <><path {...P} d="M12 4l6.5 2.5v5c0 4-2.7 7-6.5 8.5-3.8-1.5-6.5-4.5-6.5-8.5v-5z" /><path {...P} d="M9.5 12l1.8 1.8 3.4-3.6" /></>,
  hand: <path {...P} d="M8 12V6.5a1.5 1.5 0 0 1 3 0V11m0-5.5V5a1.5 1.5 0 0 1 3 0v6m0-4.5a1.5 1.5 0 0 1 3 0V14a6 6 0 0 1-6 6c-2.5 0-4-1-5.5-3.5L4 13.5a1.5 1.5 0 0 1 2.5-1.5L8 13.5" />,
  sun: <><circle {...P} cx="12" cy="12" r="3.5" /><path {...P} d="M12 4v1.5M12 18.5V20M4 12h1.5M18.5 12H20M6.3 6.3l1.1 1.1M16.6 16.6l1.1 1.1M6.3 17.7l1.1-1.1M16.6 7.4l1.1-1.1" /></>,
  camera: <><path {...P} d="M5.5 8.5h2.2l1.2-2h6.2l1.2 2h2.2a1.5 1.5 0 0 1 1.5 1.500v7a1.5 1.5 0 0 1-1.5 1.500h-13A1.5 1.5 0 0 1 4 17V10a1.5 1.5 0 0 1 1.5-1.500z" /><circle {...P} cx="12" cy="13.2" r="3.1" /></>,
  clip: <path {...P} d="M18 11.5l-6.3 6.300a3.7 3.7 0 0 1-5.2-5.200l7-7a2.5 2.5 0 0 1 3.5 3.500l-6.8 6.800a1.2 1.2 0 0 1-1.7-1.700l6-6" />,
  folder: <path {...P} d="M4 8a2 2 0 0 1 2-2h3.300l1.900 2H18a2 2 0 0 1 2 2v6.500a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2z" />,
  pencil: <><path {...P} d="M5 19l1-4L15.5 5.5a2.1 2.1 0 0 1 3 3L9 18z" /><path {...P} d="M14 7l3 3" /></>,
}

export function Icon({ name, size = 22 }: { name: string; size?: number }) {
  return <svg className="icon" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg>
}

/** 둥근 흰 버튼(왼쪽 위 메뉴, 뒤로 가기 등). */
export function RoundBtn({ icon, label, onClick, badge }: { icon: string; label: string; onClick: () => void; badge?: number }) {
  return (
    <button type="button" className="round-btn" aria-label={label} title={label} onClick={onClick}>
      <Icon name={icon} />
      {badge ? <span className="dot">{badge}</span> : null}
    </button>
  )
}

/** 항목과 값 줄(카드 안의 표). */
export function Rows({ rows }: { rows?: [string, string][] }) {
  if (!rows?.length) return null
  return (
    <dl className="rows">
      {rows.map(([k, v], i) => (
        <div key={i}><dt>{k}</dt><dd>{v}</dd></div>
      ))}
    </dl>
  )
}

/** 돌아가는 표시: 뒤에서 일이 돌고 있다. 진행 줄, 승인 카드의 상태 줄, 기록 정리 안내가 함께 쓴다. */
export const Spin = ({ small = false }: { small?: boolean }) => <span className={small ? 'spin sm' : 'spin'} aria-hidden="true" />

/** 진행 줄: 뒤에서 도는 일 하나를 보인다(무엇을 하는지, 파란 글로 지금 어디쯤인지, 막대). 작업 카드와 승인 카드의 실행 중이 함께 쓴다.
    percent 를 주면 막대가 그만큼 차고, 주지 않으면(얼마나 됐는지 알 수 없는 일) 채워지지 않고 흐른다. icon 을 주지 않으면 돌아가는 표시가 선다. */
export function Doing({ head, sub, percent, icon, children }: { head: string; sub: string; percent?: number; icon?: string; children?: ReactNode }) {
  return (
    <div className="doing" role="status">
      <div className="card-title">
        <span className="box">{icon ? <Icon name={icon} size={18} /> : <Spin />}</span>
        <div><b>{head}</b><small className="blue">{sub}</small></div>
      </div>
      {children}
      <div className={percent == null ? 'bar flow' : 'bar'}><div style={percent == null ? undefined : { width: `${percent}%` }} /></div>
    </div>
  )
}

/** 뒤로 가기와 제목이 있는 하위 화면 틀. */
export function SubPage({ title, onBack, right, children, footer }: { title: string; onBack: () => void; right?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="subpage">
      <header className="sub-head">
        <RoundBtn icon="back" label="뒤로" onClick={onBack} />
        <h2>{title}</h2>
        <div className="sub-right">{right}</div>
      </header>
      <div className="sub-body">{children}</div>
      {footer}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>
}

export function Switch({ on, onChange, label }: { on: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} className={`switch ${on ? 'on' : ''}`} onClick={() => onChange(!on)}>
      <span />
    </button>
  )
}
