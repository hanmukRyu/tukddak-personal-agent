/** 목업 페이지. 위에서부터: 한눈에 보기, 코드에서 확인한 것, 사용 기록 카드, 승인한 일의 진행 표시, 정할 것. */
import { type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import '@app/App.css'
import './mock.css'
import { Phone } from './phone'
import { FULL, SPARSE, UsageCardA, UsageCardB, UsageNow } from './usage'
import { ApprovalDoing, MakingCard, OtherAsk, QuickShot, RegisterShot, TryIt, UsageNote, type Opt } from './progress'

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

const NOW: Opt = { place: 'now', speech: 'none' }
const REC: Opt = { place: 'tag', speech: 'bubble' }

function Page() {
  return (
    <div className="page">
      <section id="top">
        <h1>사용 기록 정리 카드와 승인한 일의 진행 표시: 목업</h1>
        <div className="doc">
          <p>개인 비서 채팅 화면의 두 가지를 고치기 전에 그려 본 것입니다. 휴대폰 화면은 앱의 실제 스타일(<code>frontend/src/App.css</code>)과 실제 캐릭터(<code>Mascot</code>)로 그렸고, 캐릭터와 진행 표시는 실제로 움직입니다. 학교 이름과 숫자는 지어낸 값입니다. 앱 코드는 고치지 않았습니다.</p>
        </div>
        <div className="legend">
          <span><Tag k="now" /> 지금 앱에 있는 화면을 그대로 옮긴 것</span>
          <span><Tag k="new" /> 이번에 새로 그린 것</span>
          <span><Tag k="rec" /> 여러 안 가운데 추천하는 것</span>
        </div>
        <div className="panel rec doc">
          <h3>한눈에</h3>
          <ul>
            <li><b>짐작이 맞았습니다.</b> 승인한 일은 서버가 뒤에서 돌리고, 그동안 선생님은 메시지를 보낼 수 있습니다. 그래서 채팅의 점 세 개(답을 쓰는 중)를 그대로 가져오지 않고, 뒤에서 도는 일만의 표시를 따로 그렸습니다.</li>
            <li><b>기록 정리 카드는 안 A 를 추천합니다.</b> 구역마다 숫자를 크게 놓고, 학교별 칸은 가장 많이 쓰신 학교만 펼쳐 둡니다.</li>
            <li><b>진행 표시는 안 3 과 말풍선을 추천합니다.</b> 승인 카드 안에 진행 줄이 서고, 캐릭터가 일하는 자세를 하고, 이름표 아래에 꼬리표가 붙습니다. 오래 걸리는 일에는 뚝딱이 말풍선으로 한마디 합니다.</li>
            <li>아래 <a href="#try">직접 눌러 보기</a>에서 안을 바꿔 가며 눌러 볼 수 있습니다. 골라 주실 것은 맨 아래 <a href="#decide">정할 것</a>에 모았습니다.</li>
          </ul>
        </div>
        <nav className="toc">
          <a href="#checked">1. 먼저 코드에서 확인한 것</a>
          <a href="#usage">2. 사용 기록 정리 카드</a>
          <a href="#usage-sparse">3. 기록이 적은 선생님, 좁은 화면</a>
          <a href="#try">4. 승인한 일의 진행 표시: 직접 눌러 보기</a>
          <a href="#fork-place">5. 갈림길 1: 진행 표시의 자리</a>
          <a href="#fork-speech">6. 갈림길 2: 뚝딱의 말을 어디에 둘까</a>
          <a href="#states">7. 추천 안의 상태별 화면</a>
          <a href="#quick">8. 몇 초 만에 끝나는 일</a>
          <a href="#family">9. 뒤에서 도는 일 세 가지를 나란히</a>
          <a href="#decide">10. 정할 것</a>
          <a href="#notes">11. 확인한 것과 가정한 것</a>
        </nav>
      </section>

      <section id="checked">
        <h2>1. 먼저 코드에서 확인한 것</h2>
        <div className="doc">
          <p><b>승인한 일이 실행되는 동안 선생님은 메시지를 보낼 수 있습니다.</b> 승인 버튼을 누르면 서버는 그 일을 뒤에서 도는 작업으로 시작하고 곧바로 답합니다(<code>workflows.approve</code>). 화면의 입력창은 뚝딱이 답을 쓰는 동안에만 잠깁니다(<code>App.tsx</code> 의 <code>busy</code>). 승인 실행은 입력창을 잠그지 않습니다. 실행 중에 보낸 메시지에는 평소처럼 답이 옵니다.</p>
          <p>승인 카드로 실행되는 일은 걸리는 시간에 따라 세 갈래입니다.</p>
        </div>
        <div className="panel table-wrap">
          <table>
            <thead><tr><th>갈래</th><th>어떤 일</th><th>실행 중인 시간</th><th>지금 화면</th></tr></thead>
            <tbody>
              <tr><td>금방 끝나는 일</td><td>일정 바꾸기와 지우기, 초대 보내기, 기억과 캐릭터 바꾸기, 폴더 등록, 시험일 적기</td><td>몇 초</td><td>카드에 "하고 있어요…"가 잠깐 보이고 곧 "승인했어요"와 결과 줄로 바뀐다</td></tr>
              <tr><td>승인한 일이 오래 걸리는 일</td><td>자료함에 넣기(카드가 "1분쯤 걸려요"라고 안내한다), 처음 보는 주소 열기, 웹에서 해 보기, 웹의 마지막 단추 누르기</td><td>수십 초에서 몇 분</td><td>카드에 회색 "하고 있어요…"만 있다. 캐릭터는 가만히 있다. <b>이번에 고칠 곳</b></td></tr>
              <tr><td>작업 카드로 넘어가는 일</td><td>변형문제와 워크북 만들기, 동형모의고사, 기출로 학교 세팅, 조사 시작</td><td>접수는 몇 초, 그 뒤는 작업 카드가 맡는다</td><td>"승인했어요" 아래에 진행 카드가 이어지고 캐릭터가 일하는 자세를 한다</td></tr>
            </tbody>
          </table>
        </div>
        <div className="doc">
          <p>함께 알게 된 것이 세 가지 있습니다.</p>
          <ul>
            <li><b>캐릭터가 가만히 있는 까닭.</b> 캐릭터의 자세는 채팅 중인지, 기다리는 승인이 있는지, 돌고 있는 작업 카드가 있는지만 봅니다(<code>App.tsx</code> 의 <code>mood</code>). 실행 중인 승인은 어디에도 들어 있지 않습니다.</li>
            <li><b>새로 고침.</b> 승인의 상태(실행 중)는 서버에 저장돼 있어서, 새로 고치거나 다른 기기에서 열어도 읽힙니다. 다만 실행 중인 승인에는 작업 카드와 달리 진행 단계와 %가 없습니다. 그래서 목업의 진행 줄은 %를 쓰지 않고 흐르는 막대로 그렸습니다.</li>
            <li><b>대화 비서는 실행 중인 승인을 모릅니다.</b> 비서에게 주는 맥락의 "진행 중인 작업"은 작업 카드만 읽습니다(<code>agent.py</code> 의 <code>build_instructions</code>). 실행 중에 선생님이 "다 됐어요?"라고 물으면 비서는 알 길이 없습니다. "다른 것을 부탁하셔도 돼요"라고 말하려면 이것도 함께 고치는 것이 맞습니다. 코드로 본 것이고, 실제로 물어 보지는 않았습니다.</li>
          </ul>
        </div>
      </section>

      <section id="usage">
        <h2>2. 사용 기록 정리 카드</h2>
        <div className="doc">
          <p>카드의 모든 숫자는 서버가 계산한 사실(<code>steward.py</code> 의 <code>analyze</code>)에서 옵니다. 지금 글은 모델이 사실을 엮어 쓰고, 계산에 없는 숫자가 있으면 버립니다. 카드는 숫자를 모델이 쓰지 않으므로 틀린 숫자가 들어갈 길이 없습니다. 첫 문장과 끝의 안내는 정해 둔 글입니다.</p>
          <p>화면이 길어서 채팅을 자르지 않고 끝까지 그렸습니다. 안 A 의 학교 칸은 누르면 펼쳐집니다.</p>
        </div>
        <div className="shots">
          <Shot title="지금" tags={['now']} what="말풍선 하나에 글머리표 문장 여섯 개. 숫자가 문장 안에 있다.">
            <Phone full><UsageNow /></Phone>
          </Shot>
          <Shot title="안 A: 구역마다 숫자를 크게" tags={['new', 'rec']} what="기존 카드의 틀(회색 카드, 제목 줄, 흰 안쪽 칸)에 숫자 타일과 막대를 더했다."
            good="숫자와 비율이 글을 읽지 않아도 보인다. 학교가 여럿이어도 가장 많이 쓰신 학교만 펼쳐 두어 길이가 지금 글과 비슷하다. 닫힌 학교도 한 줄에 숫자가 보인다."
            bad="타일, 막대, 접히는 칸이 새 모양이다. 닫힌 학교의 자세한 줄은 눌러야 보인다.">
            <Phone full><UsageCardA d={FULL} /></Phone>
          </Shot>
          <Shot title="안 B: 승인 카드와 같은 줄로만" tags={['new']} what="왼쪽에 항목, 오른쪽에 값. 승인 카드와 같은 모양이고 새 모양이 없다."
            good="다른 카드와 가장 닮았다. 만들 것이 적다."
            bad="숫자가 굵은 글씨일 뿐이라 크기를 한눈에 견주기 어렵다. 학교가 셋이면 안 A 보다 길다.">
            <Phone full><UsageCardB d={FULL} /></Phone>
          </Shot>
        </div>
      </section>

      <section id="usage-sparse">
        <h2>3. 기록이 적은 선생님, 좁은 화면</h2>
        <div className="doc">
          <p>말할 만큼 기록이 쌓이지 않은 항목은 서버가 사실을 만들지 않습니다. 카드는 그 구역을 통째로 빼고, 빠진 것이 있을 때만 "조금 더 쌓이면 정리해 둘게요"를 한 줄 보입니다. 왼쪽은 변형문제 2개와 워크북 2개를 만든 선생님입니다. 문항이 10개가 안 돼 유형과 난이도가 없고, 작업이 적어 요일과 한 번에 만드는 양이 없습니다.</p>
        </div>
        <div className="shots">
          <Shot title="기록이 적은 선생님 (안 A)" tags={['new']} what="학교가 한 곳이면 학교 칸은 접히지 않는다.">
            <Phone full><UsageCardA d={SPARSE} /></Phone>
          </Shot>
          <Shot title="좁은 화면 320px (안 A)" tags={['new']} narrow what="가장 좁은 휴대폰 폭. 타일과 줄이 넘치지 않는지 본다.">
            <Phone full width={320}><UsageCardA d={FULL} /></Phone>
          </Shot>
          <Shot title="좁은 화면 320px (안 B)" tags={['new']} narrow>
            <Phone full width={320}><UsageCardB d={FULL} /></Phone>
          </Shot>
        </div>
      </section>

      <section id="try">
        <h2>4. 승인한 일의 진행 표시: 직접 눌러 보기</h2>
        <div className="doc">
          <p>휴대폰 안의 '넣기'를 누르면 실행이 시작됩니다. 실행 중에 입력창에 다른 부탁을 써서 보낼 수 있습니다. 왼쪽 단추로 안을 바꾸면 같은 순간이 다른 안에서는 어떻게 보이는지 바로 볼 수 있습니다. 처음에는 추천하는 조합(안 3, 말풍선)이 골라져 있습니다.</p>
        </div>
        <div className="panel"><TryIt /></div>
      </section>

      <section id="fork-place">
        <h2>5. 갈림길 1: 진행 표시의 자리</h2>
        <div className="doc">
          <p>모두 "실행 중"의 같은 순간입니다. 세 안 모두 캐릭터가 일하는 자세를 합니다. 말의 자리는 다음 갈림길에서 따로 고르므로, 여기서는 세 안 모두 말을 카드 안의 줄로 두었습니다.</p>
        </div>
        <div className="shots">
          <Shot title="지금" tags={['now']} what="회색 글씨 '하고 있어요…'뿐이고 캐릭터는 가만히 있다.">
            <RegisterShot phase="running" opt={NOW} height={800} />
          </Shot>
          <Shot title="안 1: 카드 안에서" tags={['new']} what="승인한 그 카드 안에 진행 줄이 선다."
            good="누른 자리에서 바로 바뀐다. 카드가 하나라 단순하다."
            bad="채팅이 이어져 카드가 위로 올라가면, 남는 것은 캐릭터의 자세뿐이다. 자세만으로는 무슨 일인지 알 수 없다.">
            <RegisterShot phase="running" opt={{ place: 'card', speech: 'card' }} height={800} />
          </Shot>
          <Shot title="안 2: 카드 아래에 진행 카드" tags={['new']} what="승인 카드는 '승인했어요'로 닫히고, 아래에 작업 카드 모양의 진행 카드가 이어진다."
            good="자료 만들기와 흐름이 같다(승인했어요, 진행 카드, 결과)."
            bad="카드가 하나 더 생겨 길어진다. 몇 초짜리 일에서는 카드가 떴다가 바로 사라진다. 작업 카드처럼 보이지만 %도 '그만하기'도 없다. 올라가면 안 보이는 것은 안 1 과 같다.">
            <RegisterShot phase="running" opt={{ place: 'follow', speech: 'card' }} height={800} />
          </Shot>
          <Shot title="안 3: 카드 안 + 캐릭터 꼬리표" tags={['new', 'rec']} what="안 1 에 더해, 캐릭터 이름표 아래에 지금 하는 일을 적은 꼬리표가 붙는다."
            good="채팅이 아무리 길어져도, 뚝딱이 다른 답을 쓰는 중에도 뒤에서 도는 일이 보인다. 작업 카드와 기록 정리에도 같은 꼬리표를 달 수 있어 표시가 하나로 모인다."
            bad="머리 부분이 꼬리표 한 줄만큼 길어진다. 화면에 새 자리가 하나 생긴다.">
            <RegisterShot phase="running" opt={{ place: 'tag', speech: 'card' }} height={800} />
          </Shot>
        </div>
      </section>

      <section id="fork-speech">
        <h2>6. 갈림길 2: 뚝딱의 말을 어디에 둘까</h2>
        <div className="doc">
          <p>지금 무엇을 하는지, 얼마나 걸리는지, 그동안 다른 것을 부탁해도 된다는 것을 알리는 말입니다. 둘 다 안 3 위에 그렸습니다.</p>
        </div>
        <div className="shots">
          <Shot title="가: 말풍선으로" tags={['new', 'rec']} what="승인 직후 뚝딱이 한마디 한다. 입력창 바로 위, 눈이 가는 자리에 선다."
            good="뚝딱이 말을 거는 것으로 읽힌다. 작은 회색 글씨보다 눈에 띈다. '넣을게요, 다 되면 알려 드릴게요'라는 약속으로 써서, 일이 끝난 뒤에 대화에 남아 있어도 틀린 말이 되지 않는다."
            bad="오래 걸리는 승인마다 말풍선이 하나씩 대화에 남는다.">
            <RegisterShot phase="running" opt={{ place: 'tag', speech: 'bubble' }} height={860} />
          </Shot>
          <Shot title="나: 카드 안의 줄로" tags={['new']} what="진행 줄 아래에 작은 글씨로 적는다. 끝나면 진행 줄과 함께 사라진다."
            good="대화에 남는 것이 없다. 서버가 메시지를 새로 남기지 않아도 된다."
            bad="작은 회색 글씨라 지나치기 쉽다. 카드가 올라가면 같이 안 보인다.">
            <RegisterShot phase="running" opt={{ place: 'tag', speech: 'card' }} height={860} />
          </Shot>
        </div>
      </section>

      <section id="states">
        <h2>7. 추천 안의 상태별 화면</h2>
        <div className="doc">
          <p>안 3 과 말풍선을 고른 경우입니다. 끝난 화면과 실패한 화면의 결과 줄, 그 아래 말풍선은 지금 앱에 있는 것 그대로입니다. 캐릭터의 다 됐어요와 잘 안 됐어요 표정은 실제로는 3초쯤 짓고 돌아오는데, 여기서는 보이도록 멈춰 두었습니다.</p>
        </div>
        <div className="shots">
          <Shot title="가. 누른 직후" tags={['new']} what="서버의 답을 기다리지 않고 바로 진행 줄로 바뀐다. 캐릭터가 일하는 자세로 넘어가고 꼬리표가 붙는다.">
            <RegisterShot phase="pressed" opt={REC} height={800} />
          </Shot>
          <Shot title="나. 실행 중" tags={['new']} what="뚝딱의 한마디가 도착했다. 입력창은 열려 있다.">
            <RegisterShot phase="running" opt={REC} height={800} />
          </Shot>
          <Shot title="다. 실행 중에 다른 것을 부탁했다" tags={['new']} what="점 세 개는 지금 부탁에 답을 쓰는 중이라는 뜻으로만 쓴다. 캐릭터는 생각하는 자세이고, 꼬리표가 뒤에서 도는 일을 계속 알린다. 카드는 위로 올라가 일부만 보인다.">
            <RegisterShot phase="running" opt={REC} chatting after={<OtherAsk typing />} height={800} />
          </Shot>
          <Shot title="라. 끝났다" tags={['new']} what="카드의 '승인했어요'와 결과 줄, 그 아래 말은 지금 앱의 것 그대로다. 새로 넣는 것은 꼬리표가 사라지는 것과 캐릭터의 다 됐어요 표정이다.">
            <RegisterShot phase="done" opt={REC} height={800} />
          </Shot>
          <Shot title="마. 실패했다" tags={['new']} what="빨간 글씨의 카드와 결과 줄, 까닭을 말하는 말풍선은 지금 앱의 것 그대로다. 새로 넣는 것은 캐릭터의 잘 안 됐어요 표정이다.">
            <RegisterShot phase="failed" opt={REC} height={800} />
          </Shot>
          <Shot title="바. 실행 중에 새로 고쳤다" tags={['new']} what="나와 같은 화면이다. 진행 줄과 꼬리표는 서버에 저장된 승인 상태에서, 말풍선은 대화에 남은 메시지에서 다시 그려진다. 다른 기기에서 열어도 같다.">
            <RegisterShot phase="running" opt={REC} after={<OtherAsk />} height={800} />
          </Shot>
        </div>
      </section>

      <section id="quick">
        <h2>8. 몇 초 만에 끝나는 일</h2>
        <div className="doc">
          <p>일정 지우기처럼 금방 끝나는 일에는 말풍선도 꼬리표도 막대도 붙이지 않습니다. 카드의 상태 줄에 돌아가는 표시와 무엇을 하는지만 잠깐 보이고, 바로 결과 줄로 바뀝니다. 캐릭터는 그동안 일하는 자세를 했다가 다 됐어요 표정을 짓습니다.</p>
          <p>어느 일이 오래 걸리는지는 화면이 시간을 재서 정하지 않고, 도구에 적어 둡니다(자료함에 넣기, 웹에서 해 보기 같은 일에 "1분쯤"이라고 적는다). 적어 두지 않은 일이 뜻밖에 5초를 넘기면 꼬리표와 막대만 붙이고 말은 하지 않습니다.</p>
        </div>
        <div className="shots">
          <Shot title="누른 직후" tags={['new']} what="상태 줄에 돌아가는 표시와 하는 일. 캐릭터는 일하는 자세."><QuickShot phase="pressed" /></Shot>
          <Shot title="1~2초 뒤" tags={['new']} what="카드와 결과 줄은 지금 앱의 것 그대로다. 캐릭터의 다 됐어요 표정만 새로 넣는다."><QuickShot phase="done" /></Shot>
        </div>
      </section>

      <section id="family">
        <h2>9. 뒤에서 도는 일 세 가지를 나란히</h2>
        <div className="doc">
          <p>뒤에서 도는 일을 알리는 곳은 이제 세 군데가 됩니다. 새 진행 줄은 기록 정리 안내의 돌아가는 표시와, 작업 카드의 파란 글과 막대를 가져다 써서 셋이 한 가족으로 보이게 했습니다. 파란색은 "지금 돌고 있는 일"에만 씁니다. 꼬리표는 세 가지 모두에 답니다.</p>
        </div>
        <div className="strip">
          <div>
            <span className="cap">기록 정리 안내 <Tag k="now" /></span>
            <div className="hold"><UsageNote /></div>
            <small>꼬리표: 기록 정리 중</small>
          </div>
          <div>
            <span className="cap">작업 카드 <Tag k="now" /></span>
            <div className="hold"><MakingCard /></div>
            <small>꼬리표: 변형문제 만드는 중 · 35%</small>
          </div>
          <div>
            <span className="cap">승인한 일의 진행 줄 <Tag k="new" /></span>
            <div className="hold"><ApprovalDoing /></div>
            <small>꼬리표: 자료함에 넣는 중</small>
          </div>
        </div>
      </section>

      <section id="decide">
        <h2>10. 정할 것</h2>
        <div className="panel doc">
          <ol>
            <li><b>기록 정리 카드의 모양.</b> 안 A(숫자 타일과 막대, 추천) 또는 안 B(줄로만).</li>
            <li><b>안 A 의 학교 칸.</b> 가장 많이 쓰신 학교만 펼쳐 두기(추천, 지금 그림) 또는 모두 펼치기. 모두 펼치면 학교 셋일 때 카드가 250px 쯤 길어집니다.</li>
            <li><b>진행 표시의 자리.</b> 안 1(카드 안), 안 2(진행 카드), 안 3(카드 안과 꼬리표, 추천).</li>
            <li><b>뚝딱의 말.</b> 말풍선(추천), 카드 안의 줄, 말하지 않음.</li>
            <li><b>말을 하는 일의 범위.</b> 오래 걸린다고 적어 둔 일에만(추천) 또는 모든 승인에. 모든 승인에 하면 일정 하나 지울 때도 말풍선이 남습니다.</li>
            <li><b>꼬리표를 작업 카드와 기록 정리에도 달지.</b> 추천은 셋 모두입니다. 승인 실행에만 달면 이번 변경은 작아지지만 표시가 다시 갈립니다.</li>
            <li><b>대화 비서에게 실행 중인 승인을 알려 줄지.</b> 추천은 알려 주는 것입니다. 안 하면 "다른 것을 부탁하셔도 돼요"라고 해 놓고 "다 됐어요?"에는 답하지 못합니다.</li>
            <li><b>예전에 글로 남은 기록 정리 메시지.</b> 추천은 글 그대로 두는 것입니다. 예전 메시지에는 카드에 넣을 값이 저장돼 있지 않고, 지금 값으로 다시 그리면 그날의 숫자가 아니게 됩니다.</li>
          </ol>
        </div>
      </section>

      <section id="notes">
        <h2>11. 확인한 것과 가정한 것</h2>
        <div className="panel doc">
          <h3>코드에서 확인한 것 (origin/main 9773a28)</h3>
          <ul>
            <li>승인은 뒤에서 도는 작업으로 실행되고, 그동안 입력창이 열려 있다. 실행 중인 승인은 캐릭터의 자세와 대화 비서의 맥락에 들어 있지 않다.</li>
            <li>카드에 올린 칸은 모두 <code>analyze</code> 가 만드는 사실에 있는 값이다: 학교·학년별 개수와 합계, 자료 종류별 개수, 요일과 시간대와 그 근거(작업 몇 건 중 몇 건), 한 번에 만드는 양, 학교별 유형(몰려 있으면 비율, 고르면 이름만), 난이도와 비율, 지문을 바꾸는 정도와 비율, 재료, 워크북 유형, 출력 설정.</li>
            <li>끝난 화면과 실패한 화면의 결과 줄과 말풍선 문구는 지금 앱의 것이다.</li>
          </ul>
          <h3>가정했거나 지어낸 것</h3>
          <ul>
            <li>학교 이름, 숫자, 지문의 첫머리는 지어냈다. "지금" 화면은 stage 에서 찍은 것이 아니라 코드와 보내 주신 스크린샷을 보고 다시 그렸다.</li>
            <li>걸리는 시간은 재지 않았다. 카드의 안내 문구("1분쯤")와 하는 일로 가늠했다.</li>
            <li>카드에서 뺀 사실이 하나 있다: 최근 30일 크레딧. 요청하신 항목에 없어서 뺐고, 넣으려면 타일 하나로 들어간다.</li>
          </ul>
          <h3>구현할 때 서버에서 함께 바뀌어야 하는 것</h3>
          <ul>
            <li>사실마다 문장과 함께 값도 내야 한다. 지금은 일부 값(지문을 바꾸는 정도의 비율, 유형 비율의 기준 문항 수, 워크북 한 번의 양)이 문장 안에만 있다.</li>
            <li>도구마다 "하는 중"의 말과 걸리는 시간을 적어 둘 자리가 필요하다. 지금은 묻는 말과 끝난 말만 있다.</li>
            <li>말풍선으로 가면, 오래 걸리는 승인이 시작될 때 서버가 대화에 한마디를 남겨야 한다.</li>
          </ul>
        </div>
      </section>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(<Page />)
