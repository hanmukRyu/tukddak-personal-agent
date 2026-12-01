import { useCallback, useEffect, useState } from 'react'
import { get } from './api'

/** 주소를 일정 간격으로 다시 읽는다. [값, 지금 다시 읽기] */
export function usePoll<T>(path: string, ms: number, init: T): [T, () => void] {
  const [data, setData] = useState<T>(init)
  const load = useCallback(() => {
    get<T>(path).then(setData).catch(() => {})
  }, [path])
  useEffect(() => {
    load()
    const t = setInterval(load, ms)
    return () => clearInterval(t)
  }, [load, ms])
  return [data, load]
}
