/** 뒤에서 도는 일: 승인받아 실행 중인 일, 작업 카드(자료 만들기, 기출 분석, 조사), 뚝딱 기록 정리.
    캐릭터의 자세와 이름표 아래 꼬리표가 이 목록 하나를 본다. 채팅에서 답을 쓰는 중(점 세 개)은 여기에 들지 않는다. */
import type { Json } from './api'

/** tag: 꼬리표에 적을 말. 없으면 꼬리표 없이 캐릭터의 자세만 바뀐다(몇 초 만에 끝나는 승인, 선생님의 답을 기다리는 기출 분석). */
export type Job = { key: string; tag: string | null; at: number }

const TASK_TAG: Record<string, string> = { generation: '자료 만드는 중', exam_setup: '기출 분석 중', research: '알아보는 중' }

export function runningJobs(approvals: Json[], tasks: Json[], usageRunning: boolean): Job[] {
  const out: Job[] = []
  // 오래 걸린다고 적어 둔 일과 몇 초를 넘긴 일(slow)만 꼬리표에 올린다. 금방 끝나는 일은 카드의 상태 줄만 바뀐다.
  for (const a of approvals) if (a.status === 'executing' && a.running) out.push({ key: `a${a.id}`, tag: a.slow ? a.doing ?? '하는 중' : null, at: when(a.started_at) })
  for (const t of tasks) {
    if (!['queued', 'running'].includes(t.status)) continue
    const asking = t.kind === 'exam_setup' && t.input?.phase === 'consent'
    out.push({ key: `t${t.id}`, tag: asking ? null : `${TASK_TAG[t.kind] ?? '하는 중'} · ${t.progress ?? 0}%`, at: when(t.created_at) })
  }
  if (usageRunning) out.push({ key: 'usage', tag: '기록 정리 중', at: Infinity })
  // 먼저 시작한 일이 앞에 온다. 꼬리표가 그 일을 적으므로, 새 일을 맡겨도 보던 글이 바뀌지 않고 뒤의 수만 는다.
  return out.sort((a, b) => a.at - b.at)
}

const when = (iso?: string) => (iso ? Date.parse(iso) || Infinity : Infinity)

/** 꼬리표 한 줄. 여러 일이 함께 돌면 먼저 시작한 것 하나를 적고 나머지는 수로 센다("자료함에 넣는 중 외 1건"). */
export function jobTag(jobs: Job[]): string | null {
  const tags = jobs.map((j) => j.tag).filter((t): t is string => !!t)
  if (!tags.length) return null
  return tags.length > 1 ? `${tags[0]} 외 ${tags.length - 1}건` : tags[0]
}

/** 끝난 자료 만들기에서, 선생님이 아직 보지 않은 '한 번 확인해 주세요' 문항의 수. 맡긴 일의 '확인이 필요해요'와 탭의 숫자가 이것을 본다. */
export function heldCount(t: Json): number {
  const r = t.kind === 'generation' && !['queued', 'running'].includes(t.status) ? t.outcome?.review : null
  return r && !r.seen ? (r.held?.length ?? 0) : 0
}
