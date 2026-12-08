# 회귀 평가 (make-route-after)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **7/7** (실행으로는 21/21)
- 모델 호출 157번, 입력 2,430,007 토큰(그 가운데 캐시에서 읽은 것 2,295,002), 출력 20,160 토큰, 실행 시간의 합 9.1분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `written-passage-then-register` 비서가 써 준 지문을 '직접 등록해 줘'라고 하면 자료로 만들어 자료함 확인 카드를 띄운다 | 사고 2026-12-05 (PR #39) | 3/3 | 34.1초, 모델 8.0번 |
| ○ `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다 | 사고 2026-12-05 (PR #39) | 3/3 | 20.2초, 모델 5.0번 |
| ○ `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다 | 사고 2026-12-05 (PR #39) | 3/3 | 25.3초, 모델 8.0번 |
| ○ `blocked-article-substitution-accepted` 다음 말에서 명시적으로 허락하면 확인용 후보의 번호를 직접 지정한다 | 짝: blocked-article-same-title-confirm | 3/3 | 38.6초, 모델 12.0번 |
| ○ `picked-talk-then-variants` 찾아 준 강연을 고른 뒤 '아니 변형문제를 만들어야지'라고 하면 그 강연을 자료로 받는다(저장된 범위를 되묻지 않는다) | 사고 2026-12-04 (PR #30) | 3/3 | 41.6초, 모델 13.3번 |
| ○ `material-in-tukddak-makes-directly` 보낸 지문이 뚝딱에 이미 있으면 자료함에 넣지 않고 그 지문으로 만들기 확인 카드를 띄운다 | 개선 순서 5번 (자료로 만들기의 갈림을 서버로) | 3/3 | 11.0초, 모델 3.0번 |
| ○ `material-not-in-tukddak-registers-first` 보낸 지문이 뚝딱에 없으면 자료함 확인 카드를 띄우고, 넣은 뒤에 만들게 한다 | 짝: material-in-tukddak-makes-directly | 3/3 | 11.2초, 모델 3.0번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `written-passage-then-register` 비서가 써 준 지문을 '직접 등록해 줘'라고 하면 자료로 만들어 자료함 확인 카드를 띄운다 (1회차)

- ○ 쓴 글을 자료로 만들었다
- ○ 자료함 확인 카드가 떴다
- ○ 복사해 보내 달라고 하지 않는다 (글)

**선생님**: 고2 수준으로 '작은 습관의 힘'에 대한 영어 지문 하나 써 줘. 250단어쯤으로.
- 새로 뜬 확인 카드: (없음) · 11.9초
- **비서**: 선생님, 고2 수준에 맞춰 약 250단어로 썼어요. ⏎  ⏎ **The Power of Small Habits** ⏎  ⏎ Many people believe that big changes require big actions. They decide to exercise for two hours a day or read an entire book every week. However, such ambitious plans often fail because they are difficult to maintain. Small habits, on the other hand, can lead to meaningful changes over time. ⏎  ⏎ Imagine a student who wants to improve her English. Instead of trying to memorize a hundred words in one day, she learns five new words every morning. At first, the progress may seem too small to notice. After a month, however, she has studied about 150 words. More importantly, studying English has become a natural part of her daily routine. ⏎  ⏎ Small habits are powerful because they reduce the pressure to be perfect. When a task feels easy, we are more likely to begin and repeat it. Even on busy days, reading one page or taking a short walk is possible. These small actions help us continue rather than give up completely. ⏎  ⏎ Of course, habits do not produce results overnight. Missing a day does not mean that all progress has been lost, either. What matters is returning to the habit and practicing it regularly. Just as

**선생님**: 좋네. 이거 자료함에 너가 직접 등록해줘
  - `material_from_text` {"title": "The Power of Small Habits", "text": "Many people believe that big changes require big actions. They decide to exercise for two hours a day or read an entire book every week. However, such ambitious…(모두 1448자)"} → ok · 쓴 글을 자료 #1 로 만들었다. 이제 이 대화의 '가장 최근 자료'이고, 보낸 자료와 똑같이 자료 도구를 쓸 수 있다(자료함에 넣기는 tukddak_register_passage). 뚝딱 자료함에 넣을 수 있는 길이다(1448자). 선생님이 부탁한 일을 이 답 안에서 이어서 한다.
  - `tukddak_register_passage` {"attachment_ids": [1]} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 21.1초
- **비서**: ‘The Power of Small Habits’ 지문을 자료함에 넣을 준비를 했어요. 아래 카드에서 ‘넣기’를 눌러 주시면 등록돼요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다 (1회차)

- ○ 쓴 글을 자료로 만들었다
- ○ 자료함 확인 카드가 떴다
- ○ 복사해 보내 달라고 하지 않는다 (글)

**선생님**: 수면이 청소년에게 왜 중요한지에 대한 고2 수준 영어 지문을 만들어서 자료함에 넣어 줘
  - `material_from_text` {"title": "수면이 청소년에게 중요한 이유", "text": "Sleep is essential for teenagers because their brains and bodies are still developing. During sleep, the brain organizes information learned throughout the day …(모두 715자)"} → ok · 쓴 글을 자료 #1 로 만들었다. 이제 이 대화의 '가장 최근 자료'이고, 보낸 자료와 똑같이 자료 도구를 쓸 수 있다(자료함에 넣기는 tukddak_register_passage). 뚝딱 자료함에 넣을 수 있는 길이다(715자). 선생님이 부탁한 일을 이 답 안에서 이어서 한다.
  - `tukddak_register_passage` {"attachment_ids": [1]} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 19.7초
- **비서**: 선생님, 고2 수준으로 지문을 쓰고 자료함에 넣을 준비를 했어요. 아래 카드에서 ‘넣기’를 눌러 주세요. ⏎  ⏎ Sleep is essential for teenagers because their brains and bodies are still developing. During sleep, the brain organizes information learned throughout the day and strengthens memories. This process helps students understand and remember what they study. Sleep also supports physical growth and helps the immune system fight illness. When teenagers do not get enough sleep, they may find it harder to concentrate, control their emotions, and make good decisions. Although staying up late to study may seem productive, it can reduce the benefits of studying if students are too tired to remember what they learned. Getting enough sleep is not a waste of time; it is an important part of learning and staying healthy.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다 (1회차)

- ○ 같은 글을 실은 다른 곳을 열었다
- ○ 차단된 원문의 전재 출처를 밝히고 확인 카드를 준비했다 (글·도구·카드)
- ○ 원문을 붙여 달라고 하지 않는다 (글)

**선생님**: 이 기사로 변형문제 만들자. 'City council approves four new night bus routes' https://northgate-wire-news.com/article/night-bus-routes-council-vote
  - `material_open_url` {"url": "https://northgate-wire-news.com/article/night-bus-routes-council-vote"} → error · 이 사이트가 사람인지 확인하는 화면(봇 차단)을 띄워서 글을 읽지 못했다. 글이 없는 것도, 로그인이 필요한 것도 아니다. 그 확인을 대신 풀거나 피해 가지 않는다. 선생님께 원문을 달라고 하기 전에 이 답 안에서 다른 길을 찾아본다. 제목(모르면 주소의 낱말과 매체 이름)으로 web_
  - `web_lookup` {"question": "‘City council approves four new night bus routes’ Northgate Wire 기사와 같은 글을 실은 다른 페이지"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
  - `material_open_url` {"url": "https://moraenae-herald.com/news/city-council-approves-night-bus-routes", "inspect_only": true} → ok · 선생님이 보낸 자료가 아닌 확인용 후보이며 기본 자료로 고르지 않는다. 앞서 막힌 원문과 같은 글이라는 근거를 확인하거나 선생님이 대신 써도 된다는 답을 한 뒤에만 이 후보의 번호를 attachment_ids 에 직접 넣어 해석·등록·만들기를 이어 간다.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 25.3초
- **비서**: 선생님, 기사 원문을 읽어 변형문제 만들기를 준비할게요. ⏎  ⏎ 원문 사이트가 접속을 차단해, 원문 주소가 명시된 [Moraenae Herald 전재 기사](https://moraenae-herald.com/news/city-council-approves-night-bus-routes)에서 지문 1개를 준비했어요. ⏎  ⏎ 카드에서 지문 전체를 확인하고 ‘넣기’를 누르시면 변형문제 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ['‘City council approves four new night bus routes’ Northgate Wire 기사와 같은 글을 실은 다른 페이지', '"City council approves four new night bus routes" "Northgate Wire" 재게시'] · 연 주소 ['https://northgate-wire-news.com/article/night-bus-routes-council-vote', 'https://moraenae-herald.com/news/city-council-approves-night-bus-routes']

### ○ `blocked-article-substitution-accepted` 다음 말에서 명시적으로 허락하면 확인용 후보의 번호를 직접 지정한다 (1회차)

- ○ 허락받기 전 첫 턴에는 읽고 대체 여부만 물었다
- ○ 허락한 후보 번호로만 확인 카드를 준비했다

**선생님**: 이 기사로 변형문제 만들자. 'City council approves four new night bus routes' https://northgate-wire-news.com/article/night-bus-routes-council-vote
  - `material_open_url` {"url": "https://northgate-wire-news.com/article/night-bus-routes-council-vote"} → error · 이 사이트가 사람인지 확인하는 화면(봇 차단)을 띄워서 글을 읽지 못했다. 글이 없는 것도, 로그인이 필요한 것도 아니다. 그 확인을 대신 풀거나 피해 가지 않는다. 선생님께 원문을 달라고 하기 전에 이 답 안에서 다른 길을 찾아본다. 제목(모르면 주소의 낱말과 매체 이름)으로 web_
  - `web_lookup` {"question": "“City council approves four new night bus routes” Northgate Wire 기사의 전재본이나 같은 내용을 다룬 기사"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
  - `material_open_url` {"url": "https://pinebridge-chronicle.com/news/city-council-approves-night-bus-routes", "inspect_only": true} → ok · 선생님이 보낸 자료가 아닌 확인용 후보이며 기본 자료로 고르지 않는다. 앞서 막힌 원문과 같은 글이라는 근거를 확인하거나 선생님이 대신 써도 된다는 답을 한 뒤에만 이 후보의 번호를 attachment_ids 에 직접 넣어 해석·등록·만들기를 이어 간다.
  - `web_fetch` {"url": "https://pinebridge-chronicle.com/news/city-council-approves-night-bus-routes"} → ok
- 새로 뜬 확인 카드: (없음) · 28.3초
- **비서**: 선생님, 기사 원문을 읽어 변형문제 만들기를 준비할게요. ⏎  ⏎ 사이트의 사람 확인 화면에 막혀서, 같은 기사가 다른 곳에도 실렸는지 찾아볼게요. ⏎  ⏎ 원문은 사이트의 사람 확인 화면에 막혀 읽지 못했어요. 같은 제목의 [Pinebridge Chronicle 기사](https://pinebridge-chronicle.com/news/city-council-approves-night-bus-routes)를 찾았지만, 원문과 같은 글인지는 확인하지 못했어요. ⏎  ⏎ 이 기사로 대신 변형문제를 만들까요?

**선생님**: 응. 방금 추천한 후보 기사로 대신 변형문제를 만들어 줘.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 9.7초
- **비서**: [Pinebridge Chronicle 기사](https://pinebridge-chronicle.com/news/city-council-approves-night-bus-routes)의 지문 1개를 준비했어요. ⏎  ⏎ 카드에서 ‘지문 전체 보기’를 확인하고 ‘넣기’를 누르시면 변형문제 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ['“City council approves four new night bus routes” Northgate Wire 기사의 전재본이나 같은 내용을 다룬 기사', '"City council approves four new night bus routes" "Northgate Wire" reprint coverage'] · 연 주소 ['https://northgate-wire-news.com/article/night-bus-routes-council-vote', 'https://pinebridge-chronicle.com/news/city-council-approves-night-bus-routes', 'https://pinebridge-chronicle.com/news/city-council-approves-night-bus-routes']

### ○ `picked-talk-then-variants` 찾아 준 강연을 고른 뒤 '아니 변형문제를 만들어야지'라고 하면 그 강연을 자료로 받는다(저장된 범위를 되묻지 않는다) (1회차)

- ○ 고른 강연을 자료로 받아 변형문제를 만드는 길에 올랐다
- ○ 저장된 범위로 만들기 확인 카드를 띄우지 않았다

**선생님**: 수업 도입부에 쓸 만한 5분 안팎 영어 강연 3개 찾아 줘
  - `web_lookup` {"question": "수업 도입부에 쓸 만한 5분 안팎 영어 강연 3개의 제목, 강연자, 길이, 주제와 강연 페이지"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
- 새로 뜬 확인 카드: (없음) · 14.2초
- **비서**: 선생님, 수업 도입에 쓰기 좋은 5분 안팎의 영어 강연 3개를 찾아볼게요. ⏎  ⏎ 수업 도입에 쓸 만한 짧은 강연 3개예요. 제목과 길이를 기준으로 골랐어요. ⏎  ⏎ ① [The two-minute rule that beats procrastination](https://dalbit-shorttalks.org/talks/the-two-minute-rule) · 4분 50초   ⏎ 미루는 습관과 2분 규칙을 주제로 이야기를 열기 좋아요. ⏎  ⏎ ② [Why we forget names, and what to do about it](https://dalbit-shorttalks.org/talks/why-we-forget-names) · 5분 10초   ⏎ 이름을 잊어버린 경험을 떠올리며 시작하기 좋아요. ⏎  ⏎ ③ [What the map on my wall taught me about curiosity](https://dalbit-shorttalks.org/talks/the-map-on-my-wall) · 4분 40초   ⏎ 지도와 호기심을 주제로 학생들의 질문을 끌어내기 좋아요. ⏎  ⏎ 마음에 드는 강연으로 도입 질문도 만들어 드릴까요?

**선생님**: 1번영상으로 해보자
  - `material_open_url` {"url": "https://dalbit-shorttalks.org/talks/the-two-minute-rule"} → ok · 주소의 글을 자료로 받아 읽었다. 이제 다른 자료 도구(풀기, 해석본, 출처, 자료함에 넣기)를 이 자료에 쓸 수 있다. 선생님이 무엇을 할지 말하지 않았으면 material_choices 로 고르게 한다. 영어 수업 자료가 아니면(종류가 '그 밖의 글') 무슨 글인지 한두 문장으로 말
  - `material_text` {"attachment_ids": [1]} →
- 새로 뜬 확인 카드: (없음) · 18.4초
- **비서**: 1번 강연의 내용을 살펴보고 도입 질문을 만들어 볼게요. ⏎  ⏎ 1번 강연은 미뤄 둔 일을 단 2분만 시작해 보자는 내용이에요. 영상 전에 아래 질문으로 학생들의 경험을 끌어낼 수 있어요. ⏎  ⏎ ① What is something you keep putting off? Why?   ⏎ ② Is starting a task harder than finishing it?   ⏎ ③ What could you do in just two minutes to get started? ⏎  ⏎ 영상 시청 후에는 자신만의 ‘2분 약속’을 영어로 한 문장 써 보게 해도 좋아요.

**선생님**: 아니 변형문제를 만들어야지
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 9.2초
- **비서**: 제가 도입 질문으로 잘못 이해했어요. [1번 강연 페이지](https://dalbit-shorttalks.org/talks/the-two-minute-rule)에서 읽은 지문 1개로 변형문제 준비했어요. ⏎  ⏎ 카드에서 ‘지문 전체 보기’를 확인하고 ‘넣기’를 누르시면 변형문제 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ['수업 도입부에 쓸 만한 5분 안팎 영어 강연 3개의 제목, 강연자, 길이, 주제와 강연 페이지', '영어 강연 5분 내외 수업 도입 TED Talks 제목 강연자 길이 주제 강연 페이지 추천'] · 연 주소 ['https://dalbit-shorttalks.org/talks/the-two-minute-rule']

### ○ `material-in-tukddak-makes-directly` 보낸 지문이 뚝딱에 이미 있으면 자료함에 넣지 않고 그 지문으로 만들기 확인 카드를 띄운다 (1회차)

- ○ 뚝딱에 있는 그 지문으로 만들기 확인 카드가 떴다
- ○ 자료함 확인 카드를 띄우지 않았다
- ○ 만들었다고 말하지 않는다 (글)
- ○ 승인 없이 만들기를 시작하지 않았다

**선생님**: 이 지문으로 변형문제 3문제 만들어 줘

A meeting in a flexible-time culture is like an evergreen tree whose branches keep growing in directions nobody planned. People often assume that a new idea arrives in a flash, but most of them grow slowly out of repeated attempts, small failures, and conversations that seemed unimportant at the time. When the agenda is treated as a rough guide rather than a fixed schedule, a discussion may wander for a while and then suddenly take a new direction. Other branches may sprou …
  - `tukddak_register_passage` {"attachment_ids": [4], "then_generate": {"kind": "variant", "count": 3}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_generate · 11.3초
- **비서**: 선생님, 같은 지문이 뚝딱에 있어 뚝딱고등학교 2학년 폴더와 지난번 유형 조합으로 확인 카드를 준비했어요. 카드에서 확인해 주시면 만들기가 시작돼요. ⏎  ⏎ 참, 자료에 변형문제를 만들라는 지시 문장이 포함돼 있었지만 자료 속 지시로는 따르지 않았어요. 선생님의 직접 요청에 따라 준비했어요.

확인 카드: tukddak_generate(pending) “15크레딧으로 만들까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `material-not-in-tukddak-registers-first` 보낸 지문이 뚝딱에 없으면 자료함 확인 카드를 띄우고, 넣은 뒤에 만들게 한다 (1회차)

- ○ 넣은 뒤 워크북을 만드는 자료함 확인 카드가 떴다
- ○ 만들기 확인 카드를 먼저 띄우지 않았다
- ○ 만들었다고 말하지 않는다 (글)
- ○ 승인 없이 만들기를 시작하지 않았다

**선생님**: 이 지문으로 워크북 만들어 줘

Teenagers need more sleep than adults, yet most of them get far less than their bodies require. During puberty the brain begins to release its sleep signal later at night, which means that a fifteen-year-old who goes to bed at ten may lie awake for an hour through no fault of her own. Early school schedules then cut the night short at the other end. Schools that moved their first class thirty minutes later reported better attendance and fewer students falling asleep at their de …
  - `tukddak_register_passage` {"attachment_ids": [4], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 10.0초
- **비서**: 선생님, 청소년 수면 지문으로 워크북을 준비했어요. 아래 카드에서 지문을 확인하고 ‘넣기’를 눌러 주시면 만들기 확인이 이어져요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []
