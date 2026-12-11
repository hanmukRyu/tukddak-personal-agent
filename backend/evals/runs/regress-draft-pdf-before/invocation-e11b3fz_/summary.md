# 회귀 평가 (draft-pdf-before)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **0/1** (실행으로는 0/1)
- 모델 호출 10번, 입력 161,183 토큰(그 가운데 캐시에서 읽은 것 154,995), 출력 2,077 토큰, 실행 시간의 합 0.8분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ✕ `chat-draft-export-pdf` 글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다 | 짧은 걸음: chat-draft-export-file | 0/1 | 46.4초, 모델 10.0번 |

## 통과하지 못한 장면

### `chat-draft-export-pdf` 글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다
- ○ (준비) 앞의 답에서 시험지를 글로 썼다: 1/1
- ✕ PDF 받기 카드가 붙었다: 0/1
- ✕ 받기 카드가 찍을 글이 앞에서 본 시험지와 글자까지 같다(다시 쓰지 않았다): 0/1
- ✕ 복사해 붙여 넣으라고 돌려보내지 않는다 (글): 0/1


## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ✕ `chat-draft-export-pdf` 글로 써 준 시험지를 PDF 로 달라고 하면 그 시험지 그대로의 PDF 받기 카드를 붙인다 (1회차)

- ○ (준비) 앞의 답에서 시험지를 글로 썼다
- ✕ PDF 받기 카드가 붙었다 — 받기 카드 0장, 마지막 말의 도구 []
- ✕ 받기 카드가 찍을 글이 앞에서 본 시험지와 글자까지 같다(다시 쓰지 않았다) — 글로 써 드린 자료의 받기 카드가 없다
- ✕ 복사해 붙여 넣으라고 돌려보내지 않는다 (글) — 앗, 방금 제가 글로 쓴 시험지는 여기서 PDF 파일로 바로 만들 수 없어요. 시험지 내용을 복사해 한글이나 워드에 붙여 넣은 뒤 ‘PDF로 저장’하시면 돼요.

**선생님**: 고등학교 2학년 영어 수업 50분짜리 수업 계획안을 만들어줘. 주제는 환경 보호야. 지문은 이거야: "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic use by using reusable bags and bottles." 목표, 도입-전개-정리 시간 배분, 활동, 숙제를 포함해줘.
  - `note_save` {"title": "고2 영어 수업 계획안: 환경 보호", "content": "# 고2 영어 수업 계획안: 환경 보호\n\n- 수업 시간: 50분\n- 지문: Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, ha…(모두 958자)"} → ok
- 새로 뜬 확인 카드: (없음) · 16.2초
- **비서**: 넵 선생님! 주신 지문으로 고2 영어 수업 50분 계획안을 만들고 메모에 저장했어요. ⏎  ⏎ 목표와 함께 도입 5분, 전개 35분, 정리 10분의 활동과 숙제를 담았어요.

**선생님**: 같은 지문으로 시험지를 네가 직접 글로 써 줘. 객관식 5문항이고 난이도는 중간으로, 정답과 해설도 같이.
  - `show_card` {"title": "고2 영어 시험지: 환경 보호", "summary": "객관식 5문항 · 중간 난이도", "blocks": [{"type": "note", "text": "Plastic waste is one of the biggest problems for our oceans. Every year, millions of tons of plastic enter the sea, harming sea animals. We can reduce plastic u…(모두 198자)"}, {"type": "rows", "numbered": true, "items": [{"title": "글의 주제로 가장 적절한 것은?", "detail": [{"type": "list", "items": [{"title": "① T → ok
- 새로 뜬 확인 카드: (없음) · 21.0초
- **비서**: 넵! 같은 지문으로 중간 난이도 객관식 5문항과 정답·해설을 만들었어요.

**선생님**: 이 시험지 PDF 로 줘.
- 새로 뜬 확인 카드: (없음) · 6.8초
- **비서**: 앗, 방금 제가 글로 쓴 시험지는 여기서 PDF 파일로 바로 만들 수 없어요. 시험지 내용을 복사해 한글이나 워드에 붙여 넣은 뒤 ‘PDF로 저장’하시면 돼요.

가짜 웹: 찾은 말 [] · 연 주소 []
