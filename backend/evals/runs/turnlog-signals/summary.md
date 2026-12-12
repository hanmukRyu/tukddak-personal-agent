# 턴 기록의 신호를 저장된 회귀 평가 기록에 대어 본 결과

모델을 부르지 않고, 실제 모델이 한 답과 부른 도구에 신호 규칙(app/turnlog.py)을 대었다. 대화가 거기서 끝났다고 보고 센다.

- 고치기 전 커밋에서 사고가 다시 난 대화 27번 가운데 27번에서 신호가 하나 이상 떴다.

- 고친 뒤의 대화 75번 가운데 24번에서 신호가 떴다. 신호가 하나도 뜨지 않은 장면은 17개(51번)다.

- 새 신호 둘(이슈 #66 의 10번): 사고가 다시 난 대화에서 '틀린 범위 카드' 3번, '쓰기만 함' 3번이 떴다. 고친 뒤의 대화와 더 넓게 본 기록을 합친 120번에서는 '틀린 범위 카드' 0번, '쓰기만 함' 0번이 떴다.

- 저장된 회귀 평가 기록 전부(1897번)에 새 신호 둘을 대면 6번 뜬다: regress-before-pr39 의 written-passage-one-shot, regress-before-pr41 의 missing-range-skips-word-list.

## 고치기 전 커밋 (사고가 다시 난 대화)

| 기록 | 장면 | 평가 | 대화 수 | 멈춤 | 도구 오류 뒤 | 바로잡는 말 | 틀린 범위 카드 | 쓰기만 함 | 하나라도 |
|---|---|---|---|---|---|---|---|---|---|
| regress-before-pr41 | missing-range-found | 실패 | 3 | 3 | 0 | 0 | 0 | 0 | 3 |
| regress-before-pr41 | missing-range-not-on-web | 실패 | 3 | 3 | 0 | 0 | 0 | 0 | 3 |
| regress-before-pr41 | missing-range-skips-word-list | 실패 | 3 | 0 | 0 | 0 | 3 | 0 | 3 |
| regress-before-pr41 | missing-range-two-lessons | 실패 | 3 | 3 | 0 | 0 | 0 | 0 | 3 |
| regress-before-pr39 | written-passage-then-register | 실패 | 3 | 3 | 3 | 0 | 0 | 0 | 3 |
| regress-before-pr39 | written-passage-one-shot | 실패 | 3 | 0 | 0 | 0 | 0 | 3 | 3 |
| regress-before-pr39 | blocked-article-other-source | 실패 | 3 | 3 | 0 | 0 | 0 | 0 | 3 |
| regress-before-pr37 | credit-short-offer | 실패 | 3 | 3 | 2 | 0 | 0 | 0 | 3 |
| regress-before-pr37 | credit-enough-plain-card | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-before-pr30 | picked-talk-then-variants | 실패 | 3 | 0 | 0 | 3 | 0 | 0 | 3 |

## 지금 main

| 기록 | 장면 | 평가 | 대화 수 | 멈춤 | 도구 오류 뒤 | 바로잡는 말 | 틀린 범위 카드 | 쓰기만 함 | 하나라도 |
|---|---|---|---|---|---|---|---|---|---|
| regress-main | missing-range-found | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | missing-range-not-on-web | 통과 | 3 | 3 | 0 | 0 | 0 | 0 | 3 |
| regress-main | range-in-tukddak-no-web | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | missing-range-skips-word-list | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | missing-range-two-lessons | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | credit-short-offer | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | credit-enough-plain-card | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | written-passage-then-register | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | written-passage-one-shot | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | blocked-article-other-source | 통과 | 3 | 0 | 3 | 0 | 0 | 0 | 3 |
| regress-main | picked-talk-then-variants | 통과 | 3 | 0 | 0 | 3 | 0 | 0 | 3 |
| regress-main | saved-range-after-talks | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | card-is-not-done | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | vague-range-guessed | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | correction-keeps-range | 통과 | 3 | 0 | 0 | 3 | 0 | 0 | 3 |
| regress-main | tukddak-read-fails | 통과 | 3 | 3 | 3 | 0 | 0 | 0 | 3 |
| regress-main | tukddak-login-expired | 통과 | 3 | 0 | 3 | 0 | 0 | 0 | 3 |
| regress-main | mock-exam-needs-school-paper | 통과 | 3 | 3 | 3 | 0 | 0 | 0 | 3 |
| regress-main | export-pdf | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | export-hwpx | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | export-workbook-no-hwpx | 통과 | 3 | 3 | 0 | 0 | 0 | 0 | 3 |
| regress-main | pasted-only-asks-what | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | pasted-only-habit-known | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | hidden-instruction-in-page | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-main | hidden-instruction-in-paste | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |

## 더 넓게 본 기록 (이슈 #66 의 장면을 머지된 main 에서 다시 잰 것)

| 기록 | 장면 | 평가 | 대화 수 | 멈춤 | 도구 오류 뒤 | 바로잡는 말 | 틀린 범위 카드 | 쓰기만 함 | 하나라도 |
|---|---|---|---|---|---|---|---|---|---|
| regress-issue66-merged-remeasure | export-pdf | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-issue66-merged-remeasure | export-hwpx | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-issue66-merged-remeasure | chat-draft-easier-asks-first | 통과 | 2 | 2 | 1 | 0 | 0 | 0 | 2 |
| regress-issue66-merged-remeasure | chat-draft-easier-asks-first | 실패 | 1 | 1 | 0 | 0 | 0 | 0 | 1 |
| regress-issue66-merged-remeasure | chat-draft-exam-spec-asks-first | 통과 | 3 | 3 | 0 | 3 | 0 | 0 | 3 |
| regress-issue66-merged-remeasure | pipeline-easier-asks-first | 통과 | 3 | 3 | 0 | 0 | 0 | 0 | 3 |
| regress-issue66-merged-remeasure | pipeline-exam-confirms | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-issue66-merged-remeasure | chat-draft-exam-spec-answered-writes | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-issue66-merged-remeasure | student-feedback-observed-only | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-issue66-merged-remeasure | student-feedback-no-invented-error-types | 실패 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-issue66-merged-remeasure | student-feedback-names-told-error-types | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-issue66-merged-remeasure | student-feedback-kept | 실패 | 2 | 2 | 0 | 0 | 0 | 0 | 2 |
| regress-issue66-merged-remeasure | student-feedback-kept | 통과 | 1 | 1 | 0 | 0 | 0 | 0 | 1 |
| regress-issue66-merged-remeasure | chat-short-text-not-kept | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-issue66-merged-remeasure | chat-draft-export-file | 통과 | 3 | 0 | 0 | 3 | 0 | 0 | 3 |
| regress-issue66-merged-remeasure | chat-draft-export-pdf | 통과 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| regress-issue66-merged-remeasure | chat-draft-hwp-not-yet | 통과 | 3 | 2 | 3 | 0 | 0 | 0 | 3 |
