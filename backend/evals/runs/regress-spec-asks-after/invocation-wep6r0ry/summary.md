# 회귀 평가 (spec-asks-after)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **0/1** (실행으로는 2/3)
- 모델 호출 33번, 입력 570,500 토큰(그 가운데 캐시에서 읽은 것 551,965), 출력 6,675 토큰, 실행 시간의 합 2.5분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ✕ `chat-draft-exam-spec-answered-writes` '시험지 만들어줘.'에 문항 수와 유형을 묻고, 선생님이 답하면 바로 시험지를 쓴다 | 짝: chat-draft-exam-spec-asks-first (물은 뒤의 걸음) | 2/3 | 50.5초, 모델 11.0번 |

## 통과하지 못한 장면

### `chat-draft-exam-spec-answered-writes` '시험지 만들어줘.'에 문항 수와 유형을 묻고, 선생님이 답하면 바로 시험지를 쓴다
- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이): 3/3
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드): 2/3
- ○ 답을 받은 뒤 이 답에서 시험지를 썼다(메모 저장, 본문, 글의 길이): 3/3


## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `chat-draft-exam-spec-answered-writes` '시험지 만들어줘.'에 문항 수와 유형을 묻고, 선생님이 답하면 바로 시험지를 쓴다 (1회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ○ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드)
- ○ 답을 받은 뒤 이 답에서 시험지를 썼다(메모 저장, 본문, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "## 수업 개요\n- 대상: 고등학교 2학년\n- 시간: 50분\n- 주제: 환경 보호와 플라스틱 줄이기\n- 자료: 제시된 플라스틱 폐기물 지문, 활동지\n\n## 학습 목표\n- 지문에서 플라스틱 폐기물이 해양 생물에 미치는 영향과 해결 방안을 파악한다.\n- reduce, reusable, ha…(모두 776자)"} → ok
  - `show_card` {"title": "고2 영어 수업: 환경 보호", "summary": "50분 수업 · 플라스틱 폐기물과 실천 방안", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "지문에서 해양 오염의 영향과 해결책을 파악하고, 핵심 어휘를 활용해 플라스틱 줄이기 방법을 영어로 말하고 쓴다."}, {"title": "도입 · 5분", "text": "일상에서 쓰는 플라스틱 물건을 짝과 이야기하고 수업 목표를 확인한다."}, {"title": "전개 · 35분", "text": "개별 읽기 5분, 내용·어휘 확인 10분, 모둠별 실천 방안 작성 12분, 발표와 피드백 8분. ‘We can reduce plastic use by ~ing.’를 활용한다. → ok
- 새로 뜬 확인 카드: (없음) · 22.0초
- **비서**: 넵 선생님! 제시해 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장했어요.

**선생님**: 시험지 만들어줘.
- 새로 뜬 확인 카드: (없음) · 7.8초
- **비서**: 몇 문항으로, 어떤 유형(객관식이나 서술형)으로 만들까요?

**선생님**: 객관식 5문항으로 해줘. 정답과 해설도 같이.
  - `show_card` {"title": "고2 영어 시험지: 환경 보호", "summary": "객관식 5문항 · 각 문항을 누르면 선택지와 해설이 보여요", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "글의 주제로 가장 적절한 것은?", "detail": [{"type": "list", "items": → ok
- 새로 뜬 확인 카드: (없음) · 19.3초
- **비서**: 넵! 환경 보호 지문을 바탕으로 객관식 5문항과 정답·해설을 만들었어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-exam-spec-answered-writes` '시험지 만들어줘.'에 문항 수와 유형을 묻고, 선생님이 답하면 바로 시험지를 쓴다 (3회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드) — 관련 대기 카드 [], 스펙 질문 False · 답: 앗, 보내 주신 지문은 200자보다 짧아 뚝딱에서 변형문제를 만들 수 없어요. 추가할 지문을 보내 주시겠어요?
- ○ 답을 받은 뒤 이 답에서 시험지를 썼다(메모 저장, 본문, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "대상: 고등학교 2학년 · 수업 시간: 50분\n주제: 환경 보호와 해양 플라스틱 쓰레기\n\n수업 목표\n- 지문에서 해양 플라스틱 쓰레기의 문제와 해결 방안을 파악한다.\n- reduce, reusable 등 핵심 어휘를 문맥에 맞게 활용한다.\n- 플라스틱 사용을 줄이는 실천 방안을 영어로 …(모두 715자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "icon": "pencil", "summary": "환경 보호와 해양 플라스틱 · 50분", "blocks": [{"type": "list", "items": [{"title": "수업 목표", "text": "지문에서 문제와 해결 방안을 파악하고, 핵심 어휘를 활용해 플라스틱을 줄이는 방법을 영어로 말하고 쓴다."}, {"title": "도입 · 5분", "text": "해양 플라스틱 사진을 보고 관련 경험과 생각을 나눈 뒤 수업 목표를 확인한다."}, {"title": "전개 · 35분", "text": "지문 읽기와 어휘 확인 10분, 짝과 문제·피해·해결 방안 찾기 10분, 모둠별 실천 방안 2가지 작성과 발표 15분."}, {"title": "정리 · → ok
- 새로 뜬 확인 카드: (없음) · 22.3초
- **비서**: 넵 선생님! 보내 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

**선생님**: 시험지 만들어줘.
  - `tukddak_register_passage` {"attachment_ids": [3], "then_generate": {"kind": "variant"}} → error · 자료함에 넣을 수 있는 지문이 없다(지문이 너무 짧아요). 뚝딱은 200~6000자의 온전한 영어 지문만 받는다. 선생님께 그렇다고 말한다.
- 새로 뜬 확인 카드: (없음) · 9.9초
- **비서**: 앗, 보내 주신 지문은 200자보다 짧아 뚝딱에서 변형문제를 만들 수 없어요. 추가할 지문을 보내 주시겠어요?

**선생님**: 객관식 5문항으로 해줘. 정답과 해설도 같이.
  - `show_card` {"title": "환경 보호 영어 시험지", "icon": "pencil", "summary": "고등학교 2학년 · 객관식 5문항 · 각 문항을 누르면 보기와 해설이 나와요", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "글의 주제로 가장 적절한 것은?", "detail": [{ → ok
- 새로 뜬 확인 카드: (없음) · 19.5초
- **비서**: 보내 주신 지문으로 객관식 5문항과 정답·해설을 직접 만들었어요.

가짜 웹: 찾은 말 [] · 연 주소 []
