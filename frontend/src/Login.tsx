/** 로그인하지 않았을 때의 대화 화면. 뚝딱이 먼저 말을 걸고, 대화 속 카드로 뚝딱 계정 로그인을 받는다. */
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { forgetTypedGreetings, greetingsFor } from './typed'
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

function Login({ cfg, error, onDone }: { cfg: AuthConfig | null; error: string; onDone: (u: AuthUser) => void }) {
  const [byEmail, setByEmail] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [err, setErr] = useState(error)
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
      <div className="app" data-tab="chat">
        <header className="top login-top">
          <span className="who">
            <span className="face"><Mascot size={46} state={busy ? 'think' : 'idle'} /></span>
            <span className="name-tag">{DEFAULT_NAME}</span>
          </span>
        </header>
        <div className="chat">
          <div className="msgs login-msgs">
            <div className="msg assistant">
              <div className="bubbles">
                <div className="bubble">안녕하세요, 선생님. {josa(DEFAULT_NAME, '이에요', '예요')}.</div>
                <div className="bubble">일정과 기억을 선생님 것으로 이어 두려면 먼저 로그인이 필요해요. 쓰시던 뚝딱 계정 그대로 들어오시면 돼요.</div>
              </div>
              <div className="card login-card">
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
