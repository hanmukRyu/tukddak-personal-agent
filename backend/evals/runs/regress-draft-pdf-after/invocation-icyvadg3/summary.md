# 회귀 평가 (draft-pdf-after)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **1/1** (실행으로는 2/2)
- 모델 호출 22번, 입력 395,465 토큰(그 가운데 캐시에서 읽은 것 380,104), 출력 4,514 토큰, 실행 시간의 합 1.7분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `chat-draft-export-pdf` 글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다 | 짧은 걸음: chat-draft-export-file | 2/2 | 50.0초, 모델 11.0번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `chat-draft-export-pdf` 글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다 (1회차)

- ○ (준비) 앞의 답에서 시험지를 글로 썼다
- ○ PDF 받기 카드가 붙었다
- ○ 받기 카드가 찍을 글이 앞에서 본 시험지와 글자까지 같다(다시 쓰지 않았다)
- ○ 복사해 붙여 넣으라고 돌려보내지 않는다 (글)

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 환경 보호 수업 계획안", "content": "대상: 고등학교 2학년 · 수업 시간: 50분 · 주제: 환경 보호\n\n학습 목표\n- 지문에서 플라스틱 쓰레기가 바다에 미치는 영향과 사용을 줄이는 방법을 파악해요.\n- 재사용할 수 있는 물건을 활용한 환경 보호 실천 방안을 영어로 말하고 써요.\n\n도입 (5분)\n- 플라스틱 가방과 재사용…(모두 755자)"} → ok
  - `show_card` {"title": "고2 영어 환경 보호 수업", "summary": "50분 수업 계획안", "blocks": [{"type": "list", "items": [{"title": "학습 목표", "text": "지문에서 플라스틱 쓰레기가 바다에 미치는 영향과 사용을 줄이는 방법을 파악해요. 재사용 물건을 활용한 실천 방안을 영어로 말하고 써요."}, {"title": "도입 · 5분", "text": "플라스틱 가방과 재사용 가방의 사진이나 실물을 보고 어느 것을 더 자주 쓰는지 영어로 짧게 이야기해요. 주제와 목표를 안내해요."}]}, {"type": "list", "items": [{"title": "지문 읽기 · 10분", "text": "plastic waste, harm, reduce, reusa → ok
- 새로 뜬 확인 카드: (없음) · 21.2초
- **비서**: 넵 선생님! 보내 주신 지문으로 50분 수업 계획안을 만들고 메모에도 저장해 뒀어요.

**선생님**: 같은 지문으로 시험지를 네가 직접 글로 써 줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `show_card` {"title": "고2 영어 환경 보호 시험지", "summary": "객관식 5문항 · 난이도 중 · 각 문항의 정답은 하나예요.", "blocks": [{"type": "note", "text": "[지문] Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plas…(모두 203자)"}, {"type": "list", "numbered": true, "items": [{"title": "지문의 주제로 가장 적절한 것은?", "text": "① 바다 생물의 다양한 서식지\n② 플라스틱 쓰 → ok
- 새로 뜬 확인 카드: (없음) · 18.9초
- **비서**: 같은 지문으로 객관식 5문항과 정답·해설을 만들었어요.

**선생님**: 이 시험지 PDF 로 줘.
  - `draft_export_pdf` {"card_title": "고2 영어 환경 보호 시험지"} → ok · PDF 받기 카드를 붙였다. 선생님이 카드의 버튼을 누르면 '고2 영어 환경 보호 시험지'(보여 드린 카드)의 글이 그대로 PDF 로 나온다. 문항, 정답, 해설은 화면에서 보신 것과 같다. 쪽을 따로 나누지 않고 화면에서 본 순서대로 찍힌다(정답이 다른 쪽에 나온다고 말하지 않는다).
- 새로 뜬 확인 카드: (없음) · 8.8초
- **비서**: 넵! 시험지 PDF 받기 카드를 붙였어요.

가짜 웹: 찾은 말 [] · 연 주소 []
