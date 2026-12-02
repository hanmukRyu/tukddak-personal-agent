/** 우리 캐릭터. 고른 모양(말랑이, 망치연필, 도장)을 그리고, 지금 상황(state)에 맞춰 움직인다. 색은 테마를 따른다. */
import { useEffect, useRef } from 'react'
import { Rig, SVG_LOOKS, type Def, type MascotState } from './mascotRig'
import { lookOf, themeOf, themeVars } from './theme'

export type { MascotState }

/** flat 을 주면 도장도 평면으로 그린다(모양을 고르는 작은 미리보기처럼 three.js 를 받게 하고 싶지 않은 곳). */
export function Mascot({ look, color, size = 44, state = 'idle', flat = false }: { look?: string; color?: string; size?: number; state?: MascotState; flat?: boolean }) {
  const box = useRef<HTMLSpanElement>(null)
  const rig = useRef<Rig | null>(null)
  const last = useRef(state)
  const key = lookOf(look)

  useEffect(() => {
    const el = box.current
    if (!el) return
    const theme = themeOf(color)
    let alive = true
    const use = (def: Def) => {
      rig.current?.stop()
      el.replaceChildren()
      rig.current = new Rig(def, def.mount(el, theme, size), last.current)
    }
    use(SVG_LOOKS[key])
    // 도장은 3D 로 그린다. three.js 는 도장을 고른 사람만 내려받고, 받는 동안과 WebGL 이 없는 기기에서는 평면 도장이 보인다.
    if (key === 'stamp' && !flat) import('./mascotStamp').then((m) => { const def = m.stamp3d(); if (alive && def) use(def) }).catch(() => {})
    return () => { alive = false; rig.current?.stop(); rig.current = null; el.replaceChildren() }
  }, [key, color, size, flat])

  useEffect(() => { last.current = state; rig.current?.set(state) }, [state])

  return <span ref={box} className="mascot" data-look={key} data-state={state} style={{ ...themeVars(color), width: size, height: size }} aria-hidden="true" />
}
