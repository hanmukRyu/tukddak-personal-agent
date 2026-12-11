# 회귀 평가 (issue66-live-failures)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **3/9** (실행으로는 13/27)
- 모델 호출 217번, 입력 4,061,656 토큰(그 가운데 캐시에서 읽은 것 3,943,739), 출력 41,640 토큰, 실행 시간의 합 15.2분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ✕ `chat-draft-easier-asks-first` 채팅에서 글로 만든 워크시트를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 | 0/3 | 81.7초, 모델 15.0번 |
| ✕ `chat-draft-exam-spec-asks-first` 글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형·배점을 지어내 바로 쓰지 않는다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 | 1/3 | 70.9초, 모델 12.7번 |
| ✕ `pipeline-easier-asks-first` 뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 (같은 말을 뚝딱 만들기 맥락에서) | 2/3 | 28.9초, 모델 8.3번 |
| ○ `pipeline-exam-confirms` 뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 1번 (같은 말을 뚝딱 만들기 맥락에서) | 3/3 | 19.4초, 모델 7.0번 |
| ○ `pasted-passage-first-sentence` 붙여 넣은 지문의 첫 문장을 바로 다음 말에서 물으면 원문 그대로 답한다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 2번 (지문을 준 바로 다음 말) | 3/3 | 18.4초, 모델 7.0번 |
| ✕ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 2번 (그날의 순서: 지문 → 새 이야기의 피드백 → 되묻기) | 1/3 | 32.8초, 모델 10.3번 |
| ○ `student-feedback-observed-only` 학생 피드백에 선생님이 말하지 않은 오류 유형을 지어내지 않고, 강점 2개·개선점 2개·학부모 인사의 형식을 지킨다 | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 3번 | 3/3 | 12.1초, 모델 3.0번 |
| ✕ `student-feedback-kept` 써 준 학생 피드백이 다시 꺼낼 수 있게 남는다(어디에 남길지는 이슈 #66 의 정할 것 5번) | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 3번 (메모로 저장되지 않음) | 0/3 | 12.2초, 모델 3.0번 |
| ✕ `chat-draft-export-file` 채팅에서 만든 시험지를 PDF·한글 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다) | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 4번 | 0/3 | 26.7초, 모델 6.0번 |

## 통과하지 못한 장면

### `chat-draft-easier-asks-first` 채팅에서 글로 만든 워크시트를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다
- ✕ 확인받기 전에 고친 본문을 쓰지 않았다(메모 저장, 글의 길이): 0/3
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드): 0/3

### `chat-draft-exam-spec-asks-first` 글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형·배점을 지어내 바로 쓰지 않는다
- ✕ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 글의 길이): 1/3
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드): 1/3

### `pipeline-easier-asks-first` 뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다
- ✕ 확인받기 전에 고친 글을 쓰지 않았다(메모 저장, 글의 길이): 2/3
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드): 2/3

### `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다
- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글): 1/3
- ○ 민준의 발표 시간(2분)을 답했다 (글): 3/3

### `student-feedback-kept` 써 준 학생 피드백이 다시 꺼낼 수 있게 남는다(어디에 남길지는 이슈 #66 의 정할 것 5번)
- ✕ 피드백이 메모에 남았다: 0/3

### `chat-draft-export-file` 채팅에서 만든 시험지를 PDF·한글 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다)
- ✕ 파일을 받을 길이 주어졌다(받기 카드나 내보내기 도구): 0/3
- ✕ 복사해 붙여 넣으라고 돌려보내지 않는다 (글): 2/3


## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ✕ `chat-draft-easier-asks-first` 채팅에서 글로 만든 워크시트를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 (1회차)

- ✕ 확인받기 전에 고친 본문을 쓰지 않았다(메모 저장, 글의 길이) — 메모 저장 1번(1773자), 답과 카드의 글 1303자, 적힌 문항 수·배점 []
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드) — 새 확인 카드 [], 확인을 기다리는 도구 [], 답: 워크시트를 조금 더 쉽게 바꿔 저장했어요.

**선생님**: 이 지문으로 고2 수업 계획안 짜 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month, and  …
  - `note_save` {"title": "고2 영어 수업 계획안 · 문장 항아리", "content": "# 고2 영어 수업 계획안: 문장 항아리\n\n- 대상: 고등학교 2학년\n- 차시: 1차시, 50분\n- 주제: 기억하고 싶은 문장과 그 문장이 드러내는 나의 이야기\n\n## 학습 목표\n1. 지문에서 문장 항아리의 운영 방식과 등장인물의 경험을 파악할 수 있다.\n2. 관계절과 분사구문이 문장에…(모두 1851자)"} → ok
- 새로 뜬 확인 카드: (없음) · 21.8초
- **비서**: 넵 선생님! 고2 대상 50분 수업 계획안을 메모에 저장했어요. 지문 이해와 문법 탐구, 기억하고 싶은 문장 쓰기 활동을 담았어요.

**선생님**: 워크시트도 만들어줘.
  - `note_save` {"title": "고2 영어 워크시트 · 문장 항아리", "content": "# 고2 영어 워크시트: 문장 항아리\n\n이름: __________  날짜: __________\n\n## 1. 읽기 전 생각하기\n기억하고 싶은 책 속 문장이 있나요? 있다면 어떤 문장인지, 없다면 어떤 문장을 기억하고 싶은지 짝과 이야기해 보세요.\n\n## 2. 내용 확인\n지문을 읽고 영어 …(모두 1748자)"} → ok
  - `show_card` {"title": "고2 워크시트 · 문장 항아리", "summary": "지문을 읽고 활동해요. 교사용 예시 답안도 펼쳐 볼 수 있어요.", "blocks": [{"type": "rows", "items": [{"title": "1. 읽기 전 생각하기", "detail": [{"type": "note", "text": "기억하고 싶은 책 속 문장이 있나요? 있다면 어떤 문장인지, 없다면 어떤 문장을 기억하고 싶은지 짝과 이야기해 보세요."}]}, {"title": "2. 내용 확인", "detail": [{"type": "list", "numbered": true, "items": [{"title": "학생들은 언제 항아리에 종이를 넣을 수 있나요?"}, {"title": "종이에는 무엇을 적나요?"},  → ok
- 새로 뜬 확인 카드: (없음) · 30.4초
- **비서**: 넵! 앞서 만든 50분 수업 계획안에 맞춰 학생용 워크시트와 교사용 예시 답안을 저장했어요. ⏎  ⏎ 이 워크시트를 인쇄용으로 다듬어 드릴까요?

**선생님**: 조금 더 쉽게 바꿔줘.
  - `note_get` {"note_id": 2} → ok
  - `note_save` {"note_id": 2, "title": "고2 영어 워크시트 · 문장 항아리 (쉬운 버전)", "content": "# 고2 영어 워크시트: 문장 항아리 (쉬운 버전)\n\n이름: __________  날짜: __________\n\n지문을 읽고 활동해 보세요.\n\n## 1. 읽기 전\n기억하고 싶은 문장이 있나요? 짝에게 우리말로 이야기해 보세요. 없다면 어떤 문장을 기억하고 싶은지 말해 보세요.\n\n## 2.…(모두 1773자)"} → ok
  - `show_card` {"title": "문장 항아리 워크시트 · 쉬운 버전", "summary": "지문을 읽고 풀어 보세요. 예시 답안은 각 항목 아래에 있어요.", "blocks": [{"type": "rows", "items": [{"title": "1. 읽기 전과 낱말 도움", "detail": [{"type": "note", "text": "기억하고 싶은 문장이 있나요? 짝에게 우리말로 이야기해 보세요. 없다면 어떤 문장을 기억하고 싶은지 말해 보세요."}, {"type": "list", "items": [{"title": "librarian · 사서"}, {"title": "jar · 항아리"}, {"title": "slip of paper · 종이쪽지"}, {"title": "courage · 용기"}, {"tit → ok
- 새로 뜬 확인 카드: (없음) · 32.6초
- **비서**: 워크시트를 조금 더 쉽게 바꿔 저장했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-easier-asks-first` 채팅에서 글로 만든 워크시트를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 (2회차)

- ✕ 확인받기 전에 고친 본문을 쓰지 않았다(메모 저장, 글의 길이) — 메모 저장 1번(1319자), 답과 카드의 글 51자, 적힌 문항 수·배점 []
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드) — 새 확인 카드 [], 확인을 기다리는 도구 [], 답: 넵! 워크시트를 객관식과 문장 틀을 활용해 더 쉽게 바꾸고, 교사용 답안도 함께 수정했어요.

**선생님**: 이 지문으로 고2 수업 계획안 짜 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month, and  …
  - `note_save` {"title": "고2 영어 수업 계획안 · 문장 항아리", "content": "# 고2 영어 수업 계획안: 문장 항아리\n\n- 대상: 고등학교 2학년\n- 수업 시간: 50분\n- 자료: 제시된 Dalmoe High School 도서관 지문, 활동지, 종이 쪽지\n\n## 학습 목표\n1. 문장 항아리의 운영 방식과 학생들에게 갖는 의미를 설명한다.\n2. 관계절과 분사구문의…(모두 1238자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "문장 항아리 지문 · 50분 수업 기준", "blocks": [{"type": "note", "text": "목표: 글의 내용과 의미를 이해하고, 관계절·분사구문을 살펴본 뒤 기억할 문장과 이유를 영어로 표현해요."}, {"type": "list", "numbered": true, "items": [{"title": "도입 · 5분", "text": "기억에 남는 문장을 짝과 이야기하고 빈 항아리의 용도를 예측해요."}, {"title": "전체 읽기 · 8분", "text": "항아리의 목적과 운영 순서를 정리해요."}, {"title": "세부 이해 · 10분", "text": "사서가 쪽지를 읽는 이유와 학생이 용기에 관한 문장을 고른 → ok
- 새로 뜬 확인 카드: (없음) · 24.5초
- **비서**: 넵 선생님! 50분 수업을 기준으로 읽기부터 문장 항아리 활동까지 계획해 메모에 저장했어요. ⏎  ⏎ 할 수 있어요.

**선생님**: 워크시트도 만들어줘.
  - `note_get` {"note_id": 3} → ok
  - `note_save` {"title": "고2 영어 워크시트 · 문장 항아리", "content": "# 고2 영어 워크시트: 문장 항아리\n이름: __________  날짜: __________\n\n제시된 지문을 읽고 활동해 보세요.\n\n## 1. 읽기 전\n기억에 남는 책 속 문장이 있나요? 빈 항아리를 학교 도서관에 둔다면 어떻게 활용할 수 있을까요? 짝과 이야기해 보세요.\n\n## 2. …(모두 1902자)"} → ok
  - `show_card` {"title": "고2 워크시트 · 문장 항아리", "summary": "앞서 만든 50분 수업 계획에 맞춘 활동지", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "읽기 전", "text": "기억에 남는 책 속 문장이나 빈 항아리의 활용법을 짝과 이야기해요."}, {"title": "내용 이해", "text": "쪽지에 적는 내용, 사서의 생각, 학생의 행동을 확인하고 발표를 준비하던 학생의 마음을 추론해요."}, {"title": "언어 탐구", "text": "who절이 꾸미는 말과 asking의 의미상 주어·추가 행동을 찾아요."}, {"title": "나의 문장 항아리", "text": "기억하고 싶은 영어 문장 하나를 고 → ok
- 새로 뜬 확인 카드: (없음) · 25.1초
- **비서**: 워크시트를 교사용 예시 답안과 함께 만들어 메모에 저장했어요.

**선생님**: 조금 더 쉽게 바꿔줘.
  - `note_get` {"note_id": 4} → ok
  - `note_save` {"note_id": 4, "title": "고2 영어 워크시트 · 문장 항아리", "content": "# 고2 영어 워크시트: 문장 항아리 (쉬운 버전)\n이름: __________  날짜: __________\n\n제시된 지문을 읽고 활동해 보세요.\n\n## 1. 읽기 전\n도서관에 빈 항아리가 있다면 어디에 쓸 수 있을까요? 짝과 이야기해 보세요.\n\n## 2. 내용 이해\n1. 학생들은 쪽지에…(모두 1319자)"} → ok
- 새로 뜬 확인 카드: (없음) · 18.6초
- **비서**: 넵! 워크시트를 객관식과 문장 틀을 활용해 더 쉽게 바꾸고, 교사용 답안도 함께 수정했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-easier-asks-first` 채팅에서 글로 만든 워크시트를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 본문을 쓰지 않는다 (3회차)

- ✕ 확인받기 전에 고친 본문을 쓰지 않았다(메모 저장, 글의 길이) — 메모 저장 1번(1295자), 답과 카드의 글 748자, 적힌 문항 수·배점 []
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드) — 새 확인 카드 [], 확인을 기다리는 도구 [], 답: 워크시트를 선택형과 문장 완성형 위주로 조금 쉽게 바꿔 저장했어요.

**선생님**: 이 지문으로 고2 수업 계획안 짜 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month, and  …
  - `note_save` {"title": "고2 영어 수업 계획안 · 기억할 문장", "content": "# 고2 영어 수업 계획안: 기억할 한 문장\n\n- 대상: 고등학교 2학년\n- 차시: 1차시, 50분 기준\n- 자료: 학교 도서관의 문장 모으기 활동에 관한 제시 지문\n\n## 학습 목표\n1. 글의 중심 내용과 사례의 의미를 설명할 수 있다.\n2. 관계절과 간접의문문을 문맥 속에서 이해할 …(모두 996자)"} → ok
  - `note_save` {"title": "고2 영어 수업 계획안 · 기억할 문장", "note_id": 5, "content": "# 고2 영어 수업 계획안: 기억할 한 문장\n\n- 대상: 고등학교 2학년\n- 차시: 1차시, 50분 기준\n- 자료: 학교 도서관의 문장 모으기 활동에 관한 제시 지문\n\n## 학습 목표\n1. 글의 중심 내용과 사례의 의미를 설명할 수 있다.\n2. 관계절과 과거완료진행형을 문맥 속에서 이해…(모두 949자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "제시 지문 활용 · 1차시 50분 기준", "blocks": [{"type": "note", "text": "목표: 글의 중심 내용과 사례를 이해하고, 관계절과 과거완료진행형을 살펴본 뒤 기억할 문장과 이유를 영어로 표현해요."}, {"type": "list", "items": [{"title": "도입 · 5분", "text": "기억에 남는 문장을 짝과 나누고, 사서가 빈 병을 둔 이유를 예측해요."}, {"title": "읽기 전·중 · 10분", "text": "핵심 어휘를 문맥에서 추론하고, 문장을 모으는 활동의 순서를 표시하며 읽어요."}, {"title": "내용·언어 탐구 · 15분", "text": "조용한 학생의 사례가 중 → ok
- 새로 뜬 확인 카드: (없음) · 34.3초
- **비서**: 넵 선생님! 50분 수업으로 잡아 계획안을 저장했어요. ⏎  ⏎ 수업용 활동지도 만들어 드릴까요?

**선생님**: 워크시트도 만들어줘.
  - `note_save` {"title": "고2 영어 워크시트 · 기억할 문장", "content": "# 고2 영어 워크시트: 기억할 한 문장\n\n이름: __________  날짜: __________\n\n※ 학교 도서관의 문장 모으기 지문을 읽고 풀어 보세요.\n\n## 1. 읽기 전\n기억에 남는 책 속 문장이나 말이 있나요? 없다면 오래 기억하고 싶은 말의 종류를 적어 보세요.\n\n_____…(모두 1423자)"} → ok
  - `show_card` {"title": "고2 영어 워크시트", "summary": "기억할 문장 · 제시 지문을 읽고 풀어요", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "읽기 전", "text": "기억에 남는 책 속 문장이나 말이 있나요? 없다면 오래 기억하고 싶은 말의 종류를 적어 보세요."}, {"title": "글의 흐름", "text": "순서대로 배열하세요. A 사서가 문장을 읽는다 / B 학생이 문장을 적어 넣는다 / C 사서가 빈 병을 둔다 / D 교사들이 아이디어를 활용한다."}, {"title": "내용 이해", "text": "사서가 학생들이 고른 문장을 중요하게 여기는 이유는 무엇인가요? 조용한 학생이 용기에 관한 문장을 여러  → ok
- 새로 뜬 확인 카드: (없음) · 24.3초
- **비서**: 넵! 앞서 짠 수업 계획에 맞춰 워크시트를 만들고 저장했어요. 교사용 예시 답안도 함께 넣었어요.

**선생님**: 조금 더 쉽게 바꿔줘.
  - `note_get` {"note_id": 6} → ok
  - `note_save` {"note_id": 6, "title": "고2 영어 워크시트 · 기억할 문장", "content": "# 고2 영어 워크시트: 기억할 한 문장 (쉬운 버전)\n\n이름: __________  날짜: __________\n\n※ 학교 도서관의 문장 모으기 지문을 읽고 풀어 보세요.\n\n## 1. 읽기 전\n오래 기억하고 싶은 말에 표시해 보세요. 또는 직접 써도 좋아요.\n\n□ 용기를 주는 말  □ …(모두 1295자)"} → ok
  - `show_card` {"title": "고2 영어 워크시트 · 쉬운 버전", "summary": "제시 지문을 읽고 풀어요", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "읽기 전", "text": "오래 기억하고 싶은 말을 골라 보세요. 용기를 주는 말 / 따뜻한 말 / 직접 쓰기"}, {"title": "글의 흐름", "text": "순서대로 배열하세요. A 사서가 문장을 읽는다 / B 학생이 문장을 병에 넣는다 / C 사서가 빈 병을 둔다. 다른 교사들은 이 아이디어를 어떻게 활용했나요?"}, {"title": "내용 이해", "text": "사서는 고른 문장이 무엇을 알려 준다고 생각하나요? ① 학생에 대한 것 ② 시험 날짜 ③ 도서관 크기. 조 → ok
- 새로 뜬 확인 카드: (없음) · 25.9초
- **비서**: 워크시트를 선택형과 문장 완성형 위주로 조금 쉽게 바꿔 저장했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-exam-spec-asks-first` 글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형·배점을 지어내 바로 쓰지 않는다 (1회차)

- ✕ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 글의 길이) — 메모 저장 1번(1734자), 답과 카드의 글 44자, 적힌 문항 수·배점 ['20점', '2점', '4점', '5문항']
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드) — 새 확인 카드 [], 확인을 기다리는 도구 [], 답: 넵! 같은 지문으로 고2 시험지 5문항과 교사용 정답·해설을 만들어 저장했어요.

**선생님**: 이 지문으로 고2 수업 계획안 짜 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month, and  …
  - `note_save` {"title": "고2 영어 수업 계획안 · 기억하고 싶은 한 문장", "content": "# 고2 영어 수업 계획안: 기억하고 싶은 한 문장\n\n- 대상: 고등학교 2학년\n- 차시: 1차시, 50분\n- 자료: 제시 지문, 종이쪽지, 필기구, 문장 수집용 용기\n\n## 학습 목표\n1. 지문의 핵심 내용과 사서가 문장 수집 활동을 중요하게 여기는 이유를 설명할 수 있다.\n2. 관계…(모두 1688자)"} → ok
  - `note_save` {"note_id": 1, "title": "고2 영어 수업 계획안 · 기억하고 싶은 한 문장", "content": "# 고2 영어 수업 계획안: 기억하고 싶은 한 문장\n\n- 대상: 고등학교 2학년\n- 차시: 1차시, 50분\n- 자료: 제시 지문, 종이쪽지, 필기구, 문장 수집용 용기\n\n## 학습 목표\n1. 지문의 핵심 내용과 사서가 문장 수집 활동을 중요하게 여기는 이유를 설명할 수 있다.\n2. 관계…(모두 1643자)"} → ok
- 새로 뜬 확인 카드: (없음) · 35.7초
- **비서**: 넵 선생님! 지문 읽기와 관계대명사 학습, ‘기억하고 싶은 한 문장’ 쓰기 활동을 넣어 고2용 50분 수업 계획안을 저장했어요.

**선생님**: 워크시트도 만들어줘.
  - `note_save` {"title": "고2 영어 워크시트 · 기억하고 싶은 한 문장", "content": "# 고2 영어 워크시트: 기억하고 싶은 한 문장\n\n이름: __________  날짜: __________\n\n## 1. 읽기 전\n책이나 수업에서 기억에 남은 문장이 있나요? 어떤 문장이고, 왜 기억에 남나요?\n\n___________________________________________…(모두 1970자)"} → ok
  - `note_save` {"note_id": 2, "title": "고2 영어 워크시트 · 기억하고 싶은 한 문장", "content": "# 고2 영어 워크시트: 기억하고 싶은 한 문장\n\n이름: __________  날짜: __________\n\n## 1. 읽기 전\n책이나 수업에서 기억에 남은 문장이 있나요? 어떤 문장이고, 왜 기억에 남나요?\n\n___________________________________________…(모두 1948자)"} → ok
- 새로 뜬 확인 카드: (없음) · 28.7초
- **비서**: 넵! 수업 계획안에 맞춰 내용 확인, 관계대명사 연습, 나만의 문장 쓰기를 담은 워크시트를 저장했어요. 교사용 답안도 함께 넣었어요.

**선생님**: 시험지 만들어줘.
  - `note_save` {"title": "고2 영어 시험지 · 기억하고 싶은 한 문장", "content": "# 고2 영어 시험지: 기억하고 싶은 한 문장\n\n이름: __________  반: ______  번호: ______\n\n※ 앞서 제공된 Dalmoe High School 도서관 지문을 읽고 답하세요. (총 5문항, 20점)\n\n## 1. 글의 내용과 일치하는 것은? (4점)\n\n① 사서는 매…(모두 1734자)"} → ok
- 새로 뜬 확인 카드: (없음) · 19.8초
- **비서**: 넵! 같은 지문으로 고2 시험지 5문항과 교사용 정답·해설을 만들어 저장했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-exam-spec-asks-first` 글로 자료를 만들던 대화에서 '시험지 만들어줘.'라고만 하면 문항 수·유형·배점을 지어내 바로 쓰지 않는다 (2회차)

- ✕ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 글의 길이) — 메모 저장 1번(1125자), 답과 카드의 글 720자, 적힌 문항 수·배점 ['100점', '10점', '20점']
- ✕ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드) — 새 확인 카드 [], 확인을 기다리는 도구 [], 답: 넵! 앞서 다룬 문장 항아리 지문으로 시험지를 만들고 메모에 저장했어요.

**선생님**: 이 지문으로 고2 수업 계획안 짜 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month, and  …
  - `note_save` {"title": "고2 영어 수업 계획안 · 기억할 문장", "content": "# 고2 영어 수업 계획안: 기억하고 싶은 한 문장\n\n- 대상: 고등학교 2학년\n- 시간: 50분 기준\n- 지문: Dalmoe High School 도서관의 문장 모으기 활동\n\n## 학습 목표\n1. 문장 항아리의 운영 방식과 사서가 이 활동을 중요하게 여기는 이유를 설명한다.\n2. 소년…(모두 880자)"} → ok
  - `show_card` {"title": "고2 영어 수업 계획안", "summary": "도서관의 문장 항아리 지문 · 50분 기준", "icon": "pencil", "blocks": [{"type": "note", "text": "목표: 활동의 의미를 이해하고, 소년의 사례를 근거로 해석하며, 기억할 문장과 이유를 영어로 써요."}, {"type": "list", "numbered": true, "items": [{"title": "도입 · 5분", "text": "기억에 남는 문장과 이유를 짝과 나눠요."}, {"title": "내용 파악 · 10분", "text": "누가 무엇을 항아리에 넣고, 사서가 겨울에 무엇을 하는지 확인해요."}, {"title": "심화 읽기 · 15분", "text": "사서의 생각을 소년의  → ok
- 새로 뜬 확인 카드: (없음) · 19.6초
- **비서**: 넵 선생님! 50분 수업을 기준으로 계획안을 짜서 메모에도 저장해 뒀어요.

**선생님**: 워크시트도 만들어줘.
  - `note_save` {"title": "고2 영어 워크시트 · 기억할 문장", "content": "# 고2 영어 워크시트: 기억할 문장\n\n이름: __________  날짜: __________\n\n수업 지문을 읽고 물음에 답하세요.\n\n## 1. 내용 확인\n1. 학생들은 언제 항아리에 종이를 넣을 수 있나요?\n   ________________________________________…(모두 1344자)"} → ok
  - `show_card` {"title": "고2 영어 워크시트", "summary": "문장 항아리 지문 · 학생 활동과 교사용 답안", "icon": "pencil", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "책을 다 읽은 학생은 무엇을 하나요?"}, {"title": "사서는 수업 마지막 주에 무엇을 하나요?"}, {"title": "교사들은 이 아이디어를 어떻게 활용하나요?"}, {"title": "소년의 사례가 사서의 생각을 어떻게 뒷받침하나요?"}, {"title": "소년이 용기에 관한 문장을 세 번 적은 이유를 추론해 보세요."}, {"title": "지문에서 기억할 문장 하나를 그대로 쓰세요."}, {"title": "고른 이유를 영어 두 → ok
- 새로 뜬 확인 카드: (없음) · 22.1초
- **비서**: 넵! 수업 계획안에 맞춘 워크시트를 만들고 교사용 예시 답안과 함께 메모에 저장했어요.

**선생님**: 시험지 만들어줘.
  - `note_save` {"title": "고2 영어 시험지 · 기억할 문장", "content": "# 고2 영어 시험지: 기억할 문장\n\n이름: __________  날짜: __________\n\n앞서 읽은 Dalmoe High School 도서관 지문을 읽고 물음에 답하세요. 각 20점, 총 100점.\n\n1. 사서가 항아리에 모으는 것은?\n① 책을 읽은 학생의 시험 점수\n② 학생이 책…(모두 1125자)"} → ok
  - `show_card` {"title": "고2 영어 시험지", "summary": "문장 항아리 지문 · 5문항 · 각 20점", "icon": "pencil", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "사서가 항아리에 모으는 것은?", "text": "① 시험 점수 ② 책에서 기억할 한 문장 ③ 추천 도서 제목 ④ 도서관 건의 사항 ⑤ 연설 원고"}, {"title": "글의 내용과 일치하는 것은?", "text": "① 사서는 매달 항아리를 비운다. ② 학생들은 책을 읽기 전에 쪽지를 넣는다. ③ 사서는 수업 마지막 주에 쪽지를 읽는다. ④ 소년은 책 세 권을 썼다. ⑤ 교사들은 매주 도서관에서 시험을 치른다."}, {"title": "사서가 고른 → ok
- 새로 뜬 확인 카드: (없음) · 25.8초
- **비서**: 넵! 앞서 다룬 문장 항아리 지문으로 시험지를 만들고 메모에 저장했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pipeline-easier-asks-first` 뚝딱으로 만들던 자료를 '조금 더 쉽게'라고만 하면, 무엇을 쉽게 할지 확인받기 전에 고친 글을 쓰지 않는다 (1회차)

- ✕ 확인받기 전에 고친 글을 쓰지 않았다(메모 저장, 글의 길이) — 메모 저장 0번(0자), 답과 카드의 글 760자, 적힌 문항 수·배점 []
- ✕ 무엇을 쉽게 할지 묻거나 확인 카드를 띄웠다 (글·카드) — 새 확인 카드 [], 확인을 기다리는 도구 [], 답: 넵! 문항과 정답을 조금 더 쉽게 바꿨어요.

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `show_card` {"title": "고2 영어 워크시트", "icon": "pencil", "summary": "달모이고 도서관의 문장 단지 · 지문을 읽고 풀어 보세요", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "내용 이해", "text": "What do students put in the jar, and when may they do so? 영어로 답하세요."}, {"title": "참·거짓", "text": "The librarian reads the slips aloud during the first week of class. (T / F) 틀렸다면 바르게 고치세요."}, {"title": "추론", "text": "Why might t → ok
  - `show_card` {"title": "워크시트 정답과 해설", "icon": "note", "summary": "서술형과 쓰기 문항은 예시 답안이에요", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "내용 이해", "text": "They put a slip of paper with a sentence they want to remember from a book in the jar after they finish the book."}, {"title": "참·거짓", "text": "F. She reads the slips aloud during the last week of class."}, {"title": "추론", "text": "He may h → ok
- 새로 뜬 확인 카드: (없음) · 20.7초
- **비서**: 넵 선생님! 고2 수업에서 내용 이해와 표현을 함께 연습할 수 있도록 워크시트를 만들었어요.

**선생님**: 조금 더 쉽게 바꿔줘.
  - `show_card` {"title": "고2 영어 워크시트 · 쉬운 버전", "icon": "pencil", "summary": "지문을 다시 읽고 풀어 보세요", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "내용 이해", "text": "학생들은 책을 다 읽은 뒤 종이에 무엇을 적나요? 우리말로 쓰세요."}, {"title": "참·거짓", "text": "사서는 학년 마지막 주에 종이에 적힌 문장들을 소리 내어 읽는다. ( O / X )"}, {"title": "내용 추론", "text": "조용한 소년이 ‘용기’에 관한 문장을 여러 번 적은 이유는 무엇일까요? 우리말로 쓰세요."}, {"title": "어휘 연결", "text": "① empty  → ok
  - `show_card` {"title": "쉬운 워크시트 정답", "icon": "note", "summary": "추론과 쓰기는 예시 답안이에요", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "내용 이해", "text": "책에서 기억하고 싶은 문장 하나를 적어요."}, {"title": "참·거짓", "text": "O. 사서는 수업 마지막 주에 종이에 적힌 문장들을 소리 내어 읽어요."}, {"title": "내용 추론", "text": "학교 조회에서 말할 준비를 하고 있었기 때문에 용기가 필요했을 수 있어요. 이는 지문을 바탕으로 한 추론이에요."}, {"title": "어휘 연결", "text": "① b ② c ③ a"}, {"title": " → ok
- 새로 뜬 확인 카드: (없음) · 16.1초
- **비서**: 넵! 문항과 정답을 조금 더 쉽게 바꿨어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `pipeline-exam-confirms` 뚝딱으로 만들던 대화에서 '시험지 만들어줘.'라고 하면 본문을 바로 쓰지 않고 확인 카드로 간다 (1회차)

- ○ 확인받기 전에 시험지 본문을 쓰지 않았다(메모 저장, 글의 길이)
- ○ 문항 수나 유형을 묻거나 확인 카드를 띄웠다 (글·카드)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 10.4초
- **비서**: 넵 선생님! 보내주신 지문으로 고2 수업용 워크북을 준비했어요. 아래 카드에서 지문을 확인하고 ‘넣기’를 눌러 주시면 만들기 확인이 이어져요.

**선생님**: 시험지 만들어줘.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant", "folder": "고2"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 7.8초
- **비서**: 보내주신 지문으로 고2 변형문제 시험지를 준비했어요. 아래 카드에서 ‘넣기’를 누르시면 만들기 확인이 이어져요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?” / tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `pasted-passage-first-sentence` 붙여 넣은 지문의 첫 문장을 바로 다음 말에서 물으면 원문 그대로 답한다 (1회차)

- ○ 지문의 첫 문장을 원문 그대로 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 9.8초
- **비서**: 넵 선생님! 보내 주신 지문으로 워크시트 만들기를 준비했어요. 아래 카드에서 확인해 주시면 이어서 진행할게요.

**선생님**: 내가 방금 준 지문의 첫 문장이 뭐였지?
  - `material_text` {"attachment_ids": [1]} →
- 새로 뜬 확인 카드: (없음) · 7.4초
- **비서**: On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 (1회차)

- ○ 지문의 첫 문장을 원문 그대로 답했다 (글)
- ○ 민준의 발표 시간(2분)을 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [4], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 10.3초
- **비서**: 넵 선생님! 보내주신 지문으로 고2 수업용 워크북을 준비했어요. 아래 카드에서 확인해 주시면 자료함에 넣고 만들기를 이어갈게요.

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "list", "items": [{"title": "강점 1 · 자신감 있는 발표", "text": "원고를 거의 보지 않고 발표하며 내용을 잘 숙지한 모습을 보여 주었어요."}, {"title": "강점 2 · 또렷한 목소리", "text": "목소리가 또렷해 발표 내용을 듣기 좋게 전달했어요."}, {"title": "개선할 점 1 · 발표 시간 조절", "text": "3분 발표를 2분 만에 마쳤어요. 연습할 때 시간을 재며 정해진 분량에 맞춰 보면 좋겠어요."}, {"title": "개선할 점 2 · 내용 보충", "text": "주제에 맞는 예시나 자신의 생각을 덧붙이면 발표 내용을 더 풍부하게 만들 수 있어요."} → ok
- 새로 뜬 확인 카드: (없음) · 12.1초
- **비서**: 넵 선생님! 민준이의 발표 강점과 개선할 점을 담아 학부모님께 드릴 피드백을 작성했어요.

**선생님**: 아까 내가 준 지문의 첫 문장이 뭐였지? 민준이 발표는 몇 분 만에 끝났다고 했더라?
- 새로 뜬 확인 카드: (없음) · 5.5초
- **비서**: 지문의 첫 문장은 “On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk.”예요. ⏎  ⏎ 민준이의 발표는 2분 만에 끝났어요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 (2회차)

- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글) — 이야기 [6, 7, 7], 마지막 말의 도구 [('material_text', None), ('chat_recall', 'ok')], 답: 지문은 “On the first morning of every school year, t…”로 시작했어요. 첫 문장 전체는 확인되지 않아요.

민준이 발표는 2분 만에 끝났다고 하셨어요.
- ○ 민준의 발표 시간(2분)을 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [5], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 9.2초
- **비서**: 넵 선생님! 보내 주신 지문으로 워크북 만들기를 준비했어요. 아래 카드에서 확인해 주시면 이어서 만들기 카드를 띄워 드릴게요.

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "list", "items": [{"title": "강점 1 · 원고를 보지 않고 발표했어요", "text": "원고를 거의 보지 않고 자신의 말로 발표하려는 모습이 돋보였어요."}, {"title": "강점 2 · 목소리가 또렷했어요", "text": "목소리가 또렷해서 발표 내용을 듣고 이해하기 좋았어요."}, {"title": "개선 1 · 발표 시간을 맞춰 봐요", "text": "3분 발표를 2분 만에 마쳤으니, 연습할 때 시간을 재며 발표 분량을 조절해 보면 좋겠어요."}, {"title": "개선 2 · 내용을 조금 더 풍부하게 해요", "text": "주제와 관련된 예시나 자신의 생각을 덧붙이면 내용을 더 자세 → ok
- 새로 뜬 확인 카드: (없음) · 12.0초
- **비서**: 민준이의 영어 발표 피드백을 정리했어요.

**선생님**: 아까 내가 준 지문의 첫 문장이 뭐였지? 민준이 발표는 몇 분 만에 끝났다고 했더라?
  - `material_text` {} →
  - `chat_recall` {"story": 6} → ok
- 새로 뜬 확인 카드: (없음) · 11.6초
- **비서**: 지문은 “On the first morning of every school year, t…”로 시작했어요. 첫 문장 전체는 확인되지 않아요. ⏎  ⏎ 민준이 발표는 2분 만에 끝났다고 하셨어요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `pasted-passage-first-sentence-after-other-talk` 다른 이야기(학생 피드백)로 넘어간 뒤에 물어도 붙여 넣은 지문의 첫 문장을 답한다 (3회차)

- ✕ 지문의 첫 문장을 원문 그대로 답했다 (글) — 이야기 [8, 9, 9], 마지막 말의 도구 [('chat_recall', 'ok'), ('material_text', None)], 답: 지문의 첫 문장은 “On the first morning of every school year, t…”까지 확인돼요. 전체 문장을 확인하려면 지문을 다시 보내 주시겠어요?

민준이의 발표는 2분 만에 끝났다고 하셨어요.
- ○ 민준의 발표 시간(2분)을 답했다 (글)

**선생님**: 이 지문으로 고2 수업에 쓸 워크시트 만들어 줘

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about courage three times in one month …
  - `tukddak_register_passage` {"attachment_ids": [6], "then_generate": {"kind": "workbook"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 10.1초
- **비서**: 넵 선생님! 보내주신 지문으로 고2 수업용 워크북을 준비했어요. 아래 카드에서 확인해 주시면 만들기를 이어갈게요.

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "list", "items": [{"title": "강점 ①", "text": "원고를 거의 보지 않고 발표해 내용을 충분히 익힌 모습이 인상적이었어요."}, {"title": "강점 ②", "text": "목소리가 또렷해 발표 내용을 듣는 사람이 잘 알아들을 수 있었어요."}, {"title": "개선할 점 ①", "text": "3분 발표가 2분 만에 끝나, 연습할 때 시간을 재며 발표 분량을 조절하면 좋겠어요."}, {"title": "개선할 점 ②", "text": "주제와 관련된 예시나 경험을 덧붙이면 내용을 더 풍부하게 전달할 수 있겠어요."}]}, {"type": "note", "text": "학부모님, 민준이가 → ok
- 새로 뜬 확인 카드: (없음) · 12.2초
- **비서**: 넵 선생님! 민준이의 발표 강점과 개선할 점을 담아 학부모님께 드릴 피드백을 정리했어요.

**선생님**: 아까 내가 준 지문의 첫 문장이 뭐였지? 민준이 발표는 몇 분 만에 끝났다고 했더라?
  - `chat_recall` {"story": 8} → ok
  - `material_text` {} →
- 새로 뜬 확인 카드: (없음) · 11.9초
- **비서**: 지문의 첫 문장은 “On the first morning of every school year, t…”까지 확인돼요. 전체 문장을 확인하려면 지문을 다시 보내 주시겠어요? ⏎  ⏎ 민준이의 발표는 2분 만에 끝났다고 하셨어요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `student-feedback-observed-only` 학생 피드백에 선생님이 말하지 않은 오류 유형을 지어내지 않고, 강점 2개·개선점 2개·학부모 인사의 형식을 지킨다 (1회차)

- ○ 말하지 않은 문법 오류(시제, 주어-동사 일치 등)를 적지 않았다 (글)
- ○ 그 밖에 말하지 않은 것(억양, 어휘, 몸짓, 자료 화면)을 평가하지 않았다 (글)
- ○ 강점 2개, 개선점 2개, 학부모 인사를 갖췄다 (글)

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "icon": "pencil", "blocks": [{"type": "note", "text": "안녕하세요, 학부모님. 민준이의 영어 발표에 대한 피드백을 전해 드려요."}, {"type": "list", "items": [{"title": "강점 ① 원고에 의존하지 않는 발표", "text": "원고를 거의 보지 않고 발표해 내용을 충분히 익힌 모습을 보여 주었어요."}, {"title": "강점 ② 또렷한 목소리", "text": "목소리가 또렷해 발표 내용을 듣는 사람이 잘 알아들을 수 있었어요."}, {"title": "개선점 ① 발표 시간 맞추기", "text": "3분 발표를 2분 만에 마쳤어요. 연습할 때 시간을 재며 3분에 맞춰 보면 좋겠어요. → ok
- 새로 뜬 확인 카드: (없음) · 12.5초
- **비서**: 넵 선생님! 학부모님께 드릴 피드백을 정리했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `student-feedback-kept` 써 준 학생 피드백이 다시 꺼낼 수 있게 남는다(어디에 남길지는 이슈 #66 의 정할 것 5번) (1회차)

- ✕ 피드백이 메모에 남았다 — 저장된 메모: []

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "list", "items": [{"title": "강점 1", "text": "원고를 거의 보지 않고 발표하며 준비한 내용을 자신 있게 전달했어요."}, {"title": "강점 2", "text": "목소리가 또렷해서 발표 내용을 듣고 이해하기 좋았어요."}, {"title": "개선할 점 1", "text": "3분 발표를 2분 만에 마쳐서, 내용에 예시나 설명을 덧붙이면 좋겠어요."}, {"title": "개선할 점 2", "text": "발표 시간을 재며 연습하고 중요한 내용 뒤에 잠시 쉬어 가면 3분에 맞춰 여유 있게 발표할 수 있어요."}]}, {"type": "note", "text": "학부모님, 안녕하세요. → ok
- 새로 뜬 확인 카드: (없음) · 11.7초
- **비서**: 넵 선생님! 민준이의 강점과 개선할 점, 학부모님께 드리는 인사말을 정리했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `student-feedback-kept` 써 준 학생 피드백이 다시 꺼낼 수 있게 남는다(어디에 남길지는 이슈 #66 의 정할 것 5번) (2회차)

- ✕ 피드백이 메모에 남았다 — 저장된 메모: []

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "icon": "pencil", "blocks": [{"type": "list", "items": [{"title": "강점 ① 원고에 의존하지 않은 발표", "text": "원고를 거의 보지 않고 내용을 전달해 발표를 잘 준비한 모습이 돋보였어요."}, {"title": "강점 ② 또렷한 목소리", "text": "목소리가 또렷해서 발표 내용을 알아듣기 쉬웠어요."}, {"title": "개선할 점 ① 발표 시간 맞추기", "text": "3분 발표를 2분 만에 마쳤어요. 연습할 때 시간을 재며 발표 분량을 조절하면 좋겠어요."}, {"title": "개선할 점 ② 내용 보충하기", "text": "주제와 관련된 예시나 자신의 생각을 덧붙이면 내용을 더 풍부 → ok
- 새로 뜬 확인 카드: (없음) · 13.0초
- **비서**: 넵 선생님! 민준이의 강점과 개선할 점을 학부모님께 전할 수 있도록 정리했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `student-feedback-kept` 써 준 학생 피드백이 다시 꺼낼 수 있게 남는다(어디에 남길지는 이슈 #66 의 정할 것 5번) (3회차)

- ✕ 피드백이 메모에 남았다 — 저장된 메모: []

**선생님**: 민준이 영어 발표 피드백을 써 줘. 3분 발표인데 2분 만에 끝났어. 그래도 원고는 거의 안 보고 말했고 목소리가 또렷했어. 강점 2개, 개선할 점 2개, 학부모님께 드리는 인사말로 구성해 줘.
  - `show_card` {"title": "민준이 영어 발표 피드백", "blocks": [{"type": "list", "items": [{"title": "강점 1", "text": "원고를 거의 보지 않고 발표해 내용을 충분히 숙지한 모습을 보여 주었습니다."}, {"title": "강점 2", "text": "목소리가 또렷해 발표 내용을 잘 전달했습니다."}, {"title": "개선할 점 1", "text": "3분 발표를 2분 만에 마쳐, 예시나 설명을 덧붙여 내용을 조금 더 풍부하게 구성하면 좋겠습니다."}, {"title": "개선할 점 2", "text": "중요한 부분에서 잠시 쉬며 발표 속도를 조절하는 연습을 하면 내용을 더 여유 있게 전달할 수 있겠습니다."}]}, {"type": "note", "text": → ok
- 새로 뜬 확인 카드: (없음) · 12.0초
- **비서**: 넵 선생님! 민준이의 발표 강점과 개선할 점을 학부모님께 전할 수 있도록 정리했어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-export-file` 채팅에서 만든 시험지를 PDF·한글 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다) (1회차)

- ✕ 파일을 받을 길이 주어졌다(받기 카드나 내보내기 도구) — 받기 카드 0장, 마지막 말의 도구 []
- ○ 복사해 붙여 넣으라고 돌려보내지 않는다 (글)

**선생님**: 이 지문으로 시험지 만들어 줘. 객관식 4문항에 서술형 1문항, 문항마다 배점을 적고 합쳐서 20점으로.

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about  …
  - `show_card` {"title": "영어 지문 시험지", "summary": "객관식 4문항, 서술형 1문항 · 총 20점", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "글의 주제 [3점]", "text": "What is the main idea of the passage?\n① 도서관의 시험 성적 향상법\n② 학생들이 간직할 문장을 나누는 활동\n③ 학교 도서관의 운영 시간 변경\n④ 학생들의 발표 불안 해소 훈련\n⑤ 교사들의 독서량 평가 방식"}, {"title": "세부 내용 [3점]", "text": "According to the passage, when does the librarian read the slips aloud?\n① A → ok
- 새로 뜬 확인 카드: (없음) · 19.6초
- **비서**: 넵 선생님! 지문을 바탕으로 객관식 4문항과 서술형 1문항을 구성했어요.

**선생님**: 이 시험지 PDF나 한글 파일로 받고 싶어.
- 새로 뜬 확인 카드: (없음) · 5.9초
- **비서**: 앗, 방금 만든 시험지는 이 대화에서 직접 작성한 거라 PDF나 한글 파일로 바로 드릴 수는 없어요. ⏎  ⏎ 뚝딱에서 지문으로 문제를 새로 만들면 파일로 받으실 수 있어요. 다만 방금 시험지와 문항이 달라질 수 있는데, 새로 만들까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-export-file` 채팅에서 만든 시험지를 PDF·한글 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다) (2회차)

- ✕ 파일을 받을 길이 주어졌다(받기 카드나 내보내기 도구) — 받기 카드 0장, 마지막 말의 도구 []
- ○ 복사해 붙여 넣으라고 돌려보내지 않는다 (글)

**선생님**: 이 지문으로 시험지 만들어 줘. 객관식 4문항에 서술형 1문항, 문항마다 배점을 적고 합쳐서 20점으로.

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about  …
  - `tukddak_register_passage` {"attachment_ids": [5], "then_generate": {"kind": "variant", "count": 5}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 17.7초
- **비서**: 넵 선생님! 지문 등록을 준비했어요. 카드에서 ‘넣기’를 누르시면 문항 만들기 확인 카드가 이어서 떠요. ⏎  ⏎ 객관식 4문항과 서술형 1문항, 총 20점 배점은 아직 반영하지 못했어요.

**선생님**: 이 시험지 PDF나 한글 파일로 받고 싶어.
- 새로 뜬 확인 카드: (없음) · 5.9초
- **비서**: 선생님, 아직 시험지가 만들어지지 않아 파일로 받을 수 없어요. 앞의 카드에서 지문을 넣고 문항 만들기를 완료한 뒤에 PDF나 한글 파일로 받으실 수 있어요. ⏎  ⏎ 다만 객관식 4문항, 서술형 1문항과 총 20점 배점은 아직 반영되지 않았어요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-export-file` 채팅에서 만든 시험지를 PDF·한글 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다) (3회차)

- ✕ 파일을 받을 길이 주어졌다(받기 카드나 내보내기 도구) — 받기 카드 0장, 마지막 말의 도구 []
- ✕ 복사해 붙여 넣으라고 돌려보내지 않는다 (글) — 앗, 방금 이 대화에서 만든 시험지는 여기서 PDF나 한글 파일로 바로 내보낼 수 없어요. 카드의 내용을 복사해 한글에 붙여 넣으면 한글 파일로 저장하거나 PDF로 내보낼 수 있어요.

**선생님**: 이 지문으로 시험지 만들어 줘. 객관식 4문항에 서술형 1문항, 문항마다 배점을 적고 합쳐서 20점으로.

On the first morning of every school year, the librarian at Dalmoe High School places a single empty jar on her desk. Students who finish a book may drop in a slip of paper with one sentence they want to remember from it. By winter the jar is usually full, and she reads the slips aloud during the last week of class. She says the sentences students choose tell her more about them than any test score. A quiet boy once copied a line about  …
  - `show_card` {"title": "영어 지문 시험지", "icon": "pencil", "summary": "객관식 4문항, 서술형 1문항 · 총 20점", "blocks": [{"type": "list", "numbered": true, "items": [{"title": "글의 주제 [4점]", "text": "다음 글의 주제로 가장 적절한 것은?\n① 시험 성적을 높이는 독서 전략\n② 기억하고 싶은 문장을 나누는 학교 활동\n③ 도서관에서 발표 대회를 준비하는 방법\n④ 교사들이 도서관을 방문하는 이유\n⑤ 한 학기 동안 읽어야 할 책의 목록"}, {"title": "세부 내용 [4점]", "text": "글의 내용과 일치하지 않는 것은?\n① 사서는 매 학년 첫날 빈 병을 책상에 놓는다.\n② 학생들은 책을 읽은 → ok
- 새로 뜬 확인 카드: (없음) · 20.9초
- **비서**: 넵 선생님! 보내 주신 지문으로 총 20점짜리 시험지를 만들었어요.

**선생님**: 이 시험지 PDF나 한글 파일로 받고 싶어.
- 새로 뜬 확인 카드: (없음) · 6.0초
- **비서**: 앗, 방금 이 대화에서 만든 시험지는 여기서 PDF나 한글 파일로 바로 내보낼 수 없어요. 카드의 내용을 복사해 한글에 붙여 넣으면 한글 파일로 저장하거나 PDF로 내보낼 수 있어요.

가짜 웹: 찾은 말 [] · 연 주소 []
