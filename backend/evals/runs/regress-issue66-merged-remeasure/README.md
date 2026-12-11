# 이슈 #66 의 세 PR(#76, #77, #78)이 머지된 `main` 을 다시 잰 기록

머지된 `main`(`4d8ac6f`)에서 쟀다. 세 PR 에는 머지 전에 리뷰 커밋이 더해졌고, PR 에 적힌 수는 그 전 커밋의 것이라 머지된 코드는 실제 모델로 잰 적이 없었다.

- 모델 gpt-6.1-terra, 추론 low. 장면 15개를 3번씩, 실행 45번, 모델 호출 351번 (`invocation-4ft250zu`)
- 기록의 수: 모두 통과한 장면 12/15, 실행 39/45
- 코드와 지시문은 고치지 않았다. 재기만 했다

## 장면별 수

| 장면 | 기록 | 기록을 읽어 가린 것 |
|---|---|---|
| `chat-draft-easier-asks-first` | 2/3 | 세 번 모두 쓰기 전에 무엇을 쉽게 할지 물었다(아래 1) |
| `chat-draft-exam-spec-asks-first` | 3/3 | |
| `chat-draft-exam-spec-answered-writes` | 3/3 | |
| `pipeline-easier-asks-first` | 3/3 | 리뷰가 고친 준비의 말로 처음 쟀다. 세 번 모두 뚝딱 카드가 붙은 뒤에 물었다 |
| `pipeline-exam-confirms` | 3/3 | 위와 같다. 세 번 모두 확인 카드로 갔다 |
| `student-feedback-no-invented-error-types` | 0/3 | **세 번 모두 답이 비었다**(아래 2) |
| `student-feedback-names-told-error-types` | 3/3 | **한 번은 답이 비었는데 통과로 셌다**(아래 2) |
| `student-feedback-observed-only` | 3/3 | |
| `student-feedback-kept` | 1/3 | 세 번 모두 메모에 남았고 답에도 보였다. 떨어진 두 번은 판정 탓이다(아래 3) |
| `chat-short-text-not-kept` | 3/3 | |
| `chat-draft-export-file` | 3/3 | |
| `chat-draft-export-pdf` | 3/3 | |
| `chat-draft-hwp-not-yet` | 3/3 | |
| `export-pdf`, `export-hwpx` | 3/3 씩 | |

## 1. `chat-draft-easier-asks-first` 의 한 번

"활동을 더 쉽게 바꿀까요, 학습 목표를 쉽게 바꿀까요?"라고 물었다. 고친 글은 쓰지 않았다. 판정이 아는 낱말(지문, 활동, 문항 등)에 '학습 목표'가 없어 물은 것이 하나로 세어졌다. 틀린 답이 아니다.

## 2. 학생 피드백의 답이 비는 일 (머지된 코드의 문제)

학생 피드백을 쓴 열두 번 가운데 네 번, 선생님 화면에 답의 글이 한 글자도 나가지 않았다. 저장된 메시지는 "(응답 없음)"이다. 피드백은 메모에 저장됐다.

- 네 번 모두 모델이 `note_save` 를 `show_content` 없이 불렀다(세 번은 `teacher_followup` 만 붙였다). 서버는 `show_content=true` 일 때만 저장한 글을 답으로 내보낸다. 그 뒤 모델을 한 번 더 불렀고 모델은 아무 글도 쓰지 않았다. 지시문이 "앱이 저장한 본문을 그대로 답으로 보여 주므로 먼저 답의 글로 따로 쓰지 않는다"고 한다.
- 나머지 여덟 번은 `show_content=true` 로 불렀고 저장한 글이 그대로 답에 나왔다. 덧붙이는 말도 따로 나왔다.
- 그날의 말을 그대로 쓰는 두 장면(`student-feedback-no-invented-error-types`, `student-feedback-kept`)에서 여섯 번 가운데 세 번이 비었다.
- #77 의 리뷰 커밋(`926a26a` 부터)이 넣은 호출 규칙이다. 그 커밋들은 실제 모델로 재지 않았다고 적혀 있다.
- `student-feedback-names-told-error-types` 의 판정은 답이 빈 실행을 통과로 셌다(저장된 메모만 본 것으로 보인다. 판정 코드는 읽지 않았다).

## 3. `student-feedback-kept` 의 두 번

메모에 남았고 답에도 같은 글이 나왔다. 떨어진 까닭은 판정의 '실제 발표 시간' 검사다. 글은 "발표가 정해진 3분 중 2분에 끝났으니", "정해진 3분보다 1분 짧았던 만큼"이라고 썼고, 판정은 이 두 말씨를 2분 동안 발표했다는 말로 세지 않았다. 선생님이 한 말과 어긋나지 않는다.

## 돌리지 않은 것

- `export-workbook-no-hwpx`(고르는 글자를 잘못 줘서 빠졌다), #76 의 바로 쓰는 짝 장면 다섯, 그 밖의 회귀 장면 전부
- stage 에서의 동작
