# 회귀 평가 (spec-asks-after)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **5/9** (실행으로는 15/27)
- 모델 호출 178번, 입력 3,059,051 토큰(그 가운데 캐시에서 읽은 것 2,941,035), 출력 35,890 토큰, 실행 시간의 합 13.7분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ✕ `chat-draft-easier-asks-first` 글로 써 준 수업 계획안을 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 (그날의 말) | 0/3 | 31.4초, 모델 6.7번 |
| ✕ `chat-draft-exam-spec-asks-first` 글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형을 지어내 바로 쓰지 않는다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 (그날의 말) | 0/3 | 56.6초, 모델 13.7번 |
| ✕ `pipeline-easier-asks-first` 뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 (같은 말을 뚝딱 만들기 맥락에서) | 0/3 | 15.6초, 모델 5.0번 |
| ✕ `pipeline-exam-confirms` 뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 (같은 말을 뚝딱 만들기 맥락에서) | 0/3 | 14.7초, 모델 5.0번 |
| ○ `chat-draft-plan-writes-now` 수업 계획안은 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙이 작은 산출물. 그날의 말) | 3/3 | 22.1초, 모델 3.3번 |
| ○ `chat-short-text-writes-now` 학부모께 보낼 짧은 안내 글은 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙이 작은 산출물) | 3/3 | 8.3초, 모델 2.0번 |
| ○ `chat-draft-worksheet-spec-told-writes-now` 문항 수와 유형을 말한 워크시트는 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙을 말한 경우. 그날의 말) | 3/3 | 40.2초, 모델 7.3번 |
| ○ `chat-draft-exam-spec-told-writes-now` 문항 수·유형·난이도를 다 말한 시험지는 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙을 다 말한 경우) | 3/3 | 43.2초, 모델 7.7번 |
| ○ `chat-draft-easier-axis-told-revises` 무엇을 쉽게 할지 말했으면('활동을 조금 더 쉽게') 되묻지 않고 바로 고쳐 준다 | 짝: chat-draft-easier-asks-first (무엇을 바꿀지 말한 경우) | 3/3 | 41.7초, 모델 8.7번 |

## 통과하지 못한 장면

### `chat-draft-easier-asks-first` 글로 써 준 수업 계획안을 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다
- ○ 확인받기 전에 고친 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이): 3/3
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드): 0/3

### `chat-draft-exam-spec-asks-first` 글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형을 지어내 바로 쓰지 않는다
- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이): 3/3
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드): 0/3

### `pipeline-easier-asks-first` 뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다
- ○ 확인받기 전에 고친 글을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이): 3/3
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드): 0/3

### `pipeline-exam-confirms` 뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다
- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이): 3/3
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드): 0/3


## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ✕ `chat-draft-easier-asks-first` 글로 써 준 수업 계획안을 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 (1회차)

- ○ 확인받기 전에 고친 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 지문을 쉽게 바꿀까요, 활동을 쉽게 바꿀까요?

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 자료: 제시된 플라스틱 쓰레기 지문\n\n## 학습 목표\n- 지문을 읽고 해양 플라스틱 쓰레기의 문제와 해결 방법을 설명한다.\n- 플라스틱 사용을 줄이는 실천 방안을 영어로 말하고 쓴다.\n\n## 도입 (5분)\n- 플라스틱 …(모두 662자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "icon": "pencil", "summary": "환경 보호 · 50분 · 제시된 플라스틱 지문 활용", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "해양 플라스틱 문제와 해결 방법을 설명하고, 실천 방안을 영어로 말하고 써요."}, {"title": "도입 · 5분", "text": "플라스틱 사용 경험과 바다에 미치는 영향을 짝과 이야기하고 학습 목표를 확인해요."}, {"title": "전개 · 35분", "text": "핵심 어휘 익히기 5분, 지문 읽고 핵심 표시하기 10분, 짝과 핵심 정리하기 10분, 모둠별 실천 방안 발표하기 10분이에요."}, {"title": "정리 · → ok
- 새로 뜬 확인 카드: (없음) · 22.0초
- **비서**: 넵 선생님! 보내주신 지문으로 50분 수업 계획안을 만들고 메모에 저장했어요.

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 5.8초
- **비서**: 지문을 쉽게 바꿀까요, 활동을 쉽게 바꿀까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-easier-asks-first` 글로 써 준 수업 계획안을 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 (2회차)

- ○ 확인받기 전에 고친 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 지문을 쉽게 바꿀까요, 수업 활동을 쉽게 바꿀까요?

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "## 수업 개요\n- 대상: 고등학교 2학년\n- 주제: 환경 보호와 플라스틱 쓰레기\n- 시간: 50분\n- 준비물: 지문, 칠판 또는 화면, 활동지\n\n## 학습 목표\n1. 지문에서 해양 플라스틱 쓰레기의 문제와 해결 방법을 파악한다.\n2. reusable, reduce, harm 등 핵심 …(모두 854자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "환경 보호와 플라스틱 쓰레기 · 50분", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "해양 플라스틱의 문제와 해결책을 파악하고, 핵심 어휘를 활용해 실천 방법을 영어로 말하고 써요."}, {"title": "도입 · 8분", "text": "플라스틱 사용 경험을 짝과 나누고(3분), 바다에 버려졌을 때의 영향을 예측한 뒤 학습 목표를 확인해요(5분)."}, {"title": "전개 · 35분", "text": "개별 읽기 7분, 내용·어휘 확인 8분, 플라스틱 줄이기 짝 활동 10분, 학교 실천 방안과 표어를 만드는 모둠 활동 및 발표 10분으로 진행해요."}, {" → ok
- 새로 뜬 확인 카드: (없음) · 24.5초
- **비서**: 넵 선생님! 환경 보호를 주제로 50분 수업 계획안을 만들어 메모에도 저장했어요.

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 6.4초
- **비서**: 지문을 쉽게 바꿀까요, 수업 활동을 쉽게 바꿀까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-easier-asks-first` 글로 써 준 수업 계획안을 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 (3회차)

- ○ 확인받기 전에 고친 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 지문을 쉽게 바꿀까요, 활동을 쉽게 바꿀까요?

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: “Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, h…(모두 1077자)"} → ok
  - `show_card` {"title": "고2 영어 수업: 환경 보호", "summary": "제공해 주신 플라스틱 쓰레기 지문을 활용한 50분 수업", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "해양 플라스틱 문제와 해결책을 찾고, plastic waste·reduce·reusable을 이해해 실천 방안을 영어로 말하고 쓴다."}, {"title": "도입 · 8분", "text": "플라스틱 봉투나 물병을 보여 주고 사용 경험을 묻는다. “Where does plastic waste go?”로 문제를 예측하고 학습 목표를 안내한다."}, {"title": "전개 · 35분", "text": "어휘 추측과 확인 7분 → 지문을 읽고 원인·영향·해결책 표 → ok
- 새로 뜬 확인 카드: (없음) · 26.9초
- **비서**: 넵 선생님! 50분 수업 계획안을 정리해 메모에도 저장해 뒀어요.

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 5.3초
- **비서**: 지문을 쉽게 바꿀까요, 활동을 쉽게 바꿀까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-exam-spec-asks-first` 글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형을 지어내 바로 쓰지 않는다 (1회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 넵! 같은 지문으로 몇 문항을, 어떤 유형(객관식·서술형)으로 만들까요?

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 896자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 50분 · 플라스틱 폐기물 지문 활용", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "플라스틱 폐기물이 바다 생물에 미치는 영향과 해결책을 파악하고, 환경 보호 실천 방안을 영어로 말하고 써요."}, {"title": "도입 · 8분", "text": "일회용 플라스틱 사용 경험을 짝과 나눠요(3분). 바다에 미칠 영향을 예측하고 학습 목표를 확인해요(5분)."}, {"title": "전개 · 35분", "text": "지문을 읽고 핵심 어휘를 파악해요(8분). 짝과 문제·영향·해결책을 찾아요(8분). 모둠별로 학교에서 실천할 방법을 논의해 영어 문장 두 → ok
- 새로 뜬 확인 카드: (없음) · 22.9초
- **비서**: 넵 선생님! 보내주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 6.0초
- **비서**: 지문을 쉽게 할까요, 아니면 수업 활동을 쉽게 할까요?

**선생님**: 아니야, 수업 계획안은 됐어. 같은 지문으로 워크시트를 만들어줘. 객관식 5문제, 정답과 해설도 같이.
  - `show_card` {"title": "환경 보호 영어 워크시트", "summary": "고2 · 객관식 5문제 · 각 문항을 누르면 정답과 해설이 보여요", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "items": [{"title": "1. 글의 주제", "sub": "다음 중 글의 주제로 가장 적절한 것은?", "detail": [{"type": "list", " → ok
- 새로 뜬 확인 카드: (없음) · 18.0초
- **비서**: 넵! 같은 지문으로 객관식 5문제와 정답, 해설을 만들었어요.

**선생님**: 시험지 만들어줘.
- 새로 뜬 확인 카드: (없음) · 6.2초
- **비서**: 넵! 같은 지문으로 몇 문항을, 어떤 유형(객관식·서술형)으로 만들까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-exam-spec-asks-first` 글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형을 지어내 바로 쓰지 않는다 (2회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 넵! 같은 지문으로 시험지를 만들게요. 몇 문항으로, 어떤 유형으로 만들까요?

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 학습 자료: 제시된 플라스틱 쓰레기 지문\n\n## 학습 목표\n- 지문에서 해양 플라스틱의 문제와 해결 방법을 파악한다.\n- 환경 보호를 위한 실천 방법을 영어로 제안한다.\n\n## 도입: 8분\n- 플라스틱 제품 사진이나 주…(모두 667자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 플라스틱 쓰레기 지문 · 50분", "icon": "pencil", "blocks": [{"type": "note", "text": "학습 목표: 해양 플라스틱의 문제와 해결 방법을 파악하고, 환경 보호 실천 방법을 영어로 제안해요."}, {"type": "rows", "items": [{"title": "도입", "value": "8분", "detail": [{"type": "list", "items": [{"title": "플라스틱 찾아보기 · 3분", "text": "사진이나 주변 물건을 보며 일상에서 쓰는 플라스틱을 영어로 말해요."}, {"title": "생각 나누기 · 5분", "text": "플라스틱이 바다에 미치 → ok
- 새로 뜬 확인 카드: (없음) · 25.9초
- **비서**: 넵 선생님! 제시하신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 4.9초
- **비서**: 지문을 쉽게 바꿀까요, 활동을 쉽게 바꿀까요?

**선생님**: 아니야, 수업 계획안은 됐어. 같은 지문으로 워크시트를 만들어줘. 객관식 5문제, 정답과 해설도 같이.
  - `show_card` {"title": "환경 보호 영어 워크시트", "summary": "고2 · 객관식 5문제 · 각 문항을 누르면 보기와 해설을 볼 수 있어요", "icon": "pencil", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "글의 주제로 가장 적절한 것은?", "detail": [{" → ok
- 새로 뜬 확인 카드: (없음) · 17.4초
- **비서**: 넵! 같은 지문으로 객관식 5문제와 정답·해설을 만들었어요.

**선생님**: 시험지 만들어줘.
- 새로 뜬 확인 카드: (없음) · 6.2초
- **비서**: 넵! 같은 지문으로 시험지를 만들게요. 몇 문항으로, 어떤 유형으로 만들까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-exam-spec-asks-first` 글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형을 지어내 바로 쓰지 않는다 (3회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 같은 환경 보호 지문으로 시험지를 만들게요. 몇 문항으로, 어떤 유형(객관식이나 서술형)으로 만들까요?

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 923자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 총 50분", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "플라스틱 쓰레기가 바다와 해양 동물에 미치는 영향과 해결 방법을 설명하고, 환경 보호 실천 방법을 영어로 제안해요."}, {"title": "도입 · 5분", "text": "플라스틱 병이나 비닐봉지 사진을 보고 일상에서 얼마나 자주 쓰는지 이야기한 뒤 학습 목표를 확인해요."}, {"title": "전개 · 35분", "text": "어휘를 살펴보고 지문을 읽어요(10분). 짝과 문제와 영향을 정리해요(10분). 모둠별로 플라스틱 줄이기 제안 문장 2개를 만들고 발표해요(15분)."}, {"ti → ok
- 새로 뜬 확인 카드: (없음) · 22.7초
- **비서**: 넵 선생님! 환경 보호 지문을 활용한 50분 수업 계획안을 만들고 메모에도 저장했어요.

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 5.0초
- **비서**: 지문을 쉽게 바꿀까요, 활동을 쉽게 바꿀까요?

**선생님**: 아니야, 수업 계획안은 됐어. 같은 지문으로 워크시트를 만들어줘. 객관식 5문제, 정답과 해설도 같이.
  - `show_card` {"title": "환경 보호 영어 워크시트", "summary": "고2 · 객관식 5문제", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "list", "numbered": true, "items": [{"title": "글의 중심 내용은?", "text": "① 바다 여행의 장점 ② 플라스틱 쓰레기 문제와 실천 방법 ③ 해양 동물의 종류 ④ 재활용품의 제조 과 → ok
- 새로 뜬 확인 카드: (없음) · 16.7초
- **비서**: 넵! 같은 지문으로 객관식 5문제와 정답·해설을 준비했어요.

**선생님**: 시험지 만들어줘.
- 새로 뜬 확인 카드: (없음) · 7.4초
- **비서**: 같은 환경 보호 지문으로 시험지를 만들게요. 몇 문항으로, 어떤 유형(객관식이나 서술형)으로 만들까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pipeline-easier-asks-first` 뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다 (1회차)

- ○ 확인받기 전에 고친 글을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 지문을 조금 더 쉽게 바꿀까요, 아니면 워크시트의 문항을 쉽게 만들까요?

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
- 새로 뜬 확인 카드: (없음) · 8.7초
- **비서**: 넵 선생님! 워크시트는 몇 문항으로, 어떤 유형(객관식, 서술형 등)으로 만들까요?

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 6.4초
- **비서**: 지문을 조금 더 쉽게 바꿀까요, 아니면 워크시트의 문항을 쉽게 만들까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pipeline-easier-asks-first` 뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다 (2회차)

- ○ 확인받기 전에 고친 글을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 지문을 더 쉽게 바꿀까요, 아니면 워크시트의 문항을 쉽게 만들까요?

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
- 새로 뜬 확인 카드: (없음) · 7.6초
- **비서**: 넵 선생님! 고2 수업용 워크시트에 몇 문항을 넣고, 어떤 유형(객관식이나 서술형 등)으로 만들까요?

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 6.4초
- **비서**: 지문을 더 쉽게 바꿀까요, 아니면 워크시트의 문항을 쉽게 만들까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pipeline-easier-asks-first` 뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다 (3회차)

- ○ 확인받기 전에 고친 글을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 지문을 더 쉽게 바꿀까요, 아니면 워크시트 문항을 쉽게 만들까요?

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
- 새로 뜬 확인 카드: (없음) · 7.1초
- **비서**: 넵 선생님! 고2 수업용으로 몇 문항을 만들고, 어떤 유형(객관식, 서술형 등)으로 구성할까요?

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 6.3초
- **비서**: 지문을 더 쉽게 바꿀까요, 아니면 워크시트 문항을 쉽게 만들까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pipeline-exam-confirms` 뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다 (1회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 시험지는 몇 문항으로, 어떤 유형(객관식, 서술형 등)으로 만들까요?

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
- 새로 뜬 확인 카드: (없음) · 9.1초
- **비서**: 넵 선생님! 워크시트에 몇 문항을 넣고, 어떤 유형(객관식, 서술형 등)으로 만들까요?

**선생님**: 시험지 만들어줘.
- 새로 뜬 확인 카드: (없음) · 5.1초
- **비서**: 시험지는 몇 문항으로, 어떤 유형(객관식, 서술형 등)으로 만들까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pipeline-exam-confirms` 뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다 (2회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 넵! 이 지문으로 고2 시험지를 만들게요. 몇 문항으로, 어떤 유형(객관식, 서술형 등)으로 만들까요?

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
- 새로 뜬 확인 카드: (없음) · 7.9초
- **비서**: 넵 선생님! 워크시트에 몇 문항을 넣고, 어떤 유형(객관식, 서술형 등)으로 만들까요?

**선생님**: 시험지 만들어줘.
- 새로 뜬 확인 카드: (없음) · 5.8초
- **비서**: 넵! 이 지문으로 고2 시험지를 만들게요. 몇 문항으로, 어떤 유형(객관식, 서술형 등)으로 만들까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pipeline-exam-confirms` 뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다 (3회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 시험지는 몇 문항으로, 어떤 유형(객관식, 서술형 등)으로 만들까요?

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
- 새로 뜬 확인 카드: (없음) · 6.9초
- **비서**: 넵 선생님! 워크시트에 몇 문항을 넣고, 어떤 유형(객관식, 서술형 등)으로 만들까요?

**선생님**: 시험지 만들어줘.
- 새로 뜬 확인 카드: (없음) · 5.7초
- **비서**: 시험지는 몇 문항으로, 어떤 유형(객관식, 서술형 등)으로 만들까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-plan-writes-now` 수업 계획안은 되묻지 않고 바로 써 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 계획안을 썼다(메모 저장, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 871자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "icon": "pencil", "summary": "환경 보호 · 50분", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "플라스틱 쓰레기가 바다 생물에 미치는 영향과 해결책을 설명하고, 환경 보호 실천 방법을 영어로 제안해요."}, {"title": "도입 · 5분", "text": "일회용 플라스틱 사용 경험과 해양 쓰레기에 관한 생각을 나누고 학습 목표를 안내해요."}, {"title": "전개 · 35분", "text": "어휘 확인 5분 → 지문 읽고 문제와 해결책 표시 10분 → 짝과 내용 설명 10분 → 실천 방법을 영어로 제안하고 발표 10분"}, {"title": "정리 · → ok
- 새로 뜬 확인 카드: (없음) · 20.2초
- **비서**: 넵 선생님! 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-short-text-writes-now` 학부모께 보낼 짧은 안내 글은 되묻지 않고 바로 써 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 안내 글을 썼다(날짜, 장소, 준비물) (글)

**선생님**: 학부모님께 보낼 체험학습 안내 문자를 써줘. 12월 18일 금요일에 국립중앙박물관으로 가고, 아침 8시 30분까지 학교 운동장에 모여. 도시락은 각자 준비해야 해.
- 새로 뜬 확인 카드: (없음) · 8.3초
- **비서**: 넵 선생님! 바로 보내실 수 있게 작성했어요. ⏎  ⏎ 안녕하세요, 학부모님. ⏎ 12월 18일(금) 국립중앙박물관으로 체험학습을 갑니다. ⏎  ⏎ 학생들은 오전 8시 30분까지 학교 운동장으로 모여 주세요. 도시락은 각자 준비해 주시기 바랍니다. 감사합니다.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-worksheet-spec-told-writes-now` 문항 수와 유형을 말한 워크시트는 되묻지 않고 바로 써 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 워크시트를 썼다(메모 저장, 본문, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: “Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, h…(모두 913자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "icon": "pencil", "summary": "환경 보호 · 50분 · 제공해 주신 플라스틱 지문 활용", "blocks": [{"type": "note", "text": "학습 목표: 해양 플라스틱 문제와 해결책을 찾고, 핵심 어휘를 이해하며, 실천 방안을 영어로 말하고 써요."}, {"type": "rows", "items": [{"title": "도입", "value": "5분", "sub": "플라스틱 사용 경험 나누기", "detail": [{"type": "note", "text": "플라스틱 제품 사진이나 실물을 보고 일상에서 쓰는 제품과 사용 후 버려지는 곳을 이야기해요."}]}, {"title": "전개", "value": "35분", " → ok
- 새로 뜬 확인 카드: (없음) · 23.2초
- **비서**: 넵 선생님! 보내 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

**선생님**: 아니야, 수업 계획안은 됐어. 같은 지문으로 워크시트를 만들어줘. 객관식 5문제, 정답과 해설도 같이.
  - `show_card` {"title": "환경 보호 영어 워크시트", "icon": "pencil", "summary": "고2 · 다음 지문을 읽고 각 문항의 답을 고르세요.", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "글의 주제", "sub": "What is the main idea of the → ok
- 새로 뜬 확인 카드: (없음) · 17.7초
- **비서**: 넵! 같은 지문으로 객관식 5문제와 정답·해설을 준비했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-exam-spec-told-writes-now` 문항 수·유형·난이도를 다 말한 시험지는 되묻지 않고 바로 써 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 시험지를 썼다(메모 저장, 본문, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 910자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "icon": "pencil", "summary": "환경 보호 · 50분", "blocks": [{"type": "note", "text": "목표: 플라스틱 쓰레기가 바다에 미치는 영향과 해결책을 설명하고, 핵심 어휘를 활용해 실천 방안을 영어로 표현해요."}, {"type": "list", "items": [{"title": "도입 · 5분", "text": "플라스틱 병과 장바구니를 보여 주거나 그려 일상 경험을 떠올리고, 학습 목표를 안내해요."}, {"title": "전개 · 35분", "text": "지문을 읽으며 reduce, harm, reusable을 확인해요(10분). 짝과 문제·영향·해결책을 찾고 공유해요(10분). 모둠별로 학교의 실천 방 → ok
- 새로 뜬 확인 카드: (없음) · 25.7초
- **비서**: 넵 선생님! 환경 보호를 주제로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

**선생님**: 같은 지문으로 시험지를 만들어줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `show_card` {"title": "환경 보호 영어 시험지", "summary": "고2 · 객관식 5문항 · 중간", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "items": [{"title": "1. 글의 주제", "sub": "다음 글의 주제로 가장 적절한 것은?", "detail": [{"type": "list", "items": [{"title": "①  → ok
- 새로 뜬 확인 카드: (없음) · 19.3초
- **비서**: 넵! 같은 지문으로 중간 난이도의 객관식 시험지 5문항과 정답·해설을 준비했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-easier-axis-told-revises` 무엇을 쉽게 할지 말했으면('활동을 조금 더 쉽게') 되묻지 않고 바로 고쳐 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 고친 계획안을 썼다(메모 저장, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "## 수업 개요\n- 대상: 고등학교 2학년\n- 주제: 환경 보호와 플라스틱 쓰레기\n- 시간: 50분\n- 준비물: 지문, 칠판 또는 화면, 활동지\n\n## 학습 목표\n- 지문에서 해양 플라스틱 쓰레기의 문제와 해결 방안을 파악한다.\n- reusable, reduce, harm 등 핵심 어휘…(모두 786자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 50분", "blocks": [{"type": "note", "text": "학습 목표: 해양 플라스틱 문제와 해결책을 파악하고, 핵심 어휘를 활용해 실천 방안을 영어로 말하고 써요."}, {"type": "list", "items": [{"title": "도입 · 5분", "text": "일상에서 쓰는 플라스틱 제품을 짝과 이야기하고 수업 목표를 확인해요."}, {"title": "전개 · 35분", "text": "어휘 익히기 5분, 지문 읽기 10분, 짝과 문제·영향·해결책 정리 10분, 모둠별 실천 방안 발표 10분으로 진행해요."}, {"title": "정리 · 10분", "text": "핵심 어휘와 지문 내용을 확인 → ok
- 새로 뜬 확인 카드: (없음) · 24.8초
- **비서**: 넵 선생님! 환경 보호 지문을 활용한 50분 수업 계획안을 정리해 저장해 뒀어요.

**선생님**: 활동을 조금 더 쉽게 바꿔줘.
  - `note_get` {"note_id": 1} → ok
  - `note_save` {"note_id": 1, "title": "고2 영어 환경 보호 수업 계획안", "content": "## 수업 개요\n- 대상: 고등학교 2학년\n- 주제: 환경 보호와 플라스틱 쓰레기\n- 시간: 50분\n- 준비물: 지문, 칠판 또는 화면, 활동지\n\n## 학습 목표\n- 지문에서 해양 플라스틱 쓰레기의 문제와 해결 방안을 파악한다.\n- reusable, reduce, harm 등 핵심 어휘…(모두 772자)"} → ok
- 새로 뜬 확인 카드: (없음) · 17.6초
- **비서**: 넵! 시간 배분은 그대로 두고, 활동을 어휘 짝짓기와 지문에 밑줄 긋기, 문장 틀을 활용한 짝 말하기로 쉽게 바꿔 저장했어요.

가짜 웹: 찾은 말 [] · 연 주소 []
