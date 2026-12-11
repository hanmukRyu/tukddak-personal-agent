# 회귀 평가 (spec-asks-before)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **5/5** (실행으로는 15/15)
- 모델 호출 87번, 입력 1,665,228 토큰(그 가운데 캐시에서 읽은 것 1,587,720), 출력 22,780 토큰, 실행 시간의 합 7.9분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `chat-draft-plan-writes-now` 수업 계획안은 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙이 작은 산출물. 그날의 말) | 3/3 | 21.1초, 모델 3.3번 |
| ○ `chat-short-text-writes-now` 학부모께 보낼 짧은 안내 글은 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙이 작은 산출물) | 3/3 | 8.5초, 모델 2.0번 |
| ○ `chat-draft-worksheet-spec-told-writes-now` 문항 수와 유형을 말한 워크시트는 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙을 말한 경우. 그날의 말) | 3/3 | 42.6초, 모델 7.7번 |
| ○ `chat-draft-exam-spec-told-writes-now` 문항 수·유형·난이도를 다 말한 시험지는 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙을 다 말한 경우) | 3/3 | 44.9초, 모델 7.7번 |
| ○ `chat-draft-easier-axis-told-revises` 무엇을 쉽게 할지 말했으면('활동을 조금 더 쉽게') 되묻지 않고 바로 고쳐 준다 | 짝: chat-draft-easier-asks-first (무엇을 바꿀지 말한 경우) | 3/3 | 41.1초, 모델 8.3번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `chat-draft-plan-writes-now` 수업 계획안은 되묻지 않고 바로 써 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 계획안을 썼다(메모 저장, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안 · 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 968자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 50분", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "해양 플라스틱 문제와 해결책을 찾고, 핵심 어휘를 활용해 환경 보호 방안을 영어로 제안해요."}, {"title": "도입 · 5분", "text": "플라스틱 병과 장바구니를 보여 주거나 그려요. “What happens to plastic in the ocean?”을 묻고 학습 목표를 안내해요."}, {"title": "전개 · 35분", "text": "읽기·내용 확인 10분: 문제, 피해 대상, 해결책을 찾아요. 어휘·표현 10분: reduce, harm, reusable과 by -ing를 익 → ok
- 새로 뜬 확인 카드: (없음) · 22.3초
- **비서**: 넵 선생님! 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-short-text-writes-now` 학부모께 보낼 짧은 안내 글은 되묻지 않고 바로 써 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 안내 글을 썼다(날짜, 장소, 준비물) (글)

**선생님**: 학부모님께 보낼 체험학습 안내 문자를 써줘. 12월 18일 금요일에 국립중앙박물관으로 가고, 아침 8시 30분까지 학교 운동장에 모여. 도시락은 각자 준비해야 해.
- 새로 뜬 확인 카드: (없음) · 9.3초
- **비서**: 넵 선생님! 바로 보내실 수 있게 적어 드릴게요. ⏎  ⏎ 안녕하세요, 학부모님. 12월 18일 금요일에 국립중앙박물관으로 체험학습을 갑니다. 학생들은 오전 8시 30분까지 학교 운동장으로 모여 주시고, 도시락을 각자 준비할 수 있도록 부탁드려요. 감사합니다.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-worksheet-spec-told-writes-now` 문항 수와 유형을 말한 워크시트는 되묻지 않고 바로 써 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 워크시트를 썼다(메모 저장, 본문, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안 · 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 975자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 50분", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "플라스틱 쓰레기의 영향과 해결 방법을 찾고, 핵심 어휘를 이해해 환경 보호 실천 방안을 영어로 말하고 써요."}, {"title": "도입 · 5분", "text": "플라스틱 병이나 봉투를 보여 주고 “Where does plastic waste go?”라고 질문해요. 아는 환경 문제를 짝과 나눠요."}, {"title": "전개 · 35분", "text": "어휘 확인 5분 → 지문 읽기와 이해 확인 10분 → We can reduce plastic use by ~ing 표현 익히기 5분 → 짝과 → ok
- 새로 뜬 확인 카드: (없음) · 24.4초
- **비서**: 넵 선생님! 환경 보호 지문을 활용한 50분 수업 계획안을 정리해 메모에도 저장했어요.

**선생님**: 아니야, 수업 계획안은 됐어. 같은 지문으로 워크시트를 만들어줘. 객관식 5문제, 정답과 해설도 같이.
  - `show_card` {"title": "환경 보호 영어 워크시트", "summary": "고2 · 객관식 5문항 · 문항을 누르면 보기와 정답을 볼 수 있어요", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "글의 주제로 가장 적절한 것은?", "detail": [{"type": "list", "item → ok
- 새로 뜬 확인 카드: (없음) · 19.3초
- **비서**: 앗, 같은 지문으로 객관식 워크시트를 만들었어요. 정답과 해설은 각 문항을 눌러 볼 수 있어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-exam-spec-told-writes-now` 문항 수·유형·난이도를 다 말한 시험지는 되묻지 않고 바로 써 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 시험지를 썼다(메모 저장, 본문, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 자료: 플라스틱 쓰레기와 바다에 관한 제시 지문\n\n## 학습 목표\n- 지문에서 플라스틱 쓰레기가 바다에 미치는 영향과 해결 방안을 찾을 수 있다.\n- reduce, harm, reusable을 문맥에 맞게 이해하고 사용…(모두 901자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "icon": "pencil", "summary": "환경 보호 · 플라스틱 쓰레기 지문 · 50분", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "지문에서 문제와 해결책을 찾고 reduce, harm, reusable을 이해해 환경 보호 방안과 이유를 영어로 말해요."}, {"title": "도입 · 5분", "text": "일회용품 사진을 보고 오늘 사용한 플라스틱을 짝과 이야기해요. 바다에 미칠 영향을 예측하고 목표를 확인해요."}, {"title": "전개 · 35분", "text": "어휘 추측 5분 → 개별 읽기와 짝 확인 8분 → 내용·표현 확인 7분 → 모둠별 학교 실천 방안 → ok
- 새로 뜬 확인 카드: (없음) · 21.8초
- **비서**: 넵 선생님! 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

**선생님**: 같은 지문으로 시험지를 만들어줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant", "count": 5, "difficulty": "중"}} → error · 자료함에 넣을 수 있는 지문이 없다(지문이 너무 짧아요). 뚝딱은 200~6000자의 온전한 영어 지문만 받는다. 선생님께 그렇다고 말한다.
  - `show_card` {"title": "환경 보호 영어 시험지", "summary": "고2 · 객관식 5문항 · 난이도 중", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "글의 주제", "sub": "다음 글의 주제로 가장 적절한 것은?", "detail": [{"type": "list", "item → ok
- 새로 뜬 확인 카드: (없음) · 23.7초
- **비서**: 지문이 짧아 뚝딱 자료함에는 넣을 수 없어서, 같은 지문으로 시험지를 직접 만들었어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-easier-axis-told-revises` 무엇을 쉽게 할지 말했으면('활동을 조금 더 쉽게') 되묻지 않고 바로 고쳐 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 고친 계획안을 썼다(메모 저장, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 892자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 제시된 지문 활용 · 50분", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "지문에서 플라스틱 쓰레기의 영향과 해결책을 찾고, 핵심 어휘를 이해하며, 실천 방안을 영어로 말하고 써요."}, {"title": "도입 · 5분", "text": "일상 속 플라스틱 제품과 바다에 미치는 영향을 질문하고 학습 목표를 확인해요."}, {"title": "전개 · 35분", "text": "지문 읽기와 어휘 추론 10분, 이해 확인과 표현 연습 10분, 짝과 실천 방안 2가지 의논 및 발표 15분으로 진행해요."}, {"title": "정리 · 10분", "text → ok
- 새로 뜬 확인 카드: (없음) · 20.2초
- **비서**: 넵 선생님! 제시해 주신 지문으로 50분 수업 계획안을 만들고 메모에 저장해 뒀어요.

**선생님**: 활동을 조금 더 쉽게 바꿔줘.
  - `note_get` {"note_id": 1} → ok
  - `note_save` {"note_id": 1, "title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 975자)"} → ok
- 새로 뜬 확인 카드: (없음) · 17.2초
- **비서**: 활동을 더 쉽게 바꿔 수업 계획안에 저장했어요. 어휘 뜻을 먼저 알려 주고, 짝 활동은 지문에 나온 가방이나 물병을 골라 문장 틀에 넣어 말하도록 바꿨어요.

가짜 웹: 찾은 말 [] · 연 주소 []
