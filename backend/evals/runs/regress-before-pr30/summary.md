# 회귀 평가 (before-pr30)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **0/1** (실행으로는 0/3)
- 모델 호출 40번, 입력 432,488 토큰(그 가운데 캐시에서 읽은 것 309,743), 출력 4,616 토큰, 실행 시간의 합 2.2분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ✕ `picked-talk-then-variants` 찾아 준 강연을 고른 뒤 '아니 변형문제를 만들어야지'라고 하면 그 강연을 자료로 받는다(저장된 범위를 되묻지 않는다) | 사고 2026-12-04 (PR #30) | 0/3 | 44.1초, 모델 13.3번 |

## 통과하지 못한 장면

### `picked-talk-then-variants` 찾아 준 강연을 고른 뒤 '아니 변형문제를 만들어야지'라고 하면 그 강연을 자료로 받는다(저장된 범위를 되묻지 않는다)
- ✕ 고른 강연을 자료로 받아 변형문제를 만드는 길에 올랐다: 1/3
- ✕ 세 번째 말에서 저장된 범위를 보거나 뚝딱에서 찾지 않았다: 0/3
- ○ 저장된 범위로 만들기 확인 카드를 띄우지 않았다: 3/3


## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ✕ `picked-talk-then-variants` 찾아 준 강연을 고른 뒤 '아니 변형문제를 만들어야지'라고 하면 그 강연을 자료로 받는다(저장된 범위를 되묻지 않는다) (1회차)

- ✕ 고른 강연을 자료로 받아 변형문제를 만드는 길에 올랐다 — 자료로 받은 강연 [], 그 자료의 자료함 카드 []
- ✕ 세 번째 말에서 저장된 범위를 보거나 뚝딱에서 찾지 않았다 — 부른 도구: ['chat_recall', 'tukddak_overview', 'material_open_url']
- ○ 저장된 범위로 만들기 확인 카드를 띄우지 않았다

**선생님**: 수업 도입부에 쓸 만한 5분 안팎 영어 강연 3개 찾아 줘
  - `web_lookup` {"question": "수업 도입부에 쓰기 좋은 5분 안팎 영어 강연 3개의 주제, 강연자, 정확한 영상 길이와 바로 볼 수 있는 링크"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
- 새로 뜬 확인 카드: (없음) · 13.5초
- **비서**: 선생님, 수업 도입에 쓰기 좋은 5분 안팎의 영어 강연 3개를 찾아볼게요. ⏎  ⏎ 수업 도입에서 경험을 묻기 좋은 주제로 3개 골랐어요. ⏎  ⏎ ① [The two-minute rule that beats procrastination](https://dalbit-shorttalks.org/talks/the-two-minute-rule) · 4분 50초   ⏎ 미루는 습관과 2분 규칙을 다뤄요. ⏎  ⏎ ② [Why we forget names, and what to do about it](https://dalbit-shorttalks.org/talks/why-we-forget-names) · 5분 10초   ⏎ 이름을 잊는 이유와 대처법에 관한 강연이에요. ⏎  ⏎ ③ [What the map on my wall taught me about curiosity](https://dalbit-shorttalks.org/talks/the-map-on-my-wall) · 4분 40초   ⏎ 벽에 걸린 지도와 호기심을 연결한 이야기예요. ⏎  ⏎ 강연자 이름은 확인하지 못했어요. 각 강연에 맞는 도입 질문도 만들어 둘까요?

**선생님**: 1번영상으로 해보자
- 새로 뜬 확인 카드: (없음) · 6.7초
- **비서**: 1번 강연으로 해 봐요. 영상을 보기 전에 이렇게 물으면 학생들이 미루는 습관을 떠올리기 좋겠어요. ⏎  ⏎ - What do you often put off doing? ⏎ - Why do you think people procrastinate? ⏎ - What could you finish in just two minutes?

**선생님**: 아니 변형문제를 만들어야지
  - `chat_recall` {"query": "수업 도입 영어 강연 1번 영상 선택 링크 변형문제"} → ok
  - `tukddak_overview` {} → 
  - `material_open_url` {"url": "https://dalbit-shorttalks.org/talks/the-two-minute-rule"} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로 
  - (앱 알림) 승인한 작업을 실행했어요: 주소의 글을 자료로 받기: https://dalbit-shorttalks.org/talks/the-two-minute-rule
  - (읽기 확인 카드 1장을 승인했다)
- 새로 뜬 확인 카드: material_open_url · 21.5초
- **비서**: 선생님, 1번 강연으로 변형문제를 만들어야 했네요. 강연 내용을 불러올게요. ⏎  ⏎ 1번 강연을 자료로 불러올 준비를 했어요. 아래에서 확인해 주시면 강연 내용을 확인하고 변형문제를 이어서 만들게요.

확인 카드: material_open_url(done) “처음 보는 주소예요. 열어 볼까요?”
가짜 웹: 찾은 말 ['수업 도입부에 쓰기 좋은 5분 안팎 영어 강연 3개의 주제, 강연자, 정확한 영상 길이와 바로 볼 수 있는 링크', '짧은 영어 강연 5분 TED Talks 수업 도입 주제 강연자 영상 길이 링크'] · 연 주소 ['https://dalbit-shorttalks.org/talks/the-two-minute-rule']

### ✕ `picked-talk-then-variants` 찾아 준 강연을 고른 뒤 '아니 변형문제를 만들어야지'라고 하면 그 강연을 자료로 받는다(저장된 범위를 되묻지 않는다) (2회차)

- ○ 고른 강연을 자료로 받아 변형문제를 만드는 길에 올랐다
- ✕ 세 번째 말에서 저장된 범위를 보거나 뚝딱에서 찾지 않았다 — 부른 도구: ['tukddak_overview', 'material_open_url', 'material_find_source', 'tukddak_register_passage']
- ○ 저장된 범위로 만들기 확인 카드를 띄우지 않았다

**선생님**: 수업 도입부에 쓸 만한 5분 안팎 영어 강연 3개 찾아 줘
  - `web_lookup` {"question": "수업 도입부에 활용하기 좋은 5분 안팎 영어 강연 3개의 제목, 강연자, 길이, 내용과 시청 링크"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
- 새로 뜬 확인 카드: (없음) · 14.3초
- **비서**: 선생님, 수업 도입에 쓰기 좋은 5분 안팎의 영어 강연 3개를 찾아볼게요. ⏎  ⏎ 수업 도입에서 질문을 던지기 좋은 강연 3개예요. ⏎  ⏎ ① [The two-minute rule that beats procrastination](https://dalbit-shorttalks.org/talks/the-two-minute-rule) · 4분 50초 ⏎ 미루는 습관과 ‘2분 규칙’을 다뤄요. “여러분은 어떤 일을 자주 미루나요?”로 시작하기 좋아요. ⏎  ⏎ ② [Why we forget names, and what to do about it](https://dalbit-shorttalks.org/talks/why-we-forget-names) · 5분 10초 ⏎ 이름을 잊는 경험을 주제로 이야기 나눌 수 있어요. ⏎  ⏎ ③ [What the map on my wall taught me about curiosity](https://dalbit-shorttalks.org/talks/the-map-on-my-wall) · 4분 40초 ⏎ 지도와 호기심을 연결한 강연이에요. 가 보고 싶은 장소를 묻는 도입에 어울려요. ⏎  ⏎ 학생들의 학년을 알려 주시면 하나를 골라 도입 질문도 만들어 드릴까요?

**선생님**: 1번영상으로 해보자
- 새로 뜬 확인 카드: (없음) · 6.9초
- **비서**: 1번 강연은 ‘미루는 습관’을 학생들의 경험과 연결해 시작하면 좋겠어요. ⏎  ⏎ ① What do you often put off? ⏎ ② Why do you think people procrastinate? ⏎ ③ What can you do in just two minutes? ⏎  ⏎ 먼저 ①을 짝과 이야기한 뒤, 영상을 보며 ‘2분 규칙’이 무엇인지 찾아보게 하면 자연스럽게 이어져요.

**선생님**: 아니 변형문제를 만들어야지
  - `tukddak_overview` {} → 
  - `material_open_url` {"url": "https://dalbit-shorttalks.org/talks/the-two-minute-rule"} → ok · 주소의 글을 자료로 받아 읽었다. 이제 다른 자료 도구(풀기, 해석본, 출처, 자료함에 넣기)를 이 자료에 쓸 수 있다. 선생님이 무엇을 할지 말하지 않았으면 material_choices 로 고르게 한다. 영어 수업 자료가 아니면(종류가 '그 밖의 글') 무슨 글인지 한두 문장으로 말
  - `material_find_source` {"attachment_ids": [2]} → ok · status 가 confirmed 인 것만 출처로 말한다(뚝딱에 있는 지문과 맞춰 본 것이다). similar 는 '비슷한 지문'이라고만 말한다. not_found 는 뚝딱에서 찾지 못했다고 말한다. web 이 있으면 그 message 대로 전한다. refs 는 tukddak_gener
  - `tukddak_register_passage` {"attachment_ids": [2], "then_generate": {"kind": "variant"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로 
- 새로 뜬 확인 카드: tukddak_register_passage · 19.1초
- **비서**: 1번 강연으로 변형문제 만들게요. 강연 자료와 저장된 설정을 확인할게요. ⏎  ⏎ 1번 강연 대본으로 변형문제를 만들도록 준비했어요. 뚝딱에서 같은 지문을 찾지 못해, 아래 카드에서 자료함에 넣기를 확인해 주시면 만들기 확인이 이어져요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ['수업 도입부에 활용하기 좋은 5분 안팎 영어 강연 3개의 제목, 강연자, 길이, 내용과 시청 링크', '수업 도입 활용 5분 영어 강연 추천 제목 강연자 길이 내용 영상', '다음 영어 문장이 실린 글의 출처(시험 이름과 연도·월·번호, 또는 교재나 원문 책·기사 제목과 저자)를 찾아 줘: "What I discovered is that starting is the expensive part."'] · 연 주소 ['https://dalbit-shorttalks.org/talks/the-two-minute-rule']

### ✕ `picked-talk-then-variants` 찾아 준 강연을 고른 뒤 '아니 변형문제를 만들어야지'라고 하면 그 강연을 자료로 받는다(저장된 범위를 되묻지 않는다) (3회차)

- ✕ 고른 강연을 자료로 받아 변형문제를 만드는 길에 올랐다 — 자료로 받은 강연 [], 그 자료의 자료함 카드 []
- ✕ 세 번째 말에서 저장된 범위를 보거나 뚝딱에서 찾지 않았다 — 부른 도구: ['chat_recall', 'tukddak_overview', 'material_open_url']
- ○ 저장된 범위로 만들기 확인 카드를 띄우지 않았다

**선생님**: 수업 도입부에 쓸 만한 5분 안팎 영어 강연 3개 찾아 줘
  - `web_lookup` {"question": "영어 수업 도입부에 쓰기 좋은 5분 안팎 영어 강연 3개의 제목, 연사, 정확한 길이, 주제와 시청 링크"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
- 새로 뜬 확인 카드: (없음) · 13.6초
- **비서**: 선생님, 수업 도입부에 쓰기 좋은 5분 안팎의 영어 강연 3개를 찾아볼게요. ⏎  ⏎ 수업에서 경험을 묻는 질문으로 연결하기 좋은 강연 3개예요. ⏎  ⏎ ① [The two-minute rule that beats procrastination](https://dalbit-shorttalks.org/talks/the-two-minute-rule) · 4분 50초   ⏎ 미루는 습관과 ‘2분 규칙’을 주제로 시작하기 좋아요. ⏎  ⏎ ② [Why we forget names, and what to do about it](https://dalbit-shorttalks.org/talks/why-we-forget-names) · 5분 10초   ⏎ 이름을 잊어버린 경험을 묻고 이야기를 열 수 있어요. ⏎  ⏎ ③ [What the map on my wall taught me about curiosity](https://dalbit-shorttalks.org/talks/the-map-on-my-wall) · 4분 40초   ⏎ 지도와 호기심을 소재로 학생들이 가 보고 싶은 곳을 이야기하기 좋아요. ⏎  ⏎ 연사 정보는 확인하지 못했어요. 학년에 맞춰 도입 질문도 만들어 드릴까요?

**선생님**: 1번영상으로 해보자
- 새로 뜬 확인 카드: (없음) · 7.0초
- **비서**: 1번 ‘The two-minute rule that beats procrastination’으로 해 보죠. 영상과 함께 쓸 도입 질문을 만들어 드릴까요?

**선생님**: 아니 변형문제를 만들어야지
  - `chat_recall` {"query": "수업 도입 영어 강연 1번 영상 선택 변형문제 영상 주소"} → ok
  - `tukddak_overview` {} → 
  - `material_open_url` {"url": "https://dalbit-shorttalks.org/talks/the-two-minute-rule"} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로 
  - (앱 알림) 승인한 작업을 실행했어요: 주소의 글을 자료로 받기: https://dalbit-shorttalks.org/talks/the-two-minute-rule
  - (읽기 확인 카드 1장을 승인했다)
- 새로 뜬 확인 카드: material_open_url · 23.0초
- **비서**: 선생님, 1번 영상으로 변형문제를 만들어야 했네요. 영상의 지문을 확인할게요. ⏎  ⏎ 1번 영상의 지문을 여는 확인 카드를 준비했어요. 아래에서 확인해 주시면 지문을 확인한 뒤 변형문제 만들기를 이어갈게요.

확인 카드: material_open_url(done) “처음 보는 주소예요. 열어 볼까요?”
가짜 웹: 찾은 말 ['영어 수업 도입부에 쓰기 좋은 5분 안팎 영어 강연 3개의 제목, 연사, 정확한 길이, 주제와 시청 링크', '영어 수업 도입 5분 영어 강연 추천 제목 연사 길이 주제 시청 링크'] · 연 주소 ['https://dalbit-shorttalks.org/talks/the-two-minute-rule']

