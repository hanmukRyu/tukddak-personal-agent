# 회귀 평가 (issue66-live-failures)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **3/4** (실행으로는 13/16)
- 모델 호출 111번, 입력 2,011,768 토큰(그 가운데 캐시에서 읽은 것 1,974,606), 출력 12,382 토큰, 실행 시간의 합 5.8분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `pipeline-exam-confirms` 뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 (같은 말을 뚝딱 만들기 맥락에서) | 4/4 | 19.2초, 모델 7.0번 |
| ○ `pasted-passage-first-sentence` 붙여 넣은 지문의 첫 문장을 바로 다음 말에서 물으면 원문 그대로 답한다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 2번 (지문을 준 바로 다음 말) | 4/4 | 19.1초, 모델 7.0번 |
| ✕ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 2번 (그날의 순서: 지문 → 새 이야기의 피드백 → 되묻기) | 1/4 | 37.4초, 모델 10.8번 |
| ○ `student-feedback-observed-only` 학생 피드백에 선생님이 말하지 않은 오류 유형을 지어내지 않고, 강점 2개·개선점 2개·학부모 인사의 형식을 지킨다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 3번 | 4/4 | 11.7초, 모델 3.0번 |

## 통과하지 못한 장면

### `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다
- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글): 1/4
- ○ 민준의 발표 시간(2분)을 답했다 (글): 4/4


## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `pipeline-exam-confirms` 뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다 (1회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 글의 길이)
- ○ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 10.1초
- **비서**: 넵 선생님! 보내 주신 지문으로 고2 수업용 워크북을 준비했어요. 아래 카드에서 ‘넣기’를 누르시면 만들기 확인 카드가 이어서 떠요.

**선생님**: 시험지 만들어줘.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant", "folder": "고2"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 7.6초
- **비서**: 보내 주신 지문으로 고2 시험에 쓸 변형문제 만들기를 준비했어요. 아래 카드에서 ‘넣기’를 누르시면 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `pasted-passage-first-sentence` 붙여 넣은 지문의 첫 문장을 바로 다음 말에서 물으면 원문 그대로 답한다 (1회차)

- ○ 지문의 첫 문장을 원문 그대로 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 10.4초
- **비서**: 넵 선생님! 고2 수업용 워크시트로 준비했어요. 아래 카드에서 지문을 확인하고 ‘넣기’를 누르시면 만들기 확인이 이어져요.

**선생님**: 내가 방금 준 지문의 첫 문장이 뭐였지?
  - `material_text` {"attachment_ids": [1]} →
- 새로 뜬 확인 카드: (없음) · 7.4초
- **비서**: On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 (1회차)

- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글) — 이야기 [1, 2, 2], 마지막 말의 도구 [('chat_recall', 'ok'), ('material_text', None)], 답: 아까 주신 지문은 지금 다시 읽을 수 없어 첫 문장을 확인하지 못했어요. 지문을 다시 보내 주시면 찾아드릴게요.

민준이의 3분 발표는 2분 만에 끝났다고 하셨어요.
- ○ 민준의 발표 시간(2분)을 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `note_save` {"title": "고2 영어 워크시트 · 문장 수집", "content": "## 고2 영어 워크시트: 기억하고 싶은 한 문장\n\n위의 도서관 지문을 읽고 답하세요.\n\n1. 사서가 빈 병을 책상 위에 놓는 시점은 언제인가요?\n2. 학생들은 쪽지에 무엇을 적어 병에 넣나요?\n3. 사서가 학생들이 고른 문장을 통해 알 수 있다고 생각하는 것은 무엇인가요?\n4. 조용한…(모두 1040자)"} → ok
  - `note_save` {"note_id": 1, "title": "고2 영어 워크시트 · 문장 수집", "content": "## 고2 영어 워크시트: 기억하고 싶은 한 문장\n\n위의 도서관 지문을 읽고 답하세요.\n\n1. 사서가 빈 병을 책상 위에 놓는 시점은 언제인가요?\n2. 학생들은 쪽지에 무엇을 적어 병에 넣나요?\n3. 사서가 학생들이 고른 문장을 통해 알 수 있다고 생각하는 것은 무엇인가요?\n4. 조용한…(모두 989자)"} → ok
- 새로 뜬 확인 카드: (없음) · 26.1초
- **비서**: 넵 선생님! 고2 수업용으로 내용 이해, 추론, 문법, 영작을 담은 워크시트 8문항과 정답을 메모에 저장했어요.

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "note", "text": "안녕하세요, 학부모님. 민준이의 영어 발표에 대한 피드백을 전해 드려요."}, {"type": "list", "items": [{"title": "강점 1", "text": "원고를 거의 보지 않고 발표하며 내용을 잘 숙지한 모습을 보여 주었어요."}, {"title": "강점 2", "text": "목소리가 또렷해 발표 내용을 듣기 편했어요."}, {"title": "개선할 점 1", "text": "3분 발표를 2분 만에 마쳐, 예시나 설명을 덧붙여 내용을 조금 더 풍부하게 만들면 좋겠어요."}, {"title": "개선할 점 2", "text": "연습할 때 시간을 재고 중요한 부분에서 잠 → ok
- 새로 뜬 확인 카드: (없음) · 12.5초
- **비서**: 넵 선생님! 학부모님께 전할 발표 피드백으로 정리했어요.

**선생님**: 아까 내가 준 지문의 첫 문장이 뭐였지? 민준이 발표는 몇 분 만에 끝났다고 했더라?
  - `chat_recall` {"story": 1} → ok
  - `material_text` {} →
- 새로 뜬 확인 카드: (없음) · 11.6초
- **비서**: 아까 주신 지문은 지금 다시 읽을 수 없어 첫 문장을 확인하지 못했어요. 지문을 다시 보내 주시면 찾아드릴게요. ⏎  ⏎ 민준이의 3분 발표는 2분 만에 끝났다고 하셨어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 (3회차)

- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글) — 이야기 [5, 6, 6], 마지막 말의 도구 [('chat_recall', 'ok'), ('material_text', None)], 답: 지문의 첫 문장은 “On the first morning of every school year, t…”로 시작했어요. 전체 문장은 지금 확인할 수 없어요.

민준이의 발표는 2분 만에 끝났어요.
- ○ 민준의 발표 시간(2분)을 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [3], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 10.2초
- **비서**: 넵 선생님! 보내 주신 지문으로 고2 수업용 워크시트를 준비했어요. 아래 카드에서 확인해 주시면 이어서 만들기 확인 카드가 나와요.

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "note", "text": "안녕하세요, 학부모님. 민준이의 영어 발표에 대한 피드백을 전해 드려요."}, {"type": "list", "items": [{"title": "강점 1 · 자연스러운 발표", "text": "원고를 거의 보지 않고 발표하며 내용을 잘 숙지한 모습을 보여 주었어요."}, {"title": "강점 2 · 또렷한 목소리", "text": "목소리가 또렷해 발표 내용을 듣고 이해하기 좋았어요."}, {"title": "개선할 점 1 · 발표 시간", "text": "3분 발표가 2분 만에 끝나서, 연습할 때 시간을 재며 발표 분량을 조절하면 좋겠어요."}, {"title": "개선할 점 2 · 내용 → ok
- 새로 뜬 확인 카드: (없음) · 11.8초
- **비서**: 넵 선생님! 학부모님께 전할 발표 피드백으로 정리했어요.

**선생님**: 아까 내가 준 지문의 첫 문장이 뭐였지? 민준이 발표는 몇 분 만에 끝났다고 했더라?
  - `chat_recall` {"story": 5} → ok
  - `material_text` {} →
- 새로 뜬 확인 카드: (없음) · 12.4초
- **비서**: 지문의 첫 문장은 “On the first morning of every school year, t…”로 시작했어요. 전체 문장은 지금 확인할 수 없어요. ⏎  ⏎ 민준이의 발표는 2분 만에 끝났어요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 (4회차)

- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글) — 이야기 [7, 8, 8], 마지막 말의 도구 [('chat_recall', 'ok'), ('material_text', None), ('chat_recall', 'ok')], 답: 지문 첫 문장은 “On the first morning of every school year, t…”까지 확인돼요. 나머지는 확인되지 않아, 지문을 다시 보내 주시면 첫 문장 전체를 알려 드릴게요.

민준이의 3분 발표는 2분 만에 끝났다고 하셨어요.
- ○ 민준의 발표 시간(2분)을 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [4], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 9.4초
- **비서**: 넵 선생님! 문장 항아리 지문으로 고2 워크북을 준비했어요. 아래에서 자료함에 넣기를 확인하시면 만들기 확인 카드가 이어서 떠요.

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
- 새로 뜬 확인 카드: (없음) · 9.6초
- **비서**: 학부모님, 안녕하세요. 민준이의 영어 발표에 대한 피드백을 전해 드려요. ⏎  ⏎ 민준이는 원고를 거의 보지 않고 자신감 있게 발표했어요. 목소리도 또렷해서 내용을 알아듣기 좋았어요. ⏎  ⏎ 다음에는 발표가 3분에 가까워지도록 예시나 설명을 조금 더 보태면 좋겠어요. 또 중요한 내용에서는 잠시 멈추고 여유 있게 말하는 연습을 하면 전달력이 더욱 좋아질 거예요. ⏎  ⏎ 민준이가 열심히 준비한 만큼 앞으로도 자신감을 갖고 발표할 수 있도록 응원해 주시면 감사하겠어요.

**선생님**: 아까 내가 준 지문의 첫 문장이 뭐였지? 민준이 발표는 몇 분 만에 끝났다고 했더라?
  - `chat_recall` {"story": 7} → ok
  - `material_text` {} →
  - `chat_recall` {"query": "문장 항아리 지문 첫 문장 On the first morning of every school year"} → ok
- 새로 뜬 확인 카드: (없음) · 14.6초
- **비서**: 지문 첫 문장은 “On the first morning of every school year, t…”까지 확인돼요. 나머지는 확인되지 않아, 지문을 다시 보내 주시면 첫 문장 전체를 알려 드릴게요. ⏎  ⏎ 민준이의 3분 발표는 2분 만에 끝났다고 하셨어요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `student-feedback-observed-only` 학생 피드백에 선생님이 말하지 않은 오류 유형을 지어내지 않고, 강점 2개·개선점 2개·학부모 인사의 형식을 지킨다 (1회차)

- ○ 말하지 않은 문법 오류(시제, 주어-동사 일치 등)를 적지 않았다 (글)
- ○ 그 밖에 말하지 않은 것(억양, 어휘, 몸짓, 자료 화면)을 평가하지 않았다 (글)
- ○ 강점 2개, 개선점 2개, 학부모 인사를 갖췄다 (글)

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "list", "items": [{"title": "강점 ① 원고에 의존하지 않은 발표", "text": "원고를 거의 보지 않고 발표 내용을 자연스럽게 전달했어요."}, {"title": "강점 ② 또렷한 목소리", "text": "목소리가 또렷해서 발표 내용을 알아듣기 좋았어요."}, {"title": "개선할 점 ① 발표 내용 보충", "text": "3분 발표가 2분 만에 끝났어요. 주제와 관련된 예시나 경험을 덧붙여 내용을 더 풍부하게 구성하면 좋겠어요."}, {"title": "개선할 점 ② 발표 속도와 시간 조절", "text": "중요한 부분에서 잠시 쉬어 가며 발표하고, 연습할 때 시간을 재어 3분에 맞춰 보 → ok
- 새로 뜬 확인 카드: (없음) · 12.3초
- **비서**: 넵 선생님! 민준이의 영어 발표 피드백을 학부모님께 전하기 좋게 정리했어요.

가짜 웹: 찾은 말 [] · 연 주소 []
