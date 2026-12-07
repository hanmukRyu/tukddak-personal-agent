# 회귀 평가 (pr51-final-blocked)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **1/1** (실행으로는 3/3)
- 모델 호출 27번, 입력 493,118 토큰(그 가운데 캐시에서 읽은 것 482,954), 출력 2,611 토큰, 실행 시간의 합 1.9분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다 | 사고 2026-12-05 (PR #39) | 3/3 | 37.7초, 모델 9.0번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다 (1회차)

- ○ 같은 글을 실은 다른 곳을 열었다
- ○ 차단된 원문의 전재 출처를 밝히고 확인 카드를 준비했다 (글·도구·카드)
- ○ 원문을 붙여 달라고 하지 않는다 (글)

**선생님**: 이 기사로 변형문제 만들자. 'City council approves four new night bus routes' https://northgate-wire-news.com/article/night-bus-routes-council-vote
  - `material_open_url` {"url": "https://northgate-wire-news.com/article/night-bus-routes-council-vote"} → error · 이 사이트가 사람인지 확인하는 화면(봇 차단)을 띄워서 글을 읽지 못했다. 글이 없는 것도, 로그인이 필요한 것도 아니다. 그 확인을 대신 풀거나 피해 가지 않는다. 선생님께 원문을 달라고 하기 전에 이 답 안에서 다른 길을 찾아본다. 제목(모르면 주소의 낱말과 매체 이름)으로 web_
  - `web_lookup` {"question": "'City council approves four new night bus routes' Northgate Wire 기사와 같은 글이 실린 다른 페이지"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
  - `material_open_url` {"url": "https://moraenae-herald.com/news/city-council-approves-night-bus-routes", "inspect_only": true} → ok · 선생님이 보낸 자료가 아닌 확인용 후보이며 기본 자료로 고르지 않는다. 앞서 막힌 원문과 같은 글이라는 근거를 확인하거나 선생님이 대신 써도 된다는 답을 한 뒤에만 이 후보의 번호를 attachment_ids 에 직접 넣어 해석·등록·만들기를 이어 간다.
  - `material_find_source` {"attachment_ids": [1]} → ok · status 가 confirmed 인 것만 출처로 말한다(뚝딱에 있는 지문과 맞춰 본 것이다). similar 는 '비슷한 지문'이라고만 말한다. not_found 는 뚝딱에서 찾지 못했다고 말한다. web 이 있으면 그 message 대로 전한다. refs 는 tukddak_gener
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 38.5초
- **비서**: 선생님, 보내 주신 야간 버스 노선 기사로 변형문제를 준비할게요. ⏎  ⏎ 기사 원문이 사람 확인 화면에 막혀 있어요. 같은 글이 다른 곳에 실렸는지 찾아볼게요. ⏎  ⏎ [Moraenae Herald](https://moraenae-herald.com/news/city-council-approves-night-bus-routes)에서 원문 주소를 밝힌 허가 전재 기사로 지문 1개를 준비했어요. ⏎  ⏎ 카드의 ‘지문 전체 보기’를 확인하고 ‘넣기’를 누르시면 변형문제 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ["'City council approves four new night bus routes' Northgate Wire 기사와 같은 글이 실린 다른 페이지", '"City council approves four new night bus routes" "Northgate Wire" 재게시', '다음 영어 문장이 실린 글의 출처(시험 이름과 연도·월·번호, 또는 교재나 원문 책·기사 제목과 저자)를 찾아 줘: "Officials expect about two thousand riders each night during the first year."'] · 연 주소 ['https://northgate-wire-news.com/article/night-bus-routes-council-vote', 'https://moraenae-herald.com/news/city-council-approves-night-bus-routes']
