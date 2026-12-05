/** 목업 페이지. 위에서부터: 한눈에, 같은 선생님의 지금과 바꾼 뒤, 선생님의 상태가 다를 때, 버튼의 글이 오는 곳, 놓는 차례, 정할 것, 확인한 것과 가정한 것. */
import type { ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import '@app/App.css'
import '../../usage-card-mockup/src/mock.css'
import './mock.css'
import { ASK, ASK_LEAD, NEWCOMER, NewcomerPhone, NOW, NO_RANGE, RecordPhone, SOON, SOON_LEAD, SPARSE_BUTTONS, Why, facts } from './screen'

type TagKind = 'now' | 'new' | 'rec'
const TAGS: Record<TagKind, [string, string]> = { now: ['', '지금 있는 것'], new: ['new', '새로 그린 것'], rec: ['rec', '추천'] }
const Tag = ({ k }: { k: TagKind }) => <span className={`tag ${TAGS[k][0]}`}>{TAGS[k][1]}</span>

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

const { SCHOOL, N } = facts

function Page() {
  return (
    <div className="page">
      <section id="top">
        <h1>첫 화면의 제안 버튼을 선생님 기록에서 고르기: 목업</h1>
        <div className="doc">
          <p>뚝딱에서 자료를 많이 만들어 온 선생님이 비서를 처음 열었을 때의 화면입니다. 지금은 이 선생님에게 "변형문제 5문항"과 "TED 강연 찾기"가 뜹니다. 둘 다 그 선생님을 보고 고른 것이 아니라 처음 온 선생님에게 놓는 정해 둔 글입니다. 서버가 이미 알고 있는 값만 써서 버튼을 다시 그려 봤습니다. 휴대폰 화면은 앱의 실제 스타일로 그렸고, 학교 이름과 숫자는 지어낸 값입니다. 오늘은 2026년 12월 5일로 그렸습니다.</p>
          <p className="sub">구현하기 전에 그린 것이고, 이 목업의 추천을 그 뒤에 실제 앱에 넣었습니다. 구현하면서 두 가지가 달라졌습니다. 범위를 가리키는 말은 맞춤 제안이 이미 쓰던 모양을 따라 "한빛고등학교 2학년 시험 범위로"가 됐고(한 학교에 범위가 여럿일 때만 시험 이름이 붙습니다), 워크북 버튼의 꼬리표는 넣지 않았습니다.</p>
        </div>
        <div className="legend">
          <span><Tag k="now" /> 지금 앱에 있는 것</span>
          <span><Tag k="new" /> 이번에 새로 그린 것</span>
          <span><Tag k="rec" /> 추천</span>
        </div>
        <div className="panel rec doc">
          <h3>한눈에</h3>
          <ul>
            <li><b>왜 이렇게 나오나.</b> 지금은 "비서에게 한마디도 안 했다"는 것만 보고 처음 온 선생님으로 대합니다. 뚝딱을 얼마나 써 왔는지는 보지 않습니다. 그래서 시험일을 여쭙는 권유는 이미 만들어져 있는데도 막혀 있고, 남은 자리에 TED 가 들어갑니다.</li>
            <li><b>바꾸면.</b> 뚝딱 사용 기록이 있는 선생님에게는 첫 화면부터 시험일을 여쭙고, 자료 버튼의 문항 수를 그 선생님이 한 번에 보통 만드는 수로 씁니다. TED 는 싣지 않습니다.</li>
            <li><b>정말 처음 온 선생님의 화면은 그대로 둡니다.</b> 그 화면에는 지금도 TED 가 안 나옵니다. 첫 자료 두 개와 학교 세팅으로 세 자리가 다 차기 때문입니다. TED 는 오히려 써 온 선생님에게 나오고 있었습니다.</li>
            <li>골라 주실 것은 아래 <a href="#decide">정할 것</a>에 모았습니다.</li>
          </ul>
        </div>
      </section>

      <section id="pair">
        <h2>1. 같은 선생님, 지금과 바꾼 뒤</h2>
        <div className="doc">
          <p>자료 62개를 만들어 온 선생님입니다. 변형문제를 한 번에 보통 {N}문항 만들고, 등록해 둔 지문이 있고, 저장해 둔 시험 범위는 없습니다. 보내 주신 화면의 선생님도 같은 경우로 보입니다(범위를 하나 저장해 뒀다면 다른 글이 나옵니다).</p>
          <div className="why-key">
            <span><i style={{ background: '#a2500c' }} />바꾸면 사라지는 글</span>
            <span><i style={{ background: '#1c7f45' }} />지금도 있는 글(나오는 때만 바뀐다)</span>
            <span><i style={{ background: '#2a5fb0' }} />새로 쓰는 글</span>
          </div>
        </div>
        <div className="pair">
          <Shot title="지금" tags={['now']} what="사용 기록 카드 아래에 버튼 두 개. 선생님이 누구든 같은 글이다."
            bad={`바로 위 카드에 "변형문제 한 번에 ${N}문항"이라고 적어 놓고 5문항을 권한다. 12월인데 기말고사는 묻지 않는다.`}>
            <RecordPhone items={NOW} />
            <Why items={NOW} />
          </Shot>
          <Shot title="바꾸면" tags={['new', 'rec']} what="뚝딱이 시험일을 먼저 여쭙고, 버튼은 그 선생님의 학교와 늘 만드시던 양으로 쓴다."
            good="위의 카드와 아래의 버튼이 같은 이야기를 한다. 누르면 바로 진행되는 글이라는 조건은 그대로 지킨다."
            bad={`${N}문항은 5문항보다 크레딧이 많이 든다. 다만 버튼을 눌러도 바로 만들지 않고, 크레딧이 적힌 승인 카드에서 '만들기'를 눌러야 한다(지금과 같다). 세 자리 가운데 하나가 빈다.`}>
            <RecordPhone lead={ASK_LEAD} items={NO_RANGE} />
            <Why items={NO_RANGE} />
          </Shot>
        </div>
      </section>

      <section id="states">
        <h2>2. 선생님의 상태가 다르면</h2>
        <div className="doc">
          <p>같은 규칙으로 고르면 상태마다 이렇게 달라집니다. 값이 없는 조각은 지금 규칙으로 돌아갑니다.</p>
        </div>
        <div className="shots">
          <Shot narrow title="가. 시험 범위를 저장해 둔 선생님" tags={['new']} what="자료 버튼이 저장해 둔 범위를 가리킨다. 워크북도 같은 범위로 권한다.">
            <RecordPhone width={320} height={770} lead={ASK_LEAD} items={ASK} />
            <Why items={ASK.slice(1)} />
          </Shot>
          <Shot narrow title="나. 시험일을 적은 뒤" tags={['new']} what="시험 열흘 전. 남은 날을 앞세우고, 그다음 학교의 시험일을 여쭌다.">
            <RecordPhone width={320} height={770} lead={SOON_LEAD} items={SOON} />
            <Why items={[SOON[0], SOON[2]]} />
          </Shot>
          <Shot narrow title="다. 기록이 적은 선생님" tags={['new']} what="변형문제 2개, 워크북 2개. 한 번에 만드는 수를 아직 모른다.">
            <RecordPhone width={320} height={770} sparse lead={ASK_LEAD} items={SPARSE_BUTTONS} />
            <Why items={SPARSE_BUTTONS.slice(1)} />
          </Shot>
          <Shot narrow title="라. 정말 처음 온 선생님" tags={['now']} what="뚝딱에 폴더도 만든 자료도 없다. 지금 화면 그대로 둔다.">
            <NewcomerPhone width={320} height={770} />
            <Why items={NEWCOMER.slice(0, 1)} extra={<li className="now"><b>TED 는 여기에 없다</b><span>세 자리가 다 찼다. TED 는 자리가 남을 때만 들어간다.</span></li>} />
          </Shot>
        </div>
      </section>

      <section id="from">
        <h2>3. 버튼의 글은 어디서 오나</h2>
        <div className="doc">
          <p>새로 읽어야 하는 값은 없습니다. 모두 서버가 첫 화면을 고를 때 이미 읽고 있는 값입니다.</p>
        </div>
        <div className="panel table-wrap">
          <table>
            <thead><tr><th>글의 조각</th><th>어디서 오나</th><th>값이 없으면</th></tr></thead>
            <tbody>
              <tr><td>학교·학년</td><td>가장 최근에 쓴 뚝딱 폴더(<code>generation.folders</code>). 예: {SCHOOL}</td><td>폴더가 없으면 처음 온 선생님의 화면 그대로.</td></tr>
              <tr><td>시험 이름</td><td>지금 시험철(<code>generation.SEASON_LABEL</code>). 12월이면 2학기 기말고사.</td><td>방학이거나 시험이 지났으면 시험일을 여쭙지 않는다(지금 규칙).</td></tr>
              <tr><td>범위</td><td>그 폴더에 저장해 둔 시험 범위(<code>generation.saved_ranges</code>).</td><td>등록해 둔 지문, 그것도 없으면 가장 최근 모의고사(지금 규칙).</td></tr>
              <tr><td>문항 수</td><td>변형문제를 한 번에 보통 만드는 수(사용 기록의 <code>usage:size</code>. 변형문제 작업이 3건 이상일 때만 있다).</td><td>5문항(지금 값).</td></tr>
              <tr><td>남은 날</td><td>뚝딱에 적어 둔 시험일(<code>generation.exam_dates</code>의 남은 날 수).</td><td>시험일을 여쭙는 버튼이 그 자리에 선다.</td></tr>
              <tr><td>유형·난이도</td><td>버튼에 쓰지 않는다. 자료를 만들 때 비서가 사용 기록을 보고 잡는다(사용 기록 카드의 맺음말이 약속한 것).</td><td></td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section id="order">
        <h2>4. 무엇을 먼저 놓나</h2>
        <div className="doc">
          <p>비서에게 한마디도 안 한 선생님 가운데, 뚝딱 사용 기록이 있는 선생님의 차례입니다. 많아야 세 개를 놓고, 조건에 맞는 것이 적으면 적게 놓습니다. 바꾼 뒤의 차례는 새로 만든 것이 아니라, 이미 한 번 써 본 선생님에게 지금 쓰고 있는 차례입니다.</p>
        </div>
        <div className="panel table-wrap">
          <table>
            <thead><tr><th>차례</th><th>지금</th><th>바꾸면</th></tr></thead>
            <tbody>
              <tr><td>1</td><td>자료 만들기(5문항)</td><td>방금 만들고 받지 않은 자료가 있으면 받기</td></tr>
              <tr><td>2</td><td>학교 기출로 세팅하기(폴더가 없을 때만)</td><td>시험일 여쭙기(이번 시험 날짜가 없을 때)</td></tr>
              <tr><td>3</td><td>이번 주 일정 보기(일정이 있을 때만)</td><td>아직 안 써 본 자료 종류 권하기(변형문제만 만들어 온 선생님에게 워크북)</td></tr>
              <tr><td>4</td><td>아침 브리핑 켜기(일정이 있을 때만)</td><td>늘 만드시던 양으로 자료 만들기</td></tr>
              <tr><td>5</td><td>TED 강연 찾기(자리가 남으면 늘)</td><td>이번 주 일정 보기, 아침 브리핑 켜기(일정이 있을 때만)</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section id="decide">
        <h2>5. 정할 것</h2>
        <div className="panel table-wrap">
          <table>
            <thead><tr><th>정할 것</th><th>추천</th><th>다른 길</th></tr></thead>
            <tbody>
              <tr><td>누구를 처음 온<br />선생님으로 볼까</td><td>뚝딱 사용 기록이 없는 선생님만. 사용 기록 카드를 받는 선생님은 비서에게 한마디도 안 했어도 써 본 선생님으로 대한다.</td><td>지금처럼, 비서에게 한마디도 안 한 선생님 모두.</td></tr>
              <tr><td>자료 버튼의 문항 수</td><td>그 선생님이 한 번에 보통 만드는 수. 모르면 5문항.</td><td>숫자를 빼고 "변형문제 만들어 줘"로 쓴다(비서가 수를 되묻게 된다). 또는 지금처럼 늘 5문항.</td></tr>
              <tr><td>TED 강연 찾기</td><td>뚝딱 사용 기록이 있는 선생님에게는 싣지 않는다. 처음 온 선생님에게는 지금처럼 자리가 남을 때만.</td><td>아예 없앤다. 웹에서 찾아 주는 일을 첫 화면에서 알릴 길이 없어진다.</td></tr>
              <tr><td>세 자리가 안 찰 때</td><td>비워 둔다. 지금도 "가치 있는 것이 세 개가 안 되면 적게"가 원칙이다.</td><td>정해 둔 글로 채운다(지금의 TED 가 그렇게 들어간 것이다).</td></tr>
              <tr><td>시험일을 여쭙는 말의 자리</td><td>사용 기록 카드 아래, 버튼 바로 위.</td><td>지금 구조 그대로 두면 카드 위에 써진다. 카드가 길어서 버튼과 떨어진다.</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section id="notes">
        <h2>6. 확인한 것과 가정한 것</h2>
        <div className="doc">
          <ul>
            <li><b>코드에서 확인한 것.</b> 처음 온 선생님인지는 비서와의 대화가 있는지로만 정합니다(<code>starter.facts</code>의 <code>first</code>). 그런 선생님에게는 챙길 일을 건네지 않고(학교 기출 세팅만 예외), TED 를 맨 끝 후보로 넣습니다(<code>starter._lines</code>). 5문항은 첫 자료에 정해 둔 수입니다(<code>steward.first_buttons</code>). 시험일 권유의 글과 한마디는 이미 있는 것을 그대로 썼습니다(<code>nudges.from_account</code>).</li>
            <li><b>보내 주신 화면의 계정은 열어 보지 않았습니다.</b> 그 계정이 무엇을 근거로 그 두 버튼을 받았는지는 코드로 미루어 본 것입니다. 실제 고르기 기록(<code>/api/starters/why</code>)을 보면 확인할 수 있습니다.</li>
            <li><b>가정 하나: 학교 이름이 든 글을 비서가 되묻지 않고 받는다.</b> 지금은 저장해 둔 범위가 둘 이상이면 자료 버튼을 아예 싣지 않습니다("이번 시험 범위"가 어느 것인지 몰라서). 목업은 글에 학교와 시험 이름을 넣어 하나를 가리키게 했습니다. 구현하면 실제로 눌러서 되묻지 않는지 확인해야 합니다.</li>
            <li><b>가정 둘: 등록해 둔 지문으로 {N}문항 계획이 선다.</b> 지금은 지문 네 개로 5문항을 잡습니다. {N}문항이 안 되면 그 버튼은 싣지 않습니다(지금도 계획이 서는 것만 싣는다).</li>
            <li><b>버튼 글의 길이.</b> 버튼의 글은 60자, 꼬리표는 18자까지입니다(<code>starter.TEXT_MAX</code>, <code>HINT_MAX</code>). 이 목업의 글은 모두 그 안입니다. 학교 이름이 아주 길면 넘을 수 있고, 그때 어떻게 줄일지는 정하지 않았습니다.</li>
            <li><b>맞춤 제안은 건드리지 않았습니다.</b> 대화를 나눈 뒤에는 모델이 기억과 일정에서 고른 제안이 앞에 서고, 여기서 그린 것은 그 빈자리를 채우는 글입니다.</li>
          </ul>
        </div>
      </section>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(<Page />)
