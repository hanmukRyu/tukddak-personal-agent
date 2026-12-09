/* 목업의 자료. 실제 모델을 부르지 않았다. 모든 글과 카드 값은 사람이 썼다.
   - CARD_TOOL: 붙이려는 도구(가칭 show_card)의 이름, 설명, 인자 규칙. backend/app/tools.py 에 넣을 모양 그대로다.
   - SCENES: 장면. 비서의 답에 붙은 cards 의 값 하나하나가 그 도구를 한 번 부른 인자다. 화면은 이 값만 보고 그린다(render.js). */

const LEAF_BLOCKS = [
  {
    title: '표',
    type: 'object', additionalProperties: false, required: ['type', 'rows'],
    properties: {
      type: { const: 'table' },
      columns: { type: 'array', minItems: 2, maxItems: 4, items: { type: 'string', maxLength: 12 }, description: '열 이름. 첫 열은 항목의 이름이다. 첫 열에 이름이 필요 없으면 빈 글자를 넣는다. 이름과 값 두 열뿐이면 columns 를 뺀다(머리줄 없이 놓인다)' },
      rows: { type: 'array', minItems: 1, maxItems: 12, items: { type: 'array', minItems: 2, maxItems: 4, items: { type: 'string', maxLength: 40 } }, description: '줄마다 열의 수만큼 값을 넣는다. 첫 값은 그 줄의 이름이다' },
    },
  },
  {
    title: '목록',
    type: 'object', additionalProperties: false, required: ['type', 'items'],
    properties: {
      type: { const: 'list' },
      numbered: { type: 'boolean', description: '순서가 있거나 선생님이 번호로 고를 것이면 true' },
      items: {
        type: 'array', minItems: 1, maxItems: 20,
        items: { type: 'object', additionalProperties: false, required: ['title'], properties: { title: { type: 'string', maxLength: 40 }, text: { type: 'string', maxLength: 200 } } },
      },
      show: { type: 'integer', minimum: 1, description: '처음에 보일 개수. 나머지는 "모두 보기"를 눌러야 보인다. 빼면 모두 보인다' },
    },
  },
  {
    title: '덧붙이는 말',
    type: 'object', additionalProperties: false, required: ['type', 'text'],
    properties: { type: { const: 'note' }, text: { type: 'string', maxLength: 200 } },
  },
]

const ICONS_ALLOWED = ['note', 'list', 'calendar', 'search', 'globe', 'pencil', 'bell', 'sun', 'clip', 'brain']

const CARD_TOOL = {
  name: 'show_card',
  description: '답의 내용을 카드 한 장으로 보여 준다. 나란히 견줄 것, 훑어볼 목록, 하나씩 눌러 볼 것이 있을 때 쓴다. '
    + '한 답에 카드가 여러 장 필요하면 장마다 한 번씩 부른다. 카드에 담은 내용은 답의 글에서 다시 읊지 않는다. '
    + '선생님이 다른 모양을 원하면("표로", "다른 카드로") 같은 내용을 다른 부품으로 담아 다시 부른다.',
  parameters: {
    type: 'object', additionalProperties: false, required: ['title', 'blocks'],
    properties: {
      title: { type: 'string', maxLength: 30, description: '카드의 제목' },
      icon: { type: 'string', enum: ICONS_ALLOWED, description: '제목 옆의 그림. 빼면 note' },
      summary: { type: 'string', maxLength: 80, description: '제목 아래 한 줄. 무엇을 기준으로 한 내용인지 적는다' },
      blocks: {
        type: 'array', minItems: 1, maxItems: 4, description: '카드에 위에서 아래로 놓이는 부품',
        items: {
          anyOf: [
            ...LEAF_BLOCKS,
            {
              title: '눌러 보는 줄',
              type: 'object', additionalProperties: false, required: ['type', 'items'],
              properties: {
                type: { const: 'rows' },
                numbered: { type: 'boolean', description: '선생님이 번호로 고를 후보이면 true' },
                items: {
                  type: 'array', minItems: 1, maxItems: 12,
                  items: {
                    type: 'object', additionalProperties: false, required: ['title', 'detail'],
                    properties: {
                      title: { type: 'string', maxLength: 30 },
                      sub: { type: 'string', maxLength: 60, description: '제목 아래 한 줄' },
                      value: { type: 'string', maxLength: 12, description: '오른쪽 끝에 놓이는 짧은 값(예: 8문제)' },
                      detail: { type: 'array', minItems: 1, maxItems: 3, items: { anyOf: LEAF_BLOCKS }, description: '줄을 누르면 보이는 내용. 표, 목록, 덧붙이는 말만 넣는다' },
                    },
                  },
                },
                show: { type: 'integer', minimum: 1, description: '처음에 보일 개수. 나머지는 "모두 보기"를 눌러야 보인다. 빼면 모두 보인다' },
              },
            },
          ],
        },
      },
    },
  },
}

/* ---------------------------------------------------------------- 장면 1: 피클 캡처와 같은 흐름 (기출유형 8가지) */

const TYPES = [
  // [유형, 블루, 레드, 눌렀을 때의 한 줄]
  ['주제파악', '2문제', '', '글 전체가 말하려는 것을 고르는 문제예요. 블루의 파트 1과 2에 한 문제씩 나와요.'],
  ['제목', '2문제', '', '글에 가장 맞는 제목을 고르는 문제예요. 블루의 파트 1과 2에 한 문제씩 나와요.'],
  ['요약문 완성', '1문제', '', '글을 한 문장으로 줄이고 빈칸 두 곳을 채우는 문제예요.'],
  ['빈칸 추론', '2문제', '2문제', '두 교재에 다 나와요. 교재마다 파트 1과 2에 한 문제씩이에요.'],
  ['함의 추론', '1문제', '1문제', '밑줄 친 부분이 뜻하는 것을 고르는 문제예요. 두 교재에 다 나와요.'],
  ['낱말 쓰임', '', '2문제', '문맥에 맞지 않는 낱말을 고르는 문제예요. 레드의 파트 1과 2에 한 문제씩 나와요.'],
  ['어법', '', '2문제', '파트 1은 틀린 곳을, 파트 2는 올바른 것을 골라요.'],
  ['문장 삽입', '', '1문제', '주어진 문장이 들어갈 곳을 고르는 문제예요.'],
]
const where = (t) => [t[1] && `블루 ${t[1]}`, t[2] && `레드 ${t[2]}`].filter(Boolean).join(' · ')
const bookTable = (col) => ({ type: 'table', columns: ['유형', '문제 수'], rows: TYPES.filter((t) => t[col]).map((t) => [t[0], t[col]]) })
// 교재 줄을 눌렀을 때: 유형이 교재의 어느 파트에 나오는지. 두 문제인 유형은 파트 1과 2에 하나씩이다(피클 캡처의 "파트 1·2").
const bookParts = (col, note) => [
  { type: 'table', columns: ['유형', '나오는 곳'], rows: TYPES.filter((t) => t[col]).map((t) => [t[0], t[col] === '2문제' ? '파트 1 · 파트 2' : '한 곳']) },
  { type: 'note', text: note }]
const BASIS = '원문 그대로 출제 · 서술형/서답형 제외'

const PICKLE_FLOW = [
  {
    user: '이전에 기출유형 보여줬던 거 다시 보여줘',
    tools: ['지난 이야기를 찾아봤어요'],
    say: ['넵 선생님! 교재별로 다시 정리했어요.'],
    cards: [
      { title: '블루 · 5유형', icon: 'note', summary: `${BASIS} · 난이도 중`,
        blocks: [{ type: 'rows', items: [{ title: '합계', value: '8문제', detail: [bookTable(1)] }] }] },
      { title: '레드 · 5유형', icon: 'note', summary: `${BASIS} · 난이도 중상~상`,
        blocks: [{ type: 'rows', items: [{ title: '합계', value: '8문제', detail: [bookTable(2)] }] },
                 { type: 'note', text: '빈칸 추론과 함의 추론은 두 교재에 다 나와서 전체는 8가지예요.' }] },
      { title: '학교별 실전 포인트', icon: 'pencil', summary: '청라고 · 초은고 · 해원고',
        blocks: [{ type: 'list', items: [
          { title: '청라고', text: '외부 지문의 비중이 높고, 본문을 바꿔 낸 문제가 많아요.' },
          { title: '초은고', text: '객관식 사이에 서답형(단답형)이 섞여 나와요.' },
          { title: '해원고', text: '동의어 바꾸기와 어순 배열의 비중이 높은 편이에요.' }] }] },
    ],
  },
  {
    user: '유형들 보여줘',
    say: ['블루와 레드 통틀어 8가지 유형이에요.'],
    cards: [
      { title: '전체 기출유형 8가지', icon: 'list', summary: BASIS,
        blocks: [{ type: 'list', numbered: true, items: TYPES.map((t) => ({ title: t[0], text: where(t) })) }] },
    ],
  },
  {
    user: '카드 형태로 보기좋게',
    say: ['넵! 두 교재를 견줘 보기 좋게 표로 바꿨어요.'],
    cards: [
      { title: '중간고사 교재 기출유형 8가지', icon: 'note', summary: `${BASIS} · 교재마다 8문제`,
        blocks: [
          { type: 'table', columns: ['유형', '블루', '레드'], rows: TYPES.map((t) => [t[0], t[1] || '–', t[2] || '–']) },
          { type: 'rows', items: [
            { title: '블루 · 5유형', sub: '난이도 중 · 대의 파악과 기본기 중심', value: '8문제', detail: bookParts(1, '글 전체의 뜻을 묻는 유형이 다섯 가운데 셋이에요.') },
            { title: '레드 · 5유형', sub: '난이도 중상~상 · 어법, 어휘, 변별력 중심', value: '8문제', detail: bookParts(2, '어법은 파트 1에서 틀린 곳을, 파트 2에서 올바른 것을 골라요.') }] },
        ] },
    ],
  },
  {
    user: '다른카드로',
    say: ['이번에는 유형을 하나씩 눌러 보실 수 있게 바꿨어요.'],
    cards: [
      { title: '중간고사 기출유형 8가지', icon: 'list', summary: '유형을 누르면 어느 교재에 몇 문제 나오는지 보여요',
        blocks: [{ type: 'rows', show: 3, items: TYPES.map((t) => ({
          title: t[0], sub: where(t),
          detail: [{ type: 'table', columns: ['교재', '문제 수'], rows: [['블루', t[1] || '–'], ['레드', t[2] || '–']] }, { type: 'note', text: t[3] }] })) }] },
    ],
  },
]

/* 같은 말에 지금의 비서가 하는 답. 지금 지시문의 규칙대로 사람이 썼다(모델을 부르지 않았다).
   규칙: 표와 제목을 쓰지 않는다, 나란히 볼 것은 한 줄에 하나씩 적는다, 긴 목록은 메모에 저장한다, 못 하는 일은 먼저 분명히 말하고 다음 걸음을 하나 말한다. */
const TYPE_LINES = TYPES.map((t) => `- ${t[0]} · ${where(t)}`).join('\n')
const PICKLE_FLOW_NOW = [
  {
    user: '이전에 기출유형 보여줬던 거 다시 보여줘',
    tools: ['지난 이야기를 찾아봤어요'],
    say: ['넵 선생님! 블루와 레드 각각 5유형, 통틀어 8가지였어요.', TYPE_LINES, '빈칸 추론과 함의 추론은 두 교재에 다 나와요.'],
  },
  {
    user: '유형들 보여줘',
    say: ['8가지 유형은 이래요.', TYPE_LINES],
  },
  {
    user: '카드 형태로 보기좋게',
    tools: ['메모에 정리했어요 · 중간고사 기출유형 8가지'],
    say: ['카드 모양으로 따로 그려 드리는 건 제가 여기서 바로 해 드릴 수가 없어요. 대신 메모에 정리해 뒀어요.'],
    done: { title: '메모에 정리해 뒀어요', name: '중간고사 기출유형 8가지', note: TYPE_LINES },
  },
  {
    user: '다른카드로',
    say: ['지금은 메모 카드 한 가지로만 보여 드릴 수 있어요. 교재별로 나눠서 다시 적어 드릴까요?'],
  },
]

/* ---------------------------------------------------------------- 장면 2~5: 우리 일에서 카드가 쓰일 곳 */

const OUR_SCENES = [
  {
    id: 'compare', side: '수업', title: '세 학교의 기출을 견준다',
    why: '항목마다 값이 셋이라 글로 적으면 아홉 줄이 넘는다. 표가 맞는 자리다.',
    turns: [{
      user: '청라고, 초은고, 해원고 2학년 기출이 어떻게 달랐지?',
      tools: ['기억해 둔 기출 분석 3개를 확인했어요'],
      say: ['세 학교의 지난 중간고사를 나란히 놓았어요.'],
      cards: [{
        title: '2학년 1학기 중간 기출 비교', icon: 'brain', summary: '기억해 둔 기출 분석 기준',
        blocks: [
          { type: 'table', columns: ['', '청라고', '초은고', '해원고'], rows: [
            ['문항 수', '28', '25', '30'],
            ['서답형', '없음', '5문항', '없음'],
            ['외부 지문', '40%', '10%', '20%'],
            ['많이 나온 유형', '빈칸 추론', '어법', '어순 배열'],
            ['난이도', '중상', '중', '상']] },
          { type: 'note', text: '서답형이 있는 곳은 초은고뿐이에요.' },
        ],
      }],
      after: ['해원고 기출로 동형모의고사를 준비해 둘까요?'],
    }],
  },
  {
    id: 'made', side: '수업', title: '이번 주에 만든 자료를 다시 본다',
    why: '자료마다 범위, 유형, 난이도가 따로 있다. 줄에는 이름과 날짜만 두고 나머지는 눌러서 본다.',
    turns: [{
      user: '이번 주에 만든 자료 뭐 있었지?',
      tools: ['뚝딱에서 만든 자료를 확인했어요'],
      say: ['이번 주에 만든 자료는 네 개예요.'],
      cards: [{
        title: '이번 주에 만든 자료', icon: 'clip', summary: '12/7(월)부터 오늘까지',
        blocks: [{ type: 'rows', show: 3, items: [
          { title: '3과 본문 변형문제', sub: '12/9(수) · 해원고 2학년', value: '20문항',
            detail: [{ type: 'table', rows: [['범위', '영어Ⅰ 3과 본문 4개'], ['유형', '빈칸 추론 8 · 어법 6 · 어순 배열 6'], ['난이도', '상 8 · 중 12'], ['폴더', '해원고 2학년']] }] },
          { title: '3과 워크북', sub: '12/8(화) · 해원고 2학년', value: '4지문',
            detail: [{ type: 'table', rows: [['범위', '영어Ⅰ 3과 본문 4개'], ['구성', '단어 시험 · 빈칸 채우기'], ['폴더', '해원고 2학년']] }] },
          { title: '11월 모의고사 오답 변형', sub: '12/8(화) · 청라고 2학년', value: '12문항',
            detail: [{ type: 'table', rows: [['범위', '11월 모의고사 31~34번'], ['유형', '빈칸 추론 12'], ['난이도', '상 12'], ['폴더', '청라고 2학년']] }] },
          { title: '2과 본문 변형문제', sub: '12/7(월) · 초은고 2학년', value: '16문항',
            detail: [{ type: 'table', rows: [['범위', '영어Ⅰ 2과 본문 3개'], ['유형', '어법 8 · 주제파악 4 · 제목 4'], ['난이도', '중 16'], ['폴더', '초은고 2학년']] }] },
        ] }],
      }],
      after: ['PDF 로 받으실 자료가 있으면 이름만 말씀해 주세요.'],
    }],
  },
  {
    id: 'places', side: '일반', title: '찾아 준 가게 후보를 고른다',
    why: '후보는 번호를 붙인다(선생님이 "2번으로"라고 고른다). 가격, 분위기, 예약은 눌러서 본다. 가게 이름은 목업용으로 지었다.',
    turns: [{
      user: '토요일 저녁에 서촌에서 와인 마실 만한 곳 찾아줘',
      tools: ['웹에서 찾아봤어요'],
      say: ['서촌에서 토요일 저녁에 가실 만한 와인바 세 곳이에요.'],
      cards: [{
        title: '서촌 와인바 후보', icon: 'search', summary: '토요일 저녁 영업 · 걸어서 10분 안',
        blocks: [{ type: 'rows', numbered: true, items: [
          { title: '누하 셀러', sub: '내추럴 와인 · 조용한 편', value: '잔 1.4만~',
            detail: [{ type: 'table', rows: [['영업', '17:00 ~ 24:00'], ['예약', '전화 예약 · 2명 자리 있음'], ['안주', '치즈 플레이트, 뇨끼']] }] },
          { title: '옥인동 포도', sub: '와인과 한식 안주 · 북적이는 편', value: '잔 1.2만~',
            detail: [{ type: 'table', rows: [['영업', '18:00 ~ 01:00'], ['예약', '받지 않음 · 19시 전이면 바로 앉음'], ['안주', '육전, 들기름 막국수']] }] },
          { title: '통인 바', sub: '칵테일도 있음 · 바 자리 위주', value: '잔 1.6만~',
            detail: [{ type: 'table', rows: [['영업', '19:00 ~ 02:00'], ['예약', '앱 예약 · 20시 이후 자리 있음'], ['안주', '올리브, 살라미']] }] },
        ] }],
      }],
      after: ['번호로 말씀해 주시면 토요일 일정에 넣어 둘게요.'],
    }],
  },
  {
    id: 'week', side: '일반', title: '이번 주 일정을 훑는다',
    why: '날짜별로 묶어 훑어보는 목록이다. 겹치는 곳은 덧붙이는 말로 먼저 짚는다.',
    turns: [{
      user: '이번 주 남은 일정 정리해줘',
      tools: ['일정 7개를 확인했어요'],
      say: ['오늘부터 일요일까지 일정이 일곱 개예요.'],
      cards: [{
        title: '이번 주 남은 일정', icon: 'calendar', summary: '12/9(수) ~ 12/13(일)',
        blocks: [
          { type: 'list', items: [
            { title: '12/9(수)', text: '16:00 2학년 보충\n19:00 학부모 상담' },
            { title: '12/10(목)', text: '15:00 치과\n18:00 교과 회의\n19:30 대학 동기 저녁' },
            { title: '12/12(토)', text: '10:00 기말 대비 특강' },
            { title: '12/13(일)', text: '13:00 지수 결혼식' }] },
          { type: 'note', text: '목요일은 회의가 끝나고 저녁 약속까지 30분이에요.' },
        ],
      }],
      after: ['목요일 저녁 약속을 20시로 미루는 초대를 준비할까요?'],
    }],
  },
]

/* ---------------------------------------------------------------- 장면 6~8: 카드 없이 답하는 곳 */

const TEXT_SCENES = [
  {
    id: 'fact', title: '사실 하나를 묻는다',
    why: '답이 한 문장이다. 카드로 싸면 읽을 것이 늘어난다.',
    turns: [{ user: '내일 첫 일정 몇 시지?', tools: ['일정 3개를 확인했어요'], say: ['내일 첫 일정은 15시 치과예요.'] }],
  },
  {
    id: 'heart', title: '마음을 털어놓는다',
    why: '정리할 내용이 아니라 받아 줄 말이다. 카드는 말을 서류처럼 만든다.',
    turns: [{ user: '오늘 학부모 상담이 두 시간이나 걸려서 진이 다 빠졌어', say: ['두 시간이면 정말 지치셨겠어요. 오늘 남은 일정은 없으니 푹 쉬셔도 돼요.'] }],
  },
  {
    id: 'did', title: '일을 시킨다',
    why: '비서가 한 일은 지금도 카드가 붙는다. 이 카드는 새 도구가 아니라 일정 도구가 붙인다.',
    turns: [{ user: '내일 15시에 치과 넣어줘', tools: ['캘린더에 넣었어요 · 치과 12/10(목) 15:00~16:00'], say: ['넵 선생님! 내일 15시에 치과 넣어 뒀어요.'],
              done: { title: '캘린더에 넣었어요', rows: [['일정', '치과'], ['언제', '12/10(목) 15:00 ~ 16:00']], undo: true } }],
  },
]

/* ---------------------------------------------------------------- 부품 견본 */

const PART_SAMPLES = [
  { part: '카드 머리', field: 'title, icon, summary', use: '카드마다 있다. 무엇을 담은 카드인지와 무엇을 기준으로 한 내용인지 알려 준다.',
    card: { title: '2학년 1학기 중간 기출', icon: 'brain', summary: '기억해 둔 기출 분석 기준', blocks: [{ type: 'note', text: '아래에 부품이 놓인다.' }] } },
  { part: '표', field: 'type: table', use: '항목마다 값이 둘 넘게 있어 견줘 볼 때. 열은 넷까지다.',
    card: { title: '표', blocks: [{ type: 'table', columns: ['유형', '블루', '레드'], rows: [['빈칸 추론', '2문제', '2문제'], ['어법', '–', '2문제']] }] } },
  { part: '목록', field: 'type: list', use: '위에서 아래로 훑어볼 때. 번호를 붙일 수 있고, 길면 몇 개만 먼저 보인다.',
    card: { title: '목록', blocks: [{ type: 'list', numbered: true, show: 2, items: [{ title: '주제파악', text: '블루 2문제' }, { title: '제목', text: '블루 2문제' }, { title: '요약문 완성', text: '블루 1문제' }] }] } },
  { part: '눌러 보는 줄', field: 'type: rows', use: '하나씩 들어가 볼 때. 줄에는 이름과 한 줄만 두고, 누르면 표, 목록, 덧붙이는 말이 보인다.',
    card: { title: '눌러 보는 줄', blocks: [{ type: 'rows', items: [{ title: '합계', value: '8문제', detail: [{ type: 'table', columns: ['유형', '문제 수'], rows: [['주제파악', '2문제'], ['제목', '2문제']] }] }] }] } },
  { part: '덧붙이는 말', field: 'type: note', use: '표나 목록에서 눈여겨볼 한 가지를 짚을 때.',
    card: { title: '덧붙이는 말', blocks: [{ type: 'note', text: '서답형이 있는 곳은 초은고뿐이에요.' }] } },
]

window.MOCK = { CARD_TOOL, PICKLE_FLOW, PICKLE_FLOW_NOW, OUR_SCENES, TEXT_SCENES, PART_SAMPLES }
