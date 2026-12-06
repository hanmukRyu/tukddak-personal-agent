/** 뚝딱 계정 로그인. 뚝딱의 Supabase 에서 로그인해 받은 토큰을 서버에 건네 세션 쿠키로 바꾼다.
 *  토큰(접근·갱신)은 서버가 암호화해 보관하고, 비서가 선생님을 대신해 뚝딱에서 자료를 만들 때 쓴다.
 *  이 브라우저에서는 건넨 뒤 바로 지운다(토큰을 저장소에 남겨 두지 않으려고). 뚝딱 쪽 로그인은 끊지 않는다.
 *  (supabase-js 의 signOut 은 scope 가 'local' 이어도 서버에 로그아웃을 보내 그 세션과 갱신 토큰을 끊는다. 그러면 서버가 방금 보관한 토큰이 죽으므로 쓰지 않는다.) */
import type { SupabaseClient } from '@supabase/supabase-js'
import { during, sawBuild } from './fresh'

export type AuthUser = { email: string }
export type AuthConfig = { required: boolean; supabase_url: string | null; supabase_key: string | null; user: AuthUser | null }
export type Provider = 'kakao' | 'naver' | 'google'

/** 네이버는 뚝딱이 Supabase 에 따로 붙인 로그인이라 이름이 다르다. */
const PROVIDER_ID: Record<Provider, string> = { kakao: 'kakao', naver: 'custom:naver', google: 'google' }
export const EXPIRED = 'pa-auth-expired'

let client: Promise<SupabaseClient> | null = null
function supabase(cfg: AuthConfig): Promise<SupabaseClient> {
  client ??= import('@supabase/supabase-js').then(({ createClient }) =>
    createClient(cfg.supabase_url!, cfg.supabase_key!, { auth: { flowType: 'pkce', detectSessionInUrl: true, autoRefreshToken: false } }))
  return client
}

/** 이 브라우저에 남은 뚝딱 세션을 지운다. 서버에는 아무것도 보내지 않는다(그 세션은 이제 우리 서버가 쓴다). */
function forgetLocally() {
  try {
    for (const k of Object.keys(localStorage)) if (/^sb-.*-auth-token/.test(k)) localStorage.removeItem(k)
  } catch { /* 저장소를 못 쓰는 브라우저면 남은 것도 없다 */ }
  client = null      // 메모리에 든 세션도 버린다. 다음 로그인은 새 클라이언트로 한다
}

export async function loadConfig(): Promise<AuthConfig> {
  const r = sawBuild(await fetch('/api/auth/config'))      // 화면을 열자마자 묻는 것이라, 브라우저가 예전 화면을 내줬다면 여기서 안다
  if (!r.ok) throw new Error(`${r.status}`)
  return r.json()
}

/** 로그인 화면을 띄우자마자 클라이언트를 미리 받아 둔다(버튼을 누른 뒤 기다리지 않게). */
export const warmUp = (cfg: AuthConfig) => { supabase(cfg).catch(() => {}) }

/** 뚝딱에서 받은 토큰을 서버의 세션 쿠키로 바꾼다. */
function exchange(session: { access_token: string; refresh_token?: string | null }): Promise<AuthUser> {
  return during(() => exchangeNow(session))      // 로그인을 끝내는 동안에는 화면을 새로 고치지 않는다
}

async function exchangeNow(session: { access_token: string; refresh_token?: string | null }): Promise<AuthUser> {
  const r = await fetch('/api/auth/session', { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ access_token: session.access_token, refresh_token: session.refresh_token ?? null }) })
  forgetLocally()
  if (r.status === 403) throw new Error('이 계정으로는 아직 들어올 수 없어요. 다른 계정으로 로그인해 주세요.')
  if (!r.ok) throw new Error('로그인을 확인하지 못했어요. 다시 로그인해 주세요.')
  return (await r.json()).user
}

/** 소셜 로그인을 마치고 돌아온 주소(?code=…)면 로그인을 끝낸다. 돌아온 것이 아니면 null. */
export async function finishRedirect(cfg: AuthConfig): Promise<AuthUser | null> {
  const url = new URL(window.location.href)
  const hash = new URLSearchParams(url.hash.replace(/^#/, ''))
  const failed = url.searchParams.get('error_description') ?? hash.get('error_description')
  // 토스에서 결제를 마치거나 그만두고 돌아온 주소(?pay=…)에도 code 가 붙는다(실패 코드). 그것은 로그인 복귀가 아니다(Charge.tsx 가 다룬다).
  const returned = !url.searchParams.has('pay') && (url.searchParams.has('code') || hash.has('access_token') || failed != null)
  if (!returned) return null
  // 로그인을 끝낼 때까지 화면을 새로 고치지 않는다. 클라이언트는 코드를 세션으로 바꾸자마자 주소에서 코드를 지우는데, 그때 새로 고치면 로그인이 반만 된다
  return during(async () => {
    try {
      if (failed) throw new Error('로그인이 끝나지 않았어요. 다시 시도해 주세요.')
      const sb = await supabase(cfg)
      const { data, error } = await sb.auth.getSession()   // 주소에 실려 온 코드를 클라이언트가 세션으로 바꿔 둔다
      if (error || !data.session) throw new Error('로그인이 끝나지 않았어요. 다시 시도해 주세요.')
      return await exchange(data.session)
    } finally {
      window.history.replaceState(null, '', url.origin + url.pathname)   // 코드가 주소창과 기록에 남지 않게
    }
  })
}

/** 카카오·네이버·Google 로 간다. 로그인을 마치면 이 주소로 돌아온다. */
export async function signInWith(cfg: AuthConfig, provider: Provider): Promise<void> {
  const sb = await supabase(cfg)
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const { error } = await sb.auth.signInWithOAuth({ provider: PROVIDER_ID[provider] as any, options: { redirectTo: window.location.origin } })
  if (error) throw new Error('로그인 화면을 열지 못했어요. 잠시 뒤에 다시 시도해 주세요.')
}

export async function signInWithEmail(cfg: AuthConfig, email: string, password: string): Promise<AuthUser> {
  const sb = await supabase(cfg)
  const { data, error } = await sb.auth.signInWithPassword({ email, password })
  if (error || !data.session) throw new Error('이메일이나 비밀번호가 맞지 않아요.')
  return exchange(data.session)
}

export async function signOut(): Promise<void> {
  await fetch('/api/auth/logout', { method: 'POST' }).catch(() => {})
}
