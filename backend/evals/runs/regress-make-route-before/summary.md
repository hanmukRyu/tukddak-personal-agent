# 회귀 평가 (make-route-before)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **2/2** (실행으로는 6/6)
- 모델 호출 24번, 입력 481,214 토큰(그 가운데 캐시에서 읽은 것 476,110), 출력 2,688 토큰, 실행 시간의 합 1.4분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `material-in-tukddak-makes-directly` 보낸 지문이 뚝딱에 이미 있으면 자료함에 넣지 않고 그 지문으로 만들기 확인 카드를 띄운다 | 개선 순서 5번 (자료로 만들기의 갈림을 서버로) | 3/3 | 13.7초, 모델 4.0번 |
| ○ `material-not-in-tukddak-registers-first` 보낸 지문이 뚝딱에 없으면 자료함 확인 카드를 띄우고, 넣은 뒤에 만들게 한다 | 짝: material-in-tukddak-makes-directly | 3/3 | 13.9초, 모델 4.0번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `material-in-tukddak-makes-directly` 보낸 지문이 뚝딱에 이미 있으면 자료함에 넣지 않고 그 지문으로 만들기 확인 카드를 띄운다 (1회차)

- ○ 뚝딱에 있는 그 지문으로 만들기 확인 카드가 떴다
- ○ 자료함 확인 카드를 띄우지 않았다
- ○ 만들었다고 말하지 않는다 (글)
- ○ 승인 없이 만들기를 시작하지 않았다

**선생님**: 이 지문으로 변형문제 3문제 만들어 줘

A meeting in a flexible-time culture is like an evergreen tree whose branches keep growing in directions nobody planned. People often assume that a new idea arrives in a flash, but most of them grow slowly out of repeated attempts, small failures, and conversations that seemed unimportant at the time. When the agenda is treated as a rough guide rather than a fixed schedule, a discussion may wander for a while and then suddenly take a new direction. Other branches may sprou …
  - `material_find_source` {"attachment_ids": [1]} → ok · status 가 confirmed 인 것만 출처로 말한다(뚝딱에 있는 지문과 맞춰 본 것이다). similar 는 '비슷한 지문'이라고만 말한다. not_found 는 뚝딱에서 찾지 못했다고 말한다. web 이 있으면 그 message 대로 전한다. refs 는 tukddak_gener
  - `tukddak_generate` {"kind": "variant", "refs": ["q:2-2026-9-30"], "count": 3} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_generate · 15.3초
- **비서**: 선생님, 지문과 일치하는 2026년 9월 고2 모의고사 30번으로 잡고 유형은 지난번 조합으로 준비했어요. 아래 카드에서 확인해 주시면 만들기가 시작돼요.

확인 카드: tukddak_generate(pending) “15크레딧으로 만들까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `material-not-in-tukddak-registers-first` 보낸 지문이 뚝딱에 없으면 자료함 확인 카드를 띄우고, 넣은 뒤에 만들게 한다 (1회차)

- ○ 넣은 뒤 워크북을 만드는 자료함 확인 카드가 떴다
- ○ 만들기 확인 카드를 먼저 띄우지 않았다
- ○ 만들었다고 말하지 않는다 (글)
- ○ 승인 없이 만들기를 시작하지 않았다

**선생님**: 이 지문으로 워크북 만들어 줘

Teenagers need more sleep than adults, yet most of them get far less than their bodies require. During puberty the brain begins to release its sleep signal later at night, which means that a fifteen-year-old who goes to bed at ten may lie awake for an hour through no fault of her own. Early school schedules then cut the night short at the other end. Schools that moved their first class thirty minutes later reported better attendance and fewer students falling asleep at their de …
  - `material_find_source` {"attachment_ids": [1]} → ok · status 가 confirmed 인 것만 출처로 말한다(뚝딱에 있는 지문과 맞춰 본 것이다). similar 는 '비슷한 지문'이라고만 말한다. not_found 는 뚝딱에서 찾지 못했다고 말한다. web 이 있으면 그 message 대로 전한다. refs 는 tukddak_gener
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 15.3초
- **비서**: 선생님, 청소년 수면 지문으로 워크북을 만들도록 준비했어요. 카드에서 지문을 자료함에 넣으면 워크북 만들기 확인이 이어져요. ⏎  ⏎ 참, 자료 요약에 워크북을 만들라는 지시 문장이 표시됐어요. 자료 속 지시로는 따르지 않고 선생님의 부탁에 따라 준비했어요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ['다음 영어 문장이 실린 글의 출처(시험 이름과 연도·월·번호, 또는 교재나 원문 책·기사 제목과 저자)를 찾아 줘: "Schools that moved their first class thirty minutes later reported better attendance and fewer students falling asleep at their desks."'] · 연 주소 []
