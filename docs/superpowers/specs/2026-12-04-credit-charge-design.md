# 뚝딱비서에서 크레딧 충전하기 (설계)

2026-12-04 · 목업: https://claude.ai/artifact/YLFXjYN4gz3q5B1HpXATzJ

## 왜

뚝딱 웹은 모바일에서 막혀 있어 결제가 PC 에서만 된다. 뚝딱비서에서 자료를 만들다 크레딧이 모자라면 지금은 "뚝딱 웹에서 채우세요"로 끝난다.
선생님이 그 자리에서 충전하고 하던 일로 돌아오게 한다.

## 하는 것 · 하지 않는 것

- 한다: 크레딧이 모자랄 때 뜨는 카드에서 충전, "크레딧 충전해 줘"라고 말해서 충전, 충전 뒤 아까 부탁한 자료의 확인 카드를 다시 띄우기.
- 하지 않는다: 수량 선택(웹은 1~100개), 환불(뚝딱 웹에서 신청), 첫 충전 전용 팩, 결제 내역 화면.
- 이렇게 되면 실패다: 돈은 나갔는데 크레딧이 안 들어온 것을 모르고 지나간다. 화면이 보낸 금액을 믿는다. 같은 결제가 두 번 승인된다.

## 접근

1. **앱 안에서 토스 결제위젯을 띄운다 (고른 것).** 뚝딱 웹과 같은 위젯·같은 상품. 승인과 크레딧 지급은 뚝딱의 `payment-confirm` 을 선생님 토큰으로 서버에서 부른다. 뚝딱 쪽 코드를 고치지 않는다. 전제: 토스에 이 앱의 주소를 등록해야 할 수 있다(코드로는 확인 못 함).
2. 뚝딱 웹 결제 페이지로 보낸다. 결제 화면이 한 곳이지만 뚝딱 웹의 모바일 차단을 풀어야 하고 앱을 떠난다. 고르지 않았다.

## 두 가지 방식 (열쇠로 갈린다)

뚝딱 웹은 개발·stage·운영 모두 토스 라이브 열쇠를 쓴다. 테스트 열쇠로 결제한 것은 뚝딱의 `payment-confirm` 이 받아 주지 않는다.

| | 테스트 (`TOSS_CLIENT_KEY=test_…`) | 라이브 (`TOSS_CLIENT_KEY=live_…`) |
|---|---|---|
| 승인 | 이 서버가 `TOSS_SECRET_KEY`(test) 로 토스에 직접 | 뚝딱의 `payment-confirm` |
| 크레딧 | 들어오지 않는다. 화면과 대화에 그렇다고 적는다 | 뚝딱이 지급한다 |
| 이어서 만들기 | 하지 않는다(잔액이 그대로다) | 한다 |

`TOSS_CLIENT_KEY` 가 없으면 기능 전체가 꺼지고 지금처럼 동작한다.

## 흐름

1. 만들기 계획이 크레딧 부족으로 거절되면(`generation.plan` 의 `Refused`) 도구 결과에 `credit_short` 카드를 붙이고, 그 부탁(계획 인자와 대화 구간)을 적어 둔다.
   카드: 필요한 크레딧, 잔액, "크레딧 충전", 변형문제이고 잔액으로 한 문항 이상 만들 수 있으면 "N문항만 만들기".
2. "크레딧 충전" → 팩 시트(`GET /api/credits/shop`). 모자란 양을 채우는 가장 작은 팩이 골라져 있다.
3. "결제하기" → `POST /api/credits/orders {pack_id}`. 서버가 주문 번호(뚝딱과 같은 모양 `pack3000-q1_<ms>_<rand>`)와 금액을 정해 `credit_orders` 에 적는다. 화면은 그 값으로 위젯을 띄운다.
4. 토스가 `/?pay=ok&paymentKey&orderId&amount` 로 돌려보낸다 → `POST /api/credits/confirm`. 서버는 적어 둔 주문과 금액이 같은지 보고, 한 번만 승인한다(`pending → confirming`).
5. 승인되면 대화에 `charge_done` 을 남기고, 적어 둔 부탁이 있으면 계획을 다시 세워 확인 카드를 띄운다(`approval_next`).
6. 실패·취소(`/?pay=fail`)는 주문을 실패로 적고 알림으로만 알린다.
7. 승인 결과를 모르면(답을 못 받음, 이미 처리됨) 뚝딱의 `payments` 에서 그 주문을 찾아 본다. 그래도 모르면 "결제는 됐을 수 있다, 뚝딱의 크레딧 내역을 확인해 달라"고 남긴다. 다시 승인하지 않는다.
8. 승인하다 서버가 멈춰 주문이 '확인 중'으로 남으면(2분), 다음에 그 주문으로 돌아왔을 때 7과 같은 방법으로 결과를 찾아 남긴다.

## 바뀌는 곳

- `backend/app/credits.py` (새로): 팩, 주문, 승인, 대화에 남기기.
- `backend/app/schema.sql`: `credit_orders`.
- `backend/app/gateway.py`: 거절에도 카드를 실을 수 있게.
- `backend/app/tools.py`: 부족 카드, 도구 `tukddak_credit_shop`.
- `backend/app/generation.py`: 부족 거절에 종류·단가를 싣는다. 안내 문장.
- `backend/app/main.py`, `config.py`: API 4개, 열쇠 설정.
- `backend/evals/tukddak_stub.py`: `payment-confirm`, `payments`.
- `frontend/src/Charge.tsx` (새로), `Chat.tsx`, `App.tsx`, `App.css`, `package.json`(`@tosspayments/tosspayments-sdk`).
- `ops/deploy-gcloud.sh`, `.env.example`: 열쇠.
- 테스트: `tests/test_credits.py`, 뚝딱 저장소와 팩 값이 같은지(`test_tukddak_contract.py`).

## 만드는 사람에게 맡기는 것

카드와 시트의 세부 모양(목업을 따른다), 오류 문장, 테스트 구성.
