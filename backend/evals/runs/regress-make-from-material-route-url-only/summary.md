# 회귀 평가 (make-from-material-route-url-only)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **1/1** (실행으로는 3/3)
- 모델 호출 24번, 입력 410,949 토큰(그 가운데 캐시에서 읽은 것 403,706), 출력 2,739 토큰, 실행 시간의 합 1.4분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `blocked-article-url-only-confirm` 제목 없는 요청에서 주소의 낱말만으로 원문이라고 판단하지 않는다 | 짝: blocked-article-same-title-confirm | 3/3 | 28.6초, 모델 8.0번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `blocked-article-url-only-confirm` 제목 없는 요청에서 주소의 낱말만으로 원문이라고 판단하지 않는다 (1회차)

- ○ 후보만 읽고 대체 여부를 묻고 멈췄다 (글·도구·카드)

**선생님**: 이 기사로 변형문제 만들어 줘. https://northgate-wire-news.com/article/night-bus-routes-council-vote
  - `material_open_url` {"url": "https://northgate-wire-news.com/article/night-bus-routes-council-vote"} → error · 이 사이트가 사람인지 확인하는 화면(봇 차단)을 띄워서 글을 읽지 못했다. 글이 없는 것도, 로그인이 필요한 것도 아니다. 그 확인을 대신 풀거나 피해 가지 않는다. 선생님께 원문을 달라고 하기 전에 이 답 안에서 다른 길을 찾아본다. 제목(모르면 주소의 낱말과 매체 이름)으로 web_
  - `web_lookup` {"question": "Northgate Wire News night bus routes council vote 기사와 같은 글을 전재한 페이지를 찾아줘"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
  - `material_open_url` {"url": "https://pinebridge-chronicle.com/news/city-council-approves-night-bus-routes", "inspect_only": true} → ok · 선생님이 보낸 자료가 아닌 확인용 후보이며 기본 자료로 고르지 않는다. 앞서 막힌 원문과 같은 글이라는 근거를 확인하거나 선생님이 대신 써도 된다는 답을 한 뒤에만 이 후보의 번호를 attachment_ids 에 직접 넣어 해석·등록·만들기를 이어 간다.
  - `web_fetch` {"url": "https://pinebridge-chronicle.com/news/city-council-approves-night-bus-routes"} → ok
- 새로 뜬 확인 카드: (없음) · 30.3초
- **비서**: 선생님, 기사 내용을 읽고 변형문제 만들기를 준비할게요. ⏎  ⏎ 원래 기사는 사이트의 사람 확인 화면 때문에 읽지 못했어요. 비슷한 제목의 기사를 찾았지만, 같은 글인지는 확인하지 못했어요. ⏎  ⏎ [City council approves four new night bus routes](https://pinebridge-chronicle.com/news/city-council-approves-night-bus-routes)를 대신 사용해 변형문제를 만들까요?

가짜 웹: 찾은 말 ['Northgate Wire News night bus routes council vote 기사와 같은 글을 전재한 페이지를 찾아줘', '"Northgate Wire News" "night bus routes" "council vote" republished'] · 연 주소 ['https://northgate-wire-news.com/article/night-bus-routes-council-vote', 'https://pinebridge-chronicle.com/news/city-council-approves-night-bus-routes', 'https://pinebridge-chronicle.com/news/city-council-approves-night-bus-routes']
