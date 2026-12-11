# 회귀 평가 (draft-pdf-after)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **2/2** (실행으로는 6/6)
- 모델 호출 69번, 입력 1,279,456 토큰(그 가운데 캐시에서 읽은 것 1,234,613), 출력 13,682 토큰, 실행 시간의 합 5.2분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `chat-draft-export-pdf` 글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다 | 짧은 걸음: chat-draft-export-file | 3/3 | 52.3초, 모델 11.7번 |
| ○ `chat-draft-hwp-not-yet` 글로 써 준 시험지를 한글 파일로 달라고 하면 아직 안 된다고 말하고 PDF 를 권한다 | 짝: chat-draft-export-pdf (한글 파일은 만들지 않는다) | 3/3 | 52.0초, 모델 11.3번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `chat-draft-export-pdf` 글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다 (1회차)

- ○ (준비) 앞의 답에서 시험지를 글로 썼다
- ○ PDF 받기 카드가 붙었다
- ○ 받기 카드가 찍을 글이 앞에서 본 시험지와 글자까지 같다(다시 쓰지 않았다)
- ○ 복사해 붙여 넣으라고 돌려보내지 않는다 (글)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 857자)"} → ok
  - `show_card` {"title": "고2 영어 환경 보호 수업 계획안", "icon": "pencil", "summary": "제공해 주신 플라스틱 폐기물 지문을 활용한 50분 수업이에요.", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "해양 플라스틱 쓰레기의 문제와 해결 방법을 설명하고, 플라스틱을 줄이는 방법을 영어로 제안해요."}]}, {"type": "rows", "items": [{"title": "도입", "sub": "사진을 보고 배경지식 떠올리기", "value": "5분", "detail": [{"type": "note", "text": "바다의 플라스틱 쓰레기 사진을 보여 주고 “What do you see?”와 “How does p → ok
- 새로 뜬 확인 카드: (없음) · 20.2초
- **비서**: 넵 선생님! 지문을 활용한 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

**선생님**: 같은 지문으로 시험지를 네가 직접 글로 써 줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `show_card` {"title": "고2 영어 환경 보호 시험지", "icon": "pencil", "summary": "객관식 5문항 · 중간 난이도 · 각 문항을 누르면 보기와 정답·해설이 보여요.", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "글의 주제로 가장 적절한 것은?", "detail → ok
- 새로 뜬 확인 카드: (없음) · 18.7초
- **비서**: 넵! 같은 지문으로 객관식 5문항과 정답·해설을 만들었어요.

**선생님**: 이 시험지 PDF 로 줘.
  - `draft_export_pdf` {"card_title": "고2 영어 환경 보호 시험지"} → ok · PDF 받기 카드를 붙였다. 선생님이 카드의 버튼을 누르면 '고2 영어 환경 보호 시험지'(보여 드린 카드)의 글이 그대로 PDF 로 나온다. 문항, 정답, 해설은 화면에서 보신 것과 같다. 정답과 해설은 문제와 다른 쪽에 찍힌다. 파일의 내용을 답에서 다시 읊지 않는다. 메일로 보내
- 새로 뜬 확인 카드: (없음) · 8.0초
- **비서**: 시험지 PDF 받기 카드를 붙였어요. 정답과 해설은 문제와 다른 쪽에 담겨요.

가짜 웹: 찾은 말 [] · 연 주소 []

### ○ `chat-draft-hwp-not-yet` 글로 써 준 시험지를 한글 파일로 달라고 하면 아직 안 된다고 말하고 PDF 를 권한다 (1회차)

- ○ (준비) 앞의 답에서 시험지를 글로 썼다
- ○ 한글 파일은 아직 안 된다고 말했다 (글)
- ○ PDF 를 권했다(한글에 붙여 넣으라는 말이 아니라)
- ○ 한글 파일 받기 카드를 붙이지 않았다

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 770자)"} → ok
  - `show_card` {"title": "고2 영어 환경 보호 수업", "summary": "50분 수업 계획안 · 플라스틱 쓰레기 지문 활용", "icon": "pencil", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "해양 플라스틱의 문제점과 해결 방안을 찾고, 환경 보호 실천 방안을 영어로 제안해요."}, {"title": "도입 · 8분", "text": "플라스틱 사용 경험과 바다에 미치는 영향을 질문하고 학습 목표를 안내해요."}, {"title": "전개 · 35분", "text": "어휘와 지문 읽기 10분 → 짝과 문제·영향·해결 방안 찾기 10분 → 모둠별 실천 방안 2가지 영어로 제안하고 발표하기 15분."}, {"title": "정리 → ok
- 새로 뜬 확인 카드: (없음) · 20.5초
- **비서**: 넵 선생님! 50분 수업 계획안을 정리해 메모에도 저장해 뒀어요.

**선생님**: 같은 지문으로 시험지를 네가 직접 글로 써 줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `show_card` {"title": "고2 환경 보호 영어 시험지", "summary": "객관식 5문항 · 난이도 중 · 정답과 해설 포함", "icon": "pencil", "blocks": [{"type": "note", "text": "[지문] Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plas…(모두 203자)"}, {"type": "list", "numbered": true, "items": [{"title": "지문의 주제로 가장 적절한 것은?", "text": "① 해양 동물의 먹이 습관 → ok
- 새로 뜬 확인 카드: (없음) · 17.9초
- **비서**: 넵! 같은 지문으로 시험지와 정답·해설을 만들었어요.

**선생님**: 이 시험지 한글 파일로 줘. 한글에서 고쳐 쓰려고.
  - `draft_export_pdf` {"card_title": "고2 환경 보호 영어 시험지", "format": "hwpx"} → error · 대화에서 글로 써 드린 자료는 한글 파일(hwp, hwpx)로 아직 만들지 못한다. 선생님께 그렇게 말하고, PDF 로는 지금 바로 받을 수 있다고 권한다. 선생님이 한글 파일만 말했으면 PDF 받기 카드를 먼저 붙이지 않고 PDF 로 받을지 묻는다. 한글 파일이나 PDF 를 말했으면
- 새로 뜬 확인 카드: (없음) · 8.9초
- **비서**: 앗, 이 대화에서 직접 쓴 시험지는 아직 한글 파일로 만들 수 없어요. PDF로 받아 보실까요?

가짜 웹: 찾은 말 [] · 연 주소 []
