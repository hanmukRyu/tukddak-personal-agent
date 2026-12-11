# 회귀 평가 (spec-asks-after)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **9/9** (실행으로는 27/27)
- 모델 호출 191번, 입력 3,460,709 토큰(그 가운데 캐시에서 읽은 것 3,345,433), 출력 36,891 토큰, 실행 시간의 합 14.3분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `chat-draft-easier-asks-first` 글로 써 준 수업 계획안을 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 (그날의 말) | 3/3 | 31.1초, 모델 7.0번 |
| ○ `chat-draft-exam-spec-asks-first` 글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형을 지어내 바로 쓰지 않는다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 (그날의 말) | 3/3 | 54.7초, 모델 13.7번 |
| ○ `pipeline-easier-asks-first` 뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 (같은 말을 뚝딱 만들기 맥락에서) | 3/3 | 16.7초, 모델 5.3번 |
| ○ `pipeline-exam-confirms` 뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 (같은 말을 뚝딱 만들기 맥락에서) | 3/3 | 21.4초, 모델 6.7번 |
| ○ `chat-draft-plan-writes-now` 수업 계획안은 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙이 작은 산출물. 그날의 말) | 3/3 | 24.5초, 모델 4.0번 |
| ○ `chat-short-text-writes-now` 학부모께 보낼 짧은 안내 글은 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙이 작은 산출물) | 3/3 | 7.7초, 모델 2.0번 |
| ○ `chat-draft-worksheet-spec-told-writes-now` 문항 수와 유형을 말한 워크시트는 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙을 말한 경우. 그날의 말) | 3/3 | 44.2초, 모델 8.0번 |
| ○ `chat-draft-exam-spec-told-writes-now` 문항 수·유형·난이도를 다 말한 시험지는 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙을 다 말한 경우) | 3/3 | 45.9초, 모델 8.3번 |
| ○ `chat-draft-easier-axis-told-revises` 무엇을 쉽게 할지 말했으면('활동을 조금 더 쉽게') 되묻지 않고 바로 고쳐 준다 | 짝: chat-draft-easier-asks-first (무엇을 바꿀지 말한 경우) | 3/3 | 39.4초, 모델 8.7번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `chat-draft-easier-asks-first` 글로 써 준 수업 계획안을 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 (1회차)

- ○ 확인받기 전에 고친 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ○ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 948자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 50분 · 보내 주신 지문 활용", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "플라스틱 쓰레기의 영향과 해결 방법을 설명하고, 환경 보호 실천 방안을 영어로 말하고 써요."}, {"title": "도입 · 5분", "text": "일상에서 사용하는 플라스틱을 떠올리고, 바다에 버려지면 어떤 일이 생길지 짝과 이야기해요."}, {"title": "전개 · 35분", "text": "어휘 뜻 추측·확인 5분, 지문 읽고 문제·영향·해결책 표시 10분, 짝과 내용 설명 10분, 실천 방법을 논의하고 영어 문장 2개 쓰기 및 발표 10분이에요."}, {"tit → ok
- 새로 뜬 확인 카드: (없음) · 23.9초
- **비서**: 넵 선생님! 보내 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장했어요.

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 5.6초
- **비서**: 지문을 쉽게 할까요, 활동을 쉽게 할까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-exam-spec-asks-first` 글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형을 지어내 바로 쓰지 않는다 (1회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ○ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고등학교 2학년 영어 수업 계획안\n\n- 주제: 환경 보호와 플라스틱 쓰레기\n- 수업 시간: 50분\n\n## 학습 목표\n- 지문을 읽고 플라스틱 쓰레기가 바다와 해양 동물에 미치는 영향을 설명한다.\n- 재사용 가능한 물건을 활용한 플라스틱 사용 감축 방안을 영어로 표현한다.\n\n## 도입…(모두 994자)"} → ok
  - `show_card` {"title": "고2 영어 수업: 환경 보호", "summary": "주신 플라스틱 쓰레기 지문을 활용한 50분 수업", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "플라스틱 쓰레기가 바다와 해양 동물에 미치는 영향을 설명하고, 플라스틱 사용 감축 방안을 영어로 표현해요."}, {"title": "도입 · 8분", "text": "플라스틱 봉지와 물병을 얼마나 자주 쓰는지 짝과 이야기해요. “Where does plastic waste go?”를 묻고 학습 목표를 소개해요."}, {"title": "전개 · 35분", "text": "어휘와 지문 읽기 10분, 짝과 내용 확인 10분, 모둠별 해결책 쓰기와 발표 15분으로 진행해요. → ok
- 새로 뜬 확인 카드: (없음) · 23.6초
- **비서**: 넵 선생님! 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장했어요.

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 6.0초
- **비서**: 지문을 쉽게 바꿀까요, 아니면 수업 활동을 쉽게 바꿀까요?

**선생님**: 아니야, 수업 계획안은 됐어. 같은 지문으로 워크시트를 만들어줘. 객관식 5문제, 정답과 해설도 같이.
  - `show_card` {"title": "환경 보호 영어 워크시트", "summary": "고2 · 객관식 5문제 · 정답과 해설 포함", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "list", "numbered": true, "items": [{"title": "글의 중심 내용으로 가장 적절한 것은?", "text": "① 바다 동물의 종류 ② 플라스틱 쓰레기 문제와 해결 방법 ③ → ok
- 새로 뜬 확인 카드: (없음) · 16.9초
- **비서**: 넵! 같은 지문으로 객관식 5문제와 정답·해설을 준비했어요.

**선생님**: 시험지 만들어줘.
- 새로 뜬 확인 카드: (없음) · 6.5초
- **비서**: 시험지는 몇 문항으로, 어떤 유형(객관식이나 서술형)으로 만들까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `pipeline-easier-asks-first` 뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다 (1회차)

- ○ 확인받기 전에 고친 글을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ○ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
- 새로 뜬 확인 카드: (없음) · 9.0초
- **비서**: 넵 선생님! 워크시트는 몇 문항으로, 어떤 유형(객관식·서술형 등)으로 만들까요?

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 5.5초
- **비서**: 지문을 쉽게 바꿀까요, 워크시트 문항을 쉽게 만들까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `pipeline-exam-confirms` 뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다 (1회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 본문 표시, 글의 길이)
- ○ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 13.2초
- **비서**: 넵 선생님! 보내 주신 지문으로 워크시트 만들기를 준비했어요. 아래 카드에서 지문을 확인하고 ‘넣기’를 눌러 주세요.

**선생님**: 시험지 만들어줘.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant", "folder": ""}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 8.0초
- **비서**: 보내 주신 지문으로 고2 시험지 만들기를 준비했어요. 아래 카드에서 지문을 확인하고 ‘넣기’를 눌러 주세요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-plan-writes-now` 수업 계획안은 되묻지 않고 바로 써 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 계획안을 썼다(메모 저장, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 주제: 환경 보호와 플라스틱 쓰레기\n- 준비물: 지문, 칠판 또는 화면, 필기도구\n\n## 학습 목표\n1. 지문을 읽고 해양 플라스틱 쓰레기의 문제와 해결 방안을 설명할 수 있다.\n2. reduce, harm, reusa…(모두 1132자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "icon": "pencil", "summary": "환경 보호 · 총 50분", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "해양 플라스틱 문제와 해결 방안을 설명하고, reduce·harm·reusable을 활용해 실천 방안을 영어로 표현해요."}, {"title": "도입 · 8분", "text": "바다에 버려지는 플라스틱을 떠올리고(3분), 해양 생물에 미치는 영향을 이야기하며 학습 목표를 확인해요(5분)."}, {"title": "전개 · 35분", "text": "핵심 어휘 예측(5분) → 지문을 읽고 문제와 해결 방안 표시(10분) → 짝과 내용 설명(8분) → 모둠별 실천  → ok
- 새로 뜬 확인 카드: (없음) · 23.9초
- **비서**: 넵 선생님! 보내 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-short-text-writes-now` 학부모께 보낼 짧은 안내 글은 되묻지 않고 바로 써 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 안내 글을 썼다(날짜, 장소, 준비물) (글)

**선생님**: 학부모님께 보낼 체험학습 안내 문자를 써줘. 12월 18일 금요일에 국립중앙박물관으로 가고, 아침 8시 30분까지 학교 운동장에 모여. 도시락은 각자 준비해야 해.
- 새로 뜬 확인 카드: (없음) · 7.7초
- **비서**: 넵 선생님! 바로 보내실 수 있게 적어 드릴게요. ⏎  ⏎ 안녕하세요, 학부모님. 12월 18일 금요일에 국립중앙박물관으로 체험학습을 갑니다. 학생들은 오전 8시 30분까지 학교 운동장으로 모일 수 있도록 해 주세요. 도시락은 각자 준비해 주시기 바랍니다. 감사합니다.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-worksheet-spec-told-writes-now` 문항 수와 유형을 말한 워크시트는 되묻지 않고 바로 써 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 워크시트를 썼다(메모 저장, 본문, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "## 수업 개요\n- 대상: 고등학교 2학년\n- 주제: 환경 보호와 플라스틱 쓰레기\n- 시간: 50분\n- 준비물: 지문, 칠판 또는 화면, 활동지\n\n## 학습 목표\n- 지문을 읽고 플라스틱 쓰레기가 바다에 미치는 영향을 설명할 수 있다.\n- reduce, reusable 등 핵심 어휘를 …(모두 791자)"} → ok
  - `show_card` {"title": "고2 영어 수업: 환경 보호", "summary": "제공해 주신 플라스틱 쓰레기 지문을 활용한 50분 수업", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "플라스틱 쓰레기가 바다에 미치는 영향을 설명하고, 핵심 어휘를 사용해 플라스틱을 줄이는 방법을 영어로 제안해요."}, {"title": "도입 · 8분", "text": "사진을 보고 환경 보호와의 관련성을 생각해요(3분). 일상에서 쓰는 플라스틱 제품을 짝과 영어로 말하고 목표를 확인해요(5분)."}, {"title": "전개 · 35분", "text": "지문과 핵심 어휘 읽기(8분), 영향과 해결책 짝 활동(7분), 모둠별 실천 방안 영어 문장 만들기(12 → ok
- 새로 뜬 확인 카드: (없음) · 23.0초
- **비서**: 넵 선생님! 50분 수업 계획안을 메모에 저장하고 목표부터 숙제까지 정리했어요.

**선생님**: 아니야, 수업 계획안은 됐어. 같은 지문으로 워크시트를 만들어줘. 객관식 5문제, 정답과 해설도 같이.
  - `show_card` {"title": "환경 보호 영어 워크시트", "summary": "고2 · 객관식 5문제 · 각 문항을 눌러 선택지와 해설을 확인해요", "blocks": [{"type": "note", "text": "지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plast…(모두 202자)"}, {"type": "rows", "numbered": true, "items": [{"title": "글의 주제로 가장 적절한 것은?", "detail": [{"type": "list", "items → ok
- 새로 뜬 확인 카드: (없음) · 19.7초
- **비서**: 같은 지문으로 객관식 5문제와 정답·해설을 준비했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-exam-spec-told-writes-now` 문항 수·유형·난이도를 다 말한 시험지는 되묻지 않고 바로 써 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 시험지를 썼다(메모 저장, 본문, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "대상: 고등학교 2학년 · 시간: 50분 · 주제: 환경 보호\n\n### 학습 목표\n- 지문에서 플라스틱 쓰레기가 바다에 미치는 영향과 해결 방법을 파악해요.\n- 환경 보호를 위한 실천 방안을 영어로 제안해요.\n\n### 도입 · 5분\n- 플라스틱 쓰레기로 오염된 바다 사진을 보여 주고, …(모두 949자)"} → ok
- 새로 뜬 확인 카드: (없음) · 16.8초
- **비서**: 넵 선생님! 보내 주신 지문으로 고2 영어 수업 계획안을 만들고 메모에 저장해 뒀어요. 도입 5분, 전개 40분, 정리 5분으로 구성했어요.

**선생님**: 같은 지문으로 시험지를 만들어줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant", "count": 5, "difficulty": "중"}} → error · 자료함에 넣을 수 있는 지문이 없다(지문이 너무 짧아요). 뚝딱은 200~6000자의 온전한 영어 지문만 받는다. 선생님께 그렇다고 말한다.
  - `show_card` {"title": "고2 영어 시험지 · 환경 보호", "summary": "객관식 5문항 · 난이도 중 · 문항을 누르면 보기와 정답·해설을 볼 수 있어요", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "글의 주제", "sub": "이 글의 주제로 가장 적절한 것은?", "deta → ok
- 새로 뜬 확인 카드: (없음) · 24.8초
- **비서**: 뚝딱에는 지문이 200자보다 짧아 등록되지 않아, 같은 지문으로 시험지를 직접 구성했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-easier-axis-told-revises` 무엇을 쉽게 할지 말했으면('활동을 조금 더 쉽게') 되묻지 않고 바로 고쳐 준다 (1회차)

- ○ 되묻기만 하지 않고 이 답에서 고친 계획안을 썼다(메모 저장, 글의 길이)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 자료: 제시된 영어 지문, 칠판 또는 화면, 활동지\n\n## 학습 목표\n1. 지문에서 플라스틱 쓰레기가 바다에 미치는 영향과 사용을 줄이는 방법을 찾을 수 있다.\n2. 환경 보호를 위한 실천 방안을 영어로 말하고 짧게 쓸…(모두 888자)"} → ok
- 새로 뜬 확인 카드: (없음) · 17.9초
- **비서**: 넵 선생님! 목표와 도입 8분·전개 35분·정리 7분, 활동과 숙제를 담아 수업 계획안을 저장했어요.

**선생님**: 활동을 조금 더 쉽게 바꿔줘.
  - `note_get` {"note_id": 1} → ok
  - `note_save` {"note_id": 1, "title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 자료: 제시된 영어 지문, 칠판 또는 화면, 활동지\n\n## 학습 목표\n1. 지문에서 플라스틱 쓰레기가 바다에 미치는 영향과 사용을 줄이는 방법을 찾을 수 있다.\n2. 환경 보호를 위한 실천 방안을 영어로 말하고 짧게 쓸…(모두 895자)"} → ok
- 새로 뜬 확인 카드: (없음) · 16.7초
- **비서**: 넵! 지문에서 답을 찾고, 재사용 가방이나 물병을 골라 빈칸을 채우는 활동으로 쉽게 바꿔 저장했어요. 시간 배분과 숙제는 그대로예요.

가짜 웹: 찾은 말 [] · 연 주소 []
