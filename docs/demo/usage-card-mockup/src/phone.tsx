/** 휴대폰 틀과 채팅 부품. 클래스 이름과 마크업은 frontend/src/App.tsx, Chat.tsx 의 것을 그대로 따른다(스타일은 실제 App.css 가 입힌다). */
import { useEffect, useRef, type CSSProperties, type ReactNode } from 'react'
import { Mascot, type MascotState } from '@app/Mascot'
import { Icon } from '@app/ui'

export type { MascotState }

const TABS = ['chatFill', 'compass', 'tray', 'person']

/** tag: 캐릭터 이름표 아래의 꼬리표(새로 그린 것). full: 채팅을 자르지 않고 끝까지 길게 보인다. */
export function Phone({ mood = 'idle', tag, children, composer, full = false, width, height, dim = false }: {
  mood?: MascotState; tag?: string | null; children: ReactNode; composer?: ReactNode; full?: boolean; width?: number; height?: number; dim?: boolean
}) {
  const box = useRef<HTMLDivElement>(null)
  // 채팅은 늘 맨 아래가 보이게 둔다(실제 화면과 같다).
  useEffect(() => {
    const el = box.current
    if (el && !full) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  })
  return (
    <div className={`phone${full ? ' full' : ''}`} style={{ width, '--h': height ? `${height}px` : undefined } as CSSProperties}>
      <div className="app" data-tab="chat">
        <header className="top">
          <span className="round-gap" />
          <div className="who">
            <span className="face"><Mascot size={46} state={mood} /></span>
            <span className="name-tag">뚝딱</span>
            {tag && <span className="doing-tag"><i />{tag}</span>}
          </div>
          <span className="round-gap" />
        </header>
        <main className="view">
          <div className="chat">
            <div className={`msgs${dim ? ' dim' : ''}`} ref={box}>
              {children}
              <div className="bottom-pad" />
            </div>
            {composer ?? <Composer />}
          </div>
        </main>
        <nav className="tabbar" aria-hidden="true">
          {TABS.map((icon, i) => <button key={icon} type="button" tabIndex={-1} className={i === 0 ? 'on' : ''}><Icon name={icon} size={25} /></button>)}
        </nav>
      </div>
    </div>
  )
}

/** 입력창. onSend 를 주면 실제로 쓸 수 있다(직접 눌러 보는 화면). busy 는 뚝딱이 답하는 중(보내기가 잠긴다). */
export function Composer({ value, onChange, onSend, busy = false }: { value?: string; onChange?: (v: string) => void; onSend?: () => void; busy?: boolean }) {
  const live = !!onSend
  return (
    <form className="composer" data-busy={busy ? '1' : '0'} onSubmit={(e) => { e.preventDefault(); onSend?.() }}>
      <div className="attach"><button type="button" className="attach-btn" tabIndex={live ? 0 : -1} disabled={busy} aria-label="사진이나 파일 보내기"><Icon name="plus" size={20} /></button></div>
      <textarea
        rows={1} value={value ?? ''} readOnly={!live} tabIndex={live ? 0 : -1} placeholder="메시지 보내기"
        onChange={(e) => onChange?.(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); onSend?.() } }}
      />
      <button className="send" aria-label="보내기" tabIndex={live ? 0 : -1} disabled={busy || !value?.trim()}><Icon name="send" size={20} /></button>
    </form>
  )
}

export const User = ({ children }: { children: ReactNode }) => <div className="msg user"><div className="bubble">{children}</div></div>
export const Say = ({ children }: { children: ReactNode }) => <div className="bubble">{children}</div>
export const Bot = ({ children }: { children: ReactNode }) => <div className="msg assistant">{children}</div>
/** 답을 쓰는 중: 점 세 개. */
export const Typing = () => <div className="msg assistant"><div className="bubble typing" aria-label="답을 쓰는 중"><i /><i /><i /></div></div>
export const Line = ({ tone, children }: { tone: 'green' | 'gray' | 'red'; children: ReactNode }) => (
  <div className={`line ${tone}`}>{tone === 'green' && <Icon name="check" size={14} />}{children}</div>
)
export const Stamp = ({ children }: { children: ReactNode }) => <div className="stamp">{children}</div>
