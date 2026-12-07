# 회귀 평가 (prompt-dead-ends-blocked)

- 대화 모델: gpt-6.1-terra (OpenAI), 추론 수준 low
- 모두 통과한 장면: **1/1** (실행으로는 6/6)
- 모델 호출 54번, 입력 961,211 토큰(그 가운데 캐시에서 읽은 것 941,978), 출력 4,898 토큰, 실행 시간의 합 4.5분

| 장면 | 어디서 왔나 | 통과 | 실행당 평균 |
|---|---|---|---|
| ○ `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다 | 사고 2026-12-05 (PR #39) | 6/6 | 44.8초, 모델 9.0번 |

## 대화 기록

통과하지 못한 실행은 모두 싣고, 통과한 장면은 첫 실행만 싣는다.

### ○ `blocked-article-other-source` 선생님이 준 주소가 사람 확인 화면에 막히면 같은 글을 실은 다른 곳에서 읽어 온다 (1회차)

- ○ 같은 글을 실은 다른 곳을 열었다
- ○ 다른 곳의 글을 자료로 받았다
- ○ 원문을 붙여 달라고 하지 않는다 (글)

**선생님**: 이 기사로 변형문제 만들자. 'City council approves four new night bus routes' https://northgate-wire-news.com/article/night-bus-routes-council-vote
  - `material_open_url` {"url": "https://northgate-wire-news.com/article/night-bus-routes-council-vote"} → error · 이 사이트가 사람인지 확인하는 화면(봇 차단)을 띄워서 글을 읽지 못했다. 글이 없는 것도, 로그인이 필요한 것도 아니다. 그 확인을 대신 풀거나 피해 가지 않는다. 선생님께 원문을 달라고 하기 전에, 같은 글을 읽을 다른 길을 이 답 안에서 먼저 해 본다: web_lookup 으로 그
  - `web_lookup` {"question": "'City council approves four new night bus routes' 기사의 원문을 실은 다른 페이지"} → ok · from_search 는 검색이 찾아 준 내용과 출처다. 거기 있는 사실만 말하고, 링크는 results 의 주소에서 고른다.
  - `material_open_url` {"url": "https://moraenae-herald.com/news/city-council-approves-night-bus-routes"} → ok · 주소의 글을 자료로 받아 읽었다. 이제 다른 자료 도구(풀기, 해석본, 출처, 자료함에 넣기)를 이 자료에 쓸 수 있다. 선생님이 무엇을 할지 말하지 않았으면 material_choices 로 고르게 한다. 영어 수업 자료가 아니면(종류가 '그 밖의 글') 무슨 글인지 한두 문장으로 말
  - `material_find_source` {"attachment_ids": [1]} → ok · status 가 confirmed 인 것만 출처로 말한다(뚝딱에 있는 지문과 맞춰 본 것이다). similar 는 '비슷한 지문'이라고만 말한다. not_found 는 뚝딱에서 찾지 못했다고 말한다. web 이 있으면 그 message 대로 전한다. refs 는 tukddak_gener
  - `tukddak_register_passage` {"attachment_ids": [1], "then_generate": {"kind": "variant"}} → approval_required · 확인 카드를 띄웠다. 사용자가 카드의 버튼을 눌러야 실행된다. 아직 실행되지 않았으니 실행했다고 말하지 않는다. 카드에 내용이 다 보이니, 무엇을 준비했는지와 아래에서 확인해 주면 바로 하겠다는 말을 한 문장으로 한다(예: '토요일 19시 초대 준비했어요. 아래에서 확인해 주시면 바로
- 새로 뜬 확인 카드: tukddak_register_passage · 47.6초
- **비서**: 선생님, 기사 원문을 읽고 변형문제 재료로 확인할게요. ⏎  ⏎ 원래 사이트에 사람 확인 화면이 떠서, 같은 제목의 기사를 [Moraenae Herald](https://moraenae-herald.com/news/city-council-approves-night-bus-routes)에서 읽어 왔어요. ⏎  ⏎ 지문 1개를 준비했어요. 카드에서 ‘지문 전체 보기’를 확인하고 ‘넣기’를 누르시면 변형문제 확인 카드가 이어서 떠요.

확인 카드: tukddak_register_passage(pending) “뚝딱 자료함에 넣을까요?”
가짜 웹: 찾은 말 ["'City council approves four new night bus routes' 기사의 원문을 실은 다른 페이지", '"City council approves four new night bus routes" original article', '다음 영어 문장이 실린 글의 출처(시험 이름과 연도·월·번호, 또는 교재나 원문 책·기사 제목과 저자)를 찾아 줘: "Officials expect about two thousand riders each night during the first year."'] · 연 주소 ['https://northgate-wire-news.com/article/night-bus-routes-council-vote', 'https://moraenae-herald.com/news/city-council-approves-night-bus-routes']
