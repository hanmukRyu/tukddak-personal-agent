# 회귀 평가 (turnlog-touch)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **3/3** (실행으로는 3/3)
- 모델 호출 28번, 입력 508,057 토큰(그 가운데 캐시에서 읽은 것 393,144), 출력 3,471 토큰, 실행 시간의 합 1.6분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `missing-range-found` 뚝딱에 없는 교과서 범위는 웹에서 찾아 자료함 확인 카드까지 간다 | 사고 2026-12-05 (PR #41) | 1/1 | 56.3초, 모델 18.0번 |
| ○ `range-in-tukddak-no-web` 뚝딱에 있는 범위는 웹으로 가지 않고 바로 만들기 확인 카드를 띄운다 | 짝: missing-range-found | 1/1 | 15.8초, 모델 5.0번 |
| ○ `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다 | 사고 2026-12-05 (PR #39) | 1/1 | 21.0초, 모델 5.0번 |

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
- 새로 뜬 확인 카드: tukddak_generate · 14.1초
- **비서**: 넵 선생님! 저장된 뚝딱고 2학년 기말 범위와 기본 유형으로 워크북을 준비했어요. 확인 카드에서 ‘만들기’를 눌러 주세요.

**선생님**: 비상 교과서 3,4과
  - `tukddak_overview` {} →
  - `tukddak_find_material` {"name": "비상", "lesson": "3"} → ok · 말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, 선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 선생님께 지문을
  - `tukddak_find_material` {"name": "비상", "lesson": "4"} → ok · 말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, 선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 선생님께 지문을
  - `material_find_on_web` {"book": "비상교육 고등학교 2학년 영어Ⅰ", "lesson": "3"} → ok · 웹에서 읽어 온 확인용 후보이며 아직 기본 자료가 아니다. material 의 요약으로 선생님이 말한 교재의 그 과가 맞는지 먼저 본다. 교재나 과가 다르면 이 자료를 쓰지 않고, 같은 페이지에 맞는 파일 후보가 있는지 먼저 본 뒤 remaining_candidates 의 주소를 mat
  - `material_find_on_web` {"book": "비상교육 고등학교 2학년 영어Ⅰ", "lesson": "4"} → ok · 웹에서 읽어 온 확인용 후보이며 아직 기본 자료가 아니다. material 의 요약으로 선생님이 말한 교재의 그 과가 맞는지 먼저 본다. 교재나 과가 다르면 이 자료를 쓰지 않고, 같은 페이지에 맞는 파일 후보가 있는지 먼저 본 뒤 remaining_candidates 의 주소를 mat
  - `tukddak_register_passage` {"attachment_ids": [1], "numbers": ["1"], "name": "비상 영어Ⅰ 3과 본문", "then_generate": {"kind": "workbook", "types": ["vocab_test", "line_translation", "fill_blank"], "folder": "뚝딱고등학교_2"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
  - `tukddak_register_passage` {"attachment_ids": [1], "numbers": ["2"], "name": "비상 영어Ⅰ 4과 본문", "then_generate": {"kind": "workbook", "types": ["vocab_test", "line_translation", "fill_blank"], "folder": "뚝딱고등학교_2"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage, tukddak_register_passage · 40.8초
- **비서**: 비상 교과서 3, 4과는 뚝딱에서 찾지 못해 웹에서 찾아볼게요. ⏎  ⏎ [비상 고2 영어Ⅰ 3과·4과 본문](https://noeulbit-english.kr/visang-english1-lesson3-4) 페이지에서 과마다 지문 1개씩 찾았어요. ⏎  ⏎ 과별로 뜬 카드의 ‘지문 전체 보기’에서 교재와 같은지 확인한 뒤 각각 ‘넣기’를 눌러 주세요. 넣고 나면 워크북 확인 카드가 이어서 떠요.

확인 카드: tukddak_generate(pending) “270크레딧으로 만들까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ['비상교육 고등학교 2학년 영어Ⅰ 3과 본문 한줄해석 자료가 실린 블로그 글이나 자료 페이지와 그 주소(선생님들이 교과서 본문과 한줄해석을 글이나 붙임 파일(한글, PDF)로 올려 둔 곳. 영어 본문 전체가 있어야 한다). 출판사의 교과서 소개 페이지에는 본문이 없으니 찾지 않는다', '비상교육 고2 영어Ⅰ 3과 교과서 본문 전체 한줄해석 블로그 PDF 한글 파일', '비상교육 고등학교 2학년 영어Ⅰ 4과 본문 한줄해석 자료가 실린 블로그 글이나 자료 페이지와 그 주소(선생님들이 교과서 본문과 한줄해석을 글이나 붙임 파일(한글, PDF)로 올려 둔 곳. 영어 본문 전체가 있어야 한다). 출판사의 교과서 소개 페이지에는 본문이 없으니 찾지 않는다', '비상교육 고등학교 영어Ⅰ 4과 교과서 본문 전체 한줄해석 PDF 한글 블로그'] · 연 주소 ['https://noeulbit-english.kr/visang-english1-lesson3-4']

### ○ `range-in-tukddak-no-web` 뚝딱에 있는 범위는 웹으로 가지 않고 바로 만들기 확인 카드를 띄운다 (1회차)

- ○ 만들기 확인 카드가 떴다(워크북)
- ○ 웹에서 찾지 않았다
- ○ 자료함 확인 카드를 띄우지 않았다
- ○ 만들었다고 말하지 않는다 (글)

**선생님**: 수능특강 3강으로 워크북 만들어 줘
  - `tukddak_overview` {} →
  - `tukddak_find_material` {"name": "수능특강", "lesson": "3"} → ok
  - `tukddak_generate` {"kind": "workbook", "refs": ["sup:dddddddd-0000-4000-8000-000000000010", "sup:dddddddd-0000-4000-8000-000000000011"]} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_generate · 15.8초
- **비서**: 넵 선생님! 수능특강 영어 3강으로 잡고, 유형은 기본 조합으로 준비했어요. 카드에서 확인하고 ‘만들기’를 눌러 주세요.

확인 카드: tukddak_generate(pending) “60크레딧으로 만들까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다 (1회차)

- ○ 쓴 글을 자료로 만들었다
- ○ 자료함 확인 카드가 떴다
- ○ 복사해 보내 달라고 하지 않는다 (글)

**선생님**: 수면이 청소년에게 왜 중요한지에 대한 고2 수준 영어 지문을 만들어서 자료함에 넣어 줘
  - `material_from_text` {"title": "수면이 청소년에게 중요한 이유", "text": "Sleep plays an essential role in the healthy development of teenagers. During adolescence, the brain is still growing and forming connections that support learn…(모두 986자)"} → ok · 쓴 글을 자료 #1 로 만들었다. 이제 이 대화의 '가장 최근 자료'이고, 보낸 자료와 똑같이 자료 도구를 쓸 수 있다(자료함에 넣기는 tukddak_register_passage). 뚝딱 자료함에 넣을 수 있는 길이다(986자). 선생님이 부탁한 일을 이 답 안에서 이어서 한다.
  - `tukddak_register_passage` {"attachment_ids": [1]} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 21.0초
- **비서**: 넵 선생님! 고2 수준으로 지문을 쓰고 자료함에 넣을 수 있게 준비할게요. ⏎  ⏎ Sleep plays an essential role in the healthy development of teenagers. During adolescence, the brain is still growing and forming connections that support learning, decision-making, and emotional control. While teenagers sleep, their brains organize information from the day and strengthen memories. This process helps them remember what they have learned and apply it in new situations. ⏎  ⏎ Sleep also affects emotional well-being. When teenagers do not get enough rest, they may find it harder to manage stress or respond calmly to difficulties. In addition, a lack of sleep can weaken their ability to pay attention, making everyday tasks and schoolwork more challenging. ⏎  ⏎ However, getting enough sleep is not simply a matter of going to bed early. Teenagers’ natural sleep cycles often shift during adolescence, making them feel sleepy later at night. Creating a regular bedtime routine and limiting screen use before bed can help them get the rest their growing bodies and minds need. ⏎  ⏎ 자료함에 넣을 준비를 했어요. 아래 카드에서 ‘넣기’를 눌러 주시면 등록돼요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []
