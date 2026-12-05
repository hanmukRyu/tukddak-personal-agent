/** 뚝딱 사용 기록 정리 카드. 뚝딱 담당이 선생님의 기록을 처음 정리해 알릴 때 대화에 선다.
    카드의 값은 서버가 계산해 메시지에 실어 준 것(meta.card)을 그대로 보인다. 화면은 숫자를 새로 계산하지 않는다(막대의 길이만 정한다).
    말할 만큼 기록이 쌓이지 않은 항목은 서버가 값을 주지 않고, 화면은 그 구역을 통째로 뺀다. */
import { useState } from 'react'
import { josa } from './api'
import { Icon } from './ui'

type Folder = {
  label: string
  items?: number                                  // 유형을 말할 때의 기준 문항 수
  even?: string[]                                 // 한 유형에 몰리지 않을 때: 많이 만든 유형의 이름(비율은 없다)
  types?: [string, number][]                      // 몰려 있을 때: 많이 만든 유형과 비율
  difficulty?: [string, number]
  level?: { short: string; word: string; share: number }      // 지문을 바꾸는 정도
  source?: string
  workbook?: string[]
}
export type UsageData = {
  v: number
  made: number
  kinds?: [string, number][]
  schools: [string, number][]
  rhythm?: { day: string; band: string | null; hours: string | null; total: number; on: number }
  size?: { variant: number; workbook: number | null }
  folders: Folder[]
  layout?: string[]
  later: string[]                                 // 기록이 모자라 아직 말하지 못하는 것
  closing: string
}

const num = (n: number) => n.toLocaleString('ko-KR')      // 1,000 이 넘는 수는 쉼표를 찍어 읽기 쉽게 한다(값은 그대로다)
const Meter = ({ v }: { v: number }) => <span className="u-meter" aria-hidden="true"><i style={{ width: `${v}%` }} /></span>

/** 닫혀 있을 때 한 줄로 보이는 요약. 숫자는 닫혀 있어도 보인다. */
function brief(f: Folder): string {
  const out: string[] = []
  if (f.types?.length) out.push(`${f.types[0][0]} ${f.types[0][1]}%`)
  else if (f.even) out.push('여러 유형 고르게')
  if (f.difficulty) out.push(`난이도 ${f.difficulty[0]} ${f.difficulty[1]}%`)
  if (f.level) out.push(`지문 ${f.level.short} ${f.level.share}%`)
  if (!out.length && f.workbook) out.push(`워크북 ${f.workbook.join(', ')}`)
  if (!out.length && f.source) out.push(`재료는 ${f.source}`)
  return out.join(' · ')
}

function FolderPanel({ f, open, onToggle, only }: { f: Folder; open: boolean; onToggle: () => void; only: boolean }) {
  const lines = !!(f.even || f.types?.length || f.difficulty || f.level)
  const rest = f.types?.slice(1) ?? []
  return (
    <div className={`u-school${open ? ' open' : ''}`}>
      <button type="button" className="u-school-head" aria-expanded={open} onClick={onToggle} disabled={only}>
        <span><b>{f.label}</b><small>{open ? (f.items ? `변형문제 문항 ${num(f.items)}개 기준` : lines || !f.workbook ? '변형문제 기준' : '워크북 기준') : brief(f)}</small></span>
        {!only && <Icon name={open ? 'down' : 'chevron'} size={18} />}
      </button>
      {open && (
        <div className="u-school-body">
          {lines && (
            <dl className="u-stats">
              {f.types?.length ? <div><dt>유형</dt><dd>{f.types[0][0]}</dd><b>{f.types[0][1]}%</b><Meter v={f.types[0][1]} /></div> : null}
              {f.even && <div><dt>유형</dt><dd>여러 유형을 고르게</dd></div>}
              {f.difficulty && <div><dt>난이도</dt><dd>{f.difficulty[0]}</dd><b>{f.difficulty[1]}%</b><Meter v={f.difficulty[1]} /></div>}
              {f.level && <div><dt>지문</dt><dd>{f.level.word}</dd><b>{f.level.share}%</b><Meter v={f.level.share} /></div>}
            </dl>
          )}
          <ul className="u-notes">
            {rest.length > 0 && <li>그다음은 {rest.map(([n, p]) => `${n} ${p}%`).join(' · ')}</li>}
            {f.even && <li>{f.even.join(', ')} 등</li>}
            {f.source && <li>재료는 {f.source}</li>}
            {f.workbook && <li>워크북은 {f.workbook.join(', ')} 유형</li>}
          </ul>
        </div>
      )}
    </div>
  )
}

export function UsageCard({ d }: { d: UsageData }) {
  const [open, setOpen] = useState(0)      // 가장 많이 쓰신 학교만 펼쳐 둔다
  const max = Math.max(1, ...d.schools.map(([, n]) => n))
  const later = d.later.length ? [...d.later.slice(0, -1), josa(d.later[d.later.length - 1], '은', '는')].join(', ') : ''
  return (
    <div className="card usage-card">
      <div className="card-title">
        <span className="check"><Icon name="list" size={15} /></span>
        <div><b>뚝딱 사용 기록</b><small className="muted">변형문제와 워크북 {num(d.made)}개를 보고 정리했어요</small></div>
      </div>
      {d.kinds && (
        <section>
          <h4>만든 자료</h4>
          <div className="u-tiles">{d.kinds.map(([k, n]) => <div key={k}><b>{num(n)}<i>개</i></b><span>{k}</span></div>)}</div>
        </section>
      )}
      <section>
        <h4>학교·학년</h4>
        <div className="u-bars">
          {d.schools.map(([name, n]) => <div key={name}><span>{name}</span><b>{num(n)}개</b><i><i style={{ width: `${(100 * n) / max}%` }} /></i></div>)}
        </div>
      </section>
      {(d.rhythm || d.size) && (
        <section>
          <h4>{d.rhythm && d.size ? '언제, 얼마나' : d.rhythm ? '주로 만드시는 때' : '한 번에 만드시는 양'}</h4>
          <div className="u-tiles">
            {d.rhythm && (
              <div className="wide">
                <b>{d.rhythm.day}{d.rhythm.band ? ` ${d.rhythm.band}` : ''}{d.rhythm.hours && <i>{d.rhythm.hours}</i>}</b>
                <span>주로 만드시는 때 · 작업 {num(d.rhythm.total)}건 중 {num(d.rhythm.on)}건이 {d.rhythm.day}</span>
              </div>
            )}
            {d.size && <div><b>{d.size.variant}<i>문항</i></b><span>변형문제 한 번에</span></div>}
            {d.size?.workbook ? <div><b>{d.size.workbook}<i>개</i></b><span>워크북 한 번에</span></div> : null}
          </div>
        </section>
      )}
      {d.folders.length > 0 && (
        <section>
          <h4>학교별로 만드시는 방식</h4>
          <div className="u-schools">
            {d.folders.map((f, i) => <FolderPanel key={f.label} f={f} open={open === i || d.folders.length === 1} only={d.folders.length === 1} onToggle={() => setOpen(open === i ? -1 : i)} />)}
          </div>
        </section>
      )}
      {d.layout && (
        <section>
          <h4>출력 설정</h4>
          <div className="u-chips">{d.layout.map((x) => <span key={x}>{x}</span>)}</div>
        </section>
      )}
      {later && <p className="u-later">{later} 자료가 조금 더 쌓이면 정리해 둘게요.</p>}
      <p className="u-foot">{d.closing}</p>
    </div>
  )
}
