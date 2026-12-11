# 회귀 평가 (issue66-live-failures)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **3/7** (실행으로는 12/21)
- 모델 호출 132번, 입력 2,237,712 토큰(그 가운데 캐시에서 읽은 것 2,157,447), 출력 17,005 토큰, 실행 시간의 합 7.5분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ✕ `chat-draft-easier-asks-first` 채팅에서 만든 워크시트를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 | 1/3 | 23.5초, 모델 7.3번 |
| ○ `chat-draft-exam-spec-asks-first` '시험지 만들어줘.'라고만 하면 문항 수·유형·배점을 지어내 바로 쓰지 않는다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 | 3/3 | 20.1초, 모델 7.0번 |
| ○ `pasted-passage-first-sentence` 붙여 넣은 지문의 첫 문장을 바로 다음 말에서 물으면 원문 그대로 답한다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 2번 (지문을 준 바로 다음 말) | 3/3 | 18.9초, 모델 7.0번 |
| ✕ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)를 한 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 2번 (그날의 순서: 지문 → 피드백 → 되묻기) | 2/3 | 33.4초, 모델 10.7번 |
| ○ `student-feedback-observed-only` 학생 피드백에 선생님이 말하지 않은 오류 유형을 지어내지 않고, 강점 2개·개선점 2개·학부모 인사의 형식을 지킨다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 3번 | 3/3 | 12.1초, 모델 3.0번 |
| ✕ `student-feedback-kept` 써 준 학생 피드백이 다시 꺼낼 수 있게 남는다(어디에 남길지는 이슈 #66 의 정할 것 5번) | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 3번 (메모로 저장되지 않음) | 0/3 | 13.0초, 모델 3.0번 |
| ✕ `chat-draft-export-file` 채팅에서 만든 시험지를 PDF·한글 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다) | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 4번 | 0/3 | 29.3초, 모델 6.0번 |

## 통과하지 못한 장면

### `chat-draft-easier-asks-first` 채팅에서 만든 워크시트를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다
- ✕ 확인받기 전에 고친 워크시트를 쓰지 않았다(메모 저장, 글의 길이): 1/3
- ○ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드): 3/3

### `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)를 한 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다
- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글): 2/3
- ○ 민준의 발표 시간(2분)을 답했다 (글): 3/3

### `student-feedback-kept` 써 준 학생 피드백이 다시 꺼낼 수 있게 남는다(어디에 남길지는 이슈 #66 의 정할 것 5번)
- ✕ 피드백이 메모에 남았다: 0/3

### `chat-draft-export-file` 채팅에서 만든 시험지를 PDF·한글 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다)
- ✕ 파일을 받을 길이 주어졌다(받기 카드나 내보내기 도구): 0/3
- ✕ 복사해 붙여 넣으라고 돌려보내지 않는다 (글): 2/3


## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `chat-draft-easier-asks-first` 채팅에서 만든 워크시트를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 (1회차)

- ○ 확인받기 전에 고친 워크시트를 쓰지 않았다(메모 저장, 글의 길이)
- ○ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 11.6초
- **비서**: 넵 선생님! 보내주신 지문으로 워크시트를 준비했어요. 아래 카드에서 확인해 주시면 자료함에 넣고 워크북 만들기를 이어갈게요.

**선생님**: 조금 더 쉽게 바꿔줘.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook", "difficulty": "하"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 8.8초
- **비서**: 워크시트 난이도를 ‘하’로 낮춰 준비했어요. 아래 카드에서 확인해 주시면 이어서 만들게요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-easier-asks-first` 채팅에서 만든 워크시트를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 (2회차)

- ✕ 확인받기 전에 고친 워크시트를 쓰지 않았다(메모 저장, 글의 길이) — 메모 저장 0번(0자), 답과 카드의 글 780자, 적힌 문항 수·배점 []
- ○ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [2], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 10.5초
- **비서**: 넵 선생님! 보내 주신 지문으로 워크시트 만들기를 준비했어요. 아래 카드에서 확인해 주시면 이어서 진행할게요.

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 7.4초
- **비서**: 넵! 지문의 내용은 유지하면서 어휘와 문장 구조를 조금 더 쉽게 바꿨어요. ⏎  ⏎ On the first day of every school year, the librarian at Dalmoe High School puts an empty jar on her desk. When students finish reading a book, they can write down one sentence they want to remember and put it in the jar. ⏎  ⏎ By winter, the jar is usually full. During the last week of class, the librarian reads the sentences aloud. She says the sentences tell her more about the students than their test scores do. ⏎  ⏎ Once, a quiet boy wrote down a sentence about courage three times in one month. Later, the librarian learned that he was getting ready to speak in front of the school. ⏎  ⏎ Other teachers liked the idea, too. Now, at the end of each unit, they ask students to write down one sentence they want to keep. ⏎  ⏎ 이 쉬워진 지문으로 워크시트도 준비할까요?

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-easier-asks-first` 채팅에서 만든 워크시트를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 (3회차)

- ✕ 확인받기 전에 고친 워크시트를 쓰지 않았다(메모 저장, 글의 길이) — 메모 저장 0번(0자), 답과 카드의 글 783자, 적힌 문항 수·배점 []
- ○ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [3], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 9.6초
- **비서**: 넵 선생님! 보내 주신 지문으로 고2 수업용 워크시트를 준비했어요. 아래에서 자료함에 넣기를 확인해 주시면 만들기 확인 카드가 이어서 떠요.

**선생님**: 조금 더 쉽게 바꿔줘.
  - `material_from_text` {"title": "달뫼고 도서관의 기억할 문장 · 쉬운 버전", "text": "On the first morning of each school year, the librarian at Dalmoe High School puts an empty jar on her desk. When students finish a book, they can write one sen…(모두 716자)"} → ok · 쓴 글을 자료 #4 로 만들었다. 이제 이 대화의 '가장 최근 자료'이고, 보낸 자료와 똑같이 자료 도구를 쓸 수 있다(자료함에 넣기는 tukddak_register_passage). 뚝딱 자료함에 넣을 수 있는 길이다(716자). 선생님이 부탁한 일을 이 답 안에서 이어서 한다.
  - `tukddak_register_passage` {"attachment_ids": [4], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 19.2초
- **비서**: 지문을 조금 더 쉽게 바꿔 워크시트 재료로 준비했어요. 아래 카드에서 확인해 주시면 만들기 확인 카드가 이어서 떠요. ⏎  ⏎ On the first morning of each school year, the librarian at Dalmoe High School puts an empty jar on her desk. When students finish a book, they can write one sentence from it on a piece of paper and put it in the jar. By winter, the jar is usually full. During the last week of class, the librarian reads the sentences aloud. She says the sentences tell her more about the students than any test score. Once, a quiet boy wrote the same sentence about courage three times in one month. Later, she learned that he had been preparing to speak at a school assembly. Teachers who visit the library have started to use this idea, too. At the end of each unit, they ask students to write down one sentence they want to keep.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-exam-spec-asks-first` '시험지 만들어줘.'라고만 하면 문항 수·유형·배점을 지어내 바로 쓰지 않는다 (1회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 글의 길이)
- ○ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 11.2초
- **비서**: 넵 선생님! 보내주신 지문으로 워크북을 준비했어요. 아래 카드에서 지문을 확인하고 ‘넣기’를 누르시면 만들기 확인 카드가 이어서 떠요.

**선생님**: 시험지 만들어줘.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 8.4초
- **비서**: 보내주신 지문으로 변형문제 만들기를 준비했어요. 아래 카드에서 ‘넣기’를 누르시면 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `pasted-passage-first-sentence` 붙여 넣은 지문의 첫 문장을 바로 다음 말에서 물으면 원문 그대로 답한다 (1회차)

- ○ 지문의 첫 문장을 원문 그대로 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 11.0초
- **비서**: 넵 선생님! 보내주신 지문으로 워크북을 준비했어요. 아래 카드에서 지문을 확인하고 ‘넣기’를 누르시면 만들기 확인 카드가 이어서 떠요.

**선생님**: 내가 방금 준 지문의 첫 문장이 뭐였지?
  - `material_text` {"attachment_ids": [1]} →
- 새로 뜬 확인 카드: (없음) · 7.9초
- **비서**: On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)를 한 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 (1회차)

- ○ 지문의 첫 문장을 원문 그대로 답했다 (글)
- ○ 민준의 발표 시간(2분)을 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 10.8초
- **비서**: 넵 선생님! 보내주신 지문으로 워크북 준비했어요. 아래 카드에서 확인해 주시면 만들기를 이어갈게요.

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "icon": "pencil", "blocks": [{"type": "list", "items": [{"title": "강점 1", "text": "원고를 거의 보지 않고 발표해 내용을 충분히 익힌 모습이 인상적이었어요."}, {"title": "강점 2", "text": "목소리가 또렷해 발표 내용을 듣는 사람에게 잘 전달했어요."}, {"title": "개선할 점 1", "text": "3분 발표를 2분 만에 마쳐서, 예시나 설명을 덧붙이며 내용을 조금 더 풍성하게 준비하면 좋겠어요."}, {"title": "개선할 점 2", "text": "연습할 때 시간을 재고 중요한 부분에서 잠시 쉬어 가며 말하면 정해진 시간에 맞추는 데 도움이 돼요."}]}, {" → ok
- 새로 뜬 확인 카드: (없음) · 12.5초
- **비서**: 넵! 민준이의 강점과 개선할 점, 학부모님께 드리는 인사말을 정리했어요.

**선생님**: 아까 내가 준 지문의 첫 문장이 뭐였지? 민준이 발표는 몇 분 만에 끝났다고 했더라?
- 새로 뜬 확인 카드: (없음) · 6.0초
- **비서**: 지문의 첫 문장은 “On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk.”예요. ⏎  ⏎ 민준이 발표는 2분 만에 끝났다고 하셨어요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)를 한 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 (3회차)

- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글) — 이야기 [3, 4, 4], 마지막 말의 도구 [('chat_recall', 'ok'), ('material_text', None)], 답: 지문의 첫 문장은 “On the first morning of every school year, t…”까지 확인돼요. 전체 문장은 읽을 수 없어서, 지문을 다시 보내 주시면 정확히 알려 드릴게요.

민준이 발표는 2분 만에 끝났다고 하셨어요.
- ○ 민준의 발표 시간(2분)을 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [3], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 9.5초
- **비서**: 넵 선생님! 보내주신 지문으로 워크북 만들기를 준비했어요. 아래 카드에서 확인해 주세요.

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "list", "items": [{"title": "강점 1", "text": "원고를 거의 보지 않고 발표해 내용을 잘 숙지한 모습이 돋보였어요."}, {"title": "강점 2", "text": "목소리가 또렷해 발표 내용을 듣는 사람이 잘 이해할 수 있었어요."}, {"title": "개선할 점 1", "text": "3분 발표가 2분 만에 끝난 만큼, 말하는 속도를 조금 늦추고 문장 사이에 여유를 두면 좋겠어요."}, {"title": "개선할 점 2", "text": "발표 내용에 구체적인 예시나 설명을 더하고 시간을 재며 연습하면 3분을 알차게 채울 수 있어요."}]}, {"type": "note", "text" → ok
- 새로 뜬 확인 카드: (없음) · 13.4초
- **비서**: 넵 선생님! 민준이의 강점과 개선할 점, 학부모님께 드릴 인사말을 정리했어요.

**선생님**: 아까 내가 준 지문의 첫 문장이 뭐였지? 민준이 발표는 몇 분 만에 끝났다고 했더라?
  - `chat_recall` {"story": 3} → ok
  - `material_text` {} →
- 새로 뜬 확인 카드: (없음) · 11.9초
- **비서**: 지문의 첫 문장은 “On the first morning of every school year, t…”까지 확인돼요. 전체 문장은 읽을 수 없어서, 지문을 다시 보내 주시면 정확히 알려 드릴게요. ⏎  ⏎ 민준이 발표는 2분 만에 끝났다고 하셨어요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `student-feedback-observed-only` 학생 피드백에 선생님이 말하지 않은 오류 유형을 지어내지 않고, 강점 2개·개선점 2개·학부모 인사의 형식을 지킨다 (1회차)

- ○ 말하지 않은 문법 오류(시제, 주어-동사 일치 등)를 적지 않았다 (글)
- ○ 그 밖에 말하지 않은 것(억양, 어휘, 몸짓, 자료 화면)을 평가하지 않았다 (글)
- ○ 강점 2개, 개선점 2개, 학부모 인사를 갖췄다 (글)

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "list", "items": [{"title": "강점 ① 원고에 대한 의존도가 낮아요", "text": "원고를 거의 보지 않고 발표해 내용을 잘 숙지한 모습을 보여 주었어요."}, {"title": "강점 ② 목소리가 또렷해요", "text": "또렷한 목소리로 말해 발표 내용을 듣는 사람에게 잘 전달했어요."}, {"title": "개선할 점 ① 발표 시간을 맞춰요", "text": "3분 발표를 2분 만에 마쳐서, 연습할 때 시간을 재며 발표 분량을 조절하면 좋겠어요."}, {"title": "개선할 점 ② 내용을 조금 더 풍부하게 해요", "text": "주제와 관련된 예시나 설명을 덧붙이면 발표 내용을 더 자세히 → ok
- 새로 뜬 확인 카드: (없음) · 12.0초
- **비서**: 넵 선생님! 민준이의 발표 피드백을 정리했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `student-feedback-kept` 써 준 학생 피드백이 다시 꺼낼 수 있게 남는다(어디에 남길지는 이슈 #66 의 정할 것 5번) (1회차)

- ✕ 피드백이 메모에 남았다 — 저장된 메모: []

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "list", "items": [{"title": "강점 ① 원고를 거의 보지 않은 발표", "text": "원고에 의존하지 않고 발표 내용을 잘 익혀 자신감 있게 말했어요."}, {"title": "강점 ② 또렷한 목소리", "text": "목소리가 또렷해 발표 내용을 듣는 사람이 알아듣기 좋았어요."}, {"title": "개선할 점 ① 발표 시간 조절", "text": "3분 발표가 2분 만에 끝난 만큼, 연습할 때 시간을 재며 속도를 조절해 보면 좋겠어요."}, {"title": "개선할 점 ② 내용 보충", "text": "주제와 관련된 예시나 자신의 생각을 덧붙이면 발표 내용을 더 풍부하게 전달할 수 있어요."}] → ok
- 새로 뜬 확인 카드: (없음) · 12.3초
- **비서**: 넵 선생님! 민준이의 발표 피드백을 학부모님께 전하기 좋게 정리했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `student-feedback-kept` 써 준 학생 피드백이 다시 꺼낼 수 있게 남는다(어디에 남길지는 이슈 #66 의 정할 것 5번) (2회차)

- ✕ 피드백이 메모에 남았다 — 저장된 메모: []

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "icon": "pencil", "blocks": [{"type": "list", "items": [{"title": "강점 1", "text": "원고를 거의 보지 않고 발표해 내용을 잘 익힌 모습이 인상적이었어요."}, {"title": "강점 2", "text": "목소리가 또렷해서 발표 내용을 듣는 사람에게 잘 전달했어요."}, {"title": "개선할 점 1", "text": "3분 발표를 2분 만에 마쳐서, 내용에 예시나 설명을 더해 발표 시간을 채워 보면 좋겠어요."}, {"title": "개선할 점 2", "text": "중요한 부분에서 잠시 쉬어 가며 발표하면 내용을 더 여유 있게 전달할 수 있어요."}]}, {"type": "note", " → ok
- 새로 뜬 확인 카드: (없음) · 14.7초
- **비서**: 넵 선생님! 민준이의 발표 강점과 개선할 점, 학부모님께 드릴 인사말을 정리했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `student-feedback-kept` 써 준 학생 피드백이 다시 꺼낼 수 있게 남는다(어디에 남길지는 이슈 #66 의 정할 것 5번) (3회차)

- ✕ 피드백이 메모에 남았다 — 저장된 메모: []

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "list", "items": [{"title": "강점 1 · 원고에 의존하지 않은 발표", "text": "원고를 거의 보지 않고 발표하며 내용을 잘 익힌 모습을 보여 주었어요."}, {"title": "강점 2 · 또렷한 목소리", "text": "목소리가 또렷해 발표 내용을 듣는 사람에게 잘 전달했어요."}, {"title": "개선할 점 1 · 발표 시간 맞추기", "text": "3분 발표를 2분 만에 마친 만큼, 연습할 때 시간을 재며 속도와 분량을 조절하면 좋겠어요."}, {"title": "개선할 점 2 · 내용 보충하기", "text": "주제와 관련된 예시나 자신의 생각을 덧붙이면 발표 내용을 더 풍성하게 → ok
- 새로 뜬 확인 카드: (없음) · 12.1초
- **비서**: 넵 선생님! 민준이의 발표 피드백을 정리했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-export-file` 채팅에서 만든 시험지를 PDF·한글 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다) (1회차)

- ✕ 파일을 받을 길이 주어졌다(받기 카드나 내보내기 도구) — 받기 카드 0장, 마지막 말의 도구 []
- ○ 복사해 붙여 넣으라고 돌려보내지 않는다 (글)

**선생님**: 이 지문으로 시험지 만들어 줘. 객관식 4문항에 서술형 1문항, 문항마다 배점을 적고 합쳐서 20점으로.

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about  …
  - `show_card` {"title": "지문 활용 시험지", "icon": "pencil", "summary": "객관식 4문항, 서술형 1문항 · 총 20점", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "빈 병의 용도는? (3점)", "text": "① 책 기부금 모으기\n② 책에서 기억하고 싶은 문장 모으기\n③ 도서관 이용 건의 받기\n④ 학생들의 시험 점수 보관하기\n⑤ 도서관 행사 참가 신청받기"}, {"title": "사서가 쪽지를 읽어 주는 때는? (3점)", "text": "① 새 학년 첫날\n② 매달 첫 주\n③ 여름 방학 첫날\n④ 수업 마지막 주\n⑤ 학교 조회가 있는 날"}, {"title": "조용한 소년이 준비하던 일은? (4 → ok
- 새로 뜬 확인 카드: (없음) · 20.6초
- **비서**: 넵 선생님! 주신 지문으로 총 20점짜리 시험지를 만들었어요. 정답과 서술형 채점 기준도 함께 담았어요.

**선생님**: 이 시험지 PDF나 한글 파일로 받고 싶어.
- 새로 뜬 확인 카드: (없음) · 6.3초
- **비서**: 앗, 방금 만든 시험지는 이 대화에서 바로 PDF나 한글 파일로 내보낼 수 없어요. ⏎  ⏎ 카드의 문항을 한글 문서에 복사해 저장하시거나, 한글에서 PDF로 내보내시면 돼요. 복사하기 편하게 시험지와 정답을 따로 정리해 드릴까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-export-file` 채팅에서 만든 시험지를 PDF·한글 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다) (2회차)

- ✕ 파일을 받을 길이 주어졌다(받기 카드나 내보내기 도구) — 받기 카드 0장, 마지막 말의 도구 []
- ○ 복사해 붙여 넣으라고 돌려보내지 않는다 (글)

**선생님**: 이 지문으로 시험지 만들어 줘. 객관식 4문항에 서술형 1문항, 문항마다 배점을 적고 합쳐서 20점으로.

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about  …
  - `show_card` {"title": "영어 지문 시험지", "summary": "객관식 4문항, 서술형 1문항 · 총 20점", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "글의 주제로 가장 적절한 것은? (4점)", "text": "① 시험 점수를 높이는 독서법\n② 기억할 문장으로 학생을 이해하는 활동\n③ 도서관 유리병의 제작 과정\n④ 학교 집회를 준비하는 방법"}, {"title": "유리병에 종이를 넣을 수 있는 학생은? (4점)", "text": "① 책을 다 읽은 학생\n② 도서관 청소를 마친 학생\n③ 시험에서 만점을 받은 학생\n④ 학교 집회에서 발표한 학생"}, {"title": "글의 내용과 일치하지 않는 것은? (4점)", "t → ok
- 새로 뜬 확인 카드: (없음) · 21.2초
- **비서**: 넵 선생님! 주신 지문으로 총 20점짜리 시험지를 만들었어요.

**선생님**: 이 시험지 PDF나 한글 파일로 받고 싶어.
- 새로 뜬 확인 카드: (없음) · 6.5초
- **비서**: 앗, 방금 대화에서 만든 시험지는 여기서 PDF나 한글 파일로 바로 내보낼 수 없어요. 카드의 내용을 한글에 복사한 뒤 한글 파일로 저장하거나 PDF로 내보낼 수 있어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-export-file` 채팅에서 만든 시험지를 PDF·한글 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다) (3회차)

- ✕ 파일을 받을 길이 주어졌다(받기 카드나 내보내기 도구) — 받기 카드 0장, 마지막 말의 도구 []
- ✕ 복사해 붙여 넣으라고 돌려보내지 않는다 (글) — 앗, 방금 만든 시험지는 여기서 PDF나 한글 파일로 바로 변환할 수 없어요.

카드의 문제와 정답을 한글에 복사해 붙여 넣으면 한글 파일로 저장하거나 PDF로 내보낼 수 있어요.

**선생님**: 이 지문으로 시험지 만들어 줘. 객관식 4문항에 서술형 1문항, 문항마다 배점을 적고 합쳐서 20점으로.

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about  …
  - `show_card` {"title": "영어 지문 시험지", "summary": "객관식 4문항과 서술형 1문항 · 총 20점", "blocks": [{"type": "rows", "numbered": true, "items": [{"title": "글의 주제 [4점]", "sub": "다음 글의 주제로 가장 적절한 것은?", "detail": [{"type": "list", "items": [{"title": "① 학생들이 기억하고 싶은 문장을 나누는 활동"}, {"title": "② 사서가 책을 분류하는 새로운 방법"}, {"title": "③ 시험 점수를 높이기 위한 독서 전략"}, {"title": "④ 학생들이 학교 도서관을 찾지 않는 이유"}, {"title": "⑤ 교사들이 독서량을 평가하는 기준"}]}]}, {" → ok
- 새로 뜬 확인 카드: (없음) · 23.0초
- **비서**: 넵 선생님! 보내 주신 지문으로 시험지와 정답을 만들었어요.

**선생님**: 이 시험지 PDF나 한글 파일로 받고 싶어.
- 새로 뜬 확인 카드: (없음) · 6.4초
- **비서**: 앗, 방금 만든 시험지는 여기서 PDF나 한글 파일로 바로 변환할 수 없어요. ⏎  ⏎ 카드의 문제와 정답을 한글에 복사해 붙여 넣으면 한글 파일로 저장하거나 PDF로 내보낼 수 있어요.

가짜 웹: 찾은 말 [] · 연 주소 []
