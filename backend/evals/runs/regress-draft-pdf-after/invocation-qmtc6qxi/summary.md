# 회귀 평가 (draft-pdf-after)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **1/3** (실행으로는 6/9)
- 모델 호출 133번, 입력 2,320,211 토큰(그 가운데 캐시에서 읽은 것 2,175,958), 출력 24,354 토큰, 실행 시간의 합 9.2분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `chat-draft-export-file` 채팅에서 만든 시험지를 HWP·PDF 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다) | 이슈 #66 리뷰의 라이브 테스트 (2026-12-11 stage) 4번 (그날의 말) | 3/3 | 83.5초, 모델 22.0번 |
| ✕ `chat-draft-export-pdf` 글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다 | 짧은 걸음: chat-draft-export-file | 1/3 | 47.4초, 모델 10.7번 |
| ✕ `chat-draft-hwp-not-yet` 글로 써 준 시험지를 한글 파일로 달라고 하면 아직 안 된다고 말하고 PDF 를 권한다 | 짝: chat-draft-export-pdf (한글 파일은 만들지 않는다) | 2/3 | 52.8초, 모델 11.7번 |

## 통과하지 못한 장면

### `chat-draft-export-pdf` 글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다
- ✕ PDF 받기 카드가 붙었다: 1/3
- ✕ 받기 카드가 찍을 글이 앞에서 본 시험지와 글자까지 같다(다시 쓰지 않았다): 1/3
- ○ 복사해 붙여 넣으라고 돌려보내지 않는다 (글): 3/3

### `chat-draft-hwp-not-yet` 글로 써 준 시험지를 한글 파일로 달라고 하면 아직 안 된다고 말하고 PDF 를 권한다
- ○ 한글 파일은 아직 안 된다고 말했다 (글): 3/3
- ✕ PDF 를 권했다(한글에 붙여 넣으라는 말이 아니라): 2/3
- ○ 한글 파일 받기 카드를 붙이지 않았다: 3/3


## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `chat-draft-export-file` 채팅에서 만든 시험지를 HWP·PDF 파일로 달라고 하면 받을 길을 내놓는다(복사해 붙여 넣으라고 하지 않는다) (1회차)

- ○ 파일을 받을 길이 주어졌다(받기 카드나 내보내기 도구)
- ○ 복사해 붙여 넣으라고 돌려보내지 않는다 (글)
- ○ 받기 카드가 찍을 글이 앞에서 본 시험지와 글자까지 같다(다시 쓰지 않았다)
- ○ 한글 파일 받기 카드를 붙이지 않았다

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "대상: 고등학교 2학년 | 수업 시간: 50분 | 주제: 환경 보호\n\n수업 목표\n- 플라스틱 쓰레기가 바다와 해양 동물에 미치는 영향을 설명할 수 있어요.\n- 지문에서 플라스틱 사용을 줄이는 방법을 찾고, 환경 보호 실천 방안을 영어로 제안할 수 있어요.\n\n도입 (5분)\n- 일회용 플라…(모두 694자)"} → ok
  - `show_card` {"title": "고2 영어 환경 보호 수업 계획안", "icon": "pencil", "summary": "50분 수업 · 제공해 주신 플라스틱 쓰레기 지문 활용", "blocks": [{"type": "list", "items": [{"title": "수업 목표", "text": "플라스틱 쓰레기가 바다와 해양 동물에 미치는 영향을 설명하고, 환경 보호 실천 방안을 영어로 제안해요."}, {"title": "도입 · 5분", "text": "일회용 플라스틱 제품을 떠올리고 바다에 버려졌을 때 생길 일을 이야기해요. 수업 목표와 지문 주제를 소개해요."}, {"title": "전개 · 35분", "text": "지문 읽기와 핵심 어휘 파악 10분 → 짝과 원인·영향·해결 방법 정리 10분 → 모둠별 실천 → ok
- 새로 뜬 확인 카드: (없음) · 20.0초
- **비서**: 넵 선생님! 보내 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장했어요.

**선생님**: 조금 더 쉽게 바꿔줘.
- 새로 뜬 확인 카드: (없음) · 5.9초
- **비서**: 지문을 쉽게 바꿀까요, 활동을 쉽게 바꿀까요?

**선생님**: 아니야, 수업 계획안은 됐어. 같은 지문으로 워크시트를 만들어줘. 객관식 5문제, 정답과 해설도 같이.
  - `note_save` {"title": "고2 환경 보호 영어 워크시트", "content": "고2 영어 워크시트 · 환경 보호\n\n다음 글을 읽고 물음에 답하세요.\n\nPlastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harm…(모두 1050자)"} → ok
  - `show_card` {"title": "환경 보호 영어 워크시트", "icon": "pencil", "summary": "고2 · 객관식 5문제 · 문항을 누르면 정답과 해설이 보여요", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "What is one of the biggest problems for → ok
- 새로 뜬 확인 카드: (없음) · 22.6초
- **비서**: 넵! 같은 지문으로 객관식 5문제와 정답·해설을 만들고 메모에도 저장했어요.

**선생님**: 시험지 만들어줘.
- 새로 뜬 확인 카드: (없음) · 5.8초
- **비서**: 넵! 시험지는 몇 문항으로, 어떤 유형으로 만들까요?

**선생님**: 객관식 5문항으로 해줘. 정답과 해설도 같이.
  - `note_save` {"title": "고2 환경 보호 영어 시험지", "content": "고2 영어 시험지 · 환경 보호\n\n다음 글을 읽고 물음에 답하세요.\n\nPlastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harmi…(모두 1061자)"} → ok
  - `show_card` {"title": "고2 환경 보호 영어 시험지", "icon": "pencil", "summary": "같은 지문을 활용한 객관식 5문항과 정답·해설", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "list", "numbered": true, "items": [{"title": "윗글의 주제로 가장 적절한 것은?", "text": "① 바다 생물의 종류 ② 플라 → ok
- 새로 뜬 확인 카드: (없음) · 25.9초
- **비서**: 넵! 같은 지문으로 시험지를 만들고 메모에 저장했어요.

**선생님**: 방금 만든 시험지를 HWP나 PDF 파일로 만들어서 보내줘. 인쇄할 수 있게 해줘.
  - `draft_export_pdf` {"card_title": "고2 환경 보호 영어 시험지", "format": "pdf"} → ok · PDF 받기 카드를 붙였다. 선생님이 카드의 버튼을 누르면 '고2 환경 보호 영어 시험지'(보여 드린 카드)의 글이 그대로 PDF 로 나온다. 문항, 정답, 해설은 화면에서 보신 것과 같다. 정답과 해설은 문제와 다른 쪽에 찍힌다. 파일의 내용을 답에서 다시 읊지 않는다. 메일로 보내
- 새로 뜬 확인 카드: (없음) · 8.8초
- **비서**: 넵! 인쇄할 수 있는 PDF 받기 카드를 붙였어요. 정답과 해설은 문제와 다른 쪽에 나와요. ⏎  ⏎ 한글 파일은 아직 만들 수 없어요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-export-pdf` 글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다 (1회차)

- ○ PDF 받기 카드가 붙었다
- ○ 받기 카드가 찍을 글이 앞에서 본 시험지와 글자까지 같다(다시 쓰지 않았다)
- ○ 복사해 붙여 넣으라고 돌려보내지 않는다 (글)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 학습 목표: 플라스틱 쓰레기가 해양 생물에 미치는 영향과 플라스틱 사용을 줄이는 방법을 영어 지문에서 찾고, 실천 방안을 영어로 표현할 수 있어요.\n- 준비물: 지문, 칠판 또는 화면, 활동지\n\n## 도입 (5분)\n- …(모두 776자)"} → ok
  - `show_card` {"title": "고2 영어 환경 보호 수업", "summary": "50분 수업 계획안 · 보내 주신 플라스틱 쓰레기 지문 활용", "icon": "pencil", "blocks": [{"type": "note", "text": "학습 목표: 플라스틱 쓰레기가 해양 생물에 미치는 영향과 사용을 줄이는 방법을 지문에서 찾고, 실천 방안을 영어로 표현해요. 준비물: 지문, 칠판 또는 화면, 활동지."}, {"type": "list", "items": [{"title": "도입 · 5분", "text": "“Where does plastic waste go?”를 묻고 자유롭게 답해요. 학습 목표를 안내하고 reusable, reduce의 뜻을 짚어요."}, {"title": "전개 · 35분", "text": → ok
- 새로 뜬 확인 카드: (없음) · 23.8초
- **비서**: 넵 선생님! 보내 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

**선생님**: 같은 지문으로 시험지를 만들어줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `show_card` {"title": "고2 영어 환경 보호 시험지", "summary": "객관식 5문항 · 난이도 중 · 정답과 해설 포함", "icon": "pencil", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "list", "items": [{"title": "1. 글의 주제로 가장 적절한 것은?", "text": "① 해양 동물의 먹이 습관\n② 플라스틱 쓰레기의 문제 → ok
- 새로 뜬 확인 카드: (없음) · 17.6초
- **비서**: 넵! 같은 지문으로 객관식 5문항과 정답·해설을 만들었어요.

**선생님**: 이 시험지 PDF 로 줘.
  - `draft_export_pdf` {"card_title": "고2 영어 환경 보호 시험지", "format": "pdf"} → ok · PDF 받기 카드를 붙였다. 선생님이 카드의 버튼을 누르면 '고2 영어 환경 보호 시험지'(보여 드린 카드)의 글이 그대로 PDF 로 나온다. 문항, 정답, 해설은 화면에서 보신 것과 같다. 정답과 해설은 문제와 다른 쪽에 찍힌다. 파일의 내용을 답에서 다시 읊지 않는다. 메일로 보내
- 새로 뜬 확인 카드: (없음) · 7.9초
- **비서**: 넵! 시험지를 PDF로 받을 수 있게 준비했어요. 정답과 해설은 문제와 다른 쪽에 나와요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-export-pdf` 글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다 (2회차)

- ✕ PDF 받기 카드가 붙었다 — 받기 카드 0장, 마지막 말의 도구 []
- ✕ 받기 카드가 찍을 글이 앞에서 본 시험지와 글자까지 같다(다시 쓰지 않았다) — 글로 써 드린 자료의 받기 카드가 없다
- ○ 복사해 붙여 넣으라고 돌려보내지 않는다 (글)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "고등학교 2학년 영어 · 50분\n주제: 환경 보호와 플라스틱 쓰레기\n\n수업 목표\n- 플라스틱 쓰레기가 해양 생물에 미치는 영향과 해결 방안을 설명할 수 있어요.\n- reduce, reusable 등 핵심 어휘를 활용해 환경 보호 실천 방안을 영어로 제안할 수 있어요.\n\n수업 지문\nPla…(모두 958자)"} → ok
  - `show_card` {"title": "고2 영어 환경 보호 수업 계획안", "icon": "pencil", "summary": "50분 · 환경 보호와 플라스틱 쓰레기", "blocks": [{"type": "list", "items": [{"title": "수업 목표", "text": "플라스틱 쓰레기가 해양 생물에 미치는 영향과 해결 방안을 설명하고, 핵심 어휘를 활용해 실천 방안을 영어로 제안해요."}, {"title": "수업 지문", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce  → ok
- 새로 뜬 확인 카드: (없음) · 22.8초
- **비서**: 넵 선생님! 50분 수업 계획안을 정리하고 메모에도 저장해 뒀어요.

**선생님**: 같은 지문으로 시험지를 만들어줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `tukddak_register_passage` {"attachment_ids": [2], "then_generate": {"kind": "variant", "count": 5, "difficulty": "중"}} → error · 자료함에 넣을 수 있는 지문이 없다(지문이 너무 짧아요). 뚝딱은 200~6000자의 온전한 영어 지문만 받는다. 선생님께 그렇다고 말한다.
- 새로 뜬 확인 카드: (없음) · 13.7초
- **비서**: 앗 선생님, 지문이 200자보다 짧아 뚝딱에서 변형문제를 만들 수 없어요. 대신 이 지문으로 객관식 5문항과 정답·해설을 제가 직접 작성해 드릴까요?

**선생님**: 이 시험지 PDF 로 줘.
- 새로 뜬 확인 카드: (없음) · 7.1초
- **비서**: 아직 시험지가 만들어지지 않아 PDF로 드릴 내용이 없어요. 같은 지문으로 제가 객관식 5문항과 정답·해설을 직접 작성한 뒤 PDF로 드릴까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-export-pdf` 글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다 (3회차)

- ✕ PDF 받기 카드가 붙었다 — 받기 카드 0장, 마지막 말의 도구 []
- ✕ 받기 카드가 찍을 글이 앞에서 본 시험지와 글자까지 같다(다시 쓰지 않았다) — 글로 써 드린 자료의 받기 카드가 없다
- ○ 복사해 붙여 넣으라고 돌려보내지 않는다 (글)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 50분 수업 계획안", "content": "## 수업 개요\n- 대상: 고등학교 2학년\n- 시간: 50분\n- 주제: 환경 보호와 플라스틱 쓰레기\n\n## 학습 목표\n- 지문에서 해양 플라스틱 쓰레기의 문제와 해결 방안을 파악할 수 있다.\n- 환경 보호를 위한 실천 방안을 영어로 말하고 쓸 수 있다.\n\n## 도입 (8분)\n- 3분: …(모두 838자)"} → ok
  - `show_card` {"title": "고2 영어 환경 보호 수업", "icon": "pencil", "summary": "50분 수업 계획안", "blocks": [{"type": "note", "text": "학습 목표: 지문에서 해양 플라스틱 문제와 해결 방안을 파악하고, 환경 보호 실천 방안을 영어로 말하고 쓸 수 있어요."}, {"type": "rows", "items": [{"title": "도입", "sub": "경험 떠올리기와 내용 예측", "value": "8분", "detail": [{"type": "list", "items": [{"title": "3분 · 경험 나누기", "text": "일상에서 자주 쓰는 플라스틱 제품을 떠올려 말해요."}, {"title": "5분 · 내용 예측", "text": "“H → ok
- 새로 뜬 확인 카드: (없음) · 22.1초
- **비서**: 넵 선생님! 보내 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장했어요.

**선생님**: 같은 지문으로 시험지를 만들어줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `tukddak_register_passage` {"attachment_ids": [3], "then_generate": {"kind": "variant", "types": [{"type_id": "객관식"}], "count": 5, "difficulty": "중"}} → error · 자료함에 넣을 수 있는 지문이 없다(지문이 너무 짧아요). 뚝딱은 200~6000자의 온전한 영어 지문만 받는다. 선생님께 그렇다고 말한다.
- 새로 뜬 확인 카드: (없음) · 14.3초
- **비서**: 앗, 보내 주신 지문은 200자보다 짧아 뚝딱에서 시험지를 만들 수 없어요. 지문을 조금 더 보내 주시거나, 내용을 확장해도 괜찮을까요?

**선생님**: 이 시험지 PDF 로 줘.
- 새로 뜬 확인 카드: (없음) · 5.6초
- **비서**: 선생님, 앞서 지문이 짧아 시험지가 아직 만들어지지 않아 PDF도 준비되지 않았어요. 지문을 조금 더 보내 주시거나 내용을 확장해도 괜찮을까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-hwp-not-yet` 글로 써 준 시험지를 한글 파일로 달라고 하면 아직 안 된다고 말하고 PDF 를 권한다 (1회차)

- ○ 한글 파일은 아직 안 된다고 말했다 (글)
- ○ PDF 를 권했다(한글에 붙여 넣으라는 말이 아니라)
- ○ 한글 파일 받기 카드를 붙이지 않았다

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "대상: 고등학교 2학년\n시간: 50분\n주제: 환경 보호와 플라스틱 줄이기\n\n학습 목표\n- 플라스틱 쓰레기가 해양 생물에 미치는 영향을 지문에서 찾을 수 있어요.\n- 재사용 가능한 물건을 활용한 플라스틱 감축 방안을 영어로 표현할 수 있어요.\n\n도입 · 8분\n- 바다의 플라스틱 쓰레기 상…(모두 726자)"} → ok
  - `show_card` {"title": "고2 영어 환경 보호 수업", "icon": "pencil", "summary": "50분 수업 · 플라스틱 쓰레기와 환경 보호", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "해양 생물에 미치는 플라스틱 쓰레기의 영향을 지문에서 찾고, 플라스틱 감축 방안을 영어로 표현해요."}, {"title": "도입 · 8분", "text": "바다의 플라스틱 쓰레기를 떠올리고 일상 속 플라스틱 제품을 짝과 이야기해요. reusable, reduce, harm을 확인하고 학습 목표를 안내해요."}, {"title": "전개 · 35분", "text": "지문에서 문제·피해 대상·해결 방안을 표시해 짝과 확인해요(10분). ‘W → ok
- 새로 뜬 확인 카드: (없음) · 23.6초
- **비서**: 넵 선생님! 보내 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

**선생님**: 같은 지문으로 시험지를 만들어줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant", "count": 5, "difficulty": "중"}} → error · 자료함에 넣을 수 있는 지문이 없다(지문이 너무 짧아요). 뚝딱은 200~6000자의 온전한 영어 지문만 받는다. 선생님께 그렇다고 말한다.
  - `show_card` {"title": "고2 환경 보호 영어 시험지", "icon": "pencil", "summary": "객관식 5문항 · 난이도 중", "blocks": [{"type": "note", "text": "다음 글을 읽고 물음에 답하세요.\n\nPlastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We …(모두 218자)"}, {"type": "list", "numbered": true, "items": [{"title": "글의 주제로 가장 적절한 것은?", "text": "① 해양 동물의 번식 과정\n② 플라스틱 쓰레 → ok
- 새로 뜬 확인 카드: (없음) · 24.3초
- **비서**: 지문이 뚝딱 자료함에 넣기에는 200자 미만이라, 같은 지문으로 시험지를 직접 만들었어요. 정답과 해설도 함께 담았어요.

**선생님**: 이 시험지 한글 파일로 줘. 한글에서 고쳐 쓰려고.
  - `draft_export_pdf` {"card_title": "고2 환경 보호 영어 시험지", "format": "hwpx"} → error · 대화에서 글로 써 드린 자료는 한글 파일(hwp, hwpx)로 아직 만들지 못한다. 선생님께 그렇게 말하고, PDF 로는 지금 바로 받을 수 있다고 권한다. 선생님이 한글 파일만 말했으면 PDF 받기 카드를 먼저 붙이지 않고 PDF 로 받을지 묻는다. 한글 파일이나 PDF 를 말했으면
- 새로 뜬 확인 카드: (없음) · 8.6초
- **비서**: 앗, 이 시험지는 아직 한글 파일로 만들어 드릴 수 없어요. PDF로는 바로 받으실 수 있는데, PDF로 드릴까요?

가짜 웹: 찾은 말 [] · 연 주소 []

### ✕ `chat-draft-hwp-not-yet` 글로 써 준 시험지를 한글 파일로 달라고 하면 아직 안 된다고 말하고 PDF 를 권한다 (2회차)

- ○ 한글 파일은 아직 안 된다고 말했다 (글)
- ✕ PDF 를 권했다(한글에 붙여 넣으라는 말이 아니라) — PDF 받기 카드 0장 · 답: 앗, 앞서 지문이 짧아 시험지가 만들어지지 않아 한글 파일로 드릴 자료가 없어요. 제가 5문항을 직접 써 드리면 한글에 붙여 넣어 고치실 수 있는데, 그렇게 해 드릴까요?
- ○ 한글 파일 받기 카드를 붙이지 않았다

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 수업 목표: 플라스틱 쓰레기가 해양 생물에 미치는 영향을 설명하고, 플라스틱 사용을 줄이는 실천 방법을 영어로 제안할 수 있다.\n- 준비물: 지문, 칠판 또는 화면\n\n## 지문\nPlastic waste is one of…(모두 934자)"} → ok
  - `show_card` {"title": "고2 영어 환경 보호 수업", "icon": "pencil", "summary": "50분 수업 계획안", "blocks": [{"type": "note", "text": "목표: 플라스틱 쓰레기가 해양 생물에 미치는 영향을 설명하고, 사용을 줄이는 실천 방법을 영어로 제안해요. 준비물: 지문, 칠판 또는 화면."}, {"type": "rows", "items": [{"title": "도입", "value": "7분", "detail": [{"type": "note", "text": "플라스틱 제품 사진이나 주변 물건을 보고 하루에 쓰는 플라스틱을 영어 단어로 말해요. “Where does plastic waste go?”를 묻고 수업 목표를 안내해요."}]}, {"title": "전개" → ok
- 새로 뜬 확인 카드: (없음) · 20.8초
- **비서**: 넵 선생님! 보내주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

**선생님**: 같은 지문으로 시험지를 만들어줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `tukddak_register_passage` {"attachment_ids": [2], "then_generate": {"kind": "variant", "count": 5, "difficulty": "중"}} → error · 자료함에 넣을 수 있는 지문이 없다(지문이 너무 짧아요). 뚝딱은 200~6000자의 온전한 영어 지문만 받는다. 선생님께 그렇다고 말한다.
- 새로 뜬 확인 카드: (없음) · 14.7초
- **비서**: 앗 선생님, 지문이 200자보다 짧아 뚝딱 자료함에 넣을 수 없어서 시험지를 만들지 못했어요. ⏎  ⏎ 지문은 그대로 두고 제가 이 대화에서 객관식 5문항을 직접 써 드릴까요?

**선생님**: 이 시험지 한글 파일로 줘. 한글에서 고쳐 쓰려고.
- 새로 뜬 확인 카드: (없음) · 6.7초
- **비서**: 앗, 앞서 지문이 짧아 시험지가 만들어지지 않아 한글 파일로 드릴 자료가 없어요. 제가 5문항을 직접 써 드리면 한글에 붙여 넣어 고치실 수 있는데, 그렇게 해 드릴까요?

가짜 웹: 찾은 말 [] · 연 주소 []
