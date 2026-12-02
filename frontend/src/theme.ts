/** 캐릭터 색. 고른 색이 캐릭터, 내 말풍선, 배경 그라데이션에 함께 쓰인다. */
export type ColorKey = 'green' | 'pink' | 'blue' | 'yellow' | 'purple' | 'orange'

export type Theme = { label: string; main: string; deep: string; bubble: string; tint: string }

export const THEMES: Record<ColorKey, Theme> = {
  green: { label: '초록', main: '#46cf6f', deep: '#249a4b', bubble: '#a9eaa0', tint: '#e4f7e1' },
  pink: { label: '분홍', main: '#f4609f', deep: '#cf3379', bubble: '#f8c6dd', tint: '#fbe6f0' },
  blue: { label: '파랑', main: '#8c9ff4', deep: '#5d72d6', bubble: '#c5cef9', tint: '#e6ebfc' },
  yellow: { label: '노랑', main: '#f6cc3a', deep: '#cf9f0c', bubble: '#f9e58f', tint: '#fcf4d2' },
  purple: { label: '보라', main: '#ab82f1', deep: '#7c4fd0', bubble: '#dccdfa', tint: '#f0e9fd' },
  orange: { label: '주황', main: '#f8994a', deep: '#d56f1b', bubble: '#fbd3ae', tint: '#fdecdb' },
}

/** 로그인 전 화면에 쓰는 기본 이름. 로그인 뒤에는 설정의 이름을 쓴다(백엔드 voice.py 의 DEFAULT_NAME 과 같다). */
export const DEFAULT_NAME = '뚝딱'

/** 캐릭터 모양. 색과 따로 고른다(백엔드 agent.py 의 LOOKS 와 같다). */
export type LookKey = 'blob' | 'mallet' | 'stamp'

export const LOOKS: Record<LookKey, { label: string; hint: string }> = {
  blob: { label: '말랑이', hint: '안경 쓴 조약돌, 망치 더듬이' },
  mallet: { label: '망치연필', hint: '머리는 망치, 자루는 연필' },
  stamp: { label: '도장', hint: '참 잘했어요 도장' },
}

export const lookOf = (key?: string): LookKey => ((key as LookKey) in LOOKS ? (key as LookKey) : 'blob')

export const themeOf = (key?: string) => THEMES[(key as ColorKey) in THEMES ? (key as ColorKey) : 'green']

export function themeVars(key?: string): React.CSSProperties {
  const t = themeOf(key)
  return { '--c-main': t.main, '--c-deep': t.deep, '--c-bubble': t.bubble, '--c-tint': t.tint } as React.CSSProperties
}
