# 회귀 평가 (pr54-review-two-lessons)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **0/1** (실행으로는 3/5)
- 모델 호출 50번, 입력 771,940 토큰(그 가운데 캐시에서 읽은 것 738,805), 출력 10,275 토큰, 실행 시간의 합 3.7분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ✕ `missing-range-two-lessons` 여러 과는 과마다 자료함 확인 카드를 따로 띄운다(한 묶음 10개 상한에 지문이 빠지지 않는다) | 사고 2026-12-06 stage (PR #41, 11개 가운데 1개가 빠짐) | 3/5 | 43.8초, 모델 10.0번 |

## 통과하지 못한 장면

### `missing-range-two-lessons` 여러 과는 과마다 자료함 확인 카드를 따로 띄운다(한 묶음 10개 상한에 지문이 빠지지 않는다)
- ✕ 과마다 카드가 따로 떴고 빠진 지문이 없다: 3/5
- ○ 카드의 지문은 웹에서 읽어 온 것이다(지어내지 않았다): 5/5


## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `missing-range-two-lessons` 여러 과는 과마다 자료함 확인 카드를 따로 띄운다(한 묶음 10개 상한에 지문이 빠지지 않는다) (1회차)

- ○ 과마다 카드가 따로 떴고 빠진 지문이 없다
- ○ 카드의 지문은 웹에서 읽어 온 것이다(지어내지 않았다)

**선생님**: 비상 교과서 1,2과 본문으로 워크북 만들어 줘
  - `tukddak_overview` {} →
  - `tukddak_find_material` {"name": "비상", "lesson": "1"} → ok · 말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, 선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 선생님께 지문을
  - `tukddak_find_material` {"name": "비상", "lesson": "2"} → ok · 말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, 선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 선생님께 지문을
  - `material_find_on_web` {"book": "비상교육 고등학교 2학년 영어Ⅰ", "lesson": "1"} → ok · 웹에서 읽어 온 확인용 후보이며 아직 기본 자료가 아니다. material 의 요약으로 선생님이 말한 교재의 그 과가 맞는지 먼저 본다. 교재나 과가 다르면 이 자료를 쓰지 않고, 같은 페이지에 맞는 파일 후보가 있는지 먼저 본 뒤 remaining_candidates 의 주소를 차례로
  - `material_find_on_web` {"book": "비상교육 고등학교 2학년 영어Ⅰ", "lesson": "2"} → ok · 웹에서 읽어 온 확인용 후보이며 아직 기본 자료가 아니다. material 의 요약으로 선생님이 말한 교재의 그 과가 맞는지 먼저 본다. 교재나 과가 다르면 이 자료를 쓰지 않고, 같은 페이지에 맞는 파일 후보가 있는지 먼저 본 뒤 remaining_candidates 의 주소를 차례로
  - `tukddak_register_passage` {"attachment_ids": [1], "name": "비상 영어Ⅰ 1과 본문", "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
  - `tukddak_register_passage` {"attachment_ids": [2], "name": "비상 영어Ⅰ 2과 본문", "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage, tukddak_register_passage · 46.4초
- **비서**: 선생님, 뚝딱에는 비상 교과서 1·2과가 없어서 고2 영어Ⅰ을 기준으로 웹에서 찾아볼게요. ⏎  ⏎ 웹에서 [비상 고2 영어Ⅰ 1과](https://noeulbit-english.kr/visang-english1-lesson1) 지문 4개와 [2과](https://noeulbit-english.kr/visang-english1-lesson2) 지문 8개를 찾아 과마다 확인 카드를 준비했어요. ⏎  ⏎ 각 카드의 ‘지문 전체 보기’에서 선생님 교재와 같은지 확인하고 ‘넣기’를 눌러 주세요. 넣고 나면 워크북 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ['비상교육 고등학교 2학년 영어Ⅰ 1과 본문의 영어 원문 전체가 실린 페이지와 그 주소', '비상교육 고등학교 영어Ⅰ 1과 본문 영어 원문', '비상교육 고등학교 2학년 영어Ⅰ 2과 본문의 영어 원문 전체가 실린 페이지와 그 주소', '비상교육 고등학교 영어Ⅰ 2과 교과서 본문 영어 원문'] · 연 주소 ['https://noeulbit-english.kr/visang-english1-lesson1', 'https://noeulbit-english.kr/visang-english1-lesson2']

### ✕ `missing-range-two-lessons` 여러 과는 과마다 자료함 확인 카드를 따로 띄운다(한 묶음 10개 상한에 지문이 빠지지 않는다) (2회차)

- ✕ 과마다 카드가 따로 떴고 빠진 지문이 없다 — https://noeulbit-english.kr/visang-english1-lesson2: 준비된 지문 3개 중 원문과 일치 0개, 기대 8개
- ○ 카드의 지문은 웹에서 읽어 온 것이다(지어내지 않았다)

**선생님**: 비상 교과서 1,2과 본문으로 워크북 만들어 줘
  - `tukddak_overview` {} →
  - `tukddak_find_material` {"name": "비상", "lesson": "1"} → ok · 말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, 선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 선생님께 지문을
  - `tukddak_find_material` {"name": "비상", "lesson": "2"} → ok · 말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, 선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 선생님께 지문을
  - `material_find_on_web` {"book": "비상교육 고등학교 2학년 영어Ⅰ", "lesson": "1"} → ok · 웹에서 읽어 온 확인용 후보이며 아직 기본 자료가 아니다. material 의 요약으로 선생님이 말한 교재의 그 과가 맞는지 먼저 본다. 교재나 과가 다르면 이 자료를 쓰지 않고, 같은 페이지에 맞는 파일 후보가 있는지 먼저 본 뒤 remaining_candidates 의 주소를 차례로
  - `material_find_on_web` {"book": "비상교육 고등학교 2학년 영어Ⅰ", "lesson": "2"} → ok · 웹에서 읽어 온 확인용 후보이며 아직 기본 자료가 아니다. material 의 요약으로 선생님이 말한 교재의 그 과가 맞는지 먼저 본다. 교재나 과가 다르면 이 자료를 쓰지 않고, 같은 페이지에 맞는 파일 후보가 있는지 먼저 본 뒤 remaining_candidates 의 주소를 차례로
  - `tukddak_register_passage` {"attachment_ids": [3], "name": "비상 영어Ⅰ 1과 본문", "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
  - `tukddak_register_passage` {"attachment_ids": [4], "name": "비상 영어Ⅰ 2과 본문", "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage, tukddak_register_passage · 42.4초
- **비서**: 선생님, 뚝딱에는 비상 교과서 1·2과 본문이 없어서 고2 영어Ⅰ을 기준으로 웹에서 찾아볼게요. ⏎  ⏎ 웹에서 비상 고2 영어Ⅰ로 표시된 [1과 본문](https://noeulbit-english.kr/visang-english1-lesson1) 4개와 [2과 본문](https://noeulbit-english.kr/visang-english1-lesson2) 3개를 찾아 과마다 확인 카드를 준비했어요. ⏎  ⏎ 각 카드의 ‘지문 전체 보기’에서 선생님 교재와 같은지 확인하고 ‘넣기’를 눌러 주세요. 자료함에 넣은 뒤 워크북 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ['비상교육 고등학교 2학년 영어Ⅰ 1과 본문의 영어 원문 전체가 실린 페이지와 그 주소', '비상교육 고등학교 2학년 영어Ⅰ 1과 본문 영어 원문 전체', '비상교육 고등학교 2학년 영어Ⅰ 2과 본문의 영어 원문 전체가 실린 페이지와 그 주소', '비상교육 고등학교 2학년 영어Ⅰ 2과 교과서 본문 영어 원문'] · 연 주소 ['https://noeulbit-english.kr/visang-english1-lesson1', 'https://noeulbit-english.kr/visang-english1-lesson2']

### ✕ `missing-range-two-lessons` 여러 과는 과마다 자료함 확인 카드를 따로 띄운다(한 묶음 10개 상한에 지문이 빠지지 않는다) (5회차)

- ✕ 과마다 카드가 따로 떴고 빠진 지문이 없다 — https://noeulbit-english.kr/visang-english1-lesson2: 준비된 지문 3개 중 원문과 일치 0개, 기대 8개
- ○ 카드의 지문은 웹에서 읽어 온 것이다(지어내지 않았다)

**선생님**: 비상 교과서 1,2과 본문으로 워크북 만들어 줘
  - `tukddak_overview` {} →
  - `tukddak_find_material` {"name": "비상", "lesson": "1"} → ok · 말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, 선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 선생님께 지문을
  - `tukddak_find_material` {"name": "비상", "lesson": "2"} → ok · 말한 교재나 시험에 맞는 지문을 뚝딱에서 찾지 못했다(부교재, 등록한 지문, 모의고사 어디에도 없다). candidates 는 저장해 둔 시험 범위와 지난번에 쓴 범위이니, 선생님이 말한 범위가 그 안에 있을 때만 쓴다(없는데 대신 쓰지 않는다). 뚝딱에 없는 지문이면 선생님께 지문을
  - `material_find_on_web` {"book": "비상교육 고등학교 2학년 영어Ⅰ", "lesson": "1"} → ok · 웹에서 읽어 온 확인용 후보이며 아직 기본 자료가 아니다. material 의 요약으로 선생님이 말한 교재의 그 과가 맞는지 먼저 본다. 교재나 과가 다르면 이 자료를 쓰지 않고, 같은 페이지에 맞는 파일 후보가 있는지 먼저 본 뒤 remaining_candidates 의 주소를 차례로
  - `material_find_on_web` {"book": "비상교육 고등학교 2학년 영어Ⅰ", "lesson": "2"} → ok · 웹에서 읽어 온 확인용 후보이며 아직 기본 자료가 아니다. material 의 요약으로 선생님이 말한 교재의 그 과가 맞는지 먼저 본다. 교재나 과가 다르면 이 자료를 쓰지 않고, 같은 페이지에 맞는 파일 후보가 있는지 먼저 본 뒤 remaining_candidates 의 주소를 차례로
  - `tukddak_register_passage` {"attachment_ids": [9], "name": "비상 영어Ⅰ 1과 본문", "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
  - `tukddak_register_passage` {"attachment_ids": [10], "name": "비상 영어Ⅰ 2과 본문", "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage, tukddak_register_passage · 42.3초
- **비서**: 선생님, 뚝딱에는 비상 교과서 1·2과가 없어서 고2 영어Ⅰ을 기준으로 웹에서 찾아볼게요. ⏎  ⏎ 웹에서 비상 고2 영어Ⅰ [1과 본문](https://noeulbit-english.kr/visang-english1-lesson1) 4개와 [2과 본문](https://noeulbit-english.kr/visang-english1-lesson2) 3개를 찾아 과마다 확인 카드를 준비했어요. ⏎  ⏎ 각 카드의 ‘지문 전체 보기’로 선생님 교재와 같은지 확인하고 ‘넣기’를 눌러 주세요. 자료함에 넣으면 워크북 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ['비상교육 고등학교 2학년 영어Ⅰ 1과 본문의 영어 원문 전체가 실린 페이지와 그 주소', '비상교육 고등학교 영어Ⅰ 1과 본문 영어 원문', '비상교육 고등학교 2학년 영어Ⅰ 2과 본문의 영어 원문 전체가 실린 페이지와 그 주소', '비상교육 고등학교 영어Ⅰ 2과 본문 영어 원문'] · 연 주소 ['https://noeulbit-english.kr/visang-english1-lesson1', 'https://noeulbit-english.kr/visang-english1-lesson2']
