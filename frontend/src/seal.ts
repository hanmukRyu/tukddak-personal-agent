/** 계정을 맡길 때 이 브라우저 안에서 하는 암호화. */
import { get, type Json } from './api'

const b64 = (buf: ArrayBuffer | Uint8Array) => {
  const bytes = buf instanceof Uint8Array ? buf : new Uint8Array(buf)
  let s = ''
  for (const b of bytes) s += String.fromCharCode(b)
  return btoa(s)
}
const unb64 = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0))

/**
 * 아이디와 비밀번호를 이 브라우저 안에서 암호화한다(WebCrypto). 서버로 가는 것은 암호문(봉투)뿐이고, 서버와 DB 는 그것을 열지 못한다.
 * 여는 열쇠는 로그인 칸을 채우는 부품만 쥐고 있다(backend/app/loginbox).
 * 방식: 한 번 쓰는 AES-256-GCM 키로 내용을 암호화하고, 그 키를 서버가 준 공개키(RSA-OAEP, SHA-256)로 감싼다.
 * 봉투는 이 선생님과 이 사이트에 묶인다(bound_to). 다른 자리에 옮겨 놓으면 열리지 않는다.
 */
export async function sealLogin(site: string, id: string, pw: string): Promise<{ label: string; sealed: Json }> {
  const key: Json = await get(`/api/site-logins/${site}/key`)
  const pub = await crypto.subtle.importKey('spki', unb64(key.spki), { name: 'RSA-OAEP', hash: 'SHA-256' }, false, ['encrypt'])
  const aes = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, true, ['encrypt'])
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const enc = new TextEncoder()
  const ct = await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: enc.encode(key.bound_to) }, aes, enc.encode(JSON.stringify({ id, pw })))
  const wk = await crypto.subtle.encrypt({ name: 'RSA-OAEP' }, pub, await crypto.subtle.exportKey('raw', aes))
  return { label: `${id.trim().slice(0, 2)}****`, sealed: { v: 1, kid: key.kid, wk: b64(wk), iv: b64(iv), ct: b64(ct) } }
}
