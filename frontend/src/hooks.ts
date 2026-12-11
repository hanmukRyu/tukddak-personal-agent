import { useCallback, useEffect, useState } from 'react'
import { get } from './api'

/** 주소를 일정 간격으로 다시 읽는다. [값, 지금 다시 읽기] */
/** path 가 null 이면 읽지 않는다(맥 앱의 창에서만 읽는 주소처럼, 이 화면에서는 필요 없는 것). */
export function usePoll<T>(path: string | null, ms: number, init: T): [T, () => void] {
  const [data, setData] = useState<T>(init)
  const load = useCallback(() => {
    if (path) get<T>(path).then(setData).catch(() => {})
  }, [path])
  useEffect(() => {
    if (!path) return
    load()
    const t = setInterval(load, ms)
    return () => clearInterval(t)
  }, [load, ms, path])
  return [data, load]
}
