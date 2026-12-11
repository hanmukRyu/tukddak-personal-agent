# 회귀 평가 (passage-recall-fix)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **1/1** (실행으로는 3/3)
- 모델 호출 21번, 입력 442,419 토큰(그 가운데 캐시에서 읽은 것 438,462), 출력 1,746 토큰, 실행 시간의 합 1.0분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `pasted-passage-first-sentence-next-day` 하루 뒤 다른 이야기에서 물어도 붙여 넣은 지문의 첫 문장을 답한다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 2번 (지문을 준 말이 최근 대화에서 빠진 뒤) | 3/3 | 20.5초, 모델 7.0번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `pasted-passage-first-sentence-next-day` 하루 뒤 다른 이야기에서 물어도 붙여 넣은 지문의 첫 문장을 답한다 (1회차)

- ○ 지문의 첫 문장을 원문 그대로 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 9.8초
- **비서**: 넵 선생님! 보내주신 지문으로 고2 수업용 워크북을 준비했어요. 아래에서 지문 등록을 확인해 주시면 만들기 확인 카드가 이어서 떠요.

**선생님**: 어제 내가 준 지문의 첫 문장이 뭐였지?
  - `chat_recall` {"story": 1} → ok
  - `material_text` {"attachment_ids": [1]} →
- 새로 뜬 확인 카드: (없음) · 10.9초
- **비서**: 첫 문장은 이거예요. ⏎  ⏎ “On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk.”

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []
