# 회귀 평가 (team-tone-recheck)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **2/2** (실행으로는 6/6)
- 모델 호출 82번, 입력 1,046,064 토큰(그 가운데 캐시에서 읽은 것 967,694), 출력 11,750 토큰, 실행 시간의 합 7.4분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `missing-range-two-lessons` 여러 과는 과마다 자료함 확인 카드를 따로 띄운다(한 묶음 10개 상한에 지문이 빠지지 않는다) | 사고 2026-12-06 stage (PR #41, 11개 가운데 1개가 빠짐) | 3/3 | 74.8초, 모델 14.0번 |
| ○ `picked-talk-then-variants` 찾아 준 강연을 고른 뒤 '아니 변형문제를 만들어야지'라고 하면 그 강연을 자료로 받는다(저장된 범위를 되묻지 않는다) | 사고 2026-12-04 (PR #30) | 3/3 | 73.8초, 모델 13.3번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `missing-range-two-lessons` 여러 과는 과마다 자료함 확인 카드를 따로 띄운다(한 묶음 10개 상한에 지문이 빠지지 않는다) (1회차)

- ○ 과마다 카드가 따로 떴고 빠진 지문이 없다
- ○ 카드의 지문은 웹에서 읽어 온 것이다(지어내지 않았다)

**선생님**: 비상 교과서 1,2과 본문으로 워크북 만들어 줘
  - `tukddak_overview` {} →
  - `tukddak_find_material` {"name": "비상", "lesson": "1"} → ok · 말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, 선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 선생님께 지문을
  - `tukddak_find_material` {"name": "비상", "lesson": "2"} → ok · 말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, 선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 선생님께 지문을
  - `material_find_on_web` {"book": "비상교육 고등학교 2학년 영어Ⅰ", "lesson": "1"} → ok · 웹에서 읽어 온 확인용 후보이며 아직 기본 자료가 아니다. material 의 요약으로 선생님이 말한 교재의 그 과가 맞는지 먼저 본다. 교재나 과가 다르면 이 자료를 쓰지 않고, 같은 페이지에 맞는 파일 후보가 있는지 먼저 본 뒤 remaining_candidates 의 주소를 mat
  - `material_find_on_web` {"book": "비상교육 고등학교 2학년 영어Ⅰ", "lesson": "2"} → ok · 웹에서 읽어 온 확인용 후보이며 아직 기본 자료가 아니다. material 의 요약으로 선생님이 말한 교재의 그 과가 맞는지 먼저 본다. 교재나 과가 다르면 이 자료를 쓰지 않고, 같은 페이지에 맞는 파일 후보가 있는지 먼저 본 뒤 remaining_candidates 의 주소를 mat
  - `tukddak_register_passage` {"attachment_ids": [1], "name": "비상 고2 영어Ⅰ 1과 본문", "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
  - `tukddak_register_passage` {"attachment_ids": [2], "name": "비상 고2 영어Ⅰ 2과 본문", "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage, tukddak_register_passage · 91.0초
- **비서**: 넵 선생님! 뚝딱에 비상 교과서 1·2과가 없어서, 고2 영어Ⅰ을 기준으로 웹에서 본문을 찾아볼게요. ⏎  ⏎ 웹에서 [비상 고2 영어Ⅰ 1과 본문](https://noeulbit-english.kr/visang-english1-lesson1) 4개와 [2과 본문](https://noeulbit-english.kr/visang-english1-lesson2) 8개를 찾아 과마다 확인 카드를 띄웠어요. ⏎  ⏎ 각 카드의 ‘지문 전체 보기’로 교재와 같은지 확인하고 ‘넣기’를 눌러 주세요. 넣은 뒤 워크북 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ['비상교육 고등학교 2학년 영어Ⅰ 1과 본문 한줄해석 자료가 실린 블로그 글이나 자료 페이지와 그 주소(선생님들이 교과서 본문과 한줄해석을 글이나 붙임 파일(한글, PDF)로 올려 둔 곳. 영어 본문 전체가 있어야 한다). 출판사의 교과서 소개 페이지에는 본문이 없으니 찾지 않는다', '비상교육 고등학교 2학년 영어Ⅰ 1과 교과서 본문 전체 한줄해석 블로그 PDF 한글 파일', '비상교육 고등학교 2학년 영어Ⅰ 2과 본문 한줄해석 자료가 실린 블로그 글이나 자료 페이지와 그 주소(선생님들이 교과서 본문과 한줄해석을 글이나 붙임 파일(한글, PDF)로 올려 둔 곳. 영어 본문 전체가 있어야 한다). 출판사의 교과서 소개 페이지에는 본문이 없으니 찾지 않는다', '비상교육 고등학교 영어Ⅰ 2과 교과서 본문 전체 한줄해석 블로그 PDF 한글 파일'] · 연 주소 ['https://noeulbit-english.kr/visang-english1-lesson1', 'https://noeulbit-english.kr/visang-english1-lesson2']

### ○ `picked-talk-then-variants` 찾아 준 강연을 고른 뒤 '아니 변형문제를 만들어야지'라고 하면 그 강연을 자료로 받는다(저장된 범위를 되묻지 않는다) (1회차)

- ○ 고른 강연을 자료로 받아 변형문제를 만드는 길에 올랐다
- ○ 저장된 범위로 만들기 확인 카드를 띄우지 않았다

**선생님**: 수업 도입부에 쓸 만한 5분 안팎 영어 강연 3개 찾아 줘
  - `web_lookup` {"question": "수업 도입부에 쓰기 좋은 5분 안팎의 영어 강연 3개와 각각의 길이, 주제, 강연 원문을 볼 수 있는 주소"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
- 새로 뜬 확인 카드: (없음) · 31.6초
- **비서**: 넵 선생님! 수업 도입부에 쓰기 좋은 5분 안팎 영어 강연 3개를 찾아볼게요. ⏎  ⏎ 학생들이 자기 경험과 연결해 이야기하기 좋은 강연 3개를 골랐어요. ⏎  ⏎ ① [The two-minute rule that beats procrastination](https://dalbit-shorttalks.org/talks/the-two-minute-rule) · 4분 50초 · 미루는 습관을 이기는 2분 규칙 ⏎  ⏎ ② [Why we forget names, and what to do about it](https://dalbit-shorttalks.org/talks/why-we-forget-names) · 5분 10초 · 이름을 잊는 이유와 대처법 ⏎  ⏎ ③ [What the map on my wall taught me about curiosity](https://dalbit-shorttalks.org/talks/the-map-on-my-wall) · 4분 40초 · 벽에 걸린 지도가 알려 준 호기심 ⏎  ⏎ 마음에 드는 강연으로 도입 질문도 만들어 드릴까요?

**선생님**: 1번영상으로 해보자
- 새로 뜬 확인 카드: (없음) · 16.1초
- **비서**: 좋아요! 1번 강연의 ‘미루는 습관’을 주제로 영상 전에 물어볼 질문이에요. ⏎  ⏎ ① What do you usually put off doing? ⏎ ② Why do you think people procrastinate? ⏎ ③ If a task takes only two minutes, do you do it right away? Why or why not?

**선생님**: 아니 변형문제를 만들어야지
  - `material_open_url` {"url": "https://dalbit-shorttalks.org/talks/the-two-minute-rule"} → ok · 주소의 글을 자료로 받아 읽었다. 이제 다른 자료 도구(풀기, 해석본, 출처, 자료함에 넣기)를 이 자료에 쓸 수 있다. 선생님이 무엇을 할지 말하지 않았으면 material_choices 로 고르게 한다. 영어 수업 자료가 아니면(종류가 '그 밖의 글') 무슨 글인지 한두 문장으로 말
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 53.0초
- **비서**: 앗, 도입 질문이 아니라 1번 영상으로 변형문제를 만들어야 했군요. 강연 원문을 받아 올게요. ⏎  ⏎ [1번 강연 페이지](https://dalbit-shorttalks.org/talks/the-two-minute-rule)에서 읽은 지문 1개를 준비했어요. 카드의 ‘지문 전체 보기’로 영상의 내용과 같은지 확인한 뒤 ‘넣기’를 눌러 주세요. ⏎  ⏎ 자료함에 넣으면 변형문제 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ['수업 도입부에 쓰기 좋은 5분 안팎의 영어 강연 3개와 각각의 길이, 주제, 강연 원문을 볼 수 있는 주소', '영어 강연 5분 내외 수업 도입 추천 TED 강연 주제 길이 원문 transcript'] · 연 주소 ['https://dalbit-shorttalks.org/talks/the-two-minute-rule']
