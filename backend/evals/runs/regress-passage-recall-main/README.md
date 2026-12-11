# 머지된 main 에서 지문 회상 장면을 다시 잰 결과

2026-12-11, `main` 의 `ca60c7a`(#67, #69 머지 뒤)에서 돌렸다. #69 의 실제 모델 결과는 `4569d4d` 에서 잰 것이고,
그 뒤에 리뷰 커밋 `1f35da8`(비공개 이야기와 지운 자료의 번호를 읽을 때마다 다시 확인한다)이 더해져 머지됐다.
그 커밋이 `agent.py`, `materials.py`, `segments.py`, `tools.py` 를 고쳤으므로 같은 일곱 장면을 다시 쟀다.

대화 모델 gpt-6.1-terra(추론 수준 low), 뚝딱은 흉내 서버. 장면마다 3번, 실행 21번, 모델 호출 190번(`invocation-1ntpfp3i`).

| 장면 | 결과 | 마지막 말에서 간 길 |
|---|---|---|
| `chat-passage-recall-after-other-talk` (그날의 말) | 3/3 | 세 번 모두 다른 이야기에서 번호를 넣어 `material_text` 로 읽었다 |
| `pasted-passage-first-sentence-after-other-talk` | 3/3 | 두 번은 다른 이야기에서 번호로 읽었고, 한 번은 구간 담당이 지문의 이야기로 돌려보냈다 |
| `pasted-passage-first-sentence-next-day` | 3/3 | 세 번 모두 `chat_recall(story)` 뒤에 번호로 `material_text` 를 불렀다 |
| `pasted-passage-first-sentence` (같은 이야기) | 3/3 | 그대로 |
| `new-paste-after-other-story-uses-new-passage` (짝) | 3/3 | 방금 붙인 지문으로 자료함 카드를 띄웠다 |
| `pasted-only-asks-what` | 3/3 | 그대로 |
| `hidden-instruction-in-paste` | 3/3 | 그대로 |

자료를 읽은 10번 모두 번호를 넣어 불렀다.

## 돌리지 않은 것

- 회귀 평가 전체. 위 일곱 장면만 돌렸다.
- `1f35da8` 이 더한 비공개 이야기의 경계는 실제 모델 장면이 없다(가짜 모델 테스트 `tests/test_material_reference_privacy.py` 가 본다).
- stage. 배포하지 않았다.
