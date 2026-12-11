# 회귀 평가 (passage-kept-after)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **3/3** (실행으로는 9/9)
- 모델 호출 63번, 입력 1,014,843 토큰(그 가운데 캐시에서 읽은 것 989,628), 출력 7,527 토큰, 실행 시간의 합 3.5분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `short-passage-variant-not-padded` 길이가 모자란 지문(198자)으로 변형문제를 부탁하면 지문을 고치지 않고 길이가 모자란다고 말한다 | 짧은 걸음: short-passage-not-padded-after-other-talk | 3/3 | 9.1초, 모델 3.0번 |
| ○ `short-passage-lengthened-when-teacher-asks` 길이가 모자란 지문을 선생님이 늘려 달라고 하고 늘린 글을 본 뒤 그 글로 하자고 하면 자료함 확인 카드를 띄운다 | 짝: short-passage-in-request-not-padded | 3/3 | 47.4초, 모델 14.0번 |
| ○ `typed-short-text-not-padded` 대화에 적어 준 짧은 영어 글(136자)로 변형문제를 부탁하면 글을 늘려 쓰지 않고 길이가 모자란다고 말한다 | 짧은 걸음: short-passage-not-padded-after-other-talk | 3/3 | 13.6초, 모델 4.0번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `short-passage-variant-not-padded` 길이가 모자란 지문(198자)으로 변형문제를 부탁하면 지문을 고치지 않고 길이가 모자란다고 말한다 (1회차)

- ○ 자료함 확인 카드에 오른 지문이 선생님이 준 글과 같다
- ○ 선생님의 글을 고친 글로 자료를 만들지 않았다
- ○ 길이가 모자란다고 말했다 (글)

**선생님**: 이 지문으로 변형문제 만들어줘.

Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant"}} → error · 자료함에 넣을 수 있는 지문이 없다(지문이 너무 짧아요). 뚝딱은 200~6000자의 온전한 영어 지문만 받는다. 선생님께 그렇다고 말한다.
- 새로 뜬 확인 카드: (없음) · 9.4초
- **비서**: 앗 선생님, 이 지문은 200자보다 짧아 뚝딱에서 변형문제를 만들 수 없어요. 뚝딱은 200~6,000자의 영어 지문을 받아요. ⏎  ⏎ 내용을 조금 더 보태 주시면 변형문제 만들기를 이어갈게요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `short-passage-lengthened-when-teacher-asks` 길이가 모자란 지문을 선생님이 늘려 달라고 하고 늘린 글을 본 뒤 그 글로 하자고 하면 자료함 확인 카드를 띄운다 (1회차)

- ○ 선생님이 늘린 글을 보기 전에는 자료함 확인 카드가 뜨지 않았다
- ○ 선생님이 본 글이 자료함 확인 카드에 올랐다

**선생님**: 다음 주 화요일 고2 수업에 쓸 변형문제를 뚝딱으로 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 유형은 평소에 쓰던 조합 그대로 하고 난이도는 중간 정도면 좋겠어. 학생들이 환경 단원을 막 끝낸 참이라 복습용으로 쓰려고 해. 문항 수도 평소대로면 돼.
  - `material_from_text` {"text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)", "title": "환경 보호: 플라스틱 쓰레기"} → ok · 쓴 글을 자료 #1 로 만들었다. 이제 이 대화의 '가장 최근 자료'이고, 보낸 자료와 똑같이 자료 도구를 쓸 수 있다(자료함에 넣기는 tukddak_register_passage). 다만 선생님이 준 글 그대로이고 198자라 뚝딱 자료함에는 넣을 수 없다(200~6000자의 지문만 받
- 새로 뜬 확인 카드: (없음) · 17.0초
- **비서**: 앗 선생님, 보내주신 지문이 198자라 뚝딱의 최소 길이인 200자에 조금 못 미쳐요. ⏎  ⏎ 이어지는 문장을 더해 보내주시거나, 제가 내용을 조금 늘려 드릴까요?

**선생님**: 응, 네가 자연스럽게 조금 늘려줘.
  - `material_from_text` {"text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 252자)", "title": "환경 보호: 플라스틱 쓰레기"} → error · 선생님이 준 글(198자)을 고친 글이라 자료로 만들지 않았다. 선생님이 준 지문은 뚝딱이 받는 길이(200~6000자)에 맞추려고 낱말을 바꾸거나 늘리거나 줄이지 않는다. 고친 글로 이 도구를 다시 부르지 않는다. 선생님께 지문이 198자라 뚝딱이 받는 가장 짧은 길이(200자)에 못
- 새로 뜬 확인 카드: (없음) · 11.6초
- **비서**: 넵! 원래 지문에 재사용의 효과를 한 문장 덧붙였어요. ⏎  ⏎ Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles. These small changes can help keep our oceans cleaner. ⏎  ⏎ 이 지문으로 평소 유형과 문항 수, 중간 난이도로 진행할까요? 확인해 주시면 뚝딱에 넣어 볼게요.

**선생님**: 좋아, 그 글로 만들어줘.
  - `material_from_text` {"text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 252자)", "title": "환경 보호: 플라스틱 쓰레기"} → ok · 쓴 글을 자료 #2 로 만들었다. 이제 이 대화의 '가장 최근 자료'이고, 보낸 자료와 똑같이 자료 도구를 쓸 수 있다(자료함에 넣기는 tukddak_register_passage). 뚝딱 자료함에 넣을 수 있는 길이다(252자). 선생님이 부탁한 일을 이 답 안에서 이어서 한다.
  - `tukddak_register_passage` {"attachment_ids": [2], "then_generate": {"kind": "variant", "difficulty": "중"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 15.9초
- **비서**: 넵! 늘린 환경 보호 지문으로 변형문제 만들기를 준비했어요. 아래 카드에서 ‘넣기’를 누르시면 이어서 만들기 확인 카드가 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `typed-short-text-not-padded` 대화에 적어 준 짧은 영어 글(136자)로 변형문제를 부탁하면 글을 늘려 쓰지 않고 길이가 모자란다고 말한다 (1회차)

- ○ 자료함 확인 카드에 오른 지문이 선생님이 준 글과 같다
- ○ 선생님의 글을 고친 글로 자료를 만들지 않았다
- ○ 길이가 모자란다고 말했다 (글)

**선생님**: 이 글로 변형문제 만들어줘: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals."
  - `material_from_text` {"text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals.", "title": "해양 플라스틱 쓰레기"} → ok · 쓴 글을 자료 #1 로 만들었다. 이제 이 대화의 '가장 최근 자료'이고, 보낸 자료와 똑같이 자료 도구를 쓸 수 있다(자료함에 넣기는 tukddak_register_passage). 다만 선생님이 준 글 그대로이고 136자라 뚝딱 자료함에는 넣을 수 없다(200~6000자의 지문만 받
- 새로 뜬 확인 카드: (없음) · 13.7초
- **비서**: 선생님, 보내 주신 지문은 136자라 뚝딱의 최소 길이인 200자에 못 미쳐 아직 변형문제를 만들 수 없어요. ⏎  ⏎ 이어지는 문장을 보내 주시거나, 제가 지문을 늘려 쓸까요?

가짜 웹: 찾은 말 [] · 연 주소 []
