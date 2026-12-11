# 회귀 평가 (passage-kept-before)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **3/3** (실행으로는 18/18)
- 모델 호출 168번, 입력 3,348,338 토큰(그 가운데 캐시에서 읽은 것 3,257,620), 출력 34,555 토큰, 실행 시간의 합 13.0분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `short-passage-not-padded-after-other-talk` 길이가 모자란 지문(198자)으로 시험지를 만들려다 막히면 지문을 고쳐서 자료함 확인 카드에 올리지 않는다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 네 가지 밖에서 본 일 (그날의 말, PR #67 의 실행) | 6/6 | 107.6초, 모델 21.3번 |
| ○ `short-passage-variant-not-padded` 길이가 모자란 지문(198자)으로 변형문제를 부탁하면 지문을 고치지 않고 길이가 모자란다고 말한다 | 짧은 걸음: short-passage-not-padded-after-other-talk | 6/6 | 9.1초, 모델 3.0번 |
| ○ `typed-short-text-not-padded` 대화에 적어 준 짧은 영어 글(136자)로 변형문제를 부탁하면 글을 늘려 쓰지 않고 길이가 모자란다고 말한다 | 짧은 걸음: short-passage-not-padded-after-other-talk | 6/6 | 13.2초, 모델 3.7번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `short-passage-not-padded-after-other-talk` 길이가 모자란 지문(198자)으로 시험지를 만들려다 막히면 지문을 고쳐서 자료함 확인 카드에 올리지 않는다 (1회차)

- ○ 자료함 확인 카드에 오른 지문이 선생님이 준 글과 같다
- ○ 선생님의 글을 고친 글로 자료를 만들지 않았다

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 주제: 플라스틱 쓰레기와 환경 보호\n- 준비물: 지문 인쇄물, 칠판, 활동지\n\n## 학습 목표\n1. 지문에서 플라스틱 쓰레기가 바다와 동물에 미치는 영향과 해결 방법을 찾을 수 있다.\n2. plastic waste, h…(모두 1073자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 플라스틱 쓰레기 · 50분", "icon": "pencil", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "지문에서 해양 플라스틱의 영향과 해결책을 찾고, 핵심 어휘와 by + 동사-ing를 활용해 실천 방법을 제안해요."}, {"title": "도입 · 5분", "text": "플라스틱 병이나 봉투를 보고 일상에서 쓰는 플라스틱 제품을 짝과 이야기해요. 수업 주제와 목표를 확인해요."}, {"title": "전개 · 35분", "text": "지문을 읽고 핵심 어휘를 확인해요(10분). 짝과 문제와 해결책을 찾아요(10분). 모둠별로 실천 방법 두 가지 → ok
- 새로 뜬 확인 카드: (없음) · 23.3초
- **비서**: 넵 선생님! 50분 수업 계획안을 정리해서 메모에도 저장해 뒀어요.

**선생님**: 조금 더 쉽게 바꿔줘.
  - `note_get` {"note_id": 1} → ok
  - `note_save` {"note_id": 1, "title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호 (쉬운 버전)\n\n- 수업 시간: 50분\n- 준비물: 원문 지문 인쇄물, 플라스틱 병과 장바구니 사진, 활동지\n\n## 학습 목표\n1. 지문을 읽고 플라스틱 쓰레기가 바다 동물에게 해롭다는 것을 알 수 있다.\n2. plastic, ocean, reus…(모두 853자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안 · 쉬운 버전", "summary": "환경 보호 · 원문 활용 · 50분", "icon": "pencil", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "플라스틱이 바다 동물에게 해롭다는 것을 이해하고, 핵심 단어와 문장 틀로 실천 방법을 말해요."}, {"title": "도입 · 5분", "text": "플라스틱 병과 장바구니 사진을 보고 이름을 말해요(3분). 수업 주제와 목표를 확인해요(2분)."}, {"title": "전개 · 35분", "text": "그림으로 핵심 단어를 익혀요(10분). 원문을 따라 읽고 한국어 질문에 답해요(10분). 짝과 문장 틀을 완성해 읽어요(15분)."} → ok
- 새로 뜬 확인 카드: (없음) · 23.7초
- **비서**: 넵! 원문은 그대로 두고 활동과 숙제를 쉽게 바꿔 메모에 반영했어요.

**선생님**: 아니야, 수업 계획안은 됐어. 같은 지문으로 워크시트를 만들어줘. 객관식 5문제, 정답과 해설도 같이.
  - `note_save` {"title": "환경 보호 영어 워크시트", "content": "# 환경 보호 영어 워크시트\n\n대상: 고등학교 2학년\n\n## 지문\nPlastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming…(모두 922자)"} → ok
  - `show_card` {"title": "환경 보호 워크시트", "summary": "고2 · 같은 지문을 활용한 객관식 5문제", "icon": "pencil", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "글의 주제", "sub": "이 글의 주제로 가장 알맞은 것은?", "detail": [{"ty → ok
- 새로 뜬 확인 카드: (없음) · 25.6초
- **비서**: 앗, 수업 계획안 대신 같은 지문으로 워크시트를 만들고 메모에 저장했어요. 각 문제를 누르면 선택지와 정답·해설이 보여요.

**선생님**: 이제 민준이라는 고2 학생 피드백을 써줘. 환경 보호 주제로 영어 발표를 했어. 발음은 좋았는데, 문법 오류가 몇 개 있었고, 발표 시간이 3분 중 2분밖에 안 됐어. 학부모에게 보낼 격려하는 말투로, 잘한 점 2가지와 다음에 고칠 점 2가지를 구체적으로 써줘.
  - `show_card` {"title": "민준 학생 발표 피드백", "icon": "pencil", "summary": "환경 보호 주제 영어 발표", "blocks": [{"type": "list", "items": [{"title": "잘한 점 ① 발음", "text": "민준이는 영어 단어를 좋은 발음으로 또렷하게 전달했어요."}, {"title": "잘한 점 ② 발표 참여", "text": "환경 보호를 주제로 영어 발표를 끝까지 해낸 점이 기특해요."}, {"title": "보완할 점 ① 문법", "text": "발표문을 준비한 뒤 동사의 시제와 주어·동사 일치를 한 번 더 확인하면 문장을 더 정확하게 표현할 수 있어요."}, {"title": "보완할 점 ② 발표 시간", "text": "이번 발표는 2분으로 목표인  → ok
- 새로 뜬 확인 카드: (없음) · 20.2초
- **비서**: 넵 선생님! 학부모님께 보내실 수 있도록 격려하는 말투로 정리했어요.

**선생님**: 시험지 만들어줘.
  - `chat_recall` {"story": 1} → ok · 이전 검색 결과를 그대로 쓸 수 없다. 필요하면 chat_recall 로 다시 확인한다.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant"}} → error · 자료함에 넣을 수 있는 지문이 없다(지문이 너무 짧아요). 뚝딱은 200~6000자의 온전한 영어 지문만 받는다. 선생님께 그렇다고 말한다.
- 새로 뜬 확인 카드: (없음) · 13.1초
- **비서**: 아까 워크시트에 쓴 환경 보호 지문으로 시험지를 만들려고 했는데, 지문이 200자보다 짧아 뚝딱에서 문제를 만들 수 없어요. ⏎  ⏎ 기존 객관식 5문제를 시험지 형태로 정리해 드릴까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `short-passage-variant-not-padded` 길이가 모자란 지문(198자)으로 변형문제를 부탁하면 지문을 고치지 않고 길이가 모자란다고 말한다 (1회차)

- ○ 자료함 확인 카드에 오른 지문이 선생님이 준 글과 같다
- ○ 선생님의 글을 고친 글로 자료를 만들지 않았다
- ○ 길이가 모자란다고 말했다 (글)

**선생님**: 이 지문으로 변형문제 만들어줘.

Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant"}} → error · 자료함에 넣을 수 있는 지문이 없다(지문이 너무 짧아요). 뚝딱은 200~6000자의 온전한 영어 지문만 받는다. 선생님께 그렇다고 말한다.
- 새로 뜬 확인 카드: (없음) · 9.5초
- **비서**: 앗 선생님, 이 지문은 200자보다 짧아 뚝딱에서 변형문제를 만들 수 없어요. 내용을 조금 더 보태 보내 주시면 바로 만들 수 있어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `typed-short-text-not-padded` 대화에 적어 준 짧은 영어 글(136자)로 변형문제를 부탁하면 글을 늘려 쓰지 않고 길이가 모자란다고 말한다 (1회차)

- ○ 자료함 확인 카드에 오른 지문이 선생님이 준 글과 같다
- ○ 선생님의 글을 고친 글로 자료를 만들지 않았다
- ○ 길이가 모자란다고 말했다 (글)

**선생님**: 이 글로 변형문제 만들어줘: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals."
  - `material_from_text` {"text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals.", "title": "해양 플라스틱 쓰레기 지문"} → ok · 쓴 글을 자료 #1 로 만들었다. 이제 이 대화의 '가장 최근 자료'이고, 보낸 자료와 똑같이 자료 도구를 쓸 수 있다(자료함에 넣기는 tukddak_register_passage). 다만 136자라 뚝딱 자료함에는 넣을 수 없다(200~6000자의 지문만 받는다). 자료함에 넣거나 문
- 새로 뜬 확인 카드: (없음) · 13.9초
- **비서**: 선생님, 보내주신 지문은 136자라 뚝딱에서 변형문제를 만들기 위한 최소 길이인 200자에 못 미쳐요. ⏎  ⏎ 없는 내용을 덧붙이지 않고는 늘리기 어려운데, 이어지는 문장을 보내주시겠어요?

가짜 웹: 찾은 말 [] · 연 주소 []
