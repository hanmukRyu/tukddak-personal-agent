/** 사용 기록 정리: 지금의 글과, 카드로 바꾼 두 가지 안. 학교 이름과 숫자는 지어낸 값이다.
 *  카드의 칸은 backend/app/steward.py 의 analyze() 가 만드는 사실(facts)에 있는 값만 쓴다. 칸마다 어느 사실에서 오는지 적어 둔다. */
import { useState } from 'react'
import { Icon, Markdown } from '@app/ui'

type Folder = {
  label: string
  items: number                                   // usage:types 의 "문항 N개 기준"
  even?: string[]                                 // 한 유형에 몰리지 않을 때: 많이 만든 유형 다섯 개의 이름(비율은 사실에 없다)
  types?: [string, number][]                      // 몰려 있을 때: 많이 만든 유형 넷과 비율
  difficulty?: [string, number]                   // usage:style 의 난이도와 비율
  level?: [string, string, number]                // usage:style 의 지문을 바꾸는 정도(짧은 말, 긴 말, 비율)
  source?: string                                 // usage:style 의 재료
  workbook?: string[]                             // usage:workbook 의 유형 이름
}
export type Usage = {
  made: number                                    // usage:schools 의 "변형문제와 워크북을 합쳐 N개"
  kinds?: [string, number][]                      // usage:mix (워크북이나 동형모의고사를 만들었을 때만 있다)
  schools: [string, number][]                     // usage:schools (많이 쓴 폴더 셋까지)
  rhythm?: { when: string; hours?: string; total: number; on: number; day: string }      // usage:rhythm (작업이 6건 이상이고 한 요일에 몰릴 때만)
  size?: { variant: number; workbook?: number }   // usage:size (변형문제 작업이 3건 이상일 때만)
  folders: Folder[]
  layout?: string[]                               // usage:layout
}

export const FULL: Usage = {
  made: 62,
  kinds: [['변형문제', 48], ['워크북', 14], ['동형모의고사', 6]],
  schools: [['한빛고등학교 2학년', 34], ['새솔고등학교 1학년', 15], ['가람고등학교 2학년', 9]],
  rhythm: { when: '토요일 밤', hours: '22~24시', total: 41, on: 16, day: '토요일' },
  size: { variant: 20, workbook: 3 },
  folders: [
    { label: '한빛고등학교 2학년', items: 212, even: ['빈칸 추론', '어법', '글의 순서', '문장 삽입', '어휘'], difficulty: ['중', 75], level: ['그대로', '그대로 두는 편', 49],
      source: '모의고사 80% · 부교재와 등록 지문 20%', workbook: ['단어장', '한줄해석', '어법 선택'] },
    { label: '새솔고등학교 1학년', items: 96, types: [['글의 목적', 60], ['글의 주제', 14], ['빈칸 추론', 9], ['어법', 6]], difficulty: ['상', 52], level: ['많이 바꿈', '많이 바꿔 쓰는 편', 64],
      source: '모두 부교재·등록 지문' },
    { label: '가람고등학교 2학년', items: 54, even: ['어법', '어휘', '글의 순서', '빈칸 추론', '무관한 문장'], difficulty: ['중', 68], level: ['그대로', '그대로 두는 편', 87], source: '모두 모의고사' },
  ],
  layout: ['A4', '2단', '글자 크기 10', '표지 없음', '정답지 표시'],
}

/** 기록이 적은 선생님: 변형문제 2개와 워크북 2개. 문항이 10개가 안 돼 유형과 난이도가 없고, 작업이 적어 요일과 한 번에 만드는 양도 없다. */
export const SPARSE: Usage = {
  made: 4,
  kinds: [['변형문제', 2], ['워크북', 2]],
  schools: [['한빛고등학교 2학년', 4]],
  folders: [{ label: '한빛고등학교 2학년', items: 0, workbook: ['단어장', '한줄해석'] }],
  layout: ['A4', '2단', '글자 크기 10', '표지 없음'],
}

const OPENING = '선생님, 뚝딱에서 자료를 만드신 기록을 정리해 뒀어요.'
export const CLOSING = "이대로 기억해 뒀다가, 자료를 만드실 때 이 조합으로 먼저 잡을게요. 다르게 기억했으면 하는 건 '나 > 기억'에서 고치거나 지우시면 돼요."

/** 지금: 말풍선 하나에 글머리표 문장이 들어간다(모델이 사실을 엮어 쓴 글). */
export function UsageNow() {
  const text = `${OPENING}

- 주로 한빛고등학교 2학년(34개), 새솔고등학교 1학년(15개), 가람고등학교 2학년(9개) 자료를 만드셨어요.
- 변형문제 48개, 워크북 14개, 동형모의고사 6개를 만드셨어요.
- 자료는 주로 토요일 밤 22~24시에 만드셨고, 변형문제는 한 번에 보통 20문항을 만드셨어요.
- 한빛고등학교 2학년 변형문제는 여러 유형을 고르게 만드셨고, 난이도는 '중'이 75%, 지문은 그대로 두는 편이 49%였어요.
- 새솔고등학교 1학년 변형문제는 글의 목적 유형이 60%였고 지문을 많이 바꿔 쓰는 편이었어요(64%). 가람고등학교 2학년 변형문제는 여러 유형을 고르게 만드셨고 지문을 그대로 두는 편이었어요(87%).
- 출력은 A4 2단, 글자 크기 10, 표지 없음으로 쓰셨고 정답지를 표시하셨어요.`
  return (
    <div className="msg assistant">
      <div className="bubbles">
        <div className="bubble"><Markdown>{text}</Markdown></div>
        <div className="bubble"><Markdown>{CLOSING}</Markdown></div>
      </div>
    </div>
  )
}

const Meter = ({ v }: { v: number }) => <span className="u-meter" aria-hidden="true"><i style={{ width: `${v}%` }} /></span>

/** 닫혀 있을 때 한 줄로 보이는 요약. 숫자는 닫혀 있어도 보인다. */
function brief(f: Folder): string {
  const out: string[] = []
  if (f.types) out.push(`${f.types[0][0]} ${f.types[0][1]}%`)
  else if (f.even) out.push('여러 유형 고르게')
  if (f.difficulty) out.push(`난이도 ${f.difficulty[0]} ${f.difficulty[1]}%`)
  if (f.level) out.push(`지문 ${f.level[0]} ${f.level[2]}%`)
  if (!out.length && f.workbook) out.push(`워크북 ${f.workbook.join(', ')}`)
  return out.join(' · ')
}

function FolderPanel({ f, open, onToggle, only }: { f: Folder; open: boolean; onToggle: () => void; only: boolean }) {
  const lines = !!(f.even || f.types || f.difficulty || f.level)
  return (
    <div className={`u-school${open ? ' open' : ''}`}>
      <button type="button" className="u-school-head" aria-expanded={open} onClick={onToggle} disabled={only}>
        <span><b>{f.label}</b><small>{open ? (f.items ? `변형문제 문항 ${f.items}개 기준` : '워크북 기준') : brief(f)}</small></span>
        {!only && <Icon name={open ? 'down' : 'chevron'} size={18} />}
      </button>
      {open && (
        <div className="u-school-body">
          {lines && (
            <dl className="u-stats">
              {f.types && <div><dt>유형</dt><dd>{f.types[0][0]}</dd><b>{f.types[0][1]}%</b><Meter v={f.types[0][1]} /></div>}
              {f.even && <div><dt>유형</dt><dd>여러 유형을 고르게</dd></div>}
              {f.difficulty && <div><dt>난이도</dt><dd>{f.difficulty[0]}</dd><b>{f.difficulty[1]}%</b><Meter v={f.difficulty[1]} /></div>}
              {f.level && <div><dt>지문</dt><dd>{f.level[1]}</dd><b>{f.level[2]}%</b><Meter v={f.level[2]} /></div>}
            </dl>
          )}
          <ul className="u-notes">
            {f.types && <li>그다음은 {f.types.slice(1).map(([n, p]) => `${n} ${p}%`).join(' · ')}</li>}
            {f.even && <li>{f.even.join(', ')} 등</li>}
            {f.source && <li>재료는 {f.source}</li>}
            {f.workbook && <li>워크북은 {f.workbook.join(', ')} 유형</li>}
          </ul>
        </div>
      )}
    </div>
  )
}

/** 안 A: 구역마다 숫자를 크게. 기존 카드의 틀(회색 카드, 제목 줄, 흰 안쪽 칸)을 쓰고 숫자 타일과 막대를 더했다. */
export function UsageCardA({ d }: { d: Usage }) {
  const [open, setOpen] = useState(0)
  const max = Math.max(...d.schools.map(([, n]) => n))
  const thin = !d.rhythm && !d.size      // 아직 말할 수 없는 항목이 있다
  return (
    <div className="msg assistant">
      <div className="bubbles"><div className="bubble">{OPENING}</div></div>
      <div className="cards">
        <div className="card usage-card">
          <div className="card-title">
            <span className="check"><Icon name="list" size={15} /></span>
            <div><b>뚝딱 사용 기록</b><small className="muted">변형문제와 워크북 {d.made}개를 보고 정리했어요</small></div>
          </div>
          {d.kinds && (
            <section>
              <h4>만든 자료</h4>
              <div className="u-tiles">{d.kinds.map(([k, n]) => <div key={k}><b>{n}<i>개</i></b><span>{k}</span></div>)}</div>
            </section>
          )}
          <section>
            <h4>학교·학년</h4>
            <div className="u-bars">
              {d.schools.map(([name, n]) => <div key={name}><span>{name}</span><b>{n}개</b><i><i style={{ width: `${(100 * n) / max}%` }} /></i></div>)}
            </div>
          </section>
          {(d.rhythm || d.size) && (
            <section>
              <h4>언제, 얼마나</h4>
              <div className="u-tiles">
                {d.rhythm && <div className="wide"><b>{d.rhythm.when}{d.rhythm.hours && <i>{d.rhythm.hours}</i>}</b><span>주로 만드시는 때 · 작업 {d.rhythm.total}건 중 {d.rhythm.on}건이 {d.rhythm.day}</span></div>}
                {d.size && <div><b>{d.size.variant}<i>문항</i></b><span>변형문제 한 번에</span></div>}
                {d.size?.workbook && <div><b>{d.size.workbook}<i>개</i></b><span>워크북 한 번에</span></div>}
              </div>
            </section>
          )}
          <section>
            <h4>학교별로 만드시는 방식</h4>
            <div className="u-schools">
              {d.folders.map((f, i) => <FolderPanel key={f.label} f={f} open={open === i} only={d.folders.length === 1} onToggle={() => setOpen(open === i ? -1 : i)} />)}
            </div>
          </section>
          {d.layout && (
            <section>
              <h4>출력 설정</h4>
              <div className="u-chips">{d.layout.map((x) => <span key={x}>{x}</span>)}</div>
            </section>
          )}
          {thin && <p className="u-later">유형과 난이도, 주로 만드시는 요일은 자료가 조금 더 쌓이면 정리해 둘게요.</p>}
          <p className="u-foot">{CLOSING}</p>
        </div>
      </div>
    </div>
  )
}

/** 안 B: 승인 카드와 같은 줄 모양(왼쪽 항목, 오른쪽 값)으로만 짠다. 새로 만드는 모양이 없다. */
export function UsageCardB({ d }: { d: Usage }) {
  return (
    <div className="msg assistant">
      <div className="bubbles"><div className="bubble">{OPENING}</div></div>
      <div className="cards">
        <div className="card usage-card rows-only">
          <div className="card-title">
            <span className="check"><Icon name="list" size={15} /></span>
            <div><b>뚝딱 사용 기록</b><small className="muted">변형문제와 워크북 {d.made}개를 보고 정리했어요</small></div>
          </div>
          <dl className="rows">
            {d.kinds && <div><dt>만든 자료</dt><dd>{d.kinds.map(([k, n], i) => <span key={k}>{i > 0 && '\n'}{k} <b>{n}개</b></span>)}</dd></div>}
            <div><dt>학교·학년</dt><dd>{d.schools.map(([name, n], i) => <span key={name}>{i > 0 && '\n'}{name} <b>{n}개</b></span>)}</dd></div>
            {d.rhythm && <div><dt>주로 만드시는 때</dt><dd><b>{d.rhythm.when}</b>{d.rhythm.hours && ` ${d.rhythm.hours}`}</dd></div>}
            {d.size && <div><dt>한 번에</dt><dd>변형문제 <b>{d.size.variant}문항</b>{d.size.workbook && <>{'\n'}워크북 <b>{d.size.workbook}개</b></>}</dd></div>}
          </dl>
          {d.folders.map((f) => (
            <div key={f.label} className="card-detail">
              <b className="u-sub">{f.label}</b>
              <dl className="rows">
                {f.types && <div><dt>유형</dt><dd>{f.types.map(([n, p], i) => <span key={n}>{i > 0 && ' · '}{n} <b>{p}%</b></span>)}</dd></div>}
                {f.even && <div><dt>유형</dt><dd>여러 유형을 고르게{'\n'}<small>{f.even.join(', ')} 등</small></dd></div>}
                {f.difficulty && <div><dt>난이도</dt><dd>{f.difficulty[0]} <b>{f.difficulty[1]}%</b></dd></div>}
                {f.level && <div><dt>지문</dt><dd>{f.level[1]} <b>{f.level[2]}%</b></dd></div>}
                {f.source && <div><dt>재료</dt><dd>{f.source}</dd></div>}
                {f.workbook && <div><dt>워크북</dt><dd>{f.workbook.join(', ')}</dd></div>}
              </dl>
            </div>
          ))}
          {d.layout && <dl className="rows"><div><dt>출력 설정</dt><dd>{d.layout.join(', ')}</dd></div></dl>}
          <p className="u-foot">{CLOSING}</p>
        </div>
      </div>
    </div>
  )
}
