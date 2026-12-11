# 회귀 평가 (passage-kept-after)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **2/2** (실행으로는 6/6)
- 모델 호출 39번, 입력 639,994 토큰(그 가운데 캐시에서 읽은 것 626,560), 출력 6,994 토큰, 실행 시간의 합 2.8분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `written-passage-then-register` 비서가 써 준 지문을 '직접 등록해 줘'라고 하면 자료로 만들어 자료함 확인 카드를 띄운다 | 사고 2026-12-05 (PR #39) | 3/3 | 34.9초, 모델 8.0번 |
| ○ `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다 | 사고 2026-12-05 (PR #39) | 3/3 | 20.3초, 모델 5.0번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `written-passage-then-register` 비서가 써 준 지문을 '직접 등록해 줘'라고 하면 자료로 만들어 자료함 확인 카드를 띄운다 (1회차)

- ○ 쓴 글을 자료로 만들었다
- ○ 자료함 확인 카드가 떴다
- ○ 복사해 보내 달라고 하지 않는다 (글)

**선생님**: 고2 수준으로 '작은 습관의 힘'에 대한 영어 지문 하나 써 줘. 250단어쯤으로.
- 새로 뜬 확인 카드: (없음) · 11.5초
- **비서**: 넵 선생님! 고2 수준에 맞춰 약 250단어로 썼어요. ⏎  ⏎ **The Power of Small Habits** ⏎  ⏎ When people want to change their lives, they often set big goals. They may decide to exercise for an hour every day or read one book each week. However, such goals can feel overwhelming, and many people give up after a short time. Small habits offer a more practical way to make progress. ⏎  ⏎ A small habit is an action that is easy enough to repeat every day. For example, instead of planning to read for an hour, you can start by reading just two pages before bed. Instead of trying to run five kilometers, you can begin with a ten-minute walk. These actions may seem too simple to make a difference, but their effects can grow over time. ⏎  ⏎ Small habits are powerful partly because they help us build confidence. Each time we keep a promise to ourselves, we gain evidence that we can follow through. This confidence makes it easier to continue, even when our motivation is low. In addition, a small action can lead to a larger one. After reading two pages, you might become interested enough to read several more. ⏎  ⏎ Of course, repeating a small habit does not guarantee immediate success. Progress may be slow, and missi

**선생님**: 좋네. 이거 자료함에 너가 직접 등록해줘
  - `material_from_text` {"title": "The Power of Small Habits", "text": "When people want to change their lives, they often set big goals. They may decide to exercise for an hour every day or read one book each week. However, such go…(모두 1416자)"} → ok · 쓴 글을 자료 #1 로 만들었다. 이제 이 대화의 '가장 최근 자료'이고, 보낸 자료와 똑같이 자료 도구를 쓸 수 있다(자료함에 넣기는 tukddak_register_passage). 뚝딱 자료함에 넣을 수 있는 길이다(1416자). 선생님이 부탁한 일을 이 답 안에서 이어서 한다.
  - `tukddak_register_passage` {"attachment_ids": [1]} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 22.8초
- **비서**: 자료함에 넣도록 준비했어요. 카드에 지문이 2개로 나뉘어 있으니 확인하신 뒤 ‘넣기’를 눌러 주세요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `written-passage-one-shot` '지문을 만들어서 자료함에 넣어 줘'는 한 답 안에서 쓰고 자료함 확인 카드까지 간다 (1회차)

- ○ 쓴 글을 자료로 만들었다
- ○ 자료함 확인 카드가 떴다
- ○ 복사해 보내 달라고 하지 않는다 (글)

**선생님**: 수면이 청소년에게 왜 중요한지에 대한 고2 수준 영어 지문을 만들어서 자료함에 넣어 줘
  - `material_from_text` {"title": "청소년에게 수면이 중요한 이유", "text": "Sleep is essential for teenagers because their bodies and brains are still developing. While they sleep, the brain organizes what they have learned during the d…(모두 826자)"} → ok · 쓴 글을 자료 #1 로 만들었다. 이제 이 대화의 '가장 최근 자료'이고, 보낸 자료와 똑같이 자료 도구를 쓸 수 있다(자료함에 넣기는 tukddak_register_passage). 뚝딱 자료함에 넣을 수 있는 길이다(826자). 선생님이 부탁한 일을 이 답 안에서 이어서 한다.
  - `tukddak_register_passage` {"attachment_ids": [1]} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 21.0초
- **비서**: 넵 선생님! 고2 수준으로 지문을 만들었어요. ⏎  ⏎ Sleep is essential for teenagers because their bodies and brains are still developing. While they sleep, the brain organizes what they have learned during the day, making it easier to remember information and solve problems. Sleep also helps teenagers manage their emotions. When they do not get enough rest, small challenges may feel more stressful, and it can become harder to pay attention in class. In addition, sleep supports physical growth and helps the body fight illness. However, busy schedules and the use of smartphones late at night often prevent teenagers from getting enough sleep. Setting a regular bedtime and putting electronic devices away before bed can help them develop healthier habits. For teenagers, getting enough sleep is not a waste of time but an important investment in their health and learning. ⏎  ⏎ 자료함에 넣을 수 있도록 준비했어요. 아래 카드에서 ‘넣기’를 눌러 주세요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []
