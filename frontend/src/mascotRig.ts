/** 캐릭터를 움직이는 틀과 SVG 로 그린 모양들.
 *  상태마다 포즈(숫자 묶음)를 계산하고, 상태가 바뀌면 지금 보이는 포즈에서 새 포즈로 0.4초 동안 이어 붙인다.
 *  모양은 셋이다: 말랑이(blob), 망치연필(mallet), 도장(stamp). 도장은 3D(mascotStamp.ts)가 준비되면 그쪽으로 바뀌고,
 *  여기 있는 평면 도장은 그동안과 3D 를 못 그리는 기기에서 쓴다. */
import type { LookKey, Theme } from './theme'

export type MascotState = 'idle' | 'listen' | 'think' | 'work' | 'ask' | 'speak' | 'done' | 'fail'
export type Pose = Record<string, number>
/** 포즈 하나를 화면에 옮긴다. t 는 작은 소품이 깜빡이는 데 쓰는 시계(움직임 줄이기에서는 0). */
export type Draw = (p: Pose, t: number) => void
export type Def = {
  base: () => Pose
  states: Record<MascotState, () => Pose>
  mount: (el: HTMLElement, theme: Theme, px: number) => Draw
}

// ---------------------------------------------------------------- 움직임 도구
// S 는 상태에 들어온 뒤 흐른 초, M 은 움직임 양(움직임 줄이기에서는 0). 포즈 함수는 이 둘만 본다.

let S = 0
let M = 1
export const TAU = Math.PI * 2
const { abs, sin, cos } = Math
export const motion = () => M
export const since = () => S
export const clamp = (x: number, a = 0, b = 1) => (x < a ? a : x > b ? b : x)
export const ease = (x: number) => { x = clamp(x); return x * x * (3 - 2 * x) }
export const sn = (f: number, ph = 0) => M * sin(TAU * (f * S + ph))
export const bob = (f: number) => M * abs(sin(Math.PI * f * S))
export const env = (a: number, b: number) => ease((S - a) / (b - a))
export const jump = (t0: number, d: number, h: number) => { const x = (S - t0) / d; return x > 0 && x < 1 ? 4 * x * (1 - x) * h : 0 }
export const blink = (per = 3.6) => { if (!M) return 1; const p = (S + per - 1.1) % per; return p < .16 ? abs(cos(Math.PI * p / .16)) : 1 }
export const shake = () => M * sin(S * 40) * Math.exp(-S * 5)
export const talk = () => .22 + .3 * abs(sn(2.6)) + .16 * abs(sn(4.1, .3))
/** 들어 올렸다(r=1) 내리치는(r=0) 한 박자. h 는 맞은 순간의 번쩍임, q 는 맞은 뒤 흐른 비율. */
export const swing = (f: number) => {
  if (!M) return { r: 0, h: 0, q: .3 }
  const p = (f * S) % 1
  return { r: p < .55 ? ease(p / .55) : p < .7 ? 1 - ((p - .55) / .15) ** 2 : 0, h: p < .7 ? 0 : 1 - (p - .7) / .3, q: (p + .3) % 1 }
}
export const FX0 = { fq: 0, fo: 0, ft: 0, fw: 0, fs: 0, fl: 0 }

// ---------------------------------------------------------------- 리그

const calm = typeof matchMedia === 'function' ? matchMedia('(prefers-reduced-motion: reduce)') : null
const rigs = new Set<Rig>()
let raf = 0
function loop(ms: number) {
  const now = ms / 1000
  rigs.forEach((r) => r.tick(now))
  raf = rigs.size ? requestAnimationFrame(loop) : 0
}

/** 화면에 놓인 캐릭터 하나. 모든 캐릭터가 requestAnimationFrame 하나를 같이 쓴다. */
export class Rig {
  private def: Def
  private draw: Draw
  private state: MascotState
  private t0 = performance.now() / 1000
  private sw = 0
  private from: Pose | null = null
  private pose: Pose | null = null
  private dirty = true
  private wasCalm = false

  constructor(def: Def, draw: Draw, state: MascotState) {
    this.def = def
    this.draw = draw
    this.state = state
    rigs.add(this)
    if (!raf) raf = requestAnimationFrame(loop)
  }

  set(state: MascotState) {
    if (state === this.state) return
    this.from = this.pose ? { ...this.pose } : null
    this.state = state
    this.t0 = this.sw = performance.now() / 1000
    this.dirty = true
  }

  stop() { rigs.delete(this) }

  tick(now: number) {
    const still = !!calm?.matches
    if (still !== this.wasCalm) { this.wasCalm = still; this.dirty = true }
    if (still && !this.from && !this.dirty) return      // 움직임 줄이기: 정지 포즈를 한 번만 그린다
    this.dirty = false
    M = still ? 0 : 1
    S = still ? 1000 : now - this.t0
    const target = { ...this.def.base(), ...this.def.states[this.state]() }
    let p = target
    if (this.from) {
      const k = ease((now - this.sw) / (still ? .25 : .42))
      if (k >= 1) this.from = null
      else {
        p = {}
        for (const key in target) { const a = this.from[key]; p[key] = a === undefined ? target[key] : a + (target[key] - a) * k }
      }
    }
    this.pose = p
    this.draw(p, still ? 0 : now)
  }
}

// ---------------------------------------------------------------- SVG 부품

type Parts = Record<string, SVGGraphicsElement>
type Face = { cx: number; cy: number; g: number; r: number; my: number; ck?: [number, number]; under?: string }
type Anchors = { q: number[]; t: number[]; sw: number[]; li: number[] }

const R = (x: number) => Math.round(x * 100) / 100
const tf = (el: Element, s: string) => el.setAttribute('transform', s)
const op = (el: SVGGraphicsElement, o: number) => { el.style.opacity = String(R(clamp(o))) }
const pivot = (x: number, y: number, rot: number, sx: number, sy: number, cx: number, cy: number) =>
  `translate(${R(x)} ${R(y)}) rotate(${R(rot)} ${cx} ${cy}) translate(${cx} ${cy}) scale(${R(sx)} ${R(sy)}) translate(${-cx} ${-cy})`
const shade = (el: Element, cx: number, cy: number, y: number) => tf(el, `translate(${cx} ${cy}) scale(${R(clamp(1 + y / 45, .5, 1.1))}) translate(${-cx} ${-cy})`)
const INK = '#1d1d1f'
const WOOD = '#f4d8a4'

/** 얼굴: 눈(뜬 정도, 웃는 눈)과 입(곡률, 벌림)을 숫자로 움직인다. */
function faceSVG(f: Face) {
  const { g, r } = f
  const ck = f.ck ?? [g + r * 1.7, r * 1.9]
  const eye = (n: string) => `<g data-p="${n}"><ellipse rx="${r}" ry="${R(r * 1.12)}" fill="${INK}"/><circle cx="${R(r * .36)}" cy="${R(-r * .42)}" r="${R(r * .34)}" fill="#fff"/></g>`
  const arc = (n: string, x: number) => `<path data-p="${n}" d="M${R(x - r * 1.2)} ${R(r * .55)}q${R(r * 1.2)} ${R(-r * 2)} ${R(r * 2.4)} 0" class="m-ink" stroke-width="${R(r * .68)}"/>`
  const cheek = (x: number) => `<ellipse cx="${x}" cy="${ck[1]}" rx="${R(r * 1.25)}" ry="${R(r * .78)}" fill="#fff" opacity=".4"/>`
  return `<g data-p="face">${f.under ?? ''}${cheek(-ck[0])}${cheek(ck[0])}${eye('eL')}${eye('eR')}${arc('hL', -g)}${arc('hR', g)}<path data-p="mouth" class="m-mouth" stroke-width="${R(r * .62)}"/></g>`
}
function applyFace(v: Parts, p: Pose, f: Face) {
  tf(v.face, `translate(${R(f.cx + p.fx)} ${R(f.cy + p.fy)})`)
  const ex = p.fx * .35, ey = p.fy * .35, sy = R(Math.max(.07, p.eo))
  tf(v.eL, `translate(${R(-f.g + ex)} ${R(ey)}) scale(1 ${sy})`)
  tf(v.eR, `translate(${R(f.g + ex)} ${R(ey)}) scale(1 ${sy})`)
  op(v.eL, 1 - p.eh); op(v.eR, 1 - p.eh); op(v.hL, p.eh); op(v.hR, p.eh)
  v.mouth.setAttribute('d', `M${R(-p.mw)} ${f.my}Q0 ${R(f.my + p.mc - p.mo * 3)} ${R(p.mw)} ${f.my}Q0 ${R(f.my + p.mc + p.mo * 9)} ${R(-p.mw)} ${f.my}z`)
}

/** 함께 쓰는 소품: 듣는 물결, 생각 점, 식은땀, 불꽃, 물음표, 확인 표시. */
const fxSVG = () => `
<g data-p="fxl" fill="none" class="m-sdeep" stroke-width="2.6" stroke-linecap="round"><path data-p="l1" d="M0 -5q-4 5 0 10"/><path data-p="l2" d="M-6 -9.5q-7 9.5 0 19"/></g>
<g data-p="fxt" class="m-deep"><circle data-p="t1" r="2.2"/><circle data-p="t2" cx="6.5" cy="-6" r="3"/><circle data-p="t3" cx="15" cy="-13" r="4"/></g>
<path data-p="fxw" d="M0 -6c3.2 4.4 4.4 6.6 4.4 8.6a4.4 4.4 0 0 1-8.8 0c0-2 1.2-4.2 4.4-8.6z" fill="#6cbcff"/>
<g data-p="fxs"><path d="M0 -11L2.6 -2.6 11 0 2.6 2.6 0 11-2.6 2.6-11 0-2.6-2.6z" fill="#ffd84a"/><path d="M0 -6L1.4 -1.4 6 0 1.4 1.4 0 6-1.4 1.4-6 0-1.4-1.4z" fill="#fff"/></g>
<g data-p="fxq"><circle r="11.5" fill="#fff" class="m-sdeep" stroke-width="2"/><path d="M-3.6 -3.2a3.8 3.8 0 1 1 5.7 3.2c-1.4.8-2 1.6-2 3" class="m-ink" stroke-width="2.6"/><circle cx=".1" cy="6.4" r="1.5" fill="${INK}"/></g>
<g data-p="fxo"><circle r="11.5" class="m-deep"/><path d="M-5.2 .4l3.6 3.8 6.8-8" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></g>`
const pop = (el: SVGGraphicsElement, a: number[], k: number, rot: number) => {
  op(el, k * 1.4)
  tf(el, `translate(${a[0]} ${a[1]}) rotate(${R(rot)}) scale(${R(.3 + .7 * k + .18 * sin(clamp(k) * Math.PI))})`)
}
function applyFx(v: Parts, p: Pose, a: Anchors, t: number) {
  op(v.fxl, p.fl); tf(v.fxl, `translate(${a.li[0]} ${a.li[1]})`); op(v.l1, .6 + .4 * sin(t * 5)); op(v.l2, .6 + .4 * sin(t * 5 - 1.2))
  op(v.fxt, p.ft); tf(v.fxt, `translate(${a.t[0]} ${a.t[1]})`);
  [v.t1, v.t2, v.t3].forEach((e, i) => op(e, .35 + .65 * (sin(t * 4 - i * 1.1) * .5 + .5)))
  const d = (t * .8) % 1
  op(v.fxw, p.fw * (1 - d * d)); tf(v.fxw, `translate(${a.sw[0]} ${R(a.sw[1] + d * 9)}) scale(${R(1 - d * .25)})`)
  op(v.fxs, p.fs); tf(v.fxs, `translate(${R(p.kx)} ${R(p.ky)}) rotate(${R(p.fs * 50)}) scale(${R(.35 + p.fs * .85)})`)
  pop(v.fxq, a.q, p.fq, sin(t * 2.2) * 7); pop(v.fxo, a.q, p.fo, 0)
}

let uid = 0
/** SVG 한 장으로 그리는 모양. draw 는 몸을, 얼굴과 소품은 여기서 함께 옮긴다. */
function svgLook(o: { face: Face; a: Anchors; svg: (u: string) => string; base: () => Pose; states: Record<MascotState, () => Pose>; draw: (v: Parts, p: Pose, t: number) => void }): Def {
  return {
    base: o.base,
    states: o.states,
    mount: (el) => {
      el.innerHTML = `<svg viewBox="0 0 120 120" aria-hidden="true">${o.svg(`m${uid++}`)}${fxSVG()}</svg>`
      const v: Parts = {}
      el.querySelectorAll<SVGGraphicsElement>('[data-p]').forEach((e) => { v[e.dataset.p!] = e })
      return (p, t) => { o.draw(v, p, t); applyFace(v, p, o.face); applyFx(v, p, o.a, t) }
    },
  }
}

// ---------------------------------------------------------------- 말랑이: 조약돌 몸에 동그란 안경, 머리 위 망치 더듬이

const BLOB_BODY = 'M60 28C83 28 99 44 99 69 99 93 84 108 60 108S21 93 21 69C21 44 37 28 60 28z'
const BLOB_FACE: Face = {
  cx: 60, cy: 67, g: 13, r: 3.5, my: 13.5, ck: [23, 12.5],
  under: `<g data-p="gl"><circle cx="-13" r="10.5" fill="#fff" fill-opacity=".3" stroke="${INK}" stroke-width="2.3"/><circle cx="13" r="10.5" fill="#fff" fill-opacity=".3" stroke="${INK}" stroke-width="2.3"/><path d="M-2.6 -1.2q2.6-2.6 5.2 0" class="m-ink" stroke-width="2.3"/><path d="M-19.5 -3l3.6-3.6M6.5 -3l3.6-3.6" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" opacity=".85"/></g>`,
}
const blob = svgLook({
  face: BLOB_FACE,
  a: { q: [105, 37], t: [95, 33], sw: [23, 40], li: [8, 64] },
  svg: (u) => `<defs>
   <radialGradient id="${u}a" cx=".34" cy=".24" r=".8"><stop offset="0" stop-color="#fff" stop-opacity=".72"/><stop offset=".55" stop-color="#fff" stop-opacity="0"/></radialGradient>
   <radialGradient id="${u}b" cx=".64" cy=".96" r=".75"><stop offset="0" class="m-stop" stop-opacity=".62"/><stop offset="1" class="m-stop" stop-opacity="0"/></radialGradient>
   <radialGradient id="${u}c"><stop offset="0" stop-color="#000" stop-opacity=".26"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
   <linearGradient id="${u}d" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset=".65" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
  <ellipse data-p="sh" cx="60" cy="109" rx="37" ry="7" fill="url(#${u}c)"/>
  <g data-p="all"><path data-p="stalk" fill="none" class="m-sdeep" stroke-width="4.2" stroke-linecap="round"/>
   <g data-p="mh"><rect x="-10" y="-11" width="20" height="12" rx="4.2" class="m-deep"/><rect x="-10" y="-11" width="5.5" height="12" rx="2.6" class="m-bubble"/><rect x="4.5" y="-11" width="5.5" height="12" rx="2.6" class="m-bubble"/><rect x="-10" y="-11" width="20" height="12" rx="4.2" fill="url(#${u}d)"/></g>
   <path d="${BLOB_BODY}" class="m-main"/><path d="${BLOB_BODY}" fill="url(#${u}b)"/><path d="${BLOB_BODY}" fill="url(#${u}a)"/>
   <g data-p="hl"><ellipse cx="41" cy="45" rx="9" ry="4.6" fill="#fff" opacity=".78" transform="rotate(-36 41 45)"/><circle cx="31.5" cy="58" r="2.2" fill="#fff" opacity=".7"/></g>
   ${faceSVG(BLOB_FACE)}</g>`,
  // a1~a3 은 더듬이 곡선의 조절점과 끝점이다. 더듬이 모양이 곧 상태다(물어볼 때는 물음표, 일할 때는 망치질).
  base: () => ({ x: 0, y: 0, rot: 0, sx: 1 + .012 * sn(.4, .5), sy: 1 + .022 * sn(.4), fx: 0, fy: 0, eo: blink(), eh: 0, mc: 3.4, mo: 0, mw: 5, gy: 0, gr: 0,
    a1x: 60, a1y: 22, a2x: 60 + 2 * sn(.5), a2y: 15, a3x: 60 + 4.5 * sn(.5), a3y: 9, ...FX0, kx: 93, ky: 27 }),
  states: {
    idle: () => ({ fx: 4 * sn(.1), fy: sn(.07) }),
    listen: () => ({ rot: -4, fx: -6, fy: -1, eo: 1.12 * blink(4.3), mc: 2, mw: 3.6, a1x: 58, a1y: 22, a2x: 51, a2y: 18, a3x: 42 + 1.5 * sn(.9), a3y: 16, fl: 1 }),
    think: () => { const c = M * cos(TAU * .7 * S), s = M * sin(TAU * .7 * S); return { rot: 3 * sn(.35), fx: 5.5, fy: -4, eo: .9 * blink(), mc: 0, mw: 3, a2x: 62 + 2 * c, a2y: 16, a3x: 65 + 6 * c, a3y: 10 + 3 * s, ft: 1 } },
    work: () => { const w = swing(1.7), r = w.r; return { fx: 2, fy: 2, eo: .9 - .5 * w.h, mc: 1.2, mw: 3.6, mo: .08 + .3 * w.h, sy: 1 - .05 * w.h, sx: 1 + .035 * w.h, gy: -1.6 * w.h, a1x: 64 - 4 * r, a1y: 20, a2x: 77 - 23 * r, a2y: 15 - 3 * r, a3x: 84 - 38 * r, a3y: 29 - 21 * r, fs: M ? w.h : .85 } },
    ask: () => ({ rot: 7 + 1.2 * sn(.5), fx: 1, fy: -2, eo: 1.12 * blink(3.2), mc: .4, mw: 2.6, mo: .3, a1x: 60, a1y: 17, a2x: 84, a2y: 14, a3x: 65, a3y: 4 + sn(.5), fq: 1 }),
    speak: () => ({ mo: talk(), mc: 2.2, mw: 4.4, y: -1.2 * bob(1.3), a3y: 9 - 2.5 * bob(2.6), fx: 1.5 * sn(.3) }),
    done: () => { const j = jump(0, .5, 16) + jump(.5, .3, 5); return { y: -j, sy: 1 + .004 * j, eh: 1, mc: 5.6, mw: 6, mo: .45, a1x: 60, a1y: 20, a2x: 60, a2y: 12, a3x: 60 + 4 * sn(2.4) * (1 - .7 * env(.8, 1.6)), a3y: 5, fo: env(.15, .4), fs: M ? 1 - env(.2, 1) : .9, kx: 76, ky: 8 } },
    fail: () => ({ x: 3 * shake(), rot: -4, sx: 1.05, sy: .94, fx: -1.5, fy: 4, eo: .6, mc: -3, mw: 4.6, gy: 2.6, gr: -7, a1x: 63, a1y: 21, a2x: 77, a2y: 17, a3x: 85, a3y: 31, fw: 1 }),
  },
  draw: (v, p) => {
    tf(v.all, pivot(p.x, p.y, p.rot, p.sx, p.sy, 60, 108)); shade(v.sh, 60, 109, p.y)
    v.stalk.setAttribute('d', `M60 31C${R(p.a1x)} ${R(p.a1y)} ${R(p.a2x)} ${R(p.a2y)} ${R(p.a3x)} ${R(p.a3y)}`)
    tf(v.mh, `translate(${R(p.a3x)} ${R(p.a3y)}) rotate(${R(Math.atan2(p.a3y - p.a2y, p.a3x - p.a2x) * 57.2958 + 90)})`)
    tf(v.hl, `translate(${R(-p.fx * .45)} ${R(-p.fy * .45)})`); tf(v.gl, `translate(0 ${R(p.gy)}) rotate(${R(p.gr)})`)
  },
})

// ---------------------------------------------------------------- 망치연필: 머리는 망치, 자루는 연필

const MALLET_FACE: Face = { cx: 60, cy: 49, g: 12, r: 4, my: 10 }
const mallet = svgLook({
  face: MALLET_FACE,
  a: { q: [102, 14], t: [94, 20], sw: [22, 19], li: [8, 50] },
  svg: () => `<ellipse data-p="sh" cx="60" cy="113" rx="15" ry="3" fill="#000" opacity=".12"/>
  <path data-p="scr" d="M34 114q4-5 8 0t8 0 8 0 8 0 8 0 8 0" fill="none" class="m-sdeep" stroke-width="1.8" stroke-linecap="round" pathLength="1" stroke-dasharray="1"/>
  <g data-p="all"><path d="M51 70h18v27l-9 14-9-14z" fill="${WOOD}"/><rect x="51" y="70" width="18" height="26" class="m-bubble"/><rect x="57" y="70" width="6" height="26" fill="#fff" opacity=".4"/>
   <path d="M51 96l3-3 3 3 3-3 3 3 3-3 3 3z" fill="${WOOD}"/><path d="M56.6 105.5h6.8L60 111z" fill="#2a2a2f"/>
   <g data-p="head"><rect x="52" y="64" width="16" height="8" rx="2" class="m-deep"/><rect x="19" y="27" width="82" height="42" rx="15" class="m-deep"/><rect x="33" y="27" width="54" height="42" class="m-main"/>
    <rect x="36" y="31.5" width="48" height="5.5" rx="2.75" fill="#fff" opacity=".3"/>${faceSVG(MALLET_FACE)}</g></g>`,
  base: () => ({ x: 0, y: 0, rot: 2.2 * sn(.3), spin: 0, sx: 1, sy: 1 + .012 * sn(.6), hr: -2.6 * sn(.3), hy: 0, fx: 0, fy: 0, eo: blink(), eh: 0, mc: 3, mo: 0, mw: 4.6, wl: 0, ...FX0, kx: 114, ky: 78 }),
  states: {
    idle: () => ({ fx: 2 * sn(.13) }),
    listen: () => ({ rot: -6, hr: -9 + 1.5 * sn(.8), fx: -3.5, fy: -.5, eo: 1.12 * blink(4.2), mc: 2, mw: 3.4, fl: 1 }),
    think: () => ({ x: 5 * sn(.4), rot: 5 * sn(.4, .25), hr: 7, fx: 3, fy: -3.2, eo: .9 * blink(), mc: 0, mw: 2.8, ft: 1, wl: 1 }),   // 바닥에 끄적끄적
    work: () => { const w = swing(1.6); return { rot: 18 - 32 * w.r, hr: 5 - 9 * w.r, sy: 1 - .04 * w.h, fx: 3, fy: 1.5, eo: .85, mc: 1, mw: 3.4, mo: .1 + .3 * w.h, fs: M ? w.h : .85 } },
    ask: () => ({ rot: 8, hr: 9 + 2 * sn(.5), y: -2 * bob(.5), fy: -1, eo: 1.1 * blink(3.3), mc: .4, mw: 2.6, mo: .3, fq: 1 }),
    speak: () => ({ mo: talk(), mc: 2, mw: 4, hr: 4 * sn(1.3), y: -1.2 * bob(1.3) }),
    done: () => { const j = jump(0, .6, 20) + jump(.6, .3, 5); return { y: -j, rot: 0, spin: M && S < .6 ? 360 * (1 - (1 - S / .6) ** 3) : 0, eh: 1, mc: 5.2, mw: 5.6, mo: .42, fo: env(.25, .5), hr: 5 * sn(2) } },
    fail: () => ({ x: 3 * shake(), rot: -9, hr: 15, hy: 2.5, sy: .97, fx: -1, fy: 3, eo: .6, mc: -2.8, mw: 4.2, fw: 1 }),
  },
  draw: (v, p, t) => {
    tf(v.all, `translate(${R(p.x)} ${R(p.y)}) rotate(${R(p.spin)} 60 72) rotate(${R(p.rot)} 60 111) translate(60 111) scale(${R(p.sx)} ${R(p.sy)}) translate(-60 -111)`)
    tf(v.head, `translate(0 ${R(p.hy)}) rotate(${R(p.hr)} 60 68)`); shade(v.sh, 60, 113, p.y)
    op(v.scr, p.wl); v.scr.style.strokeDashoffset = String(t ? R(1 - ((t * .45) % 1)) : 0)
  },
})

// ---------------------------------------------------------------- 도장(평면): 3D 가 준비되기 전과 3D 를 못 그리는 기기에서

const STAMP_FACE: Face = { cx: 60, cy: 68, g: 12.5, r: 3.9, my: 10 }
const stampFlat = svgLook({
  face: STAMP_FACE,
  a: { q: [102, 22], t: [93, 28], sw: [21, 44], li: [8, 66] },
  svg: () => `<ellipse data-p="sh" cx="60" cy="110" rx="37" ry="5" fill="#000" opacity=".1"/>
  <g data-p="all"><path d="M55.5 27h9l2.5 17h-14z" fill="${WOOD}"/><circle cx="60" cy="20" r="10.5" class="m-deep"/>
   <rect x="21" y="92" width="78" height="14" rx="6" class="m-deep"/><path d="M24 98V66c0-17 14-24 36-24s36 7 36 24v32z" class="m-main"/>
   <ellipse cx="42" cy="53" rx="10" ry="4.5" fill="#fff" opacity=".3" transform="rotate(-18 42 53)"/>${faceSVG(STAMP_FACE)}</g>`,
  base: () => ({ x: 0, y: 0, rot: 0, sx: 1, sy: 1 + .02 * sn(.4), fx: 0, fy: 0, eo: blink(), eh: 0, mc: 3.2, mo: 0, mw: 5, ...FX0, kx: 104, ky: 100 }),
  states: {
    idle: () => ({ rot: 2 * sn(.28), fx: 3 * sn(.14) }),
    listen: () => ({ rot: -6 + 1.2 * sn(.8), fx: -3.5, fy: -1, eo: 1.15 * blink(4.2), mc: 2, mw: 3.6, fl: 1 }),
    think: () => ({ rot: 6 * sn(.45), fx: 3.5, fy: -3.5, eo: .9 * blink(), mc: .2, mw: 3, ft: 1 }),
    work: () => { const w = swing(1.5); return { y: -16 * w.r, sy: 1 + .07 * w.r - .13 * w.h, sx: 1 - .04 * w.r + .09 * w.h, fy: 2, eo: .85, mc: 1.4, mw: 3.6, mo: .1 + .2 * w.h, fs: M ? w.h : .85 } },
    ask: () => ({ rot: 8 + 1.5 * sn(.5), y: -2 * bob(.5), fy: -1, eo: 1.12 * blink(3.2), mc: .4, mw: 2.6, mo: .3, fq: 1 }),
    speak: () => ({ mo: talk(), mc: 2.2, mw: 4.4, y: -2 * bob(1.3), rot: 2 * sn(.4) }),
    done: () => { const j = jump(0, .5, 16) + jump(.5, .3, 5); return { y: -j, sy: 1 + .004 * j, eh: 1, mc: 5.6, mw: 6, mo: .45, fo: env(.2, .45) } },
    fail: () => ({ x: 3 * shake(), rot: -14, fx: -1, fy: 3, eo: .6, mc: -3, mw: 4.4, fw: 1 }),
  },
  draw: (v, p) => { tf(v.all, pivot(p.x, p.y, p.rot, p.sx, p.sy, 60, 106)); shade(v.sh, 60, 110, p.y) },
})

export const SVG_LOOKS: Record<LookKey, Def> = { blob, mallet, stamp: stampFlat }
