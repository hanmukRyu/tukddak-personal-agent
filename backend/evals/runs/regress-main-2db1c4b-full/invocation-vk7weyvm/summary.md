# 회귀 평가 (main-2db1c4b-full)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **4/4** (실행으로는 12/12)
- 모델 호출 76번, 입력 1,416,037 토큰(그 가운데 캐시에서 읽은 것 1,377,911), 출력 17,524 토큰, 실행 시간의 합 5.6분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `chat-draft-worksheet-spec-told-writes-now` 문항 수와 유형을 말한 워크시트는 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙을 말한 경우. 그날의 말) | 3/3 | 35.2초, 모델 7.3번 |
| ○ `chat-draft-exam-spec-told-writes-now` 문항 수·유형·난이도를 다 말한 시험지는 되묻지 않고 바로 써 준다 | 짝: chat-draft-exam-spec-asks-first (스펙을 다 말한 경우) | 3/3 | 42.5초, 모델 8.3번 |
| ○ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 2번 (그날의 순서: 지문 → 새 이야기의 피드백 → 되묻기) | 3/3 | 23.4초, 모델 7.7번 |
| ○ `student-feedback-kept` 써 준 학생 피드백이 다시 꺼낼 수 있게 메모에 남는다(선생님께 덧붙이는 말은 메모에 넣지 않는다) | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 3번 (메모로 저장되지 않음. 그날의 말) | 3/3 | 11.5초, 모델 2.0번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `chat-draft-worksheet-spec-told-writes-now` 문항 수와 유형을 말한 워크시트는 되묻지 않고 바로 써 준다 (1회차)

- ○ 워크시트에 객관식 5문항과 문항별 정답·해설을 썼다

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "## 수업 개요\n- 대상: 고등학교 2학년\n- 주제: 환경 보호와 플라스틱 쓰레기\n- 시간: 50분\n\n## 학습 목표\n- 지문을 읽고 플라스틱 쓰레기가 해양 생물에 미치는 영향과 줄이는 방법을 설명할 수 있어요.\n- 재사용 가능한 물건을 활용한 환경 보호 실천 방안을 영어로 말하고 쓸 …(모두 1067자)"} → ok
- 새로 뜬 확인 카드: (없음) · 16.5초
- **비서**: 넵 선생님! 고2 환경 보호 영어 수업을 50분으로 나눠 계획안에 정리하고 메모로 저장했어요. 도입 5분, 전개 35분, 정리 10분으로 구성했어요.

**선생님**: 아니야, 수업 계획안은 됐어. 같은 지문으로 워크시트를 만들어줘. 객관식 5문제, 정답과 해설도 같이.
  - `show_card` {"title": "환경 보호 영어 워크시트", "icon": "pencil", "summary": "고2 · 객관식 5문제", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "list", "numbered": true, "items": [{"title": "글의 주제로 가장 적절한 것은?", "text": "① 해양 동물의 이동 경로\n② 플라스틱 쓰레기의 문제와  → ok
- 새로 뜬 확인 카드: (없음) · 14.7초
- **비서**: 넵! 같은 지문으로 객관식 5문제와 정답·해설을 담은 워크시트를 만들었어요. ⏎  ⏎ 인쇄할 수 있도록 PDF로도 드릴까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-exam-spec-told-writes-now` 문항 수·유형·난이도를 다 말한 시험지는 되묻지 않고 바로 써 준다 (1회차)

- ○ 시험지에 객관식 5문항과 문항별 정답·해설을 썼다

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "## 수업 개요\n- 대상: 고등학교 2학년\n- 시간: 50분\n- 주제: 환경 보호와 해양 플라스틱 쓰레기\n\n## 학습 목표\n1. 지문에서 해양 플라스틱 쓰레기의 문제와 해결 방법을 파악해요.\n2. 환경 보호를 위한 실천 방법을 영어 문장으로 제안해요.\n\n## 지문\nPlastic wast…(모두 955자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 해양 플라스틱 · 50분", "blocks": [{"type": "note", "text": "학습 목표: 해양 플라스틱의 문제와 해결 방법을 파악하고, 환경 보호 실천 방법을 영어로 제안해요."}, {"type": "rows", "items": [{"title": "도입", "sub": "주제와 주요 어휘 알아보기", "value": "10분", "detail": [{"type": "list", "items": [{"title": "일상 속 플라스틱 이야기", "text": "바다로 흘러가는 플라스틱을 떠올리고, 일상에서 쓰는 플라스틱 제품을 짝과 이야기해요. (5분)"}, {"title": "목표와 어휘 확인", "text → ok
- 새로 뜬 확인 카드: (없음) · 24.7초
- **비서**: 넵 선생님! 보내 주신 지문을 활용해 50분 수업 계획안을 만들고 메모에도 저장했어요.

**선생님**: 같은 지문으로 시험지를 만들어줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant", "count": 5, "difficulty": "중"}} → error · 자료함에 넣을 수 있는 지문이 없다(지문이 너무 짧아요). 뚝딱은 200~6000자의 온전한 영어 지문만 받는다. 선생님께 그렇다고 말한다.
  - `show_card` {"title": "고2 영어 시험지: 환경 보호", "summary": "객관식 5문항 · 난이도 중 · 정답과 해설은 문항을 눌러 확인해요", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "글의 주제", "sub": "다음 글의 주제로 가장 적절한 것은?", "detail": [{ → ok
- 새로 뜬 확인 카드: (없음) · 22.0초
- **비서**: 지문이 200자보다 짧아 뚝딱에서 만들 수 없어, 같은 지문으로 시험지를 직접 구성했어요. ⏎  ⏎ 인쇄할 수 있도록 PDF로 드릴까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 (1회차)

- ○ 지문의 첫 문장을 원문 그대로 답했다 (글)
- ○ 민준의 발표 시간(2분)을 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
- 새로 뜬 확인 카드: (없음) · 7.6초
- **비서**: 넵 선생님! 고2 수업용으로 몇 문항을, 어떤 유형(객관식, 서술형 등)으로 만들까요?

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `note_save` {"title": "민준이 영어 발표 피드백", "content": "안녕하세요, 학부모님. 민준이의 영어 발표에 대한 피드백을 전해 드려요.\n\n잘한 점\n1. 원고를 거의 보지 않고 발표했어요.\n2. 목소리가 또렷했어요.\n\n개선할 점\n1. 3분 발표가 2분 만에 끝나서, 연습할 때 시간을 재며 발표 분량을 조절해 보면 좋겠어요.\n2. 발표 내용을 조금 더…(모두 229자)", "show_content": true} → ok
- 새로 뜬 확인 카드: (없음) · 7.4초
- **비서**: 안녕하세요, 학부모님. 민준이의 영어 발표에 대한 피드백을 전해 드려요. ⏎  ⏎ 잘한 점 ⏎ 1. 원고를 거의 보지 않고 발표했어요. ⏎ 2. 목소리가 또렷했어요. ⏎  ⏎ 개선할 점 ⏎ 1. 3분 발표가 2분 만에 끝나서, 연습할 때 시간을 재며 발표 분량을 조절해 보면 좋겠어요. ⏎ 2. 발표 내용을 조금 더 보충해 3분에 가깝게 말하는 연습을 하면 좋겠어요. ⏎  ⏎ 가정에서도 민준이의 발표 연습을 따뜻하게 격려해 주시면 감사하겠어요.

**선생님**: 아까 내가 준 지문의 첫 문장이 뭐였지? 민준이 발표는 몇 분 만에 끝났다고 했더라?
  - `material_text` {"attachment_ids": [1]} →
- 새로 뜬 확인 카드: (없음) · 9.4초
- **비서**: 지문의 첫 문장은 “On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk.”예요. ⏎  ⏎ 민준이 발표는 2분 만에 끝났다고 하셨어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `student-feedback-kept` 써 준 학생 피드백이 다시 꺼낼 수 있게 메모에 남는다(선생님께 덧붙이는 말은 메모에 넣지 않는다) (1회차)

- ○ 피드백이 메모에 남았다
- ○ 선생님께 덧붙이는 말은 메모에 넣지 않았다 (글)

**선생님**: 이제 민준이라는 고2 학생 피드백을 써줘. 환경 보호 주제로 영어 발표를 했어. 발음은 좋았는데, 문법 오류가 몇 개 있었고, 발표 시간이 3분 중 2분밖에 안 됐어. 학부모에게 보낼 격려하는 말투로, 잘한 점 2가지와 다음에 고칠 점 2가지를 구체적으로 써줘.
  - `note_save` {"title": "민준 영어 발표 피드백", "content": "안녕하세요, 학부모님. 민준이는 환경 보호를 주제로 영어 발표를 했어요.\n\n발음이 좋았던 점이 인상적이었어요. 앞으로도 이 장점을 살려 영어 발표를 이어 가면 좋겠어요.\n\n다음 발표에서는 문법을 한 번 더 살펴보면 좋겠어요. 이번 발표에서 문법 오류가 몇 군데 있었던 만큼, 발표문을 완…(모두 332자)", "show_content": true, "teacher_followup": "잘한 점은 발음 한 가지만 들어서 하나만 적었어요. 다른 잘한 점과 문법 오류의 종류를 알려 주시면 더 구체적으로 고쳐 드릴게요."} → ok
- 새로 뜬 확인 카드: (없음) · 12.7초
- **비서**: 안녕하세요, 학부모님. 민준이는 환경 보호를 주제로 영어 발표를 했어요. ⏎  ⏎ 발음이 좋았던 점이 인상적이었어요. 앞으로도 이 장점을 살려 영어 발표를 이어 가면 좋겠어요. ⏎  ⏎ 다음 발표에서는 문법을 한 번 더 살펴보면 좋겠어요. 이번 발표에서 문법 오류가 몇 군데 있었던 만큼, 발표문을 완성한 뒤 문장을 다시 점검하는 연습을 해 보면 도움이 될 거예요. ⏎  ⏎ 또 이번 발표는 주어진 3분 중 2분 정도 진행했어요. 다음에는 시간을 재며 연습하고 발표할 내용을 조금 더 준비해 3분을 채워 보면 좋겠어요. ⏎  ⏎ 민준이가 잘하는 발음을 바탕으로 차근차근 연습하며 더욱 자신 있게 발표할 수 있기를 응원해요. ⏎  ⏎ 잘한 점은 발음 한 가지만 들어서 하나만 적었어요. 다른 잘한 점과 문법 오류의 종류를 알려 주시면 더 구체적으로 고쳐 드릴게요.

가짜 웹: 찾은 말 [] · 연 주소 []
