/** 첫 화면(채팅에 들어온 순간)의 아랫부분: 뚝딱의 한마디와 제안 버튼. 클래스 이름과 마크업은 frontend/src/Chat.tsx 의 Welcome 을 따른다.
 *  학교 이름, 숫자, 날짜는 지어낸 값이다(사용 기록 카드 목업의 선생님과 같은 사람이다). 오늘은 2026년 12월 5일로 그렸다. */
import type { ReactNode } from 'react'
import { Icon } from '@app/ui'
import { Phone, Say } from '../../usage-card-mockup/src/phone'
import { FULL, SPARSE, UsageCardA } from '../../usage-card-mockup/src/usage'

/** 버튼 하나. from 은 이 글의 조각이 어디서 오는지(화면에는 안 보이고, 휴대폰 아래 설명에 쓴다). */
export type Button = { hint?: string; text: string; from: string; kind: 'now' | 'new' | 'gone' }

const SCHOOL = FULL.schools[0][0]                 // 가장 최근에 쓴 폴더
const NEXT = FULL.schools[1][0]                   // 그다음 폴더
const SEASON = '2학기 기말고사'                    // 지금 시험철(generation.SEASON_LABEL)
const N = FULL.size!.variant                      // 변형문제를 한 번에 보통 만드는 수(usage:size)
const WB = FULL.folders[0].workbook!.join(' · ')  // 그 학교의 워크북 유형(usage:workbook)

export const CANNOT = '전화와 메일, 결제는 아직 못 해요.'

// ---- 지금: 비서에게 한마디도 안 한 선생님은 뚝딱을 얼마나 써 왔든 처음 온 선생님으로 대한다
export const NOW: Button[] = [
  { text: '등록해 둔 지문으로 변형문제 5문항 만들어 줘', kind: 'gone',
    from: '"처음이니까 가볍게 5문항"이라는 정해 둔 값. 이 선생님이 한 번에 만드는 수가 아니다.' },
  { text: '수업 도입부에 쓸 만한 5분 안팎 영어 TED 강연 3개 찾아 줘', kind: 'gone',
    from: '세 자리가 안 찼을 때 맨 끝에 넣는 견본. 누구에게나 같은 글이다.' },
]

// ---- 바꾸면: 뚝딱 기록이 있는 선생님에게는 첫 화면부터 챙길 일과 늘 만드시던 자료를 놓는다
export const ASK_LEAD = `${SCHOOL} ${SEASON}가 언제예요? 알려 주시면 남은 날에 맞춰 챙길게요.`
export const ASK: Button[] = [
  { hint: '시험 준비', text: `${SCHOOL} ${SEASON} 날짜 등록할게`, kind: 'now',
    from: '이 폴더에 이번 시험 날짜가 적혀 있지 않다. 이미 있는 권유인데, 지금은 한마디도 안 한 선생님에게 막혀 있다.' },
  { hint: `늘 만드시던 ${N}문항`, text: `${SCHOOL} ${SEASON} 범위로 변형문제 ${N}문항 만들어 줘`, kind: 'new',
    from: `학교는 가장 최근에 쓴 폴더, 범위는 그 폴더에 저장해 둔 것, ${N}문항은 "한 번에 보통 ${N}문항"이라는 사용 기록.` },
  { hint: '늘 쓰시던 워크북 유형', text: `${SCHOOL} ${SEASON} 범위로 워크북 만들어 줘`, kind: 'new',
    from: `같은 범위. 유형(${WB})은 버튼에 쓰지 않고 승인 카드에서 잡는다.` },
]

// ---- 시험일을 적은 뒤(시험 열흘 전): 남은 날을 앞세우고, 다음 학교의 시험일을 여쭌다
export const SOON_LEAD = `${SCHOOL} ${SEASON}가 열흘 남았어요. 늘 만드시던 대로 준비해 둘까요?`
export const SOON: Button[] = [
  { hint: '시험 10일 전', text: ASK[1].text, kind: 'new', from: '적어 둔 시험일(12월 15일)에서 남은 날을 센다. 글은 같고 꼬리표만 바뀐다.' },
  { hint: ASK[2].hint, text: ASK[2].text, kind: 'new', from: ASK[2].from },
  { hint: '다음 학교', text: `${NEXT} ${SEASON} 날짜 등록할게`, kind: 'now', from: '첫 폴더의 시험일을 적었으니 그다음으로 많이 쓴 폴더를 여쭌다.' },
]

// ---- 저장해 둔 범위가 없는 선생님: 재료는 지금 규칙(등록해 둔 지문) 그대로, 문항 수만 기록에서
export const NO_RANGE: Button[] = [
  ASK[0],
  { hint: ASK[1].hint, text: `등록해 둔 '능률 영어Ⅰ 4과' 지문으로 변형문제 ${N}문항 만들어 줘`, kind: 'new',
    from: `재료는 지금처럼 등록해 둔 지문. 문항 수만 ${N}으로 바뀐다. 그 지문으로 ${N}문항 계획이 서지 않으면 싣지 않는다.` },
]

// ---- 기록이 적은 선생님(변형문제 2개, 워크북 2개): 한 번에 만드는 수를 아직 모른다
export const SPARSE_BUTTONS: Button[] = [
  ASK[0],
  { text: `${SCHOOL} ${SEASON} 범위로 변형문제 5문항 만들어 줘`, kind: 'new',
    from: '변형문제 작업이 3건이 안 돼 "한 번에 보통"을 모른다. 그럴 때는 지금처럼 5문항이다. 학교와 범위는 넣는다.' },
]

// ---- 뚝딱 기록이 없는, 정말 처음 온 선생님: 지금 그대로다(docs/demo/starters/6-newcomer.png)
export const NEWCOMER: Button[] = [
  { text: '2026년 10월 고2 모의고사 20~24번으로 변형문제 5문항 만들어 줘', kind: 'now', from: '첫 자료. 재료가 없으니 가장 최근 모의고사로, 가볍게 5문항.' },
  { text: '2026년 10월 고2 모의고사 20번으로 워크북 만들어 줘', kind: 'now', from: '첫 자료. 지문 하나로 가볍게.' },
  { hint: '처음이라면', text: '학교 기출 한 부로 우리 학교 세팅해 줘', kind: 'now', from: '폴더도 만든 자료도 없다.' },
]

/** 뚝딱의 한마디와 버튼 묶음. lead 는 버튼 바로 위의 말풍선(새로 그린 자리). */
export function Starters({ lead, items, cannot = true }: { lead?: string; items: Button[]; cannot?: boolean }) {
  return (
    <>
      {lead && <div className="welcome-later"><div className="msg assistant welcome-talk"><div className="bubbles"><div className="bubble">{lead}</div></div></div></div>}
      <div className="welcome rest">
        <div className="starters">
          {items.map((s) => (
            <button key={s.text} type="button" tabIndex={-1}>
              {s.hint && <small>{s.hint}</small>}
              {s.text}
            </button>
          ))}
        </div>
        {cannot && <small>{CANNOT}</small>}
      </div>
    </>
  )
}

/** 사용 기록 카드 아래에 버튼이 놓인 화면(뚝딱을 써 온 선생님). 채팅은 맨 아래가 보이게 내려가 있다. */
export function RecordPhone({ lead, items, sparse = false, width, height = 780 }: { lead?: string; items: Button[]; sparse?: boolean; width?: number; height?: number }) {
  return (
    <Phone width={width} height={height}>
      <UsageCardA d={sparse ? SPARSE : FULL} />
      <Starters lead={lead} items={items} />
    </Phone>
  )
}

/** 뚝딱 기록이 없는 선생님의 화면: 뚝딱 담당의 첫인사와 버튼. */
export function NewcomerPhone({ width, height = 780 }: { width?: number; height?: number }) {
  return (
    <Phone width={width} height={height}>
      <div className="welcome lead">
        <div className="msg assistant welcome-talk">
          <div className="bubbles">
            <Say>선생님, 반가워요! 오늘부터 선생님 수업 준비를 옆에서 도울 조교 뚝딱이에요.</Say>
            <Say>변형문제나 워크북이 필요하실 때 말로만 부탁해 주세요. 범위를 찾는 일부터 문항을 만드는 일까지 제가 챙길게요.</Say>
            <Say>처음이시니까 가볍게 하나 만들어 보실래요? 쓰실 모의고사나 지문만 알려 주시면 나머지는 제가 준비할게요.</Say>
            <div className="bubble soft"><Icon name="camera" size={15} />시험지나 교재 사진, PDF, 한글 파일, 주소를 보내 주시면 풀이, 해석본, 출처 찾기, 자료함에 넣기를 해 드려요.</div>
          </div>
        </div>
      </div>
      <Starters items={NEWCOMER} />
    </Phone>
  )
}

/** 휴대폰 아래의 설명: 버튼마다 그 글이 어디서 왔는지. */
export function Why({ items, extra }: { items: Button[]; extra?: ReactNode }) {
  return (
    <ol className="why">
      {items.map((s) => (
        <li key={s.text} className={s.kind}>
          <b>{s.text}</b>
          <span>{s.from}</span>
        </li>
      ))}
      {extra}
    </ol>
  )
}

export const facts = { SCHOOL, NEXT, SEASON, N }
