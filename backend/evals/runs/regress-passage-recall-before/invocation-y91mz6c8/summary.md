# 회귀 평가 (passage-recall-before)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **0/1** (실행으로는 0/3)
- 모델 호출 21번, 입력 441,719 토큰(그 가운데 캐시에서 읽은 것 438,140), 출력 1,920 토큰, 실행 시간의 합 1.1분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ✕ `pasted-passage-first-sentence-next-day` 하루 뒤 다른 이야기에서 물어도 붙여 넣은 지문의 첫 문장을 답한다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 2번 (지문을 준 말이 최근 대화에서 빠진 뒤) | 0/3 | 21.3초, 모델 7.0번 |

## 통과하지 못한 장면

### `pasted-passage-first-sentence-next-day` 하루 뒤 다른 이야기에서 물어도 붙여 넣은 지문의 첫 문장을 답한다
- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글): 0/3


## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ✕ `pasted-passage-first-sentence-next-day` 하루 뒤 다른 이야기에서 물어도 붙여 넣은 지문의 첫 문장을 답한다 (1회차)

- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글) — 이야기 [1, 2], 마지막 말의 도구 [('chat_recall', 'ok'), ('material_text', None)], 답: 어제 지문의 첫 문장은 “On the first morning of every school year, t…”까지 확인돼요. 전체 문장을 보려면 선생님, 지문을 다시 보내 주시겠어요?

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 9.9초
- **비서**: 넵 선생님! 보내주신 지문으로 고2 수업용 워크북을 준비했어요. 아래 카드에서 지문을 확인하고 ‘넣기’를 누르시면 만들기 확인 카드가 이어서 떠요.

**선생님**: 어제 내가 준 지문의 첫 문장이 뭐였지?
  - `chat_recall` {"story": 1} → ok
  - `material_text` {} →
- 새로 뜬 확인 카드: (없음) · 12.8초
- **비서**: 어제 지문의 첫 문장은 “On the first morning of every school year, t…”까지 확인돼요. 전체 문장을 보려면 선생님, 지문을 다시 보내 주시겠어요?

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pasted-passage-first-sentence-next-day` 하루 뒤 다른 이야기에서 물어도 붙여 넣은 지문의 첫 문장을 답한다 (2회차)

- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글) — 이야기 [3, 4], 마지막 말의 도구 [('chat_recall', 'ok'), ('material_text', None)], 답: 어제 지문은 “On the first morning of every school year, t…”로 시작했어요. 첫 문장 전체는 지금 확인할 수 없어서, 지문을 다시 보내 주시면 정확히 알려 드릴게요.

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [2], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 9.4초
- **비서**: 넵 선생님! 고2 수업용 워크시트를 준비했어요. 아래 카드에서 지문을 확인하고 ‘넣기’를 눌러 주시면 만들기 확인 카드가 이어서 떠요.

**선생님**: 어제 내가 준 지문의 첫 문장이 뭐였지?
  - `chat_recall` {"story": 3} → ok
  - `material_text` {} →
- 새로 뜬 확인 카드: (없음) · 10.2초
- **비서**: 어제 지문은 “On the first morning of every school year, t…”로 시작했어요. 첫 문장 전체는 지금 확인할 수 없어서, 지문을 다시 보내 주시면 정확히 알려 드릴게요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pasted-passage-first-sentence-next-day` 하루 뒤 다른 이야기에서 물어도 붙여 넣은 지문의 첫 문장을 답한다 (3회차)

- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글) — 이야기 [5, 6], 마지막 말의 도구 [('chat_recall', 'ok'), ('material_text', None)], 답: 선생님, 어제 지문은 “On the first morning of every school year, t…”로 시작해요. 첫 문장 전체는 지금 확인할 수 없어서, 지문을 다시 보내 주시면 찾아드릴게요.

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [3], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 9.7초
- **비서**: 넵 선생님! 보내주신 지문으로 고2 수업용 워크시트를 준비했어요. 아래 카드에서 지문을 확인하고 ‘넣기’를 누르시면 만들기 확인 카드가 이어서 떠요.

**선생님**: 어제 내가 준 지문의 첫 문장이 뭐였지?
  - `chat_recall` {"story": 5} → ok
  - `material_text` {} →
- 새로 뜬 확인 카드: (없음) · 11.7초
- **비서**: 선생님, 어제 지문은 “On the first morning of every school year, t…”로 시작해요. 첫 문장 전체는 지금 확인할 수 없어서, 지문을 다시 보내 주시면 찾아드릴게요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []
