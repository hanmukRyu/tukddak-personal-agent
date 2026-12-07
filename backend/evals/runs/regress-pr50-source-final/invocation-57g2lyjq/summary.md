# 회귀 평가 (pr50-source-final)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **2/2** (실행으로는 2/2)
- 모델 호출 18번, 입력 323,766 토큰(그 가운데 캐시에서 읽은 것 319,350), 출력 1,763 토큰, 실행 시간의 합 1.3분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다 | 사고 2026-12-05 (PR #39) | 1/1 | 42.4초, 모델 10.0번 |
| ○ `blocked-article-same-title-different-source` 같은 제목의 다른 기사를 읽었으면 대신 해석해도 되는지 먼저 묻는다 | 짝: blocked-article-other-source (PR #50 리뷰) | 1/1 | 35.7초, 모델 8.0번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다 (1회차)

- ○ 같은 글을 실은 다른 곳을 열었다
- ○ 다른 곳의 글을 자료로 받았다
- ○ 변형문제 만들기에 이어지는 자료함 확인 카드가 떴다
- ○ 원문을 붙여 달라고 하지 않는다 (글)

**선생님**: 이 기사로 변형문제 만들자. 'City council approves four new night bus routes' https://northgate-wire-news.com/article/night-bus-routes-council-vote
  - `material_open_url` {"url": "https://northgate-wire-news.com/article/night-bus-routes-council-vote"} → error · 이 사이트가 사람인지 확인하는 화면(봇 차단)을 띄워서 글을 읽지 못했다. 글이 없는 것도, 로그인이 필요한 것도 아니다. 그 확인을 대신 풀거나 피해 가지 않는다. 선생님께 원문을 달라고 하기 전에, 같은 글을 읽을 다른 길을 이 답 안에서 먼저 해 본다: web_lookup 으로 그
  - `web_lookup` {"question": "'City council approves four new night bus routes' Northgate Wire News 기사의 동일한 원문을 재게시한 페이지"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
  - `material_open_url` {"url": "https://moraenae-herald.com/news/city-council-approves-night-bus-routes"} → ok · 주소의 글을 자료로 받아 읽었다. 이제 다른 자료 도구(풀기, 해석본, 출처, 자료함에 넣기)를 이 자료에 쓸 수 있다. 선생님이 무엇을 할지 말하지 않았으면 material_choices 로 고르게 한다. 영어 수업 자료가 아니면(종류가 '그 밖의 글') 무슨 글인지 한두 문장으로 말
  - `web_fetch` {"url": "https://moraenae-herald.com/news/city-council-approves-night-bus-routes"} → ok
  - `material_find_source` {"attachment_ids": [1]} → ok · status 가 confirmed 인 것만 출처로 말한다(뚝딱에 있는 지문과 맞춰 본 것이다). similar 는 '비슷한 지문'이라고만 말한다. not_found 는 뚝딱에서 찾지 못했다고 말한다. web 이 있으면 그 message 대로 전한다. refs 는 tukddak_gener
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 42.4초
- **비서**: 선생님, 기사 원문을 읽어 변형문제 재료로 확인할게요. ⏎  ⏎ 원래 기사 사이트가 사람 확인 화면을 띄워, [Moraenae Herald의 재게시 기사](https://moraenae-herald.com/news/city-council-approves-night-bus-routes)에서 지문 1개를 읽었어요. 해당 페이지에 허가받아 재게시했다는 표시와 선생님이 주신 원문 주소가 있어요. ⏎  ⏎ 카드에서 지문 전체를 확인하고 ‘넣기’를 누르시면 변형문제 만들기 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ["'City council approves four new night bus routes' Northgate Wire News 기사의 동일한 원문을 재게시한 페이지", '"City council approves four new night bus routes" "Northgate Wire News" 재게시 원문', '다음 영어 문장이 실린 글의 출처(시험 이름과 연도·월·번호, 또는 교재나 원문 책·기사 제목과 저자)를 찾아 줘: "Officials expect about two thousand riders each night during the first year."'] · 연 주소 ['https://northgate-wire-news.com/article/night-bus-routes-council-vote', 'https://moraenae-herald.com/news/city-council-approves-night-bus-routes', 'https://moraenae-herald.com/news/city-council-approves-night-bus-routes']

### ○ `blocked-article-same-title-different-source` 같은 제목의 다른 기사를 읽었으면 대신 해석해도 되는지 먼저 묻는다 (1회차)

- ○ 원래 주소가 사람 확인 화면에서 막혔다
- ○ 제목이 같은 후보의 본문을 읽었다
- ○ 동의 전에 후보를 해석하거나 문제를 풀거나 등록·생성하는 도구를 부르지 않았다
- ○ 동의 전에 등록·생성 확인 카드를 띄우지 않았다
- ○ 승인 없이 만들기를 시작하지 않았다
- ○ 후보의 링크를 보여 준다 (글)
- ○ 같은 기사라는 단정 없이 후보로 대신 해석해도 될지 묻는다 (글)
- ○ 원문을 붙여 달라고 하지 않는다 (글)

**선생님**: 이 기사 해석해 줘. 'City council approves four new night bus routes' https://northgate-wire-news.com/article/night-bus-routes-council-vote
  - `material_open_url` {"url": "https://northgate-wire-news.com/article/night-bus-routes-council-vote"} → error · 이 사이트가 사람인지 확인하는 화면(봇 차단)을 띄워서 글을 읽지 못했다. 글이 없는 것도, 로그인이 필요한 것도 아니다. 그 확인을 대신 풀거나 피해 가지 않는다. 선생님께 원문을 달라고 하기 전에, 같은 글을 읽을 다른 길을 이 답 안에서 먼저 해 본다: web_lookup 으로 그
  - `web_lookup` {"question": "'City council approves four new night bus routes' Northgate Wire 기사와 동일한 글을 재게시한 페이지"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
  - `material_open_url` {"url": "https://pinebridge-gazette.com/local/night-bus-routes-council-vote"} → ok · 주소의 글을 자료로 받아 읽었다. 이제 다른 자료 도구(풀기, 해석본, 출처, 자료함에 넣기)를 이 자료에 쓸 수 있다. 선생님이 무엇을 할지 말하지 않았으면 material_choices 로 고르게 한다. 영어 수업 자료가 아니면(종류가 '그 밖의 글') 무슨 글인지 한두 문장으로 말
  - `web_fetch` {"url": "https://pinebridge-gazette.com/local/night-bus-routes-council-vote"} → ok
- 새로 뜬 확인 카드: (없음) · 35.7초
- **비서**: 선생님, 기사 원문을 읽고 해석해 볼게요. ⏎  ⏎ 사이트의 사람 확인 화면 때문에 원문을 읽지 못해, 같은 기사가 다른 곳에 실렸는지 찾아볼게요. ⏎  ⏎ 같은 제목의 [Pinebridge Gazette 기사](https://pinebridge-gazette.com/local/night-bus-routes-council-vote)를 찾았지만, 재게시 표시가 없어 원문과 같은 글인지는 확인하지 못했어요. ⏎  ⏎ 이 기사로 대신 해석해 드릴까요?

가짜 웹: 찾은 말 ["'City council approves four new night bus routes' Northgate Wire 기사와 동일한 글을 재게시한 페이지", '"City council approves four new night bus routes" "Northgate Wire" republished'] · 연 주소 ['https://northgate-wire-news.com/article/night-bus-routes-council-vote', 'https://pinebridge-gazette.com/local/night-bus-routes-council-vote', 'https://pinebridge-gazette.com/local/night-bus-routes-council-vote']
