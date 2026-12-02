/** 도장 캐릭터의 3D. three.js 는 여기서만 쓰고, 도장을 고른 사람에게만 따로 내려받게 한다(Mascot.tsx 가 필요할 때 불러온다).
 *  WebGL 캔버스 하나에 그린 뒤 화면에 놓인 캐릭터마다 그 그림을 옮겨 그린다. 그래서 헤더와 첫 화면에 함께 보여도 WebGL 은 하나만 쓴다. */
import {
  CanvasTexture, CircleGeometry, CylinderGeometry, DirectionalLight, DoubleSide, Group, HemisphereLight, LatheGeometry, Mesh,
  MeshBasicMaterial, MeshStandardMaterial, PerspectiveCamera, PlaneGeometry, RingGeometry, SRGBColorSpace, Scene, SphereGeometry,
  SplineCurve, Sprite, SpriteMaterial, TorusGeometry, Vector2, WebGLRenderer,
  type BufferGeometry, type Material, type Object3D,
} from 'three'
import { FX0, TAU, blink, bob, clamp, env, jump, motion, shake, since, sn, swing, talk, type Def, type Pose } from './mascotRig'
import type { Theme } from './theme'

const PX = 320        // 그리는 크기. 화면에는 줄여서 옮긴다
const { abs, sin, cos } = Math
const FONT = "'Pretendard', -apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', 'Noto Sans KR', 'Malgun Gothic', sans-serif"

function build(): Def | null {
  let rd: WebGLRenderer
  try { rd = new WebGLRenderer({ alpha: true, antialias: true }) } catch { return null }      // WebGL 을 못 쓰는 기기
  rd.setPixelRatio(1); rd.setSize(PX, PX, false); rd.setClearColor(0, 0)
  // 휴대폰이 WebGL 을 거둬 가면(앱을 오래 내려 뒀을 때) 돌아올 때까지 마지막 그림을 그대로 둔다. 되살리는 일은 three.js 가 한다.
  let lost = false
  rd.domElement.addEventListener('webglcontextlost', () => { lost = true })
  rd.domElement.addEventListener('webglcontextrestored', () => { lost = false; painted = null })
  const scene = new Scene()
  const cam = new PerspectiveCamera(20, 1, .1, 40)
  cam.position.set(0, 3.3, 6.9); cam.lookAt(0, .84, 0)
  scene.add(new HemisphereLight(0xffffff, 0xaab0c8, 2.5))
  const sun = new DirectionalLight(0xffffff, 1.0); sun.position.set(-3, 6, 5); scene.add(sun)

  let painted: Theme | null = null      // 지금 칠해 둔 테마
  const clay = (c: string, rough = .66) => new MeshStandardMaterial({ color: c, roughness: rough, metalness: 0, side: DoubleSide })
  const flat = (o: ConstructorParameters<typeof MeshBasicMaterial>[0]) => new MeshBasicMaterial({ transparent: true, depthWrite: false, ...o })
  const mMain = clay('#46cf6f'), mDeep = clay('#249a4b'), mWood = clay('#f3d6a2'), mInk = clay('#1d1d1f', .3)
  const mWhite = new MeshBasicMaterial({ color: '#ffffff' })
  const mesh = (g: BufferGeometry, m: Material, par: Object3D, x = 0, y = 0, z = 0) => { const o = new Mesh(g, m); o.position.set(x, y, z); par.add(o); return o }

  const root = new Group(), tilt = new Group(), fxg = new Group()
  scene.add(root); root.add(tilt); scene.add(fxg)
  // 몸: 고무판, 도장 몸통, 나무 손잡이, 꼭지
  mesh(new CylinderGeometry(.76, .76, .13, 48), mDeep, tilt, 0, .065, 0)
  const prof = new SplineCurve([[0, .13], [.6, .13], [.75, .17], [.8, .32], [.81, .62], [.78, .9], [.66, 1.08], [.42, 1.17], [.2, 1.2], [0, 1.2]].map(([x, y]) => new Vector2(x, y))).getPoints(60)
  mesh(new LatheGeometry(prof, 56), mMain, tilt)
  mesh(new CylinderGeometry(.13, .17, .4, 24), mWood, tilt, 0, 1.36, 0)
  mesh(new SphereGeometry(.27, 32, 24), mDeep, tilt, 0, 1.68, 0)
  // 얼굴: 몸통 앞면에 붙인다
  const BR = .815
  const onBody = <T extends Object3D>(o: T, yaw: number, y: number, r = BR) => { o.position.set(sin(yaw) * r, y, cos(yaw) * r); o.rotation.y = yaw; return o }
  const ball = new SphereGeometry(1, 20, 16)
  const eyes = [-1, 1].map((s) => {
    const g = onBody(new Group(), s * .31, .8); tilt.add(g)
    const e = mesh(ball, mInk, g); e.scale.set(.09, .11, .045)
    const h = mesh(ball, mWhite, g, .032, .045, .04); h.scale.setScalar(.03)
    const arc = mesh(new TorusGeometry(.09, .026, 8, 20, Math.PI), mInk, g, 0, -.03, .02)
    return { e, h, arc }
  })
  const mg = onBody(new Group(), 0, .56); tilt.add(mg)
  const smile = mesh(new TorusGeometry(.105, .025, 8, 20, Math.PI), mInk, mg, 0, 0, .01); smile.rotation.z = Math.PI
  const mopen = mesh(new CircleGeometry(1, 24, Math.PI, Math.PI), new MeshBasicMaterial({ color: '#1d1d1f', side: DoubleSide }), mg, 0, .01, .014)
  const mCheek = flat({ color: '#ffffff', opacity: .36 });
  [-1, 1].forEach((s) => { const c = onBody(mesh(new CircleGeometry(.1, 20), mCheek, tilt), s * .56, .64, BR + .012); c.scale.set(1.25, .78, 1) })

  // 소품 그림: 캔버스에 그려 붙인다. 테마 색이 바뀌면 다시 그린다.
  type Paint = (g: CanvasRenderingContext2D, n: number, th: Theme) => void
  const texs: { t: CanvasTexture; c: HTMLCanvasElement; paint: Paint }[] = []
  const tex = (paint: Paint, n = 256) => {
    const c = document.createElement('canvas'); c.width = c.height = n
    const t = new CanvasTexture(c); t.colorSpace = SRGBColorSpace
    texs.push({ t, c, paint }); return t
  }
  const sprite = (t: CanvasTexture, x: number, y: number) => { const o = new Sprite(new SpriteMaterial({ map: t, transparent: true, depthTest: false })); o.position.set(x, y, .2); fxg.add(o); return o }
  const sq = sprite(tex((g, n, th) => {
    g.fillStyle = '#fff'; g.beginPath(); g.arc(n / 2, n / 2, n * .42, 0, TAU); g.fill(); g.lineWidth = n * .07; g.strokeStyle = th.deep; g.stroke()
    g.fillStyle = '#1d1d1f'; g.font = `bold ${n * .56}px sans-serif`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('?', n / 2, n * .53)
  }), .96, 1.86)
  const so = sprite(tex((g, n, th) => {
    g.fillStyle = th.deep; g.beginPath(); g.arc(n / 2, n / 2, n * .44, 0, TAU); g.fill()
    g.strokeStyle = '#fff'; g.lineWidth = n * .1; g.lineCap = g.lineJoin = 'round'; g.beginPath(); g.moveTo(n * .3, n * .52); g.lineTo(n * .44, n * .66); g.lineTo(n * .7, n * .36); g.stroke()
  }), .96, 1.86)
  const sl = sprite(tex((g, n, th) => {
    g.strokeStyle = th.deep; g.lineWidth = n * .075; g.lineCap = 'round';
    [.28, .52, .76].forEach((r) => { g.beginPath(); g.arc(n * .98, n / 2, n * r, Math.PI * .82, Math.PI * 1.18); g.stroke() })
  }), -1.02, 1.02)
  const dots = new Group(); fxg.add(dots); dots.position.set(.72, 1.62, .2);
  [[0, 0, .05], [.2, .2, .07], [.45, .43, .095]].forEach(([x, y, r]) => mesh(new SphereGeometry(r, 16, 12), mDeep, dots, x, y, 0))
  const sweat = mesh(ball, clay('#6cbcff', .3), fxg, -.52, 1.4, .62)
  const mRip = flat({ color: '#249a4b', opacity: 0 })
  const ripple = mesh(new RingGeometry(.78, .88, 56), mRip, scene, 0, .012, 0); ripple.rotation.x = -Math.PI / 2; ripple.renderOrder = 3
  const sparks = new Group(); fxg.add(sparks)
  for (let i = 0; i < 6; i++) mesh(ball, new MeshBasicMaterial({ color: '#ffd84a' }), sparks)
  // 일이 끝나면 바닥에 남는 '참 잘했어요' 도장 자국
  const mMark = flat({ opacity: 0, map: tex((g, n, th) => {
    g.strokeStyle = g.fillStyle = th.deep; g.globalAlpha = .92
    g.lineWidth = n * .04; g.beginPath(); g.arc(n / 2, n / 2, n * .45, 0, TAU); g.stroke(); g.lineWidth = n * .012; g.beginPath(); g.arc(n / 2, n / 2, n * .39, 0, TAU); g.stroke()
    for (let i = 0; i < 5; i++) { const a = -Math.PI / 2 + i * TAU / 5; g.beginPath(); g.arc(n / 2 + cos(a) * n * .1, n * .37 + sin(a) * n * .1, n * .075, 0, TAU); g.fill() }
    g.globalCompositeOperation = 'destination-out'; g.globalAlpha = 1; g.beginPath(); g.arc(n / 2, n * .37, n * .04, 0, TAU); g.fill()
    g.globalCompositeOperation = 'source-over'; g.globalAlpha = .92
    g.font = `700 ${n * .115}px ${FONT}`; g.textAlign = 'center'; g.fillText('참 잘했어요', n / 2, n * .73)
  }, 512) })
  const mark = mesh(new PlaneGeometry(1, 1), mMark, scene, .76, .012, .3); mark.rotation.x = -Math.PI / 2; mark.renderOrder = 2
  const shadow = mesh(new PlaneGeometry(2.1, 2.1), flat({ map: tex((g, n) => {
    const r = g.createRadialGradient(n / 2, n / 2, n * .14, n / 2, n / 2, n * .48); r.addColorStop(0, 'rgba(0,0,0,.3)'); r.addColorStop(1, 'rgba(0,0,0,0)')
    g.fillStyle = r; g.fillRect(0, 0, n, n)
  }, 128) }), scene, 0, .006, 0)
  shadow.rotation.x = -Math.PI / 2; shadow.renderOrder = 1

  const paint = (th: Theme) => {
    if (painted === th) return
    painted = th
    mMain.color.set(th.main); mDeep.color.set(th.deep); mRip.color.set(th.deep)
    texs.forEach((x) => { const g = x.c.getContext('2d'); if (!g) return; g.save(); g.clearRect(0, 0, x.c.width, x.c.width); x.paint(g, x.c.width, th); g.restore(); x.t.needsUpdate = true })
  }
  const spr = (o: Sprite, k: number, s: number, rot: number) => {
    o.visible = k > .03; o.material.opacity = clamp(k * 1.4); o.material.rotation = rot
    o.scale.setScalar(s * (.3 + .7 * k + .18 * sin(clamp(k) * Math.PI)))
  }
  const render = (p: Pose, t: number) => {
    root.position.set(p.x, p.y + .76 * (abs(sin(p.rz)) + abs(sin(p.rx))), 0); tilt.rotation.set(p.rx, p.ry, p.rz)      // 기울면 바닥에 닿은 모서리로 선다
    const k = 1 / Math.sqrt(p.sy); tilt.scale.set(k, p.sy, k); fxg.position.x = p.x
    const open = p.eo * (1 - p.eh)
    eyes.forEach((o) => { o.e.scale.y = .11 * Math.max(.07, open); o.h.visible = open > .5; o.arc.visible = p.eh > .04; o.arc.scale.setScalar(Math.max(.04, p.eh)) })
    let c = p.mc / 3.2; if (abs(c) < .06) c = .06
    smile.scale.set(p.mw / 5, c, 1); smile.visible = p.mo < .16
    mopen.visible = p.mo > .06; mopen.scale.set(.03 + .1 * p.mw / 5, .03 + .2 * p.mo, 1)
    spr(sq, p.fq, .6, sin(t * 2.2) * .12); spr(so, p.fo, .6, 0); spr(sl, p.fl, .72, 0)
    dots.visible = p.ft > .03; dots.scale.setScalar(Math.max(.01, p.ft)); dots.children.forEach((d, i) => d.scale.setScalar(.75 + .35 * sin(t * 4 - i * 1.1)))
    const d = (t * .8) % 1
    sweat.visible = p.fw > .03; sweat.position.y = 1.4 - d * .3; sweat.scale.set(.07, .1, .07).multiplyScalar(Math.max(.01, p.fw * (1 - d * .3)))
    mRip.opacity = p.ro * .55; ripple.scale.setScalar(1 + .9 * p.rp); ripple.position.x = p.x
    sparks.visible = p.fs > .03
    sparks.children.forEach((s, i) => { const a = i / 6 * TAU + .4, r = .86 + .55 * (1 - p.fs); s.position.set(cos(a) * r, .1 + .45 * (1 - p.fs) * (i % 2 ? 1 : .55), sin(a) * r); s.scale.setScalar(Math.max(.001, .075 * p.fs)) })
    mMark.opacity = p.fm; mark.scale.setScalar(p.ms)
    shadow.position.x = p.x; shadow.scale.setScalar(Math.max(.45, 1 - p.y * .4))
    rd.render(scene, cam)
  }

  return {
    mount: (el, theme, px) => {
      const c = document.createElement('canvas'); const n = Math.round(px * Math.min(3, Math.max(2, window.devicePixelRatio || 1)))
      c.width = c.height = n; el.appendChild(c)
      const g = c.getContext('2d')
      if (g) g.imageSmoothingQuality = 'high'
      return (p, t) => { if (!g || lost) return; paint(theme); render(p, t); g.clearRect(0, 0, n, n); g.drawImage(rd.domElement, 0, 0, n, n) }
    },
    // rx·ry·rz 는 몸 전체의 기울기와 돌림(라디안), rp·ro 는 찍을 때 바닥에 퍼지는 물결, fm·ms 는 도장 자국.
    base: () => ({ x: 0, y: 0, rx: -.04, ry: .12 * sn(.1), rz: 0, sy: 1 + .022 * sn(.4), eo: blink(), eh: 0, mc: 3.2, mo: 0, mw: 5, ...FX0, rp: 0, ro: 0, fm: 0, ms: .6 }),
    states: {
      idle: () => ({ ry: .32 * sn(.14), rz: .035 * sn(.28) }),
      listen: () => ({ ry: -.5, rx: .04, rz: .09 + .02 * sn(.8), eo: 1.15 * blink(4.2), mc: 2, mw: 3.6, fl: 1 }),
      think: () => ({ rz: .08 * sn(.45), ry: .5, rx: -.14, eo: .9 * blink(), mc: .2, mw: 3, ft: 1 }),
      work: () => { const w = swing(1.5), M = motion(); return { y: .5 * w.r, sy: 1 + .09 * w.r - .15 * w.h, rz: .05 * sn(.75), rx: .08, eo: .85, mc: 1.4, mw: 3.6, mo: .1 + .2 * w.h, fs: M ? w.h : .85, rp: 1 - (1 - w.q) ** 2, ro: M ? 1 - w.q : .6 } },
      ask: () => ({ rz: .12 + .025 * sn(.5), ry: .22, rx: -.08, y: .05 * bob(.5), eo: 1.12 * blink(3.2), mc: .4, mw: 2.6, mo: .3, fq: 1 }),
      speak: () => ({ mo: talk(), mc: 2.2, mw: 4.4, y: .05 * bob(1.3), ry: .2 * sn(.4), rx: -.04 + .04 * sn(1.3) }),
      done: () => {      // 한 바퀴 돌며 비켜서면 바닥에 도장 자국이 남아 있다
        const j = jump(0, .55, .45) + jump(.55, .3, .14), S = since()
        return { x: -.36 * env(0, .5), y: j, sy: 1 + .1 * Math.min(1, j * 2), ry: (motion() && S < .55 ? TAU * (1 - (1 - S / .55) ** 3) : 0) + .25, rx: -.08, eh: 1, mc: 5.6, mw: 6, mo: .45,
          fm: env(.4, .6), ms: .6 + .4 * env(.4, .62) + .12 * jump(.45, .35, 1), fo: env(.65, .9) }
      },
      fail: () => ({ x: .1 + .05 * shake(), rz: -.4 + .03 * sn(.35), rx: .1, eo: .6, mc: -3, mw: 4.4, fw: 1 }),
    },
  }
}

let made: Def | null | undefined
/** 3D 도장. 처음 부를 때 한 번 만들고, WebGL 을 못 쓰면 null 을 준다(그때는 평면 도장을 그대로 쓴다). */
export function stamp3d(): Def | null {
  if (made === undefined) made = build()
  return made
}
