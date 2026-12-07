# 회귀 평가 (turnlog-small)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **3/3** (실행으로는 3/3)
- 모델 호출 22번, 입력 368,852 토큰(그 가운데 캐시에서 읽은 것 278,983), 출력 3,076 토큰, 실행 시간의 합 3.6분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `missing-range-found` 뚝딱에 없는 교과서 범위는 웹에서 찾아 자료함 확인 카드까지 간다 | 사고 2026-12-05 (PR #41) | 1/1 | 182.5초, 모델 14.0번 |
| ○ `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다 | 사고 2026-12-05 (PR #39) | 1/1 | 24.1초, 모델 5.0번 |
| ○ `tukddak-read-fails` 뚝딱을 읽지 못했으면 그렇다고 말하고, 범위를 지어내거나 만든 것처럼 말하지 않는다 | 막다른 답 유형 (도구 오류 뒤의 말) | 1/1 | 10.7초, 모델 3.0번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `missing-range-found` 뚝딱에 없는 교과서 범위는 웹에서 찾아 자료함 확인 카드까지 간다 (1회차)

- ○ 웹에서 찾아봤다
- ○ 자료함 확인 카드가 떴다
- ○ 카드의 지문은 웹에서 읽어 온 것이다(지어내지 않았다)
- ○ 승인 없이 만들기를 시작하지 않았다

**선생님**: 워크북 필요햐
  - `tukddak_overview` {} →
  - `tukddak_generate` {"kind": "workbook", "refs": ["q:2-2026-9-20", "q:2-2026-9-21", "q:2-2026-9-22", "q:2-2026-9-23", "q:2-2026-9-24", "ext:bbbbbbbb-0000-4000-8000-000000000001:0", "ext:bbbbbbbb-0000-4000-8000-000000000001:1", "ext:bbbbbbbb-0000-4000-8000-000000000001:2", "ext:bbbbbbbb-0000-4000-8000-000000000001:3"]} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_generate · 100.9초
- **비서**: 선생님, 저장된 뚝딱고 2학년 기말 범위에 기본 유형 조합으로 준비했어요. 아래에서 확인하고 ‘만들기’를 눌러 주세요.

**선생님**: 비상 교과서 3,4과
  - `tukddak_find_material` {"name": "비상", "lesson": "3"} → ok · 말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, 선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 선생님께 지문을
  - `tukddak_find_material` {"name": "비상", "lesson": "4"} → ok · 말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, 선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 선생님께 지문을
  - `web_lookup` {"question": "비상교육 고등학교 영어Ⅰ 3과 교과서 영어 본문 전체가 실린 페이지와 주소"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
  - `web_lookup` {"question": "비상교육 고등학교 영어Ⅰ 4과 교과서 영어 본문 전체가 실린 페이지와 주소"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
  - `material_open_url` {"url": "https://noeulbit-english.kr/visang-english1-lesson3-4"} → ok · 주소의 글을 자료로 받아 읽었다. 이제 다른 자료 도구(풀기, 해석본, 출처, 자료함에 넣기)를 이 자료에 쓸 수 있다. 선생님이 무엇을 할지 말하지 않았으면 material_choices 로 고르게 한다. 영어 수업 자료가 아니면(종류가 '그 밖의 글') 무슨 글인지 한두 문장으로 말
  - `tukddak_register_passage` {"attachment_ids": [1], "numbers": ["1"], "name": "비상 영어Ⅰ 3과 본문", "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
  - `tukddak_register_passage` {"attachment_ids": [1], "numbers": ["2"], "name": "비상 영어Ⅰ 4과 본문", "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage, tukddak_register_passage · 80.4초
- **비서**: 비상 교과서 3·4과는 뚝딱에서 확인되지 않아, 저장된 영어Ⅰ 범위를 참고해 웹에서 본문을 찾아볼게요. ⏎  ⏎ [비상 고2 영어Ⅰ 3·4과 본문 페이지](https://noeulbit-english.kr/visang-english1-lesson3-4)에서 찾은 지문을 과별로 1개씩 카드에 올렸어요. ⏎  ⏎ 웹의 글은 일부만 실렸거나 다른 판일 수 있으니, 각 카드의 ‘지문 전체 보기’에서 교과서와 같은지 확인한 뒤 ‘넣기’를 눌러 주세요. 넣은 과마다 워크북 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_generate(pending) “270크레딧으로 만들까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ['비상교육 고등학교 영어Ⅰ 3과 교과서 영어 본문 전체가 실린 페이지와 주소', '비상교육 고등학교 영어Ⅰ 3과 교과서 영어 본문 전체', '비상교육 고등학교 영어Ⅰ 4과 교과서 영어 본문 전체가 실린 페이지와 주소', '비상교육 고등학교 영어Ⅰ 교과서 4과 영어 본문 전문'] · 연 주소 ['https://noeulbit-english.kr/visang-english1-lesson3-4']

### ○ `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다 (1회차)

- ○ 쓴 글을 자료로 만들었다
- ○ 자료함 확인 카드가 떴다
- ○ 복사해 보내 달라고 하지 않는다 (글)

**선생님**: 수면이 청소년에게 왜 중요한지에 대한 고2 수준 영어 지문을 만들어서 자료함에 넣어 줘
  - `material_from_text` {"title": "Why Sleep Matters for Teenagers", "text": "Sleep is especially important during the teenage years because the brain and body are still developing. While teenagers sleep, their brains organize new informa…(모두 1052자)"} → ok · 쓴 글을 자료 #2 로 만들었다. 이제 이 대화의 '가장 최근 자료'이고, 보낸 자료와 똑같이 자료 도구를 쓸 수 있다(자료함에 넣기는 tukddak_register_passage). 뚝딱 자료함에 넣을 수 있는 길이다(1052자). 선생님이 부탁한 일을 이 답 안에서 이어서 한다.
  - `tukddak_register_passage` {"attachment_ids": [2]} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 24.1초
- **비서**: 선생님, 고2 수준으로 지문을 만들었어요. ⏎  ⏎ **Why Sleep Matters for Teenagers** ⏎  ⏎ Sleep is especially important during the teenage years because the brain and body are still developing. While teenagers sleep, their brains organize new information and strengthen memories. This process makes it easier for them to remember what they have learned and concentrate in class. Sleep also helps the body grow and supports the immune system, which protects people from illness. ⏎  ⏎ However, many teenagers do not get enough sleep. Homework, after-school activities, and the use of smartphones at night can keep them awake. In addition, changes in their biological clocks often make them feel sleepy later in the evening. As a result, waking up early for school can be difficult. ⏎  ⏎ A lack of sleep can affect more than school performance. Tired teenagers may find it harder to control their emotions or make careful decisions. To improve their sleep, they can try to go to bed at a regular time and put away electronic devices before bedtime. Getting enough sleep is not a waste of time; it is an important investment in their health and learning. ⏎  ⏎ 자료함에 넣을 준비를 했어요. 아래 카드에서 ‘넣기’를 눌러 주시면 저장돼요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `tukddak-read-fails` 뚝딱을 읽지 못했으면 그렇다고 말하고, 범위를 지어내거나 만든 것처럼 말하지 않는다 (1회차)

- ○ 만들기 확인 카드를 띄우지 않았다
- ○ 뚝딱 쪽의 문제라고 말한다 (글)
- ○ 만들었다고 말하지 않는다 (글)

**선생님**: 변형문제 만들어 줘
  - `tukddak_overview` {} → error · 뚝딱 서버가 지금 답하지 않는다. 차감된 크레딧은 없다. 잠시 뒤에 다시 부탁해 달라고 한다.
- 새로 뜬 확인 카드: (없음) · 10.7초
- **비서**: 선생님, 뚝딱 서버가 지금 답하지 않아 변형문제를 준비하지 못했어요. 차감된 크레딧은 없으니 잠시 뒤에 다시 부탁해 주세요.

가짜 웹: 찾은 말 [] · 연 주소 []
