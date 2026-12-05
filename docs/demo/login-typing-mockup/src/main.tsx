/** 목업 페이지. 위에서부터: 한눈에 보기, 직접 보기, 세 가지를 나란히, 안 1 의 순간별 화면, 정할 것, 확인한 것과 가정한 것. */
import { useEffect, useState, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import '@app/App.css'
import '../../usage-card-mockup/src/mock.css'
import './mock.css'
import { DONE, LINES, LoginPhone, at, useSeen, useTyped, type Mode, type Shown } from './login'

type TagKind = 'now' | 'new' | 'rec'
const TAGS: Record<TagKind, [string, string]> = { now: ['', '지금 있는 것'], new: ['new', '새로 그린 것'], rec: ['rec', '추천'] }
const Tag = ({ k }: { k: TagKind }) => <span className={`tag ${TAGS[k][0]}`}>{TAGS[k][1]}</span>

const sec = (ms: number) => `${(ms / 1000).toFixed(1)}초`
const TOTAL = at(DONE)      // 기다리는 시간만 더한 값. 브라우저에서 재면 타이머가 조금씩 늦어 0.2초쯤 더 걸린다
const ABOUT = '4초쯤'
const NAMES: Record<Mode, string> = { now: '지금', after: '안 1: 인사를 쓴 뒤에 카드', with: '안 2: 카드는 처음부터' }

function Shot({ title, tags = [], what, good, bad, narrow, children }: {
  title: string; tags?: TagKind[]; what?: ReactNode; good?: ReactNode; bad?: ReactNode; narrow?: boolean; children: ReactNode
}) {
  return (
    <figure className={`shot${narrow ? ' narrow' : ''}`}>
      <figcaption>
        <span className="head">{title}{tags.map((k) => <Tag key={k} k={k} />)}</span>
        {what && <span className="what">{what}</span>}
      </figcaption>
      {children}
      {(good || bad) && (
        <div className="notes">
          {good && <span className="good">{good}</span>}
          {bad && <span className="bad">{bad}</span>}
        </div>
      )}
    </figure>
  )
}

/** 실제로 써지는 화면 한 장. run 이 바뀌면 처음부터 다시 쓴다. 화면에 들어온 뒤에 쓰기 시작한다. */
function Live({ mode, run, onTook }: { mode: Mode; run: number; onTook?: (t: { ms: number; skipped: boolean } | null) => void }) {
  const { ref, seen } = useSeen<HTMLDivElement>()
  const { shown, took, skip } = useTyped(run, seen, mode !== 'now')
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { onTook?.(took) }, [took])
  return <LoginPhone mode={mode} shown={shown} onSkip={skip} boxRef={ref} height={780} />
}

/** 직접 보기: 안을 바꾸고, 처음부터 다시 보고, 쓰는 도중에 화면을 눌러 건너뛴다. */
function TryIt() {
  const [mode, setMode] = useState<Mode>('after')
  const [run, setRun] = useState(0)
  const [took, setTook] = useState<{ ms: number; skipped: boolean } | null>(null)
  const pick = (m: Mode) => { setMode(m); setRun((n) => n + 1); setTook(null) }
  const status = mode === 'now'
    ? '움직임 없이 한꺼번에 나옵니다. 로그인 단추는 처음부터 누를 수 있습니다.'
    : !took
      ? '쓰는 중입니다. 화면을 누르면 바로 다 보입니다.'
      : took.skipped
        ? `${sec(took.ms)}에 화면을 눌러 건너뛰었습니다. 인사와 카드가 바로 다 보입니다.`
        : mode === 'after'
          ? `인사를 다 쓰고 ${sec(took.ms)}에 로그인 카드가 올라왔습니다.`
          : `로그인 단추는 처음부터 누를 수 있었고, 인사는 ${sec(took.ms)}에 다 써졌습니다.`
  return (
    <div className="try">
      <Live key={mode} mode={mode} run={run} onTook={setTook} />
      <div className="try-controls">
        <div>
          <h4>어느 화면을 볼까요</h4>
          <div className="seg">
            {(['now', 'after', 'with'] as Mode[]).map((m) => <button key={m} type="button" aria-pressed={mode === m} onClick={() => pick(m)}>{NAMES[m]}</button>)}
          </div>
        </div>
        <div className="try-buttons">
          <button type="button" className="ghost" id="again" onClick={() => { setRun((n) => n + 1); setTook(null) }}>처음부터 다시 보기</button>
        </div>
        <div className="try-status" role="status">{status}</div>
      </div>
    </div>
  )
}

const STILLS: { shown: Shown; title: string; what: string }[] = [
  { shown: { line: 0, chars: 0, done: false }, title: '가. 화면이 열렸다', what: '뚝딱이 말을 걸려는 참이다. 점 세 개만 보인다.' },
  { shown: { line: 0, chars: 10, done: false }, title: '나. 첫 말풍선을 쓰는 중', what: '글자가 하나씩 붙고 끝에 깜빡이는 막대가 선다.' },
  { shown: { line: 1, chars: 0, done: false }, title: '다. 둘째 말풍선의 점 세 개', what: '첫 말풍선은 다 썼다. 둘째는 자기 자리에서 시작한다.' },
  { shown: { line: 1, chars: 31, done: false }, title: '라. 둘째 말풍선을 쓰는 중', what: '말풍선이 아래로 길어진다. 첫 말풍선은 움직이지 않는다.' },
  { shown: DONE, title: '마. 다 썼다', what: '로그인 카드가 살짝 올라오며 나온다. 지금 화면과 같은 자리, 같은 모양이다.' },
]

function Page() {
  const [run, setRun] = useState(0)
  return (
    <div className="page">
      <section id="top">
        <h1>로그인 화면의 인사를 채팅처럼 쓰기: 목업</h1>
        <div className="doc">
          <p>할 수 있습니다. 로그인한 뒤의 첫인사는 이미 한 글자씩 써지고 있고, 로그인 화면만 한꺼번에 나옵니다. 같은 움직임을 로그인 화면에 입혀 그려 봤습니다. 휴대폰 화면은 앱의 실제 스타일(<code>frontend/src/App.css</code>)과 실제 캐릭터로 그렸고, 쓰는 빠르기는 로그인한 뒤의 인사와 같은 값입니다. 구현하기 전에 그린 것이고, 이 목업의 안 1 을 그 뒤에 실제 앱에 넣었습니다.</p>
        </div>
        <div className="legend">
          <span><Tag k="now" /> 지금 앱에 있는 화면을 그대로 옮긴 것</span>
          <span><Tag k="new" /> 이번에 새로 그린 것</span>
          <span><Tag k="rec" /> 추천</span>
        </div>
        <div className="panel rec doc">
          <h3>한눈에</h3>
          <ul>
            <li><b>안 1 을 추천합니다.</b> 뚝딱이 인사 두 마디를 차례로 쓰고, 다 쓰면 로그인 카드가 올라옵니다. 로그인한 뒤의 첫 화면(인사를 쓴 뒤에 제안 버튼이 나온다)과 같은 흐름입니다.</li>
            <li><b>로그인 단추는 {ABOUT} 뒤에 나옵니다.</b> 기다리기 싫으면 화면 아무 데나 누르면 바로 다 보입니다.</li>
            <li><b>같은 창에서는 한 번만 씁니다.</b> 로그아웃해서 돌아오거나, 카카오 화면에 갔다가 뒤로 오거나, 비밀번호가 틀렸을 때는 다시 쓰지 않고 바로 다 보입니다.</li>
            <li>골라 주실 것은 맨 아래 <a href="#decide">정할 것</a>에 모았습니다.</li>
          </ul>
        </div>
      </section>

      <section id="try">
        <h2>1. 직접 보기</h2>
        <div className="doc">
          <p>처음에는 추천하는 안 1 이 골라져 있습니다. 단추로 화면을 바꾸면 처음부터 다시 씁니다. 쓰는 도중에 휴대폰 화면을 누르면 건너뜁니다.</p>
        </div>
        <div className="panel"><TryIt /></div>
      </section>

      <section id="compare">
        <h2>2. 세 가지를 나란히</h2>
        <div className="doc">
          <p>세 화면이 같은 때에 시작합니다. 다 쓴 뒤의 모양은 셋이 똑같습니다.</p>
          <div className="try-buttons"><button type="button" className="ghost" id="again-all" onClick={() => setRun((n) => n + 1)}>셋 다 처음부터 다시 보기</button></div>
        </div>
        <div className="shots">
          <Shot title="지금" tags={['now']} what="인사 두 마디와 로그인 카드가 한꺼번에 나온다."
            good="로그인 단추를 바로 누를 수 있다."
            bad="뚝딱이 말을 거는 느낌이 없다. 로그인한 뒤에는 인사를 써 보이는데 여기서만 멈춰 있다.">
            <Live mode="now" run={run} />
          </Shot>
          <Shot title="안 1: 인사를 쓴 뒤에 카드" tags={['new', 'rec']} what={`점 세 개, 첫 말풍선, 점 세 개, 둘째 말풍선의 차례로 쓰고, 다 쓰면(${ABOUT}) 로그인 카드가 올라온다.`}
            good="대화가 순서대로 흘러간다(인사, 까닭, 로그인 카드). 로그인한 뒤의 첫 화면과 흐름이 같다. 인사를 읽는 데 드는 시간과 쓰는 시간이 비슷해서, 처음 온 선생님은 기다린다고 느끼기 어렵다."
            bad={`로그인 단추가 ${ABOUT} 늦게 나온다. 급한 사람은 화면을 눌러야 한다(누르면 된다는 것을 따로 알리지는 않는다).`}>
            <Live mode="after" run={run} />
          </Shot>
          <Shot title="안 2: 카드는 처음부터" tags={['new']} what="로그인 카드는 열자마자 있고, 그 위에서 인사만 써진다."
            good="로그인 단추를 바로 누를 수 있다. 기다리게 하는 것이 없다."
            bad="카드가 먼저 보여서 눈이 카드로 간다. 위에서 인사가 써지는 것을 못 보고 지나치기 쉽다. 뚝딱이 말을 꺼내기도 전에 로그인 카드부터 내민 순서가 된다.">
            <Live mode="with" run={run} />
          </Shot>
        </div>
      </section>

      <section id="steps">
        <h2>3. 안 1 의 순간별 화면</h2>
        <div className="doc">
          <p>움직임을 멈춰서 그린 것입니다. 말풍선과 카드의 자리는 처음부터 잡아 둡니다. 그래서 말풍선이 길어지거나 카드가 나올 때 위의 것이 밀려 올라가지 않습니다.</p>
        </div>
        <div className="shots">
          {STILLS.map((s) => (
            <Shot key={s.title} narrow title={s.title} tags={['new']} what={<><b className="when">{sec(at(s.shown))}</b> · {s.what}</>}>
              <LoginPhone mode="after" shown={s.shown} frozen width={320} height={750} />
            </Shot>
          ))}
        </div>
      </section>

      <section id="decide">
        <h2>4. 정할 것</h2>
        <div className="panel table-wrap">
          <table>
            <thead><tr><th>정할 것</th><th>추천</th><th>다른 길</th></tr></thead>
            <tbody>
              <tr><td>로그인 카드가 나오는 때</td><td>안 1. 인사를 다 쓴 뒤에 올라온다({ABOUT}).</td><td>안 2. 처음부터 있고 인사만 쓴다.</td></tr>
              <tr><td>쓰는 도중에 화면을 누르면</td><td>바로 다 보인다(인사와 카드).</td><td>끝까지 쓴다. 급한 사람도 {ABOUT}을 기다린다.</td></tr>
              <tr><td>다시 볼 때</td><td>같은 창에서는 한 번만 쓴다. 로그아웃해서 돌아오거나, 카카오 화면에서 뒤로 오거나, 비밀번호가 틀렸을 때는 바로 다 보인다. 창을 닫았다가 다시 열면 다시 쓴다.</td><td>열 때마다 쓴다. 또는 이 브라우저에서 로그인한 적이 있으면 다시는 쓰지 않는다.</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section id="notes">
        <h2>5. 확인한 것과 가정한 것</h2>
        <div className="doc">
          <ul>
            <li><b>빠르기.</b> 로그인한 뒤의 첫인사를 쓰는 <code>useTypedLines</code>와 같은 값입니다(목업을 그릴 때는 <code>Chat.tsx</code>에 있었고, 실제 앱에 넣으면서 <code>typed.ts</code>로 옮겼습니다). 말풍선마다 점 세 개 0.52초, 글자 하나 0.03초, 쉼표와 마침표 뒤 0.17초. 두 마디({LINES.map((l) => [...l].length).join('자, ')}자)를 다 쓰는 데 기다리는 시간만 더하면 {sec(TOTAL)}이고, 브라우저에서 재면 3.9초였습니다. 위의 순간별 화면에 적은 때는 더한 값입니다.</li>
            <li><b>자리.</b> 지금 로그인 화면은 내용을 아래에 붙여 그립니다. 그대로 한 글자씩 쓰면 카드가 나오는 순간 말풍선이 카드 높이만큼 위로 튑니다. 목업은 다 쓴 모양의 자리를 먼저 잡아 두고 그 안에서 씁니다.</li>
            <li><b>낮은 화면.</b> 지금 로그인 화면은 높이가 674px(폭 360px 에서는 692px)보다 낮으면 첫 말풍선이 위로 넘쳐 잘리고, 밀어 올려도 닿지 않습니다. 목업에서 실제 스타일로 잰 값이고 실제 휴대폰에서 보지는 않았습니다. 주소창이 보이는 휴대폰 브라우저는 이보다 낮을 수 있습니다. 인사를 써 보이면 맨 먼저 쓰는 말이 안 보이게 되므로, 구현할 때 이것부터 고쳐야 합니다.</li>
            <li><b>움직임을 줄인 화면.</b> 기기에서 움직임 줄이기를 켠 사람에게는 지금처럼 한꺼번에 보입니다(로그인한 뒤의 인사와 같다).</li>
            <li><b>글은 바꾸지 않았습니다.</b> 인사 두 마디와 카드의 글은 지금 그대로입니다. 캐릭터도 지금처럼 가만히 있습니다(로그인한 뒤의 인사를 쓸 때도 그렇다).</li>
            <li><b>구현하면서</b> 인사를 쓰는 부분을 채팅 화면에서 꺼내 로그인 화면과 함께 쓰게 했습니다. 서버는 바뀌지 않았습니다. 낮은 화면에서 잘리는 것도 함께 고쳤습니다.</li>
          </ul>
        </div>
      </section>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(<Page />)
