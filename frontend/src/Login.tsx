/** 로그인하지 않았을 때의 대화 화면. 뚝딱이 먼저 말을 걸고, 대화 속 카드로 뚝딱 계정 로그인을 받는다. */
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { forgetTypedGreetings, greetingsFor, loginGreeted, useTypedLines } from './typed'
import { EXPIRED, finishRedirect, loadConfig, signInWith, signInWithEmail, signOut, warmUp, type AuthConfig, type AuthUser, type Provider } from './auth'
import { DEFAULT_NAME, themeVars } from './theme'
import { josa } from './api'
import { Icon } from './ui'
import { Mascot } from './Mascot'

/** 로그인한 사람과 로그아웃. 로그인이 필요 없는 서버(로컬 개발)에서는 user 가 null 이다. */
const AuthContext = createContext<{ user: AuthUser | null; logout: () => void }>({ user: null, logout: () => {} })
export const useAuth = () => useContext(AuthContext)

export function Gate({ children }: { children: ReactNode }) {
  const [cfg, setCfg] = useState<AuthConfig | null>(null)
  const [user, setUser] = useState<AuthUser | null>(null)
  const [state, setState] = useState<'loading' | 'in' | 'out'>('loading')
  const [error, setError] = useState('')
  const seq = useRef(0)        // 확인을 새로 시작할 때마다 올린다. 번호가 달라진 옛 확인의 결과는 버린다
  const busy = useRef(false)

  useEffect(() => {
    const check = async () => {
      const run = ++seq.current
      const stale = () => run !== seq.current
      busy.current = true
      try {
        const c = await loadConfig()
        if (stale()) return
        setCfg(c)
        if (!c.required || c.user) { greetingsFor(c.user?.email ?? ''); setUser(c.user); return setState('in') }
        const back = await finishRedirect(c)
        if (stale()) return
        if (back) { forgetTypedGreetings(); greetingsFor(back.email); setUser(back); return setState('in') }      // 새로 로그인했다. 지난번 인사가 선 자리는 잊는다
        warmUp(c)
        setState('out')
      } catch (e) {
        if (stale()) return
        setError(e instanceof Error && e.message && !/^\d+$/.test(e.message) ? e.message : '서버에 연결하지 못했어요. 잠시 뒤에 다시 열어 주세요.')
        setState('out')
      } finally {
        if (!stale()) busy.current = false
      }
    }
    check()
    // 쓰는 도중에 세션이 끝나면(401) 다시 로그인 화면으로 돌아온다. 여러 요청이 한꺼번에 401 을 받아도 확인은 한 번만 한다.
    const expired = () => { if (!busy.current) { setUser(null); check() } }
    window.addEventListener(EXPIRED, expired)
    return () => { seq.current++; busy.current = false; window.removeEventListener(EXPIRED, expired) }
  }, [])

  // 이 창에서 로그인한 적이 있으면, 로그인 화면이 다시 떠도(로그아웃, 쓰는 도중에 로그인이 끝남) 인사를 다시 쓰지 않는다.
  useEffect(() => { if (state === 'in') loginGreeted.set() }, [state])

  if (state === 'loading') return <div className="stage" style={themeVars()}><div className="app" /></div>
  if (state === 'out') return <Login cfg={cfg} error={error} onDone={(u) => { forgetTypedGreetings(); greetingsFor(u.email); setUser(u); setError(''); setState('in') }} />
  const logout = () => { signOut().then(() => { forgetTypedGreetings(); setUser(null); setState('out') }) }      // 다음에 들어오는 선생님에게는 인사를 처음부터 쓴다
  return <AuthContext.Provider value={{ user, logout }}>{children}</AuthContext.Provider>
}

const PROVIDERS: { key: Provider; label: string; glyph: ReactNode }[] = [
  { key: 'kakao', label: '카카오로 계속하기', glyph: <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 4C7 4 3 7.100 3 11c0 2.500 1.700 4.700 4.200 5.900l-.9 3.400c-.1.300.3.600.6.400l4-2.700c.4 0 .7.100 1.100.100 5 0 9-3.100 9-7s-4-7.100-9-7.100z" /></svg> },
  { key: 'naver', label: '네이버로 계속하기', glyph: 'N' },
  { key: 'google', label: 'Google로 계속하기', glyph: 'G' },
]

// 뚝딱이 먼저 건네는 말. 채팅의 첫인사처럼 한 글자씩 쓰고, 다 쓰면 로그인 카드가 올라온다.
const GREETING = [
  `안녕하세요, 선생님. ${josa(DEFAULT_NAME, '이에요', '예요')}.`,
  '일정과 기억을 선생님 것으로 이어 두려면 먼저 로그인이 필요해요. 쓰시던 뚝딱 계정 그대로 들어오시면 돼요.',
]

function Login({ cfg, error, onDone }: { cfg: AuthConfig | null; error: string; onDone: (u: AuthUser) => void }) {
  // 이 창에서 이미 본 인사는 다시 쓰지 않는다. 알릴 오류가 있을 때도 쓰지 않는다(오류는 카드 안에 뜨는데, 카드는 인사를 다 쓴 뒤에 나온다).
  const [instant] = useState(() => loginGreeted.get() || !!error)
  const typed = useTypedLines(GREETING, true, instant)
  const wrote = useRef(!typed.done)      // 이번에 실제로 써 보였는가(움직임을 줄인 화면은 처음부터 다 보인다). 그때만 카드가 올라오는 움직임을 넣는다
  const [risen, setRisen] = useState(false)      // 카드가 다 올라왔다. 그 뒤에는 움직임을 떼어, 이메일 칸으로 바꿀 때 단추가 다시 떠오르지 않게 한다
  const box = useRef<HTMLDivElement>(null)
  const [byEmail, setByEmail] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [err, setErr] = useState(error)
  useEffect(() => {
    if (!typed.done) return
    loginGreeted.set()
    const t = window.setTimeout(() => setRisen(true), 700)
    return () => clearTimeout(t)
  }, [typed.done])
  // 쓰는 동안에는 화면을 누르거나 키를 누르면 바로 다 보인다. 로그인 단추를 4초 기다리게 하지 않는다.
  const skip = typed.skip
  useEffect(() => {
    if (typed.done) return
    window.addEventListener('keydown', skip)
    return () => window.removeEventListener('keydown', skip)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [typed.done])
  // 다 쓰면 카드가 다 보이게 맨 아래로 내린다. 화면이 낮아 내용이 넘칠 때만 움직인다. 카드가 길어질 때(이메일 칸, 오류 안내)도 같다.
  useEffect(() => {
    const el = box.current
    if (el && typed.done) el.scrollTo({ top: el.scrollHeight, behavior: wrote.current ? 'smooth' : 'auto' })
  }, [typed.done, byEmail, err])
  // 소셜 로그인 화면에 갔다가 뒤로 오면 브라우저가 이 화면을 그대로 되살리기도 한다(뒤로 가기 캐시). 그때 단추가 '여는 중…'으로 잠긴 채 남지 않게 푼다.
  useEffect(() => {
    const back = (e: PageTransitionEvent) => { if (e.persisted) setBusy(null) }
    window.addEventListener('pageshow', back)
    return () => window.removeEventListener('pageshow', back)
  }, [])
  const fail = (e: unknown) => { setErr(e instanceof Error ? e.message : '로그인하지 못했어요. 다시 시도해 주세요.'); setBusy(null) }

  const social = (p: Provider) => {
    if (!cfg || busy) return
    setErr(''); setBusy(p)
    signInWith(cfg, p).catch(fail)   // 성공하면 로그인 화면으로 넘어가므로 여기서 더 할 일은 없다
  }
  const submit = () => {
    if (!cfg || busy || !email.trim() || !password) return
    setErr(''); setBusy('email')
    signInWithEmail(cfg, email.trim(), password).then(onDone).catch(fail)
  }

  return (
    <div className="stage" style={themeVars()}>
      <div className="app" data-tab="chat" onClick={typed.done ? undefined : skip}>
        <header className="top login-top">
          <span className="who">
            <span className="face"><Mascot size={46} state={busy ? 'think' : 'idle'} /></span>
            <span className="name-tag">{DEFAULT_NAME}</span>
          </span>
        </header>
        <div className="chat">
          <div className="msgs login-msgs" ref={box}>
            <div className="msg assistant">
              {/* 화면을 읽어 주는 도구에는 인사를 한 번에 온전한 글로 준다. 한 글자씩 느는 글은 읽히지 않게 가린다(조각마다 읽어 준다) */}
              <p className="sr-only">{GREETING.join(' ')}</p>
              {/* 다 쓴 모양을 보이지 않게 겹쳐 두어 자리를 먼저 잡는다. 그래야 말풍선이 길어지거나 카드가 나올 때 위의 것이 밀려 올라가지 않는다 */}
              <div className="bubbles type-stack">
                {!typed.done && <div className="type-ghost" aria-hidden="true">{GREETING.map((text) => <div key={text} className="bubble">{text}</div>)}</div>}
                <div className="type-live" aria-hidden="true">
                  {typed.parts.map((p, i) => (
                    <div key={i} className="bubble">
                      {p.dots
                        ? <span className="dots" aria-label="쓰는 중"><span /><span /><span /></span>
                        : <>{p.text}{p.typing && <span className="caret" aria-hidden="true" />}</>}
                    </div>
                  ))}
                </div>
              </div>
              <div className={'card login-card' + (typed.done ? (wrote.current && !risen ? ' in' : '') : ' wait')}>
                <div className="card-title">
                  <span className="box"><Icon name="lock" size={19} /></span>
                  <div><b>뚝딱 계정으로 로그인</b><small className="muted">{byEmail ? '뚝딱에서 쓰시던 이메일과 비밀번호' : '처음이시면 같은 버튼으로 가입돼요'}</small></div>
                </div>
                {!byEmail ? (
                  <div className="providers">
                    {PROVIDERS.map((p) => (
                      <button key={p.key} type="button" className={`provider ${p.key}`} disabled={!cfg || busy !== null} onClick={() => social(p.key)}>
                        <span className="glyph">{p.glyph}</span>{busy === p.key ? '여는 중…' : p.label}
                      </button>
                    ))}
                  </div>
                ) : (
                  <form className="providers" onSubmit={(e) => { e.preventDefault(); submit() }}>
                    <input id="login-email" type="email" inputMode="email" autoComplete="username" placeholder="이메일" value={email} onChange={(e) => setEmail(e.target.value)} />
                    <input id="login-password" type="password" autoComplete="current-password" placeholder="비밀번호" value={password} onChange={(e) => setPassword(e.target.value)} />
                    <button className="provider email" disabled={!cfg || busy !== null || !email.trim() || !password}>{busy === 'email' ? '로그인하는 중…' : '로그인'}</button>
                  </form>
                )}
                {err && <div className="login-error" role="alert">{err}</div>}
                <button type="button" className="text-btn" onClick={() => { setByEmail(!byEmail); setErr('') }}>{byEmail ? '다른 방법으로 로그인' : '이메일로 로그인'}</button>
                <small className="login-legal">
                  계속하면 뚝딱의 <a href="https://tukddak.com/legal/terms" target="_blank" rel="noreferrer">이용약관</a>과 <a href="https://tukddak.com/legal/privacy" target="_blank" rel="noreferrer">개인정보처리방침</a>에 동의하게 돼요.
                </small>
              </div>
            </div>
          </div>
          <div className="composer login-composer" aria-hidden="true">
            <span>로그인하면 대화를 시작할 수 있어요</span>
            <span className="send"><Icon name="send" size={20} /></span>
          </div>
        </div>
      </div>
    </div>
  )
}
