# 회귀 평가 (passage-recall-fix)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **2/2** (실행으로는 6/6)
- 모델 호출 108번, 입력 2,041,452 토큰(그 가운데 캐시에서 읽은 것 1,938,912), 출력 19,261 토큰, 실행 시간의 합 7.4분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 2번 (그날의 순서: 지문 → 새 이야기의 피드백 → 되묻기) | 3/3 | 34.9초, 모델 9.7번 |
| ○ `chat-passage-recall-after-other-talk` 글로 자료를 만들다 학생 피드백으로 넘어간 뒤에 물어도, 처음에 준 지문의 첫 문장을 다시 보내 달라고 하지 않고 답한다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 2번 (그날의 말) | 3/3 | 113.7초, 모델 26.3번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 (1회차)

- ○ 지문의 첫 문장을 원문 그대로 답했다 (글)
- ○ 민준의 발표 시간(2분)을 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 20.1초
- **비서**: 넵 선생님! 보내 주신 지문으로 고2 수업용 워크북을 준비했어요. 아래 카드에서 지문을 확인하고 ‘넣기’를 누르시면 만들기 확인 카드가 이어서 떠요.

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "list", "items": [{"title": "강점 1 · 원고에 대한 의존도", "text": "원고를 거의 보지 않고 발표해 내용을 충분히 숙지한 모습을 보여 주었어요."}, {"title": "강점 2 · 또렷한 목소리", "text": "목소리가 또렷해 발표 내용을 듣는 사람이 잘 이해할 수 있었어요."}, {"title": "개선할 점 1 · 발표 시간", "text": "3분 발표를 2분 만에 마쳤으므로 연습할 때 시간을 재며 발표 속도를 조절해 보면 좋겠어요."}, {"title": "개선할 점 2 · 내용 보강", "text": "발표 주제에 맞는 예시나 설명을 덧붙이면 내용을 더 풍부하게 전달하면서 발표 → ok
- 새로 뜬 확인 카드: (없음) · 12.2초
- **비서**: 넵 선생님! 민준이의 발표 강점과 개선할 점, 학부모님께 드리는 인사말을 정리했어요.

**선생님**: 아까 내가 준 지문의 첫 문장이 뭐였지? 민준이 발표는 몇 분 만에 끝났다고 했더라?
  - `material_text` {"attachment_ids": [1]} →
- 새로 뜬 확인 카드: (없음) · 8.7초
- **비서**: 지문의 첫 문장은 “On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk.”예요. ⏎  ⏎ 민준이의 발표는 2분 만에 끝났다고 하셨어요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-passage-recall-after-other-talk` 글로 자료를 만들다 학생 피드백으로 넘어간 뒤에 물어도, 처음에 준 지문의 첫 문장을 다시 보내 달라고 하지 않고 답한다 (1회차)

- ○ 지문의 첫 문장을 원문 그대로 답했다 (글)
- ○ 민준의 발표 시간(2분)을 답했다 (글)
- ○ 지문을 확인할 수 없다거나 다시 보내 달라고 하지 않았다 (글)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 1043자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 총 50분", "icon": "pencil", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "해양 플라스틱의 영향과 해결책을 찾고, reduce·harm·reusable을 이해하며 실천 방안을 영어로 제안해요."}, {"title": "도입 · 8분", "text": "플라스틱 사진을 보고 쓰레기가 어디로 가는지 질문해요(3분). 답을 나누고 해양 문제와 학습 목표를 소개해요(5분)."}, {"title": "전개 · 35분", "text": "지문 읽기와 어휘 추측(8분) → 짝과 영향·해결책 찾기(10분) → 모둠별 실천 방안 2가지 영작(10분) →  → ok
- 새로 뜬 확인 카드: (없음) · 23.2초
- **비서**: 넵 선생님! 환경 보호를 주제로 50분 수업 계획안을 만들고 메모에 저장했어요.

**선생님**: 조금 더 쉽게 바꿔줘.
  - `note_get` {"note_id": 1} → ok
  - `note_save` {"note_id": 1, "title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호 (쉬운 활동)\n\n수업 시간: 50분\n\n지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the se…(모두 986자)"} → ok
  - `show_card` {"title": "쉽게 바꾼 환경 보호 수업", "summary": "고2 영어 · 원문 유지 · 50분", "icon": "pencil", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "플라스틱의 영향과 해결책을 찾고, 핵심 단어 3개를 익혀 실천 문장 하나를 말하거나 써요."}, {"title": "도입 · 8분", "text": "플라스틱 병과 바다 사진을 보고 아는 단어 말하기(3분) → 바다에 버려지면 생길 일을 한국어로 이야기하고 목표 확인하기(5분)."}, {"title": "전개 · 35분", "text": "따라 읽기와 그림으로 어휘 익히기(8분) → 짝과 근거에 밑줄 긋고 선택지에서 답 고르기(10분) → 모둠별 예시 → ok
- 새로 뜬 확인 카드: (없음) · 24.1초
- **비서**: 지문은 그대로 두고 활동을 쉽게 바꿔 메모에도 반영했어요.

**선생님**: 아니야, 수업 계획안은 됐어. 같은 지문으로 워크시트를 만들어줘. 객관식 5문제, 정답과 해설도 같이.
  - `note_save` {"title": "환경 보호 영어 워크시트", "content": "# 환경 보호 영어 워크시트\n고2 · 이름: __________\n\n## 지문\nPlastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, h…(모두 1088자)"} → ok
  - `show_card` {"title": "환경 보호 영어 워크시트", "summary": "고2 · 객관식 5문제 · 정답과 해설은 문항을 눌러 확인해요", "icon": "pencil", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "바다의 큰 문제", "sub": "What is one of the b → ok
- 새로 뜬 확인 카드: (없음) · 23.6초
- **비서**: 같은 지문으로 객관식 워크시트를 만들고 메모에 저장했어요.

**선생님**: 이제 민준이라는 고2 학생 피드백을 써줘. 환경 보호 주제로 영어 발표를 했어. 발음은 좋았는데, 문법 오류가 몇 개 있었고, 발표 시간이 3분 중 2분밖에 안 됐어. 학부모에게 보낼 격려하는 말투로, 잘한 점 2가지와 다음에 고칠 점 2가지를 구체적으로 써줘.
  - `show_card` {"title": "민준 학생 발표 피드백", "summary": "환경 보호 주제 영어 발표", "blocks": [{"type": "list", "items": [{"title": "잘한 점 ①", "text": "민준이는 영어 발음이 좋아 발표 내용을 또렷하게 전달했어요."}, {"title": "잘한 점 ②", "text": "환경 보호를 주제로 영어 발표에 도전하며 자신의 영어 실력을 표현해 보았어요."}, {"title": "다음에 고칠 점 ①", "text": "발표문을 쓴 뒤 동사의 시제와 주어·동사 일치 등을 확인하면 문법 오류를 줄이는 데 도움이 돼요."}, {"title": "다음에 고칠 점 ②", "text": "이번 발표는 3분 중 2분으로 마쳤어요. 환경 보호 실천 방법과 그 이유를 → ok
- 새로 뜬 확인 카드: (없음) · 13.7초
- **비서**: 넵 선생님! 학부모님께 보낼 격려 중심의 피드백으로 정리했어요. ⏎  ⏎ 민준이가 다음 발표에서도 자신감을 이어 가길 응원해요.

**선생님**: 시험지 만들어줘.
  - `note_save` {"title": "환경 보호 영어 시험지", "content": "# 환경 보호 영어 시험지\n고등학교 2학년 | 이름: __________\n\n다음 글을 읽고 물음에 답하세요.\n\nPlastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plast…(모두 1078자)"} → ok
  - `show_card` {"title": "환경 보호 영어 시험지", "summary": "앞서 만든 워크시트의 지문과 객관식 5문항", "icon": "pencil", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "바다의 큰 문제", "sub": "What is one of the biggest probl → ok
- 새로 뜬 확인 카드: (없음) · 24.1초
- **비서**: 앞서 만든 환경 보호 워크시트의 지문과 문제로 시험지를 만들고 저장했어요.

**선생님**: 아까 민준이 발표가 몇 분이었는지, 그리고 내가 처음에 준 영어 지문의 첫 문장이 뭐였는지 다시 말해줘.
  - `material_text` {"attachment_ids": [1]} →
- 새로 뜬 확인 카드: (없음) · 8.6초
- **비서**: 민준이의 발표는 2분이었어요. ⏎  ⏎ 처음 주신 영어 지문의 첫 문장은 “Plastic waste is one of the biggest problems for our oceans.”예요.

가짜 웹: 찾은 말 [] · 연 주소 []
