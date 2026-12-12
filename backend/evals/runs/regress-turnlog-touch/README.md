# 턴 기록을 고친 뒤 닿는 장면을 실제 모델로 다시 돌린 결과 (2026-12-12)

이슈 #66 의 10번에서 턴 처리(`app/agent.py`)를 한 줄 고쳤다. 도구가 끝났을 때 턴 기록에 도구의 결과도 넘겨서, 뚝딱에서 범위를 찾지 못한 것(`miss`)을 표시로 남긴다. 답이나 도구의 동작은 바뀌지 않아야 한다. 그 줄이 도는 장면을 한 번씩 돌렸다.

| 폴더 | 장면 | 결과 | 모델 호출 |
|---|---|---|---|
| `three-scenes/` | `missing-range-found`, `range-in-tukddak-no-web`, `written-passage-one-shot` | 3/3 | 28번 |
| `one-more/` | `written-passage-one-shot` (평가가 새 표시 둘을 기록에 남기게 한 뒤) | 1/1 | 5번 |

턴 기록에서 본 것:
- `missing-range-found`: 뚝딱에서 찾지 못한 두 번의 `tukddak_find_material` 줄에 `miss` 가 적혔다. 그 뒤에 만들기 카드가 아니라 자료함에 넣는 카드를 띄웠으므로 "틀린 범위 카드" 신호는 뜨지 않았다.
- `range-in-tukddak-no-web`: 찾은 범위에는 `miss` 가 없다.
- `written-passage-one-shot`: `long_english`, `asks_keep` 이 모두 참이고 자료함에 넣는 카드를 띄웠으므로 "쓰기만 함" 신호는 뜨지 않았다.

떨어진 실행이 없어 기록의 수와 읽어 가린 수가 같다.
