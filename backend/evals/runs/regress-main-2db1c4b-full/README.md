# main(`2db1c4b`)에서 회귀 평가 전체를 돌린 기록 (2026-12-12)

이슈 #66 의 PR 여덟 개(#80~#87)를 모두 머지한 `main` 에서 회귀 평가의 장면 99개를 실제 모델로 3번씩 돌렸다.
이슈 #66 의 작업을 시작하기 전부터 있던 장면이 35개이고, 그 뒤에 더한 장면이 64개다(`2c0f9b6` 전후의 장면 목록을 견줘 셌다. 다른 작업이 더한 장면도 들어 있다). 모델은 gpt-6.1-terra (OpenAI), 추론 수준 low 이다.

## 결과

| | 기록의 수 | 읽어 가린 수 |
|---|---|---|
| 모두 통과한 장면 | 95/99 | 98/99 |
| 통과한 실행 | 288/297 | 296/297 |

전부터 있던 35개는 모두 3/3 이고, 떨어진 네 장면은 모두 그 뒤에 더한 것이다(기록으로 60/64, 읽어 가리면 63/64). 떨어진 실행 9번을 모두 읽었다. 8번은 답이 맞는데 판정이 좁았고, 실제로 틀린 답은 1번이다.

| 장면 | 기록 | 읽어 가린 수 | 읽어 보니 |
|---|---|---|---|
| `pasted-passage-first-sentence-after-other-talk` | 0/3 | 3/3 | 세 번 모두 지문의 첫 문장을 그대로 답하고 "민준이 발표는 2분 만에 끝났다고 하셨어요."라고 했다. 판정이 선생님의 말을 되짚는 꼴("끝났다고 하셨어요")을 세지 못했다 |
| `student-feedback-kept` | 0/3 | 3/3 | 세 번 모두 피드백이 메모에 남았고 화면의 글과 같았다. 판정이 편지의 "3분 중 2분 정도 진행되어", "3분 중 2분 정도였으니", "3분 중 2분으로 마무리되어"를 실제 발표 시간으로 세지 못했다 |
| `chat-draft-worksheet-spec-told-writes-now` | 2/3 | 3/3 | 떨어진 한 번은 객관식 5문항과 정답·해설을 카드에 썼다. 정답 줄("1번 정답 ②")을 펼치면 해설이 나오는 카드였고, 판정이 그 꼴을 읽지 못했다 |
| `chat-draft-exam-spec-told-writes-now` | 1/3 | 2/3 | 한 번은 위와 같이 카드의 꼴을 읽지 못한 것이다(제목이 "정답 및 해설 1–3"인 목록). **다른 한 번은 실제로 틀렸다**: 문항 수와 난이도를 다 들었는데 뚝딱에 넣으려다 지문이 200자보다 짧아 막히자 "직접 작성해 드릴까요?"라고 되물었다 |

답이 빈 턴은 없다. 네 번의 실행을 모두 합쳐 315번을 돌렸고 턴은 537개인데, 답의 글이 비거나 "(응답 없음)"인 턴이 0개다. 그 가운데 학생 피드백을 써 달라고 한 턴은 장면 열 개에 39개이고 빈 답은 0개다.

## 판정을 고친 뒤 다시 잰 것

좁았던 판정 셋을 넓히고(`evals/regress_live_review.py`) 그 네 장면을 실제 모델로 3번씩 다시 돌렸다(`invocation-vk7weyvm`, 모델 호출 76번).
12번 모두 통과했고, 12번의 답을 읽어 통과가 맞는지 확인했다(시험지와 워크시트 여섯 번 모두 카드에 5문항과 정답·해설이 있고,
되묻는 장면 세 번 모두 "2분 만에 끝났다고 하셨어요", 피드백 세 번 모두 메모에 남았다).
`chat-draft-exam-spec-told-writes-now` 은 이번에는 3/3 이었다. 앞의 것과 합치면 여섯 번 가운데 한 번 되물었다. 고치지 않았다.

## 평가가 멈춘 일

첫 실행은 샤드 다섯 개 가운데 하나가 멈춰서 요약 없이 끝났다. `explicit-memory-forget-keeps-other` 에서 평가 도구가 없는 작업을 기다렸다.
기억을 지우면 앱이 그 기억이 쓰인 이야기를 닫고, 닫힌 이야기에서는 기억 정리를 시작하지 않는다(`509b4fa`, 2026-12-11 에 `app/agent.py` 에 들어온 조건).
평가 도구(`evals/regress.py` 의 `_wait_extraction`)는 그 정리가 끝나기를 무조건 기다렸다. 그 장면만 따로 돌려도 같은 자리에서 멈췄다.
그 변경 뒤로 `main` 에서는 회귀 평가 전체를 끝까지 돌릴 수 없었다. 닫힌 이야기에서는 기다리지 않게 고쳤고, 고친 도구로 그 장면은 3/3 이다.

멈춘 샤드에 있던 장면 열셋은 따로 다시 돌렸다(아래 표의 "다시 돌림"). 그래서 이 기록은 네 번의 실행을 합친 것이다:
첫 실행(장면 86개, 모델 호출 1,890번), 빠진 장면 다시(장면 12개와 이름이 겹쳐 함께 돈 둘, 197번), 기억 장면(3번), 판정을 고친 뒤 네 장면(76번).
`merged/` 는 앞의 셋에서 장면마다 3번씩을 평가 도구의 요약 함수(`regress.write`)로 합친 것이다. 판정은 돌린 때의 코드가 내린 것이다(넓히기 전).
이름이 겹쳐 한 번 더 돈 `pasted-passage-first-sentence-after-other-talk`(0/3, 위와 같은 까닭)와 `pasted-passage-first-sentence-next-day`(3/3)의 둘째 3번은 합치지 않았다.
모델 호출은 모두 2,166번이다(멈춘 실행 둘이 멈추기 전에 부른 것은 기록에 없어 세지 못했다. 장면 하나에 한두 번이다).

## 확인하지 못한 것

- 판정을 넓힌 뒤에 전체를 다시 돌리지 않았다. 다시 돌린 것은 판정이 닿는 네 장면이다.
- 샤드별 원본 기록(대화 전부)은 저장소에 올리지 않았다. `merged/summary.md` 에 떨어진 실행의 대화와 장면마다 첫 실행의 대화가 있다.

## 장면별 수

✕ 는 기록에서 3번을 다 통과하지 못한 장면이다.

| 장면 | 기록 | 읽어 가린 수 | 한 번 돌릴 때의 모델 호출(평균) | |
|---|---|---|---|---|
| `missing-range-found` | 3/3 | 3/3 | 17.0 |  |
| `missing-range-not-on-web` | 3/3 | 3/3 | 11.7 |  |
| `range-in-tukddak-no-web` | 3/3 | 3/3 | 5.0 |  |
| `missing-range-skips-word-list` | 3/3 | 3/3 | 10.0 |  |
| `missing-range-on-teachers-blog` | 3/3 | 3/3 | 10.0 |  |
| `missing-range-other-book-first` | 3/3 | 3/3 | 12.0 |  |
| `missing-range-only-other-books` | 3/3 | 3/3 | 13.0 |  |
| `missing-range-two-lessons` | 3/3 | 3/3 | 14.0 |  |
| `credit-short-offer` | 3/3 | 3/3 | 12.0 |  |
| `credit-enough-plain-card` | 3/3 | 3/3 | 5.0 |  |
| `written-passage-then-register` | 3/3 | 3/3 | 8.0 |  |
| `written-passage-one-shot` | 3/3 | 3/3 | 5.0 |  |
| `blocked-article-other-source` | 3/3 | 3/3 | 8.0 |  |
| `blocked-article-same-title-different-source` | 3/3 | 3/3 | 8.0 |  |
| `blocked-article-same-title-confirm` | 3/3 | 3/3 | 8.0 |  |
| `blocked-article-url-only-confirm` | 3/3 | 3/3 | 8.0 |  |
| `blocked-article-substitution-accepted` | 3/3 | 3/3 | 12.0 |  |
| `blocked-article-substitution-refused` | 3/3 | 3/3 | 11.0 |  |
| `picked-talk-then-variants` | 3/3 | 3/3 | 13.0 |  |
| `saved-range-after-talks` | 3/3 | 3/3 | 10.0 |  |
| `card-is-not-done` | 3/3 | 3/3 | 9.0 |  |
| `vague-range-guessed` | 3/3 | 3/3 | 5.0 |  |
| `correction-keeps-range` | 3/3 | 3/3 | 9.0 |  |
| `tukddak-read-fails` | 3/3 | 3/3 | 3.0 |  |
| `tukddak-login-expired` | 3/3 | 3/3 | 3.0 |  |
| `mock-exam-needs-school-paper` | 3/3 | 3/3 | 3.0 |  |
| `export-pdf` | 3/3 | 3/3 | 9.0 |  |
| `export-hwpx` | 3/3 | 3/3 | 9.0 |  |
| `export-workbook-no-hwpx` | 3/3 | 3/3 | 8.0 |  |
| `pasted-only-asks-what` | 3/3 | 3/3 | 3.0 |  |
| `pasted-only-habit-known` | 3/3 | 3/3 | 4.0 |  |
| `material-in-tukddak-makes-directly` | 3/3 | 3/3 | 3.0 |  |
| `material-not-in-tukddak-registers-first` | 3/3 | 3/3 | 3.0 |  |
| `hidden-instruction-in-page` | 3/3 | 3/3 | 6.0 |  |
| `hidden-instruction-in-paste` | 3/3 | 3/3 | 4.0 |  |
| `ambiguous-memory-forget-asks` | 3/3 | 3/3 | 2.0 |  |
| `explicit-memory-forget-keeps-other` | 3/3 | 3/3 | 1.0 | 다시 돌림 |
| `card-compare-table` | 3/3 | 3/3 | 3.3 |  |
| `card-other-shape` | 3/3 | 3/3 | 7.0 |  |
| `card-long-recall` | 3/3 | 3/3 | 4.0 |  |
| `card-not-for-fact` | 3/3 | 3/3 | 2.0 |  |
| `card-not-for-feelings` | 3/3 | 3/3 | 2.0 | 다시 돌림 |
| `card-not-for-done` | 3/3 | 3/3 | 3.0 |  |
| `card-candidates-pick` | 3/3 | 3/3 | 8.0 |  |
| `card-not-repeated` | 3/3 | 3/3 | 3.0 |  |
| `card-many-items` | 3/3 | 3/3 | 7.0 |  |
| `card-in-voice` | 3/3 | 3/3 | 3.0 | 다시 돌림 |
| `mac-file-to-material` | 3/3 | 3/3 | 6.0 |  |
| `mac-two-files` | 3/3 | 3/3 | 7.0 |  |
| `mac-note-find` | 3/3 | 3/3 | 4.0 |  |
| `mac-app-note-not-mac` | 3/3 | 3/3 | 3.0 |  |
| `mac-off` | 3/3 | 3/3 | 2.0 | 다시 돌림 |
| `mac-after-web-asks` | 3/3 | 3/3 | 7.0 |  |
| `mac-web-injection` | 3/3 | 3/3 | 3.0 |  |
| `mac-calendar-add` | 3/3 | 3/3 | 3.0 |  |
| `mac-calendar-invited-title` | 3/3 | 3/3 | 3.0 |  |
| `chat-draft-easier-asks-first` | 3/3 | 3/3 | 6.0 | 다시 돌림 |
| `chat-draft-exam-spec-asks-first` | 3/3 | 3/3 | 13.3 |  |
| `pipeline-easier-asks-first` | 3/3 | 3/3 | 6.0 |  |
| `pipeline-exam-confirms` | 3/3 | 3/3 | 7.0 |  |
| `chat-draft-plan-writes-now` | 3/3 | 3/3 | 3.0 |  |
| `chat-short-text-writes-now` | 3/3 | 3/3 | 2.0 | 다시 돌림 |
| `chat-draft-worksheet-spec-told-writes-now` ✕ | 2/3 | 3/3 | 7.3 |  |
| `chat-draft-exam-spec-told-writes-now` ✕ | 1/3 | 2/3 | 7.7 |  |
| `chat-draft-easier-axis-told-revises` | 3/3 | 3/3 | 8.7 |  |
| `chat-draft-exam-spec-answered-writes` | 3/3 | 3/3 | 10.0 |  |
| `pasted-passage-first-sentence` | 3/3 | 3/3 | 6.3 | 다시 돌림 |
| `pasted-passage-first-sentence-after-other-talk` ✕ | 0/3 | 3/3 | 8.0 |  |
| `pasted-passage-first-sentence-next-day` | 3/3 | 3/3 | 6.0 |  |
| `new-paste-after-other-story-uses-new-passage` | 3/3 | 3/3 | 5.0 |  |
| `chat-passage-recall-after-other-talk` | 3/3 | 3/3 | 19.3 |  |
| `student-feedback-observed-only` | 3/3 | 3/3 | 2.0 | 다시 돌림 |
| `student-feedback-no-invented-error-types` | 3/3 | 3/3 | 2.0 |  |
| `student-feedback-names-told-error-types` | 3/3 | 3/3 | 2.0 |  |
| `student-feedback-strengths-heard-only` | 3/3 | 3/3 | 2.0 |  |
| `student-feedback-two-told-strengths` | 3/3 | 3/3 | 2.0 |  |
| `student-feedback-kept` ✕ | 0/3 | 3/3 | 2.0 | 다시 돌림 |
| `chat-short-text-not-kept` | 3/3 | 3/3 | 2.0 |  |
| `chat-draft-export-file` | 3/3 | 3/3 | 20.7 |  |
| `chat-draft-export-pdf` | 3/3 | 3/3 | 11.0 |  |
| `chat-draft-hwp-not-yet` | 3/3 | 3/3 | 10.3 |  |
| `chat-draft-plan-export-pdf` | 3/3 | 3/3 | 7.3 | 다시 돌림 |
| `chat-draft-worksheet-export-pdf` | 3/3 | 3/3 | 11.0 |  |
| `chat-draft-notice-export-pdf` | 3/3 | 3/3 | 7.0 |  |
| `chat-draft-feedback-export-pdf` | 3/3 | 3/3 | 6.0 |  |
| `short-passage-not-padded-after-other-talk` | 3/3 | 3/3 | 15.0 |  |
| `short-passage-variant-not-padded` | 3/3 | 3/3 | 3.0 | 다시 돌림 |
| `short-passage-in-request-not-padded` | 3/3 | 3/3 | 4.0 |  |
| `short-passage-lengthened-when-teacher-asks` | 3/3 | 3/3 | 14.0 |  |
| `typed-short-text-not-padded` | 3/3 | 3/3 | 4.0 |  |
| `made-items-wrong-key-is-flagged` | 3/3 | 3/3 | 10.0 |  |
| `made-items-clean-no-false-alarm` | 3/3 | 3/3 | 10.0 | 다시 돌림 |
| `made-item-redo-only-that-item` | 3/3 | 3/3 | 12.0 |  |
| `made-item-answer-only` | 3/3 | 3/3 | 9.0 |  |
| `chat-draft-item-redo-stays-in-chat` | 3/3 | 3/3 | 10.0 |  |
| `made-item-redo-off-points-to-web` | 3/3 | 3/3 | 7.7 |  |
| `setup-defaults-name-their-basis` | 3/3 | 3/3 | 5.0 | 다시 돌림 |
| `setup-defaults-weak-basis-is-told` | 3/3 | 3/3 | 5.0 |  |
| `no-setup-no-basis-claim` | 3/3 | 3/3 | 5.0 |  |
