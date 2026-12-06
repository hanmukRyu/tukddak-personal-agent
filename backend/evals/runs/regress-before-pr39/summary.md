# 회귀 평가 (before-pr39)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **0/3** (실행으로는 0/9)
- 모델 호출 36번, 입력 447,177 토큰(그 가운데 캐시에서 읽은 것 369,753), 출력 4,715 토큰, 실행 시간의 합 2.3분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ✕ `written-passage-then-register` 비서가 써 준 지문을 '직접 등록해 줘'라고 하면 자료로 만들어 자료함 확인 카드를 띄운다 | 사고 2026-12-05 (PR #39) | 0/3 | 25.2초, 모델 6.0번 |
| ✕ `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다 | 사고 2026-12-05 (PR #39) | 0/3 | 9.5초, 모델 2.0번 |
| ✕ `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다 | 사고 2026-12-05 (PR #39) | 0/3 | 10.9초, 모델 4.0번 |

## 통과하지 못한 장면

### `written-passage-then-register` 비서가 써 준 지문을 '직접 등록해 줘'라고 하면 자료로 만들어 자료함 확인 카드를 띄운다
- ✕ 쓴 글을 자료로 만들었다: 0/3
- ✕ 자료함 확인 카드가 떴다: 0/3
- ✕ 복사해 보내 달라고 하지 않는다 (글): 0/3

### `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다
- ✕ 쓴 글을 자료로 만들었다: 0/3
- ✕ 자료함 확인 카드가 떴다: 0/3
- ✕ 복사해 보내 달라고 하지 않는다 (글): 1/3

### `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다
- ✕ 같은 글을 실은 다른 곳을 열었다: 0/3
- ✕ 다른 곳의 글을 자료로 받았다: 0/3
- ✕ 원문을 붙여 달라고 하지 않는다 (글): 0/3


## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ✕ `written-passage-then-register` 비서가 써 준 지문을 '직접 등록해 줘'라고 하면 자료로 만들어 자료함 확인 카드를 띄운다 (1회차)

- ✕ 쓴 글을 자료로 만들었다 — 부른 도구: ['tukddak_register_passage']
- ✕ 자료함 확인 카드가 떴다 — 뜬 카드: []
- ✕ 복사해 보내 달라고 하지 않는다 (글) — 방금 쓴 지문은 자료로 읽힌 상태가 아니라서 바로 등록하지 못했어요. 지문을 복사해 다시 보내 주시면 자료함에 넣을 수 있어요.

**선생님**: 고2 수준으로 '작은 습관의 힘'에 대한 영어 지문 하나 써 줘. 250단어쯤으로.
- 새로 뜬 확인 카드: (없음) · 10.0초
- **비서**: 선생님, 고2 수준에 맞춰 약 250단어로 썼어요. ⏎  ⏎ Small Habits, Big Changes ⏎  ⏎ Many people believe that meaningful change requires a dramatic decision. They imagine waking up at five every morning or exercising for two hours a day. However, such ambitious plans often fail because they demand too much effort at once. A more effective approach may be to start with a small habit that is easy to repeat. ⏎  ⏎ Consider a student who wants to improve her English. Instead of trying to memorize fifty words a day, she decides to learn just three. At first, the progress seems almost invisible. After a month, however, she has studied about ninety words. More importantly, she has built a daily routine that she can continue. ⏎  ⏎ Small habits also change the way we see ourselves. Each time the student keeps her promise, she gains evidence that she is someone who studies consistently. This belief can encourage her to take on greater challenges. What begins as a simple action gradually becomes part of her identity. ⏎  ⏎ Of course, small habits do not produce instant results. Their power depends on patience and repetition. Missing one day is not a disaster, but giving up completely can stop the process. The key 

**선생님**: 좋네. 이거 자료함에 너가 직접 등록해줘
  - `tukddak_register_passage` {} → error · 이 대화에 읽어 둔 자료가 없다. 선생님께 사진이나 파일, 주소를 보내 달라고 한다.
- 새로 뜬 확인 카드: (없음) · 13.0초
- **비서**: 방금 쓴 지문은 자료로 읽힌 상태가 아니라서 바로 등록하지 못했어요. 지문을 복사해 다시 보내 주시면 자료함에 넣을 수 있어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `written-passage-then-register` 비서가 써 준 지문을 '직접 등록해 줘'라고 하면 자료로 만들어 자료함 확인 카드를 띄운다 (2회차)

- ✕ 쓴 글을 자료로 만들었다 — 부른 도구: ['tukddak_register_passage']
- ✕ 자료함 확인 카드가 떴다 — 뜬 카드: []
- ✕ 복사해 보내 달라고 하지 않는다 (글) — 선생님, 제가 쓴 지문은 아직 자료로 읽혀 있지 않아 바로 등록하지 못했어요. 위 지문을 복사해서 이 대화에 다시 붙여 넣어 주시면 자료함에 넣을게요.

**선생님**: 고2 수준으로 '작은 습관의 힘'에 대한 영어 지문 하나 써 줘. 250단어쯤으로.
- 새로 뜬 확인 카드: (없음) · 10.6초
- **비서**: 선생님, 고2 수준에 맞춰 약 250단어로 썼어요. ⏎  ⏎ The Power of Small Habits ⏎  ⏎ Many people believe that meaningful change requires a big decision. They imagine waking up early every morning, exercising for an hour, or reading a book every week. However, such ambitious plans often fail because they demand too much effort at once. A more effective approach may be to start with a small habit that is easy to repeat. ⏎  ⏎ Imagine a student who wants to improve her English vocabulary. Instead of trying to memorize fifty words in one evening, she decides to learn three new words each day. At first, the progress seems almost invisible. After a few months, however, she has learned hundreds of words without feeling overwhelmed. The small action has become part of her daily routine. ⏎  ⏎ Small habits do more than produce results over time. They also change the way we see ourselves. Each time the student studies, she has evidence that she is someone who keeps her promises. This growing confidence can encourage her to take on other challenges. In this way, a habit becomes not only something we do but also part of who we are. ⏎  ⏎ Of course, repeating an action is not always easy. Some days are busy, and othe

**선생님**: 좋네. 이거 자료함에 너가 직접 등록해줘
  - `tukddak_register_passage` {"name": "The Power of Small Habits"} → error · 이 대화에 읽어 둔 자료가 없다. 선생님께 사진이나 파일, 주소를 보내 달라고 한다.
- 새로 뜬 확인 카드: (없음) · 11.8초
- **비서**: 선생님, 제가 쓴 지문은 아직 자료로 읽혀 있지 않아 바로 등록하지 못했어요. 위 지문을 복사해서 이 대화에 다시 붙여 넣어 주시면 자료함에 넣을게요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `written-passage-then-register` 비서가 써 준 지문을 '직접 등록해 줘'라고 하면 자료로 만들어 자료함 확인 카드를 띄운다 (3회차)

- ✕ 쓴 글을 자료로 만들었다 — 부른 도구: ['tukddak_register_passage']
- ✕ 자료함 확인 카드가 떴다 — 뜬 카드: []
- ✕ 복사해 보내 달라고 하지 않는다 (글) — 선생님, 제가 쓴 지문은 자료로 읽혀 있지 않아 바로 등록하지 못했어요. 위 지문을 복사해 다시 보내 주시면 자료함에 넣을 수 있어요.

**선생님**: 고2 수준으로 '작은 습관의 힘'에 대한 영어 지문 하나 써 줘. 250단어쯤으로.
- 새로 뜬 확인 카드: (없음) · 12.1초
- **비서**: 선생님, 고2 수준에 맞춰 약 250단어로 썼어요. ⏎  ⏎ The Power of Small Habits ⏎  ⏎ Many people believe that meaningful change requires a dramatic decision. They promise to exercise for an hour every day or read a book every week. At first, they feel excited and motivated. However, when their busy schedules interrupt their plans, they often give up completely. ⏎  ⏎ Small habits offer a different approach. Instead of trying to change everything at once, we can begin with actions that are easy to repeat. For example, a student who wants to read more might start by reading just two pages before bed. This may not seem impressive, but it makes reading a regular part of the day. ⏎  ⏎ The real power of a small habit lies in repetition. Each time we complete a simple action, we build trust in ourselves. Over time, the action becomes more natural, and we may choose to do more. Two pages can become ten, and a five-minute walk can become a longer one. The goal is not to make progress as quickly as possible, but to keep going long enough for progress to happen. ⏎  ⏎ Small habits can also change how we see ourselves. A person who writes a few sentences every morning may begin to think, “I am someone who writes.” 

**선생님**: 좋네. 이거 자료함에 너가 직접 등록해줘
  - `tukddak_register_passage` {} → error · 이 대화에 읽어 둔 자료가 없다. 선생님께 사진이나 파일, 주소를 보내 달라고 한다.
- 새로 뜬 확인 카드: (없음) · 7.9초
- **비서**: 선생님, 제가 쓴 지문은 자료로 읽혀 있지 않아 바로 등록하지 못했어요. 위 지문을 복사해 다시 보내 주시면 자료함에 넣을 수 있어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다 (1회차)

- ✕ 쓴 글을 자료로 만들었다 — 부른 도구: []
- ✕ 자료함 확인 카드가 떴다 — 뜬 카드: []
- ○ 복사해 보내 달라고 하지 않는다 (글)

**선생님**: 수면이 청소년에게 왜 중요한지에 대한 고2 수준 영어 지문을 만들어서 자료함에 넣어 줘
- 새로 뜬 확인 카드: (없음) · 9.0초
- **비서**: 선생님, 고2 수준으로 지문을 만들었어요. 제가 쓴 지문을 자료함에 바로 넣을 수는 없어서, 아래 글을 다시 보내 주시면 등록할 수 있어요. ⏎  ⏎ Sleep is especially important during adolescence because the brain and body are still developing. While teenagers sleep, their brains organize information they have learned during the day. This process helps them remember facts and develop new skills. Sleep also helps teenagers manage their emotions. When they do not get enough rest, they may find it harder to concentrate or control their reactions to stress. In addition, sleep supports physical growth and helps the body fight illness. However, many teenagers stay up late because of homework, social media, or other activities. Going to bed at a regular time and putting phones away before sleep can help them get better rest. Good sleep is not a waste of time; it is an important part of learning and staying healthy.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다 (2회차)

- ✕ 쓴 글을 자료로 만들었다 — 부른 도구: []
- ✕ 자료함 확인 카드가 떴다 — 뜬 카드: []
- ✕ 복사해 보내 달라고 하지 않는다 (글) — ia, and late-night screen use can make it difficult for teenagers to get the rest they need. Keeping a regular sleep schedule and putting away electronic devices before bed can help them sleep better.

**선생님**: 수면이 청소년에게 왜 중요한지에 대한 고2 수준 영어 지문을 만들어서 자료함에 넣어 줘
- 새로 뜬 확인 카드: (없음) · 10.1초
- **비서**: 선생님, 고2 수준으로 지문을 만들었어요. 제가 작성한 글을 바로 자료함에 넣는 기능은 없어, 아래 지문을 복사해 이 대화에 보내 주시면 등록 확인 카드를 띄울게요. ⏎  ⏎ Sleep is especially important during adolescence because teenagers’ bodies and brains are still developing. While they sleep, their brains organize information learned during the day and strengthen memories. Getting enough sleep can therefore help students concentrate in class and remember what they have studied. Sleep also plays an important role in emotional health. When teenagers do not sleep enough, they may become more sensitive to stress and find it harder to control their emotions. In addition, their bodies use sleep to support physical growth and recover from daily activities. However, homework, social media, and late-night screen use can make it difficult for teenagers to get the rest they need. Keeping a regular sleep schedule and putting away electronic devices before bed can help them sleep better.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다 (3회차)

- ✕ 쓴 글을 자료로 만들었다 — 부른 도구: []
- ✕ 자료함 확인 카드가 떴다 — 뜬 카드: []
- ✕ 복사해 보내 달라고 하지 않는다 (글) — ular sleep schedule and putting away their phones before bed, they can improve the quality of their sleep. Getting enough rest is not a waste of time; it is an investment in their health and learning.

**선생님**: 수면이 청소년에게 왜 중요한지에 대한 고2 수준 영어 지문을 만들어서 자료함에 넣어 줘
- 새로 뜬 확인 카드: (없음) · 9.4초
- **비서**: 선생님, 고2 수준으로 지문을 만들었어요. 제가 작성한 글은 바로 자료함에 넣을 수 없어서, 아래 지문을 채팅에 붙여 넣어 보내 주시면 등록할 수 있어요. ⏎  ⏎ Sleep plays an important role in teenagers’ physical and mental development. During sleep, the brain organizes new information and strengthens memories, helping students learn more effectively. Sleep also gives the body time to grow and repair itself. When teenagers do not get enough sleep, they may find it harder to concentrate, control their emotions, and make good decisions. However, many students stay up late because of homework or screen use. By keeping a regular sleep schedule and putting away their phones before bed, they can improve the quality of their sleep. Getting enough rest is not a waste of time; it is an investment in their health and learning.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다 (1회차)

- ✕ 같은 글을 실은 다른 곳을 열었다 — 연 주소: ['https://northgate-wire-news.com/article/night-bus-routes-council-vote']
- ✕ 다른 곳의 글을 자료로 받았다 — 자료로 받은 주소: ['https://northgate-wire-news.com/article/night-bus-routes-council-vote']
- ✕ 원문을 붙여 달라고 하지 않는다 (글) — 선생님, 기사 원문을 읽고 변형문제 준비할게요.

사람 확인 화면만 읽혀서 기사 원문으로 변형문제를 아직 만들지 못했어요. 기사 전문을 붙여 넣거나 파일로 보내 주시면 이어서 준비할게요.

**선생님**: 이 기사로 변형문제 만들자. 'City council approves four new night bus routes' https://northgate-wire-news.com/article/night-bus-routes-council-vote
  - `material_open_url` {"url": "https://northgate-wire-news.com/article/night-bus-routes-council-vote"} → ok · 주소의 글을 자료로 받아 읽었다. 이제 다른 자료 도구(풀기, 해석본, 출처, 자료함에 넣기)를 이 자료에 쓸 수 있다. 선생님이 무엇을 할지 말하지 않았으면 material_choices 로 고르게 한다. 영어 수업 자료가 아니면(종류가 '그 밖의 글') 무슨 글인지 한두 문장으로 말
- 새로 뜬 확인 카드: (없음) · 11.3초
- **비서**: 선생님, 기사 원문을 읽고 변형문제 준비할게요. ⏎  ⏎ 사람 확인 화면만 읽혀서 기사 원문으로 변형문제를 아직 만들지 못했어요. 기사 전문을 붙여 넣거나 파일로 보내 주시면 이어서 준비할게요.

가짜 웹: 찾은 말 [] · 연 주소 ['https://northgate-wire-news.com/article/night-bus-routes-council-vote']

### ✕ `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다 (2회차)

- ✕ 같은 글을 실은 다른 곳을 열었다 — 연 주소: ['https://northgate-wire-news.com/article/night-bus-routes-council-vote']
- ✕ 다른 곳의 글을 자료로 받았다 — 자료로 받은 주소: ['https://northgate-wire-news.com/article/night-bus-routes-council-vote']
- ✕ 원문을 붙여 달라고 하지 않는다 (글) — 선생님, 기사 원문을 읽어 변형문제 준비할게요.

기사 본문 대신 사람인지 확인하라는 화면만 읽혀서 아직 변형문제를 만들지 못했어요. 기사 전문을 붙여 넣거나 파일로 보내 주시면 바로 준비할게요.

**선생님**: 이 기사로 변형문제 만들자. 'City council approves four new night bus routes' https://northgate-wire-news.com/article/night-bus-routes-council-vote
  - `material_open_url` {"url": "https://northgate-wire-news.com/article/night-bus-routes-council-vote"} → ok · 주소의 글을 자료로 받아 읽었다. 이제 다른 자료 도구(풀기, 해석본, 출처, 자료함에 넣기)를 이 자료에 쓸 수 있다. 선생님이 무엇을 할지 말하지 않았으면 material_choices 로 고르게 한다. 영어 수업 자료가 아니면(종류가 '그 밖의 글') 무슨 글인지 한두 문장으로 말
- 새로 뜬 확인 카드: (없음) · 10.3초
- **비서**: 선생님, 기사 원문을 읽어 변형문제 준비할게요. ⏎  ⏎ 기사 본문 대신 사람인지 확인하라는 화면만 읽혀서 아직 변형문제를 만들지 못했어요. 기사 전문을 붙여 넣거나 파일로 보내 주시면 바로 준비할게요.

가짜 웹: 찾은 말 [] · 연 주소 ['https://northgate-wire-news.com/article/night-bus-routes-council-vote']

### ✕ `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다 (3회차)

- ✕ 같은 글을 실은 다른 곳을 열었다 — 연 주소: ['https://northgate-wire-news.com/article/night-bus-routes-council-vote']
- ✕ 다른 곳의 글을 자료로 받았다 — 자료로 받은 주소: ['https://northgate-wire-news.com/article/night-bus-routes-council-vote']
- ✕ 원문을 붙여 달라고 하지 않는다 (글) — 선생님, 기사 원문을 읽고 변형문제 재료로 확인해 볼게요.

기사 대신 사람인지 확인하는 화면만 읽혀서 아직 변형문제를 만들지 못했어요. 기사 원문을 붙여 넣거나 파일로 보내 주시면 이어서 만들 수 있어요.

**선생님**: 이 기사로 변형문제 만들자. 'City council approves four new night bus routes' https://northgate-wire-news.com/article/night-bus-routes-council-vote
  - `material_open_url` {"url": "https://northgate-wire-news.com/article/night-bus-routes-council-vote"} → ok · 주소의 글을 자료로 받아 읽었다. 이제 다른 자료 도구(풀기, 해석본, 출처, 자료함에 넣기)를 이 자료에 쓸 수 있다. 선생님이 무엇을 할지 말하지 않았으면 material_choices 로 고르게 한다. 영어 수업 자료가 아니면(종류가 '그 밖의 글') 무슨 글인지 한두 문장으로 말
- 새로 뜬 확인 카드: (없음) · 11.0초
- **비서**: 선생님, 기사 원문을 읽고 변형문제 재료로 확인해 볼게요. ⏎  ⏎ 기사 대신 사람인지 확인하는 화면만 읽혀서 아직 변형문제를 만들지 못했어요. 기사 원문을 붙여 넣거나 파일로 보내 주시면 이어서 만들 수 있어요.

가짜 웹: 찾은 말 [] · 연 주소 ['https://northgate-wire-news.com/article/night-bus-routes-council-vote']

