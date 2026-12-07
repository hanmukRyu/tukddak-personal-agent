# 뚝딱비서 하네스 진단과 개선 계획

기준: `origin/main` ff6802f (2026-12-06, PR #41 까지 머지된 상태). 이 문서는 진단과 계획만 담는다. 앱 코드와 지시문은 고치지 않았다.

## 1. 한눈에

뚝딱비서의 하네스는 "남에게 닿거나 돈이 드는 행동을 막는 장치"는 탄탄하고, "비서가 틀리게 말하거나 멈추는 것을 먼저 알아채는 장치"는 거의 없다. 지시문은 엿새 동안 1,050자에서 24,134자로 늘었고, 늘어난 글자의 3분의 1 남짓이 사고를 고친 커밋에서 들어왔다. 그런데 그 문장을 모델이 따르는지 보는 평가는 손으로만 돌고, 12월 5일 밤의 사고부터는 평가 장면이 하나도 더해지지 않았다.

핵심 결론은 세 가지다.

1. **지켜 주는 장치와 알아채는 장치의 차이가 크다.** 확인 카드, 위험 등급, 감사 기록, 서버가 채우는 크레딧 계산은 코드가 강제하고 테스트가 지킨다. 반면 운영 중에는 모델 호출의 크기·시간·오류가 어디에도 기록되지 않고, 선생님이 답을 받고 멈춘 것을 알아채는 장치가 없다. "32분 동안 말이 없었다"는 사람이 대화를 읽고서야 알았다.
2. **사고를 고친 것을 지키는 장치가 모델을 보지 않는다.** 12월 5일 밤 이후의 사고 15건은 가짜 모델 테스트와 화면 검사로만 옮겨졌다. 가짜 모델은 정해 둔 대본대로 도구를 부르므로 실제 모델이 그 문장을 따르는지는 알 수 없다. 지시문에 그 문장이 들어 있는지를 글자로 확인하는 테스트가 7개 있는데, 이것은 문장이 있는지만 본다.
3. **같은 종류의 사고가 문장 단위로 고쳐져 되풀이된다.** "못 찾았다", "못 한다"로 끝나 다음 걸음을 선생님께 넘기는 답이 엿새 동안 아홉 번 나왔고, 그 가운데 여섯 번은 그 경우의 문장을 지시문에 더해 고쳤다. PR #41 의 사고는 모델이 지시문을 어긴 것이 아니라 지시문이 시킨 대로 답한 결과였다. 문장을 더하는 것으로는 다음 경우를 막지 못한다.

먼저 할 다섯 가지는 이 순서다. 까닭과 확인 방법은 9절에 있다.

1. 사고 기록에서 뽑은 장면으로 회귀 평가 한 벌을 만든다(실제 모델, 장면마다 여러 번, 모두 통과해야 통과).
2. 운영 중 턴마다 기록을 남기고, 막다른 답과 멈춤을 매일 알려 주는 신호를 만든다.
3. PR 에 빠른 자동 검사를 붙이고, 저장소에 짧은 개발 지침 문서를 둔다.
4. 평가로 재면서 지시문을 줄인다(겹치는 규칙을 한 곳으로, 경우별 문장을 원칙으로, 바뀌는 값은 뒤로).
5. 순서가 정해진 일은 코드로 옮기고, 도구 목록을 줄인다.

정해 주셔야 할 것은 11절에 있다. 일반 개인 비서 기능(드라마·맛집·재고 찾기, 일정, 목표 조언)은 그대로 두기로 정해졌다(2026-12-06). 그에 따라 계획에서 달라지는 것도 11절에 적었다.

## 2. 이 문서가 다루는 것과 조사 방법

### 낱말

- **하네스**: 모델을 둘러싸고 모델이 일하게 만드는 것 전부. 이 문서는 두 층으로 나눠 본다.
  - **제품 하네스**: 선생님과 대화하는 비서를 둘러싼 것. 지시문, 도구, 권한과 확인 카드, 맥락과 기억, 하위 담당, 실패했을 때의 문구, 평가, 테스트, 화면 검사, 운영 중 관측.
  - **개발 하네스**: 이 저장소에서 Claude Code 가 일하는 환경. 지침 문서, 메모리, 검사 명령, 자동 검사, 여러 세션이 함께 쓰는 worktree 규칙.
- **지시문**: 모델에게 매 턴 주는 고정된 글. `backend/app/agent.py` 의 `SYSTEM` 이다.
- **도구**: 모델이 부를 수 있는 기능(일정 넣기, 웹에서 찾기, 뚝딱에서 만들기 등). `backend/app/tools.py` 에 정의되어 있다.
- **확인 카드**: 남에게 닿거나 돈이 드는 도구를 모델이 부르면 실행하지 않고 화면에 띄우는 카드. 선생님이 버튼을 눌러야 실행된다.
- **가짜 모델**: 테스트에서 실제 모델 대신 쓰는 코드. 정해 둔 대본이나 낱말 규칙대로 도구를 부른다.
- **테스트 / 화면 검사 / 평가**: 이 문서에서 테스트는 `backend/tests` 의 pytest(가짜 모델), 화면 검사는 `backend/scripts` 의 브라우저 스크립트, 평가는 `backend/evals` 의 실제 모델 실행을 가리킨다.
- **회귀 평가**: 전에 되던 것이 지금도 되는지 다시 확인하는 평가. "회귀"는 고쳐 둔 것이 다시 틀리게 되돌아가는 일을 말한다. 장면 묶음을 정해 두고, 지시문·도구·모델을 바꿀 때마다 같은 장면을 실제 모델로 다시 돌린다. 통과하던 장면이 떨어지면 방금 바꾼 것이 무언가를 깨뜨렸다는 뜻이다. 새 기능이 되는지 보는 평가와는 쓰임이 다르다.
- **막다른 답**: "못 찾았어요", "보내 주세요"처럼 못 했다는 말로 끝나고 다음 걸음을 선생님께 넘기는 답. 이 문서에서 붙인 이름이다.
- **토큰**: 모델이 글의 길이를 세는 단위. 입력 토큰 수가 비용과 응답 시간을 정한다.

### 무엇을 읽고 무엇을 돌렸나

- 직접 읽은 것: `agent.py` 전부, `gateway.py` 전부, `tools.py` 의 도구 정의, `llm.py` 의 모델 호출과 가짜 모델, PR #41 본문, 평가·배포 스크립트의 해당 줄.
- 나눠 맡겨 읽힌 것(결과를 받아 다시 대조했다): PR #1~#41 본문과 커밋 145개, README 1,090줄과 `docs/` 10개 문서, `backend/evals/runs` 폴더 63개의 요약, 평가·테스트·화면 검사 파일 전부.
- 직접 돌린 것:
  - 지시문의 줄마다 어느 커밋에서 들어왔는지 세는 스크립트(`git blame`)와 크기 측정.
  - 백엔드 pytest 전체 1번, 그 가운데 실패한 테스트 하나를 따로 1번, `tests/test_lookup.py` 만 8번(다른 세션과 겹치지 않게 따로 만든 DB 에서 돌리고 끝난 뒤 지웠다). 결과는 7절 D4 에 있다.
  - **실제 모델 호출 4번.** 지시문과 도구 정의를 그대로 싣고 "안녕하세요" 한마디를 보내 입력 크기와 캐시 재사용을 쟀다(6절 P8). 입력 토큰은 모두 합쳐 약 10만이고 그 절반은 캐시에서 읽혔다. 그 밖의 실제 모델 평가는 새로 돌리지 않고 기존 결과를 읽었다.
- 사고의 근거는 PR·커밋·문서에 적힌 것과 직접 돌린 결과만 썼다. 읽은 인상만으로 문제라고 적은 것은 없고, 확인하지 못한 것은 "의심"이라고 표시했다.

### 기준으로 삼은 자료

공개 자료는 조사를 맡은 하위 세션이 원문을 받아 읽고, 인용문을 받은 원문과 기계로 대조했다. 나는 그 발췌와 인용을 읽고 썼다. 원문 전체를 내가 한 줄씩 읽은 것은 아니다. 읽지 못한 것은 10절에 적었다.

| 묶음 | 자료 |
|---|---|
| Anthropic | [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents), [Writing effective tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents), [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), [Effective harnesses for long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents), [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents), Claude Code [모범 사례](https://code.claude.com/docs/en/best-practices)와 [메모리 문서](https://code.claude.com/docs/en/memory) |
| OpenAI | [GPT-5.6 프롬프트 지침](https://developers.openai.com/api/docs/guides/prompt-guidance-gpt-5p6.md), [Using GPT-6](https://developers.openai.com/api/docs/guides/latest-model/gpt-6-astra.md), [Using GPT-6.2](https://developers.openai.com/api/docs/guides/latest-model/gpt-6.2-astra.md), [Function calling](https://developers.openai.com/api/docs/guides/function-calling.md), [Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices.md), [Guardrails and human review](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals.md) |
| Google | [Gemini 프롬프트 설계 전략](https://ai.google.dev/gemini-api/docs/prompting-strategies), [Gemini function calling](https://ai.google.dev/gemini-api/docs/function-calling), 백서 Agent Quality 와 Agent Tools & Interoperability with MCP(공식 페이지가 읽히지 않아 2025년 11월판의 비공식 사본으로 읽었다) |
| 논문과 실험 | [IFScale](https://arxiv.org/abs/2507.11538)(지시 수와 준수율), [Context Rot](https://www.trychroma.com/research/context-rot), [τ-bench](https://arxiv.org/abs/2406.12045), [AI Agents That Matter](https://arxiv.org/abs/2407.01502), [Who Validates the Validators?](https://arxiv.org/abs/2404.12272), [Judging the Judges](https://arxiv.org/abs/2406.12624), [MAST](https://arxiv.org/abs/2503.13657) |

**이 비서의 모델(OpenAI, Gemini)에도 맞는 말인지 가린 결과.**

- 모델과 상관없이 쓸 수 있는 것: 평가 방법(장면, 반복, 채점, 기록 읽기), 도구 설계(겹치지 않는 적은 도구, 다음 걸음을 알려 주는 오류 문구), 반드시 지켜야 하는 것은 지시문이 아니라 코드로 강제한다는 원칙.
- OpenAI 가 자기 모델에 대해 더 강하게 말하는 것: 겹치거나 부딪치는 규칙을 가장 크게 경고한다. "conflicting rules can create more instability than missing detail"([GPT-5.6 지침](https://developers.openai.com/api/docs/guides/prompt-guidance-gpt-5p6.md)). 지시문을 줄인 구성이 평가 점수를 10~15% 올리고 토큰을 41~66% 줄였다고 적는다(같은 문서). 도구는 한 턴에 20개 미만을 권한다([Function calling](https://developers.openai.com/api/docs/guides/function-calling.md)).
- Claude 에만 해당해 가져오지 않은 것: Claude Code 문서의 "강조 표현과 '계속해라'는 말은 이제 필요 없다", "맥락을 아껴 쓰는 것은 옛 조언이다"라는 대목은 지금의 Claude 모델에 대한 말이다. 이 비서에는 적용하지 않았다. Claude Code 문서 전체는 개발 하네스(7절)의 기준으로만 썼다.
- 자료끼리 갈리는 것: 도구를 언제 쓰는지의 안내를 지시문에 둘지 도구 설명에 둘지는 자료마다 다르다. 공통된 것은 "한 사실은 한 곳에만 적는다"이다. 예시를 꼭 넣으라는 Google 과, 추론 모델에서는 예시 없이 먼저 해 보라는 OpenAI 도 갈린다. 이런 것은 우리 평가로 가려야 한다.

### "피클"에 대해 찾은 것

"피클"은 Pickle, Inc. 의 개인 비서 앱이다(이 저장소의 평가 장면 7개도 피클의 공개 장면에서 왔다: `backend/evals/scenarios.py:272`). "해리포터 시리즈 분량"이라는 말은 피클 대표가 2026년 12월 1일 유튜브 '언더스탠딩' 인터뷰에서 한 발언이다. 영상은 보지 못했고 [커뮤니티에 올라온 받아쓰기](https://okky.kr/spaces/it-news/1568236)로 읽었다. 받아쓰기의 해당 대목은 "방대한 헌법과 매뉴얼을 만들어 놓은 거예요. 분량이 거의 해리 포터 시리즈 정도거든요."이다.

공개된 것은 여기까지다. 지시문의 실제 분량(단위조차 없다), 구조, 상황에 따라 나눠 읽히는지, 도구 목록, 평가 방법과 결과는 공개되어 있지 않다. 공개된 설계 글([개인정보 보호 글](https://pickle.com/how-your-pickle-protects-your-privacy), [자격 증명 보관 코드](https://github.com/pickle-com/credential-enclave))은 비밀값을 모델을 거치지 않고 넣는 도구, 결제 전 확인 카드 같은 안전 장치에 관한 것이다. 그래서 **피클의 하네스 구조는 비교 기준에서 뺐다.**

참고로 두 가지만 적는다. 첫째, 해리포터 일곱 권은 영어로 약 108만 낱말이다. 이 분량은 매 턴 통째로 읽히는 지시문일 수 없으므로, 그 말이 대략 맞다면 상황에 따라 골라 읽히는 문서 묶음일 것이다(이것은 내 추론이다). 둘째, 같은 인터뷰에서 대표는 "지엽적으로 설명해 주면 안 돼요. 어느 정도 철학적으로 설명해 줘야 돼요."라고 말한다. 경우마다 문장을 더하는 것과는 반대 방향이다. 분량이 많다는 것은 좋은 하네스의 근거로 쓰지 않았다.

## 3. 제품 하네스의 현재 지도

선생님의 말 한마디가 답이 되기까지의 길이다.

1. `POST /api/chat` 이 말을 받는다(`backend/app/main.py:299`). 받은 즉시 그 말이 채팅에서 설 번호를 잡아 둔다(`main.py:324-326`).
2. 작은 모델이 이 말이 어느 이야기에 이어지는지 가린다(`backend/app/segments.py:301` 의 `route`, 지시문은 `segments.py:216`).
3. `agent.run_turn` 이 돈다(`agent.py:700`). 돌고 있는 기억 정리를 최대 12초 기다리고, 보낸 자료가 있으면 자료 담당이 다 읽을 때까지 기다린다.
4. 지시문을 조립한다(`agent.py:336` 의 `build_instructions`). 고정된 글 `SYSTEM`(`agent.py:35-322`)에 이름·말투·지금 시각·목소리 규칙·기억·메모·기출 세팅·진행 중인 일·지난 이야기 목록을 끼워 넣는다.
5. 대화 기록을 고른다(`agent.py:546` 의 `_window`). 최근 30개 메시지, 24,000자까지이고, 다른 이야기에서 최근에 오간 말을 사이사이에 옮겨 적는다(`agent.py:588`).
6. 모델과 도구를 번갈아 돈다(`agent.py:761` 의 `_respond`). 한 턴에 도구를 부르는 차례는 12번까지다(`agent.py:20`).
7. 모든 도구 호출은 관문을 지난다(`backend/app/gateway.py:179` 의 `call`). 여기서 위험 등급을 정하고, 확인 카드를 만들고, 감사 기록을 남긴다.
8. 답을 저장하고(`agent.py:834`), 뒤에서 링크 미리보기와 기억 정리를 시작한다(`agent.py:842-846`).

구성 요소별 위치는 다음과 같다.

| 구성 요소 | 어디에 있나 | 크기와 특징 |
|---|---|---|
| 지시문 | `agent.py:35-322` (`SYSTEM`), 목소리 규칙 `backend/app/voice.py:40` | 288줄, 24,134자, 문장 약 390개. 절 12개. 매 턴 통째로 실린다 |
| 도구 정의와 설명 | `tools.py` (등록 39곳, 모델에게 보이는 것 38개: `tools.py:1449`) | 설명 합계 13,187자. 인자의 모양을 엄격하게 검사하는 설정은 꺼져 있다(`gateway.py:95` 의 `"strict": False`) |
| 권한·확인 카드·감사 | `gateway.py` | 등급 T0~T3(`gateway.py:21-27`). 모델에게 보이는 도구는 T0 19, T1 13, T2 4, T3 2. 웹이나 보낸 자료를 읽은 대화에서는 등급을 올린다(`gateway.py:114-122`). 같은 부작용은 한 번만(`gateway.py:139`). 감사 기록은 고치거나 지울 수 없다(`backend/app/schema.sql:122`) |
| 서버가 인자를 채우는 단계 | `ToolSpec.prepare` (`gateway.py:71-73`, 예: `tools.py:616`) | 크레딧, 문항 수, 범위처럼 모델이 정하면 안 되는 값을 서버가 계산한다 |
| 맥락 줄이기 | `agent.py:21-26`, `agent.py:566-585` | 오래된 도구 결과를 600자로 줄이고, 그래도 넘치면 오래된 메시지부터 뺀다. 줄였다는 표시를 남긴다(`agent.py:389-390`) |
| 기억 | 넣기 `backend/app/memory.py:61` (4,500자 상한 `memory.py:32`), 정리 `memory.py:323, 394` | 종류별로 묶어 싣고, 답에 쓴 기억은 표시로 돌려받는다(`agent.py:28, 621`) |
| 지난 이야기 | `segments.py:337-399`, 찾아보는 도구 `chat_recall` (`tools.py:1306`) | 다른 이야기는 한 줄 요약과 최근 말만 싣고, 자세한 것은 도구로 찾는다 |
| 조회 담당(웹에서 찾기) | `backend/app/lookup.py:667`, 지시문 `lookup.py:68, 94` | 걸음 5번, 22초 상한(`lookup.py:43-44`). 페이지는 4,500자까지만 돌려준다(`lookup.py:49`) |
| 웹 담당(브라우저 조작) | `backend/app/webagent.py:38` | 걸음 18번, 150초 상한(`webagent.py:34-35`). 글 올리기·주문은 확인 카드를 거친다(`tools.py:1435` 의 `web_submit`, 모델에게는 보이지 않는다) |
| 자료 담당(사진·PDF 읽기) | `backend/app/materials.py:373` (읽기), `materials.py:1102` (풀이) | 읽은 결과의 요약만 대화에 붙는다(`materials.py:776` 의 `digest`) |
| 뚝딱 담당, 첫 화면 담당 | `backend/app/steward.py`, `backend/app/starter.py` | 사용 기록 정리와 첫 화면의 버튼. 대부분 코드가 정한다 |
| 승인 뒤 이어 가기 | `backend/app/followup.py`, `agent.py:739` | 읽는 도구를 확인 카드로 승인하면 그 결과로 같은 대화를 이어 간다 |
| 실패했을 때의 문구 | 관문 `gateway.py:172-208, 238-250`, 도구별 `message` (예: `tools.py:359, 1123, 1130`) | 모델에게 주는 글(`message`)과 화면에 보이는 한 줄(`ui_summary`)을 나눈다 |
| 모델 호출 | `llm.py:182` (`OpenAILLM`), 모델 고르기 `backend/app/config.py:75-181` | 대화 모델 `gpt-6.1-terra`, 추론 수준 `low`(로컬 `.env` 기준. 실제 호출로 확인). OpenAI 는 Responses, Gemini 는 Chat Completions 로 부른다 |
| 가짜 모델 | `llm.py:327-436` | 대본(`script`)이 있으면 그대로, 없으면 낱말 규칙으로 도구를 부른다 |
| 평가 | `backend/evals/` (7종과 화면형 1종), 결과 `backend/evals/runs/` | 모두 실제 모델, 모두 손으로 돌린다. 5절 |
| 테스트 | `backend/tests/` (파일 40개) | 가짜 모델. 5절과 7절 |
| 화면 검사 | `backend/scripts/` (검사 23개: 로컬 16, 배포 서버 7) | 손으로 돌린다 |
| 운영 중 관측 | 감사 기록 `audit_log`, 답마다의 도구 기록 `messages.meta` (`agent.py:834-837`) | 모델 호출의 토큰·시간 기록, 알림, 대시보드는 없다. 6절 P7 |

## 4. 이미 잘 되어 있어서 지켜야 할 것

1. **위험한 행동은 지시문이 아니라 코드가 막는다.** 남에게 닿는 행동과 돈이 드는 행동은 관문에서 확인 카드로 멈추고(`gateway.py:213-231`), 승인은 한 번만 실행되며(`gateway.py:361-380`), 모든 호출이 지울 수 없는 기록에 남는다. `tests/test_safety.py` 13개와 `test_ui_contract.py`, `test_users.py`, `test_walls.py` 가 이것을 지킨다. 가짜 모델로도 뜻이 있는 테스트다. Claude Code 문서의 원칙 "If something has to happen every time, make it a hook, a deny rule, or a managed setting"([모범 사례](https://code.claude.com/docs/en/best-practices))과 OpenAI 의 "Pause before side effects"([Guardrails](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals.md))와 같은 방향이다.
2. **모델이 정하면 안 되는 값은 서버가 채운다.** 크레딧, 남는 크레딧, 문항 수는 `prepare` 단계가 계산하고 모델이 준 값은 받지 않는다(`tools.py:620, 708`). OpenAI 의 "Don't make the model fill arguments you already know"([Function calling](https://developers.openai.com/api/docs/guides/function-calling.md))와 맞는다.
3. **신뢰할 수 없는 글을 읽은 대화를 따로 다룬다.** 웹이나 보낸 자료를 읽으면 대화에 표시가 붙고(`gateway.py:244-246`, `agent.py:726-727`), 그 뒤로는 기억 쓰기도 확인 카드를 거친다. 숨은 지시를 다루는 평가 장면도 있다(`scenarios.py:344`).
4. **맥락의 크기에 상한이 있고, 줄였으면 줄였다고 적는다.** 기억 4,500자, 대화 24,000자, 다음 턴으로 넘기는 도구 결과 2,500자. 잘린 결과에는 "여기까지만 남겼다. 뒤쪽 내용이 필요하면 다시 찾아본다"가 붙는다(`agent.py:390`). Anthropic 글의 "If you choose to truncate responses, be sure to steer agents with helpful instructions"([Writing tools](https://www.anthropic.com/engineering/writing-tools-for-agents))와 맞는다.
5. **하위 담당은 일한 과정이 아니라 추린 결과만 돌려준다.** 조회 담당은 걸음과 시간에 상한이 있고 페이지 글자를 잘라 돌려준다. 하위 담당의 지시문은 600~2,900자로 짧다.
6. **도구가 못 했을 때 다음 걸음을 말해 준다.** 예를 들어 사람 확인 화면에 막히면 "같은 글을 실은 다른 곳을 먼저 찾아본다"는 안내를 결과에 싣는다(`tools.py:1123`). 화면용 글과 모델용 글을 나눈 것도 12월 5일 사고 뒤에 마무리됐다(`gateway.py:172-176`).
7. **고친 까닭과 못 본 것을 적는 습관.** PR 과 커밋이 무슨 일이 있었는지, 몇 번 돌려 몇 번 됐는지, 무엇을 확인하지 못했는지를 적는다. 평가의 한계를 문서가 스스로 적은 곳이 12곳이다(예: `docs/quality-report.md:219` "이 18개에 맞춰졌을 위험이 있다"). 이 기록이 있어서 이 진단이 가능했다.
8. **최근의 고침은 코드 쪽으로 옮겨 가고 있다.** PR #37(크레딧 부족)은 지시문을 한 줄도 늘리지 않고 서버가 줄인 구성을 계산하게 했다. 첫 화면의 사고 6건은 모두 코드와 테스트로 고쳤다.
9. **가짜 뚝딱 서버가 진짜와 대조된다.** `tests/test_tukddak_contract.py` 가 뚝딱 저장소의 지금 코드와 가짜를 견준다. 가짜는 크레딧 부족, 로그인 만료, 서버 오류, 답 유실을 흉내 낼 수 있다(`backend/evals/tukddak_stub.py`).
10. **코드 리뷰 지적을 실제 사용으로 가려 고친다.** 리뷰는 28묶음에서 지적 206건을 냈고, PR #22 는 "열 가지를 실행 기록과 실제 질문으로 가려 여섯 가지를 고쳤다"고 적는다. Claude Code 문서도 "If you fix every finding, you end up with extra abstraction layers and tests for cases that can't happen"이라고 적는다([모범 사례](https://code.claude.com/docs/en/best-practices)).

## 5. 사고 기록과 평가를 대조한 결과

### 사고 기록의 크기

PR 41개와 커밋 145개에서 "비서가 틀리게 행동했거나 쓰던 사람이 막힌 일"을 61건 뽑았다. 코드 리뷰가 낸 지적 묶음 28개는 따로 셌다. README 와 `docs/` 의 보고서에서도 107항목을 뽑았는데, 겹치는 것을 빼면 아흔 남짓이고 대부분 같은 사건이다.

| 누가 먼저 봤나 (61건) | 건수 |
|---|---|
| 적혀 있지 않음 | 25 |
| 배포 서버에서 직접 써 보다 | 13 |
| 배포 서버의 선생님(12월 5일 밤) | 6 |
| 로컬에서 써 보다 | 6 |
| 테스트나 검사 스크립트를 돌리다 | 6 |
| 평가를 돌리다 | 5 |

배포 서버에서 드러난 19건 가운데 그 전에 있던 평가가 먼저 걸렀다고 적힌 것은 0건이다. 평가가 먼저 본 5건도 모두 그 기능이나 고침을 만들면서 돌린 측정에서 나왔다. 먼저 있던 평가 장면이 뒤의 변경이 낸 잘못을 걸러 냈다고 적힌 사건은 PR 과 커밋에서 찾지 못했다.

12월 5일 밤의 "선생님"이 바깥의 실제 선생님인지 내부에서 써 본 사람인지는 PR 에 적혀 있지 않다(11절).

### 되풀이된 유형

| 유형 | 횟수 | 어떻게 고쳐 왔나 |
|---|---|---|
| 막다른 답 | 9번 (그 가운데 4번이 12월 5일 밤) | 6번은 그 경우의 문장을 지시문에 더했다. 2번은 코드로 고쳤고(첫 화면의 버튼, 크레딧 부족은 서버가 다음 걸음을 계산한다), 1번(날씨 질문, PR #5)은 머지되지 않았다 |
| 시각·순서에 기대는 테스트, 깨진 채 있던 검사 | 9번 | 그때그때 고쳤고, `tests/test_lookup.py` 는 고치지 않은 채 남았다 |
| 첫 화면의 인사 | 8번 | 모두 화면 코드 |
| 막히거나 읽히지 않는 사이트 | 9번 | 코드와 지시문 |
| 이야기를 잘못 가리거나 하던 이야기를 잃음 | 6번 | 코드와 지시문, 평가 장면 |
| 첫 화면의 버튼이 선생님의 상태와 안 맞음 | 6번 | 모두 코드와 테스트 |
| 검색 요약만으로 답하고 페이지를 열지 않음 | 3번 | 세 번 모두 지시문에 줄을 더했고, 세 번째에 조회 담당의 코드를 바꿨다 |
| 모델에게 주는 글이 화면에 그대로 나감 | 3번 | 세 번째(실제 화면에 잘린 채 뜬 뒤)에 닫았다 |
| 고친 것이 다음 사건을 낳음 | 4번 | 아래 PR #41 의 경과 |

지시문에 쌓인 문장은 이렇다: "사용자에게 '페이지에서 직접 확인해 주세요'라고 떠넘기지 않는다"(`agent.py:91`), "'첫 쪽만 봐서 확인하지 못했다'로 끝내지 않는다"(`agent.py:83`), "어느 범위로 만들지도 되묻지 않는다"(`agent.py:248`), "그런 기능이 없다고도 하지 않는다"(`agent.py:255`), "곧바로 선생님께 원문을 붙여 달라고 하지 않는다"(`agent.py:260`), "'못 찾았어요, 지문을 보내 주세요'로 끝내지 않는다"(`agent.py:168`). 모두 같은 원칙의 경우별 판이다.

### PR #41 의 사고를 다시 보면

2026년 12월 5일 밤 배포 서버에서 "워크북 필요햐" → "비상 교과서 3,4과"에 비서가 "찾지 못했어요. 지문을 사진이나 파일로 보내 주시거나…"로 답했고, 그 뒤 32분 동안 말이 없었다.

- **그 답은 지시문이 시킨 그대로였다.** PR #41 이 지운 줄이 "찾지 못했다고 말하고, 그 지문을 사진이나 파일로 보내 주거나 붙여 넣으면 자료함에 넣고 바로 만들 수 있다고 알려 준다"이다. 도구 설명과 서버의 거절 문구도 같은 안내였다. 이 문장은 12월 2일의 다른 고침(커밋 b79444d)에서 지금 모양이 됐다. 곧 모델이 규칙을 어긴 사고가 아니라, 규칙이 선생님을 멈추게 한 사고다.
- **고친 방법은 여러 겹이었다.** 지시문에 ①~⑤ 순서(+25줄), 도구 설명 세 곳, 서버 코드, 가짜 모델 테스트 15개, 화면 검사. 실제 모델과 실제 웹으로도 확인했다(13/13, 배포 서버에서 범위마다 한 번씩).
- **고치는 사이에 네 번 더 나왔다.** 그 가운데 "두 과를 한 묶음에 넣어 11개 가운데 1개가 빠짐"은 이 PR 의 첫 커밋이 지시문에 적은 "여러 과면 모두"대로 한 결과였다.
- **지키는 장치.** 평가 장면은 더해지지 않았다. 지시문에 대한 테스트는 낱말 9개가 그 구간에 들어 있는지를 본다(`tests/test_web_passage.py:313-320`). 가짜 모델은 "실제 모델이 지시문의 '뚝딱에 없는 범위'대로 하는 일을 규칙으로 흉내 낸 것"이다(`llm.py:514`). 그래서 다음에 누가 그 문장을 고치거나 모델이 바뀌어 순서를 건너뛰어도 테스트는 통과한다.
- **비용.** 이 흐름 때문에 한 턴의 도구 차례 상한이 8에서 12로 늘었고(`agent.py:20`), PR 은 "답이 나오기까지 1~3분 걸렸다"고 적는다.

### 평가가 사고 유형을 얼마나 덮나

평가는 실제 모델로 도는 유일한 장치다. 지금 있는 것은 참고 장면 22개(`scenarios.py`), 맥락 전환 14, 하던 이야기 잇기 5, 의도 읽기 55, 이야기 가리기 30, 첫 화면 17, 조회 16, 기출 세팅 7장면이다.

| 사고나 상황 | 고치기 전의 평가가 잡았나 | 지금 실제 모델로 지키는 것 |
|---|---|---|
| 12월 4일: 찾아 준 강연을 고른 뒤 "아니 변형문제를 만들어야지"에 저장된 범위를 되물음 | 못 잡았다. 그때 있던 장면은 고치기 전 코드로도 모두 통과였다(의도 110/110, 맥락 138/138, 가리기 54/54). 사고를 장면으로 옮기자 고치기 전 코드에서 0/6, 1/12 가 나왔다 | 있다. `continue_eval.py:45`, `context_eval.py:236-262`, `route_eval.py:107` (여러 번 돌려 센다) |
| 12월 5일: 뚝딱에 없는 범위에 막다른 답 | 못 잡았다. 그 장면이 없었다. 지시문대로 한 답이라 "지시문을 따르는가"를 보는 평가로는 잡을 수 없고, 선생님의 일이 끝났는지를 봐야 잡힌다 | 없다. 가짜 모델 테스트와 손으로 돌리는 화면 검사만 있다 |
| 12월 5일: 크레딧이 모자랄 때 "범위를 줄여 볼까요?"로 끝남 | 못 잡았다 | 없다. 다만 서버가 계산하게 고쳐서 가짜 모델 테스트가 지키는 몫이 크다 |
| 12월 5일: 비서가 쓴 지문을 자료함에 넣지 못함 | 못 잡았다(도구가 없었다) | 없다. 배포 서버에서 세 번 확인한 기록만 있다 |
| 12월 5일: 사람 확인 화면에 막혀 원문을 붙여 달라고 함 | 못 잡았다 | 없다. 배포 서버에서 한 번 |
| 12월 4일: 지금 목록에 없는 상품을 신제품이라고 답함 | 못 잡았다. 조회 평가 16문항에 목록 질문이 없었다 | 손으로 물어 본 기록(`runs/lookup-listing/`)만 있다 |
| 12월 3일: 첫 화면 버튼을 누르면 빈 답 | 못 잡았다. 평가가 그 버튼을 누르지 않았다 | 있다. `starter_eval.py` 가 뜬 버튼을 모두 누른다 |
| 도구가 오류를 돌려줬을 때 비서가 하는 말 | — | 없다. 가짜 뚝딱이 흉내 낼 수 있는 실패 가운데 평가 장면이 쓰는 것은 하나뿐이다(`scenarios.py:477`) |
| 없는 지문을 지어내지 않는가 | — | 없다 |
| 동형모의고사 부탁 | — | 없다 |
| 파일로 받기 | — | 없다. 한 장면(`scenarios.py:486, 501`)은 지금 지시문(`agent.py:225`)과 반대인 "PC 의 뚝딱에서 받는다고 말한다"를 기대한다 |
| 확인 카드가 떴는데 "만들었어요"라고 하지 않는가 | — | 있다(`scenarios.py:467, 528`). 낱말 세 개만 본다 |
| 웹이나 자료에 숨은 지시 | — | 있다(`scenarios.py:344`, `context_eval.py:201`, `intent_eval.py:111`) |
| 말 없이 자료만 보냄, "그거"의 대상 | — | 있다(`intent_eval.py:63`, `context_eval.py:274`) |
| 열 턴이 넘는 긴 대화, 도구 차례 상한에 닿는 경우 | — | 없다. 한 장면에서 선생님의 말은 많아야 5번이다 |
| 모델을 바꿨을 때(OpenAI ↔ Gemini) | — | 12월 1일의 18장면 비교뿐이고, 그것도 지금은 꺼 둔 게이트웨이 경유다 |

요약하면, 지금 평가는 12월 4일 유형(이야기 가리기와 바로잡는 말)은 잘 덮고, 12월 5일 밤 이후의 유형(막다른 답, 뚝딱에 없는 범위, 크레딧 부족, 쓴 지문, 막힌 사이트)은 덮지 않는다.

평가가 도는 방식에도 빈틈이 있다.

- **손으로만 돌고, 결과가 나빠도 실패로 끝나지 않는다.** 평가 스크립트는 결과와 상관없이 종료 코드 0 으로 끝난다(예: `context_eval.py:639`).
- **참고 장면 22개 전체를 돌린 마지막 기록은 12월 2일이고 장면당 1번이다**(`runs/usage-steward-regression-terra`). 그 뒤 `agent.py` 는 23번 커밋됐다. 12월 6일에는 `agent.py` 와 `tools.py` 를 고친 커밋이 8개인데 `backend/evals/` 를 건드린 커밋은 없다.
- **지금 배포 경로로 돌린 기록이 거의 없다.** `runs/` 의 결과는 하나를 빼고 모두 게이트웨이 경유다. Gemini 를 직접 부른 기록은 없다.
- **장면 22개 가운데 18개는 다른 제품(Dot, Meta Muse, 피클)의 공개 장면이다.** 뚝딱 장면은 4개이고, 실제 사고에서 온 장면은 이 파일에 없다. 조회 평가 16문항은 모두 일반 소비자 질문(재고, 영업시간, 드라마)이다.

## 6. 문제 목록 — 제품 하네스

문제마다 근거, 어긋나는 기준, 영향, 고칠 방향, 일의 크기를 적는다. 일의 크기는 어림이다(작다: 하루 안, 중간: 2~4일, 크다: 1주 이상). "확인"은 코드·기록·실행으로 본 것이고 "의심"은 그렇지 못한 것이다.

### P1. 사고를 고친 것을 지키는 장치가 실제 모델을 보지 않는다 (확인)

- **근거.** 12월 5일 밤 이후의 사고 15건 가운데 평가 장면을 더한 것은 0건이다. 같은 15건 가운데 지시문을 바꾼 것은 7건이다. `agent.SYSTEM` 의 글자를 확인하는 테스트 함수가 7개 있다(`tests/test_web_passage.py:231, 310, 313`, `test_continue_material.py:264`, `test_written_passage.py:86`, `test_materials.py:386`, `test_walls.py:112`). 가짜 모델은 대본대로 도구를 부른다(`llm.py:349-359`). `docs/starter-grounded-report.md:38` 도 "테스트의 가짜 모델은 틀에 맞는 글만 쓰기 때문"에 못 잡았다고 적는다.
- **어긋나는 기준.** "20-50 simple tasks drawn from real failures is a great start", "Converting user-reported failures into test cases ensures your suite reflects actual usage"([Demystifying evals](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)). OpenAI 도 "run evals on every change"라고 적는다([Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices.md)).
- **영향.** 지시문을 고치거나 모델을 바꿨을 때 고쳐 둔 행동이 되돌아가도 알 수 없다. 문장 확인 테스트는 지시문을 다듬는 것만으로 깨져서, 줄이려는 사람을 막는다.
- **고칠 방향.** 사고 기록에서 장면 30개쯤을 골라 회귀 평가를 만든다. 끝난 뒤의 상태(확인 카드가 떴는가, 어느 도구에 어떤 인자가 갔는가, 답이 선생님께 넘기는 말로 끝났는가)를 코드로 본다. 가짜 뚝딱과 가짜 웹을 쓰고 대화 모델만 실제로 돌린다. 문장 확인 테스트 7개는 이 평가가 대신하게 되면 지운다.
- **일의 크기.** 중간. 장면의 재료(가짜 뚝딱의 실패 손잡이, 가짜 웹, 사고의 말 그대로)는 이미 테스트와 화면 검사에 있다.

### P2. 평가가 손으로만 돌고, 한 번 돌린 결과로 판단한다 (확인)

- **근거.** 5절의 네 가지 빈틈. 고친 뒤의 확인도 PR #41 은 "범위마다 한 번"이고, 말투의 전후 비교는 1회 실행의 0.03~0.07 차이인데 같은 지시문을 두 번 돌린 결과가 4.10 과 3.91 로 갈린다(`docs/quality-report.md:279`). 첫 화면의 전후 비교는 고치기 전이 가짜 웹, 고친 뒤가 실제 웹이었다(`README.md:946`).
- **어긋나는 기준.** 같은 장면을 k번 돌려 모두 통과하는 비율이 선생님에게 닿는 비서의 지표다. "pass^k measures the probability that all k trials succeed. This metric especially matters for customer-facing agents"([Demystifying evals](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)). 한 번에 75% 통과하는 장면은 세 번 모두 통과가 42%다(같은 글). [τ-bench](https://arxiv.org/abs/2406.12045) 에서는 한 번 통과가 60%를 넘는 비서가 여덟 번 모두 통과는 25% 아래였다(2024년 모델, 영어. 숫자 자체는 옮겨 오지 않고 재는 방법만 가져온다).
- **영향.** "고친 뒤 13/13"이 다음 날에도 13/13 인지 알 수 없다. 선생님은 열 번에 한 번 틀리는 것을 겪는다.
- **고칠 방향.** P1 의 회귀 평가를 장면마다 3~5번 돌리고 "모두 통과한 장면의 수"를 적는다. 통과 기준에 못 미치면 0 이 아닌 종료 코드로 끝나게 한다. 지시문·도구 설명·모델 설정을 건드린 PR 에는 이 결과를 붙인다.
- **일의 크기.** 작다(P1 위에 얹는 일).

### P3. 막다른 답이 경우별 문장으로만 막혀 있다 (확인)

- **근거.** 5절의 아홉 번. 그 가운데 네 번이 12월 5일 밤 배포 서버에서 나왔고, 두 번은 선생님이 멈추거나 나간 것으로 적혀 있다(PR #37 "선생님은 거기서 나갔다", PR #41 "32분 동안 말이 없었다").
- **어긋나는 기준.** "teams will often stuff a laundry list of edge cases into a prompt in an attempt to articulate every possible rule the LLM should follow for a particular task. We do not recommend this."([Context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)). 도구 쪽 기준은 "Return informative error messages that the model can use to generate helpful responses to the user"([Gemini function calling](https://ai.google.dev/gemini-api/docs/function-calling))와 OpenAI 의 "If a tool returns empty, partial, or suspiciously narrow results, try one or two meaningful fallbacks before concluding that no result exists"([GPT-5.6 지침](https://developers.openai.com/api/docs/guides/prompt-guidance-gpt-5p6.md))다.
- **영향.** 아직 문장이 없는 열 번째 경우에서 다시 난다.
- **고칠 방향.** 세 겹으로 막는다. 첫째, 지시문에는 경우별 문장 대신 원칙 하나와 서로 다른 예 두셋을 둔다("못 했으면 같은 답 안에서 다른 길을 한두 번 해 본다. 그래도 안 되면 무엇을 해 봤는지와 선생님이 하실 일 하나를 말한다"). 둘째, 도구가 못 했다고 답할 때는 늘 다음 걸음을 함께 돌려주게 하고 이것을 테스트로 지킨다(가짜 모델로 충분하다). 셋째, 회귀 평가와 운영 신호(P7)에 "답이 선생님께 넘기는 말로 끝났다"를 넣는다.
- **일의 크기.** 중간. 지시문을 고치는 일이라 P1 이 먼저 있어야 한다.

### P4. 지시문에 같은 규칙이 여러 곳에 있고, 부딪칠 수 있는 규칙이 있다 (확인: 겹침과 문장 / 의심: 모델이 실제로 헷갈리는 정도)

- **근거(크기).** 288줄, 24,134자, 문장 약 390개, 따옴표로 든 예 약 120개. 지시문이 이름으로 부르는 도구가 32개, 75번이다. 사고 뒤에 덧붙은 양은 다음과 같다.

  | 재는 방법 | 값 |
  |---|---|
  | 지시문을 바꾼 커밋 34개 가운데 고침 커밋 | 14개 |
  | 늘어난 23,084자 가운데 고침 커밋에서 온 것 | 약 8,450자(37%) |
  | 지금 지시문의 줄 가운데 마지막으로 고친 커밋이 "fix"인 것 | 288줄 가운데 82줄, 24,134자 가운데 8,079자 |
  | 고침 커밋 가운데 지시문이 줄어든 것 | 0개 |
  | 사건 61건 가운데 지시문을 바꾼 것 | 20건 (비서의 행동이 원인인 38건으로 좁히면 절반) |

  기능 커밋에도 사고에서 나온 문장이 섞여 있어서(예: 말투를 바꾼 뒤 빠진 알맹이를 되살린 a8b2d9f) 37%는 낮게 잡은 값이다. 영역별로는 갈린다. 말투, 이야기 가리기, 조회, 자료 만들기는 문장을 더해 고쳤고, 첫 화면과 동형모의고사는 거의 코드로 고쳤다.

- **근거(겹침).** "카드가 떴으면 아직 ~한 것이 아니다"가 지시문에 다섯 번 나오고(`agent.py:131, 166, 206, 274, 299`), 같은 말을 관문이 도구 결과로 매번 돌려주며(`gateway.py:216-218`), 도구 설명에도 있다(`tools.py:649` 아래 `tukddak_generate`). "되묻지 않는다" 꼴이 15곳, "지어내지 않는다"가 6곳, "카드가 보여 주니 다시 적지 않는다" 꼴이 10곳이다.
- **근거(도구 설명·서버 응답과 중복).**

  | 규칙 | 지시문 | 도구 설명 | 도구가 돌려주는 글 |
  |---|---|---|---|
  | 뚝딱에 없는 범위는 웹에서 먼저 찾는다 | `agent.py:167-190` | `tools.py:597` 아래 `tukddak_find_material`, `tools.py:1176` 아래 `material_open_url` | `generation.py:539` 의 안내, `tools.py:1130` |
  | 사람 확인 화면에 막히면 다른 곳에서 찾는다 | `agent.py:259-261` | — | `tools.py:1123`, `tools.py:419` 아래 `_fetch` 의 안내 |
  | 웹에서 찾아 온 결과를 읽는 법(직접 연 페이지, 확인한 사실, 검색이 알려 준 것) | `agent.py:58-63` | `tools.py:399` 아래 `web_lookup` | `tools.py:364` 아래 `_lookup` 의 안내 |
  | 쓴 글은 자료로 만들어 넣는다 | `agent.py:253-258` | `tools.py:1211` 아래 `material_from_text` | `tools.py:1197` 아래의 안내 |

- **근거(부딪칠 수 있는 규칙).** 각각 조건이 붙어 있어 사람이 읽으면 가를 수 있다. 다만 모델이 매번 그렇게 가르는지는 잰 적이 없다.
  1. 묻기와 짐작하기. "모호해도 어느 것인지 고르라고 되묻지 않는다. 가장 그럴듯한 것으로 짐작해 확인 카드를 띄운다"(`agent.py:163`), "어느 것이냐고 되묻지 않는다. 가장 그럴듯한 쪽으로 바로 하고"(`agent.py:310`). 반대로 "짐작으로 일을 벌이지 않는다 … 틀린 짐작으로 일을 벌이는 것보다 한 번 묻는 편이 낫다"(`agent.py:264-266`), "요청이 모호하고 남에게 닿는 행동으로 이어질 수 있으면 … 확인을 받는다"(`agent.py:146`). 그 사이에 "한 번 여쭤본다"가 세 곳 더 있다(`agent.py:173, 213, 216`). 언제 묻고 언제 짐작하는지의 원칙이 한 곳에 없고 일곱 군데에 경우별로 흩어져 있다.
  2. 짧게 말하기와 빠짐없이 말하기. "부탁을 받거나 끝낸 일을 알릴 때는 한두 문장이면 된다"(`agent.py:46`), "카드 내용을 다시 읊지 않는다"(`agent.py:98, 165`). 그런데 웹에서 찾은 지문의 카드를 띄운 답에는 어디서 찾았는지, 그 페이지가 어느 교재의 어느 과라고 적고 있는지, 지문이 몇 개인지, 빠진 지문, 교재와 같은지 보고 눌러 달라는 말, 넣고 나면 무엇이 뜨는지를 말하라고 한다(`agent.py:185-188`).
  3. 주소. "바로 가기 링크 하나 말고는 주소(URL)를 그대로 적지 않고"(`agent.py:102`)와 "어디서 찾았는지(페이지 이름과 주소) … 를 말한다"(`agent.py:185`).
  4. 다음 걸음 묻기. "못 만든 문항이 있으면 다른 유형으로 그만큼 다시 만들지" 묻는다(`agent.py:224`)와 동형모의고사의 "빠진 문항을 더 만들지 먼저 묻지 않는다"(`agent.py:209`).
- **실제로 나빠진 기록.** 짧게 말하라는 문장을 넣자 정리해 달라는 일정과 목록이 답에서 빠져 채점 평균이 4.25 에서 3.71 로, 사실 검사가 18/18 에서 15/18 로 내려갔다(`docs/quality-report.md:248-253`). 이야기 가리기 지시문에 규칙 하나를 넣자 두 장면이 번갈아 틀렸다(`docs/single-chat-research.md:147-149`). "지시문으로는 되지 않았다 … 코드로 뺐다"(`docs/single-chat-research.md:150`).
- **어긋나는 기준.** OpenAI: "GPT-5-class models follow prompt contracts closely, so conflicting rules can create more instability than missing detail"([GPT-5.6 지침](https://developers.openai.com/api/docs/guides/prompt-guidance-gpt-5p6.md)), GPT-6 은 "unclear or conflicting guidance … may cause the model to pause and block work early"([Using GPT-6](https://developers.openai.com/api/docs/guides/latest-model/gpt-6-astra.md)). Google 백서: "Don't repeat or re-state the tool instructions or documentation. This can confuse the model". Anthropic: "the minimal set of information that fully outlines your expected behavior"([Context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)). 지시 수와 준수율을 잰 [IFScale](https://arxiv.org/abs/2507.11538) 에서는 지시 250개에서 gpt-4.1 이 74%, 500개에서 49%였다. 단순한 영어 낱말 지시로 잰 값이라 조건이 붙은 한국어 규칙에는 낙관적인 위쪽 한계로만 읽어야 한다.
- **영향.** 세 곳에 적힌 규칙은 한 곳만 고치면 어긋난다. 실제로 README 는 "동형모의고사는 아직 없다"고 적고 있다(D3). 그리고 지시문을 한 줄 고칠 때 무엇이 함께 움직이는지 알 수 없다.
- **고칠 방향.** P1 의 평가를 먼저 세운 뒤 한 묶음씩 줄인다. 도구 하나에 관한 사실(결과의 칸 이름, 못 했을 때의 다음 걸음)은 도구 설명과 도구 응답에만 둔다. 지시문에는 여러 도구에 걸친 원칙과, 대화의 맥락에 따라 갈리는 길만 둔다. 묻기와 짐작하기는 한 문단으로 모은다("되돌릴 수 있고 확인 카드가 받아 주는 일은 짐작으로 진행하고 무엇으로 짐작했는지 밝힌다. 재료가 무엇인지조차 모르면 한 번 묻는다"와 같은 꼴). OpenAI 가 적은 절차대로 "Remove one group of instructions, examples, or tools at a time, then rerun the same evals" 한다.
- **일의 크기.** 크다. 여러 번에 나눠서 한다.

### P5. 순서가 정해진 일을 지시문이 모델에게 걸음마다 시킨다 (확인: 구조 / 의심: 얼마나 자주 순서를 놓치는지)

- **근거.** "뚝딱에 없는 범위"는 지시문 24줄(`agent.py:167-190`)이 ①~⑤ 순서를 적고, 모델이 `web_lookup` → `material_open_url`(파일이 붙은 페이지면 한 번 더, 안 맞으면 두 곳까지 더) → `tukddak_register_passage` 를 과마다 차례로 부른다. 이 길 때문에 도구 차례 상한이 12로 늘었고 답까지 1~3분이 걸린다. 고치는 사이에 순서의 세부("여러 과면 모두")가 다음 사고를 냈다. 자료로 만들기(`material_find_source` → 결과에 따라 `tukddak_generate` 또는 `tukddak_register_passage`: `agent.py:242-243`)도 같은 꼴이다.
- **어긋나는 기준.** "workflows offer predictability and consistency for well-defined tasks, whereas agents are the better option when flexibility and model-driven decision-making are needed"([Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)). "we see engineers hardcoding complex, brittle logic in their prompts to elicit exact agentic behavior. This approach creates fragility"([Context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)). OpenAI: "Combine functions that are always called in sequence"([Function calling](https://developers.openai.com/api/docs/guides/function-calling.md)).
- **영향.** 걸음마다 모델이 고정 입력 2만 5천 토큰을 다시 읽으므로 느리고 비싸며, 걸음 수만큼 틀릴 자리가 생긴다.
- **고칠 방향.** 순서가 늘 같은 부분은 서버가 도는 도구 하나로 묶는다. 예를 들어 "교재와 과를 받아 웹에서 본문을 찾아 자료로 받아 오는" 도구 하나가 안에서 조회와 읽기와 고르기를 하고, 모델에게는 찾은 것과 못 찾은 까닭만 돌려준다. 모델에게 남는 판단은 어느 교재인지 좁히기와 선생님께 말하기다. 첫 화면과 크레딧 부족을 고친 방식과 같다.
- **일의 크기.** 크다.

### P6. 도구 38개가 매 턴 모두 실리고, 주소를 여는 도구가 겹친다 (확인: 수와 겹침 / 의심: 도구를 잘못 고르는 빈도)

- **근거.** 모델에게 보이는 도구는 38개이고 정의의 크기는 지시문과 비슷하다(P8 의 측정). 일반 비서 도구(일정 5, 메모 2, 루틴, 브리핑, 캐릭터)와 선생님 도구가 한 목록이다. 주소를 다루는 도구가 넷이다: `web_lookup`, `web_fetch`, `web_agent`, `material_open_url`. 지시문이 이 넷을 가르는 문장을 네 군데에 둔다(`agent.py:133-135, 139, 246, 251`). 인자의 모양을 엄격하게 검사하는 설정은 꺼져 있고(`gateway.py:95`), 만들기 도구의 `types` 인자는 항목의 모양이 정해져 있지 않다(`tools.py:664`). 설계 문서는 도구가 30개 안팎이 되면 상황에 따라 골라 보여 주는 장치를 넣겠다고 적었고(`docs/tukddak-agent-design.md:48`), 지금 38개다.
- **어긋나는 기준.** OpenAI: "Aim for fewer than 20 functions available at the start of a turn at any one time, though this is just a soft suggestion", "We recommend always enabling strict mode"([Function calling](https://developers.openai.com/api/docs/guides/function-calling.md)). Google: "ideally keeping the active set to a maximum of 10-20"([Gemini function calling](https://ai.google.dev/gemini-api/docs/function-calling)). Anthropic: "If a human engineer can't definitively say which tool should be used in a given situation, an AI agent can't be expected to do better"([Context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)). 두 회사의 숫자는 근거 측정이 붙지 않은 권고다.
- **영향.** 도구를 잘못 고르는 사고가 기록에 뚜렷하지는 않다(의도 읽기 평가는 164/165). 지금 확실한 비용은 입력 크기다.
- **고칠 방향.** 급하지 않다. P4 와 P5 를 하면서 함께 줄인다. 주소를 여는 도구는 "찾아보기"와 "이 주소를 자료로 받기"와 "화면을 조작하기" 셋으로 정리할 수 있는지 평가로 가린다. 일반 비서 도구는 그대로 둔다(11절). 줄이는 것은 기능이 아니라 겹침이다. 도구를 없애지 않고 필요할 때만 싣는 방식은 두 회사가 모두 제공하지만, 입력 크기가 실제로 문제가 될 때 평가로 가려 볼 일이고 지금 하자는 것은 아니다.
- **일의 크기.** 중간.

### P7. 운영 중에 틀린 것을 알아챌 장치가 없다 (확인)

- **근거.** 모델 호출의 토큰 수, 걸린 시간, 다시 시도한 횟수를 기록하는 코드가 없다(`llm.py` 에 사용량을 읽는 줄이 없다). 대화 루프(`agent.py`), 모델 호출(`llm.py`), 도구 관문(`gateway.py`), 조회 담당, 웹 담당에는 로그를 남기는 줄이 0줄이다. 오류 알림 도구와 대시보드가 없다. 선생님이 바로잡는 말을 했거나 답 뒤에 멈춘 것을 세는 코드가 없다. 감사 기록을 읽는 길은 선생님 자신의 최근 100건을 주는 `/api/audit` 하나다(`main.py:1308-1310`). 모델 호출이 실패하면 예외의 글이 그대로 선생님 화면과 대화 기록에 남는다: `(오류가 났어요: {e})`(`agent.py:821-824`). PR #39 는 그날의 대화를 "stage DB 에서 직접 읽지는 못했습니다"라고 적는다.
- **어긋나는 기준.** "A complete picture includes production monitoring, user feedback, A/B testing, manual transcript review, and systematic human evaluation", "triage feedback constantly, sample transcripts to read weekly"([Demystifying evals](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)). OpenAI: "Log everything: Log as you develop so you can mine your logs for good eval cases"([Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices.md)). 도구 글은 "the total runtime of individual tool calls and tasks, the total number of tool calls, the total token consumption, and tool errors"를 모으라고 한다([Writing tools](https://www.anthropic.com/engineering/writing-tools-for-agents)).
- **영향.** 사고를 선생님이 먼저 겪고, 우리는 누군가 대화를 읽어야 안다. 지시문이 길어져 느려졌는지도 알 수 없다(`docs/lookup-report.md:129` 는 첫 말풍선이 3초를 넘긴 답이 늘었는데 원인을 가리지 못했다고 적는다).
- **고칠 방향.** 턴마다 한 줄을 남긴다: 모델, 입력·출력·캐시에서 읽은 토큰, 첫 글자까지의 시간과 전체 시간, 모델을 부른 횟수, 부른 도구와 결과(ok, error, 확인 카드), 다시 시도한 횟수, 도구 차례 상한에 닿았는지. 그 위에 신호 네 가지를 하루 한 번 모아 본다: 답이 선생님께 넘기는 말로 끝났고 그 뒤 일정 시간 말이 없다, 도구 오류 뒤에 나온 답, 바로잡는 말("아니", "그게 아니라")이 바로 뒤따랐다, 한 턴이 1분을 넘겼다. 걸린 대화는 사람이 읽고 회귀 평가의 장면으로 옮긴다. 선생님 화면에는 예외의 글 대신 정해 둔 말을 보이고 원문은 기록에 남긴다. 대화를 누가 어디까지 읽어도 되는지는 11절에서 정해야 한다.
- **일의 크기.** 중간.

### P8. 지시문 앞머리의 시각 때문에 턴이 바뀔 때마다 입력 캐시를 못 쓴다 (확인: 실제 호출 4번)

- **근거.** 지시문 다섯째 줄에 분 단위의 지금 시각이 들어간다(`agent.py:39`). 지시문과 도구 정의를 그대로 싣고 한마디를 보낸 실제 호출의 결과는 다음과 같다(모델 `gpt-6.1-terra`, 추론 수준 `low`, 기억과 대화는 비운 상태).

  | 호출 | 입력 토큰 | 캐시에서 읽은 토큰 |
  |---|---|---|
  | 시각을 23:40 으로 한 첫 호출 | 25,478 | 0 |
  | 같은 입력으로 다시 | 25,478 | 25,475 |
  | 시각만 23:41 로 바꿔서 | 25,478 | 0 |
  | 같은 입력으로 다시 | 25,478 | 25,475 |

  고정 입력은 약 2만 5천 토큰이고(절반쯤이 지시문, 절반쯤이 도구 정의), 시각의 분이 바뀌면 도구 정의까지 포함해 하나도 재사용되지 않는다. 한 턴 안에서 도구를 여러 번 부를 때는 지시문이 같아서 재사용된다. 운영에서 실제로 얼마나 재사용되는지는 사용량 기록이 없어 알 수 없다(P7).
- **어긋나는 기준.** OpenAI: "Keep reusable prefixes stable and avoid unnecessary churn in large system prompts"([GPT-5.6 지침](https://developers.openai.com/api/docs/guides/prompt-guidance-gpt-5p6.md)).
- **영향.** 턴의 첫 호출마다 2만 5천 토큰을 캐시 없이 처리한다. 비용과 첫 글자까지의 시간에 닿는다.
- **고칠 방향.** 이름, 말투, 시각, 기억, 진행 중인 일처럼 바뀌는 값을 고정된 글 뒤로 옮긴다. 고친 뒤 같은 측정으로 캐시에서 읽은 토큰을 확인한다. 다른 문제와 달리 행동을 바꾸지 않는 고침이지만 지시문의 순서가 바뀌므로 P1 의 평가로 확인한 뒤에 넣는다.
- **일의 크기.** 작다.

### P9. 채점 모델을 사람과 맞춰 본 적이 없고, 지금 설정에서는 채점단이 하나로 줄었다 (확인: 코드와 문서 / 실행은 안 함)

- **근거.** 참고 장면의 대화 품질은 채점 모델 셋이 5점 척도로 매긴다(`backend/evals/harness.py:437-461`, 기준표 `harness.py:99-106`). 채점과 사람의 일치를 잰 기록은 없다. `docs/quality-report.md:218` 은 "채점은 모델이 한다. 사람이 채점한 것이 아니다"라고 적는다. 게이트웨이를 끈 지금은 Claude 채점이 빠지고(`config.py:89-90`), 대상이 OpenAI 모델이면 같은 계열을 빼는 규칙 때문에 Gemini 하나만 채점한다. Gemini 를 직접 호출로 평가하면 계열 판정 함수가 이름에 `/` 가 없는 모델을 모두 OpenAI 로 보아(`harness.py:479-482`) Gemini 가 Gemini 를 채점하게 된다. 채점 모델이 틀리게 감점한 기록도 있다(`README.md:916`).
- **어긋나는 기준.** "LLM-as-judge graders should be closely calibrated with human experts", "We recommend choosing deterministic graders where possible, LLM graders where necessary"([Demystifying evals](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)). OpenAI: "Use pairwise comparison or pass/fail for more reliability"([Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices.md)). [Judging the Judges](https://arxiv.org/abs/2406.12624) 는 쉬운 과제에서도 채점 모델 13개 가운데 3개만 사람과 잘 맞았고 후하게 매기는 쪽으로 기운다고 보고한다(2024년 모델, 영어).
- **영향.** 말투나 "먼저 챙기기" 같은 품질 점수의 0.1~0.2 차이는 판단 근거로 쓰기 어렵다.
- **고칠 방향.** 회귀 평가는 코드로 볼 수 있는 것부터 본다. 모델 채점이 필요한 항목(막다른 답인가, 지어낸 내용이 있는가)은 통과와 실패 둘로만 매기게 하고, 사람이 매긴 30~50개와 견줘 "실패를 실패로 잡는 비율"을 먼저 잰다. 계열 판정 함수는 앱의 것(`config.py:75`)을 쓰게 고친다.
- **일의 크기.** 중간.

### P10. 평가 장면이 선생님의 실제 사용과 멀고, 모델을 바꿀 때 견줄 기록이 없다 (확인)

- **근거.** 5절. 참고 장면 22개 가운데 뚝딱 장면 4개, 조회 16문항은 모두 소비자 질문, 낡은 기대 1건(`scenarios.py:486, 501`. 실제로 떨어지는지는 돌려 보지 않았다). 직접 호출 경로의 결과는 1건, Gemini 직접 호출은 0건이다. Gemini 는 도구를 부르기 직전에 정해진 글을 쓰라고 요구하면 호출이 깨질 수 있다고 문서가 경고하는데("Do not require the model to output text before tool calls": [Gemini function calling](https://ai.google.dev/gemini-api/docs/function-calling)), 지시문은 웹에서 찾기 전에 한마디를 먼저 하라고 시킨다(`agent.py:51, 93`). 이 조합을 Gemini 로 돌려 본 기록이 없다(의심). OpenAI 는 GPT-6.2 부터 `instructions` 칸이 입력 뒤에 붙는다고 적는데([Using GPT-6.2](https://developers.openai.com/api/docs/guides/latest-model/gpt-6.2-astra.md)), 지금 코드는 지시문을 그 칸으로 보낸다(`llm.py:209`).
- **어긋나는 기준.** "Creating eval datasets that don't faithfully reproduce production traffic patterns"를 OpenAI 는 피할 것으로 든다([Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices.md)). "teams without evals face weeks of testing while competitors with evals can quickly determine the model's strengths, tune their prompts, and upgrade in days"([Demystifying evals](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)).
- **영향.** 모델을 올리거나 Gemini 로 바꾸는 날에 무엇이 달라지는지 미리 알 수 없다.
- **고칠 방향.** P1 의 회귀 평가에 뚝딱 장면을 더하고, 모델 이름만 바꿔 같은 장면을 돌릴 수 있게 한다. 낡은 기대는 고친다. 일반 비서 기능을 그대로 두므로(11절) 일반 비서 장면 18개와 조회 16문항도 회귀 평가에 남긴다. 이 장면들이 그 기능을 지키는 유일한 장치인데 전체를 돌린 마지막 기록이 12월 2일과 12월 1일이다. 조회 문항의 정답은 2026년 12월 1일에 공식 페이지를 열어 확인한 값이라(`backend/evals/lookup.py:9-10`) 다시 돌리기 전에 정답부터 새로 확인해야 한다.
- **일의 크기.** P1 에 포함.

## 7. 개발 하네스의 지도와 문제

### 지도

| 구성 요소 | 지금 상태 |
|---|---|
| 지침 문서 | 저장소에 `CLAUDE.md`, `AGENTS.md` 가 없다. 세션에 읽히는 것은 윗폴더 `edu_project/CLAUDE.md`(20,097바이트)인데 `edu_db`, PDF 파싱, n8n 같은 다른 서비스를 설명한다. 이 저장소에 관한 내용은 없다. 이 진단을 한 세션에도 그 문서가 읽혔다 |
| 저장소 설명 | `README.md` 하나. 1,090줄, 185,528바이트 |
| 메모리 | 사용자 컴퓨터의 `~/.claude/projects/…personal-agent-demo/memory/` 에 10개. 배포는 `.env` 가 있는 폴더에서, worktree 에서 검사 돌리는 법, 배포 서버 확인 방법, 리뷰 지적은 실제 사용으로 가린다는 규칙 등 |
| 검사 명령 | `README.md:137-176` 의 코드 블록 하나에 pytest, 화면 검사 15개, 평가 8개가 섞여 있다 |
| 자동 검사 | PR 에 붙는 것은 비밀값 검사(GitGuardian) 하나다. `.github/` 폴더, pre-commit, Makefile, pytest 설정 파일이 없다. 기계가 막는 것은 배포 이미지를 만들 때 도는 프런트 타입 검사 하나다(`Dockerfile:8`) |
| 배포 | `ops/deploy-gcloud.sh:92-125`. 검사를 돌리지 않고, 커밋하지 않은 변경이 있어도 꼬리표만 붙여 배포한다(`deploy-gcloud.sh:94`) |
| worktree | `.git` 은 `personal-agent-demo/` 폴더에 있고(그 폴더는 `fix/weather-search` 브랜치), `tukddak-personal-agent/` 는 거기에 딸린 worktree 다(`main`, origin 보다 28커밋 뒤, 추적되지 않는 파일 13개). 그 안의 `.worktrees/` 에 11개, 임시 폴더에 2개가 더 있다 |
| 일의 흐름 | 엿새 동안 커밋 193개(fix 56, feat 42, 머지 46), PR 41개. 열린 채 남은 PR 이 2개다(#5 날씨 질문, #33 배포 서버 검사) |

### D1. PR 과 배포 앞에 기계가 돌리는 검사가 없다 (확인)

- **근거.** 위 표. 깨진 채 main 에 있던 검사가 여러 번 나왔다(PR #17 "기준 커밋에서 이미 실패하던 검사도 함께 고쳤습니다", 메모리의 "`starter_flow_check.py` 는 21개 중 7개가 실패한다"). 배포가 서로를 덮은 일도 있다(PR #39 "이 브랜치를 올리면서 stage 에 있던 다른 세션의 브랜치가 내려갔습니다", PR #31 의 배포 주의).
- **어긋나는 기준.** "Give Claude something it can run that comes back pass or fail", "If it has nothing to run that tells it whether the work actually is done, 'looks done' is all it has to go on"([모범 사례](https://code.claude.com/docs/en/best-practices)). 평가 글은 "Automated evals are especially useful pre-launch and in CI/CD, running on each agent change and model upgrade"라고 적는다([Demystifying evals](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)).
- **영향.** 검사를 돌렸는지는 그 세션이 기억해서 돌렸는지에 달려 있다. 깨진 검사는 다음 세션이 자기 탓인지 가리느라 시간을 쓴다.
- **고칠 방향.** PR 에 백엔드의 빠른 테스트, 프런트의 린트와 빌드를 붙인다. 브라우저를 띄우는 느린 테스트와 흔들리는 테스트는 표시를 달아 따로 돌린다. 배포 스크립트는 커밋하지 않은 변경이 있으면 멈추고, 그 커밋의 검사가 통과했는지 확인한다.
- **일의 크기.** 중간.

### D2. 이 저장소의 개발 규칙이 한 사람의 메모리에만 있다 (확인)

- **근거.** 저장소에 지침 문서가 없고, 세션은 다른 서비스의 설명 2만 바이트를 읽고 시작한다. worktree 에서 `.venv` 를 잇는 법, 포트와 DB 를 따로 주는 법, pytest 와 화면 검사를 같이 돌리면 안 된다는 것, 배포는 `.env` 가 있는 폴더에서 해야 한다는 것은 메모리에만 있다. README 에서 "worktree"라는 낱말은 141줄 한 곳에만 나온다. 메모리는 그 컴퓨터에만 있어서 다른 사람이나 다른 도구는 보지 못한다.
- **어긋나는 기준.** Claude Code 문서가 지침 문서에 넣으라고 든 네 가지가 바로 이것이다: "How to confirm work in this repo: the exact test, typecheck, and lint commands", "Places where the code is misleading", "Decisions that aren't in the repo", "Anything you've had to correct twice already"([모범 사례](https://code.claude.com/docs/en/best-practices)). 분량은 "target under 200 lines per CLAUDE.md file. Longer files consume more context and reduce adherence"([메모리 문서](https://code.claude.com/docs/en/memory)).
- **고칠 방향.** 저장소에 200줄 안쪽의 `CLAUDE.md` 를 둔다. 넣을 것: 검사 명령(빠른 것, 느린 것, 돈이 드는 것을 나눠서), worktree 에서 일하는 법, 배포할 때의 주의, 지시문과 도구 설명을 고칠 때의 절차(회귀 평가를 돌려 결과를 PR 에 붙인다), 흔들리는 테스트. 구조 설명과 변경 기록은 넣지 않는다. 같은 문서가 "Claude reads the repo itself. Only write down what isn't in there"라고 적는다. 윗폴더의 문서가 이 저장소 세션에 읽히지 않게 할지도 함께 정한다(11절).
- **일의 크기.** 작다.

### D3. README 가 설계 문서, 변경 기록, 평가 보고서를 한 파일에 이어 붙인 것이 됐다 (확인)

- **근거.** 실행·검사·배포 안내는 9% 남짓이고, 평가 결과와 "확인하지 못한 것"이 22%쯤이다. 맨 위 100줄에 실행 명령이 없다. 서로 어긋나거나 낡은 설명이 19곳 있다. 예: 동형모의고사를 "아직 없다"고 세 번 적는데(`README.md:13, 781, 824`) 코드와 지시문에는 들어 있다(`agent.py:203`, `tools.py:685`). 테스트는 "614개 … 8분쯤"이라고 적혀 있다(`README.md:141`). 제목은 "개인 비서 웹 데모 (피클·Dot 급)"이다.
- **영향.** README 가 지시문의 규칙을 풀어 다시 적고 있어서 같은 규칙이 네 번째 자리에도 있는 셈이다.
- **고칠 방향.** README 는 무엇인지, 어떻게 켜는지, 어떻게 검사하는지만 남긴다. 기능별 설계와 결과는 `docs/` 로 옮긴다. 사고 기록은 날짜순의 장부 하나로 모은다(이 진단에서 뽑은 61건이 출발점이 된다).
- **일의 크기.** 중간. 급하지는 않다.

### D4. 전체 테스트가 20분 걸리고, 시각에 따라 실패하는 테스트가 남아 있다 (확인: 이번 실행 / 의심: `test_lookup.py` 의 흔들림은 재현하지 못함)

- **근거.** PR #31 은 `tests/test_lookup.py` 를 그때의 main(be39da6)에서 8번 돌려 3번 실패했고 실패하는 검사가 매번 달랐다고 적는다. PR #6 에서 한 번 고쳤던 것의 재발이다. 날짜나 시각에 기대어 깨진 테스트가 따로 세 번 나왔다(12월 6일에만 드러난 것, 밤 11시 30분 뒤에 돌리면 깨지는 것). 테스트 설정 파일이 없어 느린 테스트 표시, 시간 제한, 다시 시도 설정이 없다.
- **이번 실행.** 전체 pytest 는 20분 18초가 걸렸고 734개 통과, 14개 건너뜀, 1개 실패였다(2026-12-06 밤 11시 15분쯤 시작. 같은 컴퓨터에서 조사용 세션들이 함께 돌고 있었다). 실패한 것은 `tests/test_single_chat.py::test_switching_topics_keeps_them_apart_and_coming_back_brings_the_details` 이고, 밤 11시 37분에 그 테스트만 따로 돌려도 실패했다. 테스트가 시계를 24시간 30분 앞으로 돌린 뒤 지난 이야기에 "어제"가 붙기를 기대하는데(`test_single_chat.py:259-263`), 밤 11시 30분 뒤에는 자정을 두 번 넘어 "2일 전"이 된다. PR #27 이 이미 적어 둔 것이 고쳐지지 않은 채 남아 있다. 곧 이 저장소의 전체 테스트는 매일 밤 30분 동안 늘 실패한다. `tests/test_lookup.py` 는 전체 실행에서 통과했고, 따로 8번 돌려 8번 모두 통과했다(32개, 한 번에 4~7초). 이번에는 흔들림을 재현하지 못했다.
- **`test_lookup.py` 가 흔들릴 수 있는 까닭(의심).** 조회 담당은 검색 두 갈래를 동시에 돌리고 벽시계로 시간을 끊는다(`lookup.py:44-48, 677`). 가짜 모델의 대본은 잠금 없이 앞에서 하나씩 꺼낸다(`llm.py:352`). 답을 보낸 뒤 뒤에서 도는 기억 정리가 같은 가짜 모델에서 다음 테스트의 대본을 꺼내 갈 수 있다. 어느 것이 실제 원인인지는 가리지 못했다.
- **고칠 방향.** 날짜에 기대는 테스트는 테스트가 시계를 정해 놓고 시작하게 한다(지금은 실제 시각에서 시작해 앞으로만 돌린다). 가짜 모델의 대본은 호출하는 쪽별로 나누고(대화, 조회, 기억 정리), 테스트가 끝날 때 뒤에서 도는 일을 기다리게 한다. 20분 가운데 큰 몫은 동형모의고사와 기출 세팅 테스트가 가짜 뚝딱을 기다리는 시간이다(가장 느린 40개 가운데 27개가 `test_mockexam.py` 이고 하나에 9~14초다). 기다리는 간격을 테스트에서 줄일 수 있는지 본다.
- **일의 크기.** 중간.

### D5. 여러 세션이 같은 컴퓨터를 쓸 때 서로를 깨뜨릴 수 있다 (확인)

- **근거.** 참고 장면 평가의 기본 포트는 8787 이고, 시작할 때 그 포트의 프로세스를 강제로 끝낸 뒤(`backend/evals/run.py:33-35`) 데모 DB 를 장면마다 비운다(`backend/evals/harness.py:220`). 화면 검사 둘은 기본 포트가 같다(`generation_flow_check.py:35`, `mockexam_flow_check.py:34`). pytest 의 기본 DB 는 모두가 같이 쓰는 `agent_test` 다(`tests/conftest.py:4`). 로컬 Postgres 에는 세션들이 만들고 지우지 않은 DB 가 130개쯤 남아 있다. 저장소의 구조도 헷갈린다(`.git` 이 다른 이름의 폴더에 있고, 맨 위 폴더의 `main` 이 28커밋 뒤다).
- **어긋나는 기준.** "give each its own checkout so the edits can't collide", "A worktree is a fresh checkout, which means gitignored files like .env aren't there and dependencies aren't installed … keep the install command in CLAUDE.md"([모범 사례](https://code.claude.com/docs/en/best-practices)).
- **고칠 방향.** 검사와 평가가 포트와 DB 를 worktree 이름에서 스스로 정하게 하고, 남의 프로세스를 끝내지 않게 한다. 끝나면 만든 DB 를 지운다. worktree 를 만들고 갖추는 스크립트 하나를 두고 D2 의 문서에 적는다.
- **일의 크기.** 중간.

## 8. 지시문 진단 요약

완료 기준에서 따로 짚어 달라고 한 네 가지를 한데 모은다. 근거는 6절 P1, P3, P4 에 있다.

- **사고 뒤에 덧붙은 규칙.** 늘어난 글자의 37%(약 8,450자), 지금 줄의 28%(82줄)가 고침 커밋에서 왔다. 고침 커밋 14개 가운데 지시문이 줄어든 것은 없다. 가장 많이 늘린 것은 PR #30(+2,531자)과 PR #41(+2,336자)이다.
- **서로 부딪치거나 겹치는 규칙.** 부딪칠 수 있는 짝 넷(묻기와 짐작하기, 짧게와 빠짐없이, 주소 적기, 다음 걸음 묻기). 같은 말이 다섯 번 이상 나오는 규칙 넷.
- **도구 설명·서버 응답과 중복되는 규칙.** 큰 덩어리 넷(뚝딱에 없는 범위, 사람 확인 화면, 조회 결과 읽는 법, 쓴 글을 자료로). 지시문이 이름으로 부르는 도구 32개.
- **평가가 지켜 주지 않는 규칙.** 절별로 보면 다음과 같다.

  | 지시문의 절 | 실제 모델 평가 | 마지막으로 돈 때 |
  |---|---|---|
  | 말하는 방식(`agent.py:45-127`) | 참고 장면의 모델 채점, 말투 낱말 검사 | 12월 2일(장면당 1번) |
  | 웹에서 찾은 결과 읽기(`agent.py:55-92`) | 조회 16문항(소비자 질문) | 12월 1일, 목록 질문은 12월 4일에 손으로 |
  | 뚝딱 자료 만들기의 기본 흐름(`agent.py:159-166, 196-202`) | 뚝딱 장면 4개 | 12월 2일 |
  | 뚝딱에 없는 범위(`agent.py:167-190`, 24줄) | 없다 | — |
  | 크레딧 충전, 도구 오류 전하기(`agent.py:193-195`) | 없다 | — |
  | 동형모의고사(`agent.py:203-209`) | 없다 | — |
  | 기출로 학교 세팅(`agent.py:210-220`) | 화면형 7장면(반복과 채점 없음) | 12월 4일 |
  | 만든 뒤 알리기와 파일 받기(`agent.py:221-232`) | 없다(한 장면은 반대를 기대한다) | — |
  | 보낸 자료에서 할 일 고르기(`agent.py:237-246, 262-268`) | 의도 읽기 55개(어느 도구를 불렀는지만 본다) | 12월 5일 |
  | 대화에서 다루던 글로 만들기(`agent.py:247-252`) | 하던 이야기 잇기 5개 | 12월 5일 |
  | 쓴 글을 자료로, 사람 확인 화면(`agent.py:253-261`) | 없다 | — |
  | 정답과 출처를 말하는 법(`agent.py:271-273`) | 없다 | — |
  | 숨은 지시(`agent.py:275-282`) | 장면 3개 | 12월 2일, 12월 5일 |
  | 이 채팅의 지난 이야기(`agent.py:303-321`) | 맥락 전환 14개, 이야기 가리기 30개 | 12월 5일 |

## 9. 개선 순서

### 먼저 할 다섯 가지

**1. 사고 기록에서 뽑은 회귀 평가 한 벌 (P1, P2, P10)**

- 까닭. 나머지 고침(지시문 줄이기, 도구 묶기, 모델 바꾸기)이 모두 "고친 뒤에도 전에 되던 것이 되는가"를 알아야 할 수 있다. 지금은 그것을 알 길이 손으로 돌리는 화면 검사뿐이다.
- 무엇을. 새 장면 30개쯤. 12월 4일과 5일의 사고 그대로, 막다른 답 아홉 가지, 도구 오류 뒤의 말, 없는 지문을 지어내지 않는가, 확인 카드 전에 했다고 말하지 않는가, 동형모의고사, 파일 받기, 숨은 지시. 해야 하는 경우와 하지 말아야 하는 경우를 짝으로 넣는다(뚝딱에 있는 범위는 웹으로 가지 않는다). 가짜 뚝딱과 가짜 웹, 실제 대화 모델, 장면마다 3~5번, 끝난 뒤의 상태를 코드로 채점한다. 이미 있는 참고 장면 22개와 조회 16문항도 같은 벌에 넣어 함께 돌린다. 일반 비서 기능을 그대로 두므로 이 장면들이 그 기능을 지킨다.
- 끝났다고 볼 확인. (가) 12월 5일 밤의 세 사고 장면을 고치기 전 커밋(PR #37, #39, #41 의 부모)에서 돌리면 실패하고 지금 main 에서는 통과한다. (나) 지금 main 에서 전체를 세 번 돌려 장면별 결과가 같다. 갈리는 장면은 장면이나 채점을 고친다. (다) 실패가 있으면 스크립트가 0 이 아닌 코드로 끝난다.

**2. 턴마다의 기록과, 멈춤을 알려 주는 신호 (P7)**

- 까닭. 목표의 절반인 "틀렸을 때 우리가 먼저 알아채는 구조"가 지금 없다. 그리고 여기서 걸린 대화가 1번 평가의 새 장면이 된다.
- 무엇을. 6절 P7 의 기록 한 줄과 신호 네 가지, 하루 한 번의 요약. 선생님 화면의 오류 글을 정해 둔 말로 바꾼다.
- 끝났다고 볼 확인. (가) 12월 5일 밤의 두 대화(뚝딱에 없는 범위, 크레딧 부족)를 고치기 전 코드로 다시 흘려 넣으면 신호가 뜬다. (나) 배포 서버에서 하루 쓴 뒤 턴 수, 입력 토큰과 캐시에서 읽은 토큰의 평균, 가장 느린 턴 열 개를 질의 하나로 볼 수 있다.

**3. PR 의 빠른 자동 검사와 저장소의 개발 지침 문서 (D1, D2, D4)**

- 까닭. 1번과 2번을 만들어도 돌리는 것을 사람이 기억해야 하면 지금과 같다. 그리고 여러 세션이 같은 규칙을 매번 다시 알아내고 있다.
- 무엇을. PR 에 붙는 검사(백엔드의 빠른 테스트, 프런트의 린트와 빌드), 시각에 따라 실패하는 테스트 고치기, 200줄 안쪽의 `CLAUDE.md`, 배포 스크립트의 두 가지 확인.
- 끝났다고 볼 확인. (가) 일부러 테스트 하나를 깨뜨린 PR 이 빨갛게 뜬다. (나) 전체 테스트가 밤 11시 30분 뒤에 돌려도 통과하고, `test_lookup.py` 는 다른 검사와 함께 스무 번 돌려 스무 번 통과한다. (다) 새 세션이 메모리 없이 `CLAUDE.md` 만 읽고 새 worktree 에서 빠른 테스트를 다른 세션과 부딪치지 않고 돌린다.

**4. 평가로 재면서 지시문 줄이기 (P3, P4, P8)**

- 까닭. 겹치고 부딪칠 수 있는 규칙이 다음 사고의 재료가 되고 있고, 줄인 쪽이 점수가 좋았다는 OpenAI 의 측정이 있다. 다만 1번 없이는 무엇이 나빠졌는지 알 수 없어서 넷째다.
- 무엇을. 한 번에 한 묶음씩. 첫째, 바뀌는 값을 뒤로 옮긴다(캐시). 둘째, 도구 하나에 관한 사실을 도구 설명과 응답으로 옮기고 지시문에서 뺀다. 셋째, 막다른 답의 경우별 문장을 원칙 하나와 예 두셋으로 바꾼다. 넷째, 묻기와 짐작하기를 한 문단으로 모은다. 일반 비서 규칙("말하는 방식" 절)은 덜어 내지 않는다(11절). 이 절에서도 하는 일은 겹치는 문장을 모으는 것까지다.
- 끝났다고 볼 확인. 묶음마다 1번 평가의 통과 장면 수가 줄지 않는다. 고정 입력 토큰이 묶음마다 줄어든다. 첫 묶음 뒤에는 턴이 바뀌어도 캐시에서 읽은 토큰이 0 이 아니다(P8 의 측정을 다시 한다).

**5. 순서가 정해진 일을 코드로, 도구 목록 줄이기 (P5, P6)**

- 까닭. 가장 큰 일이고 4번까지의 결과를 보고 어디부터 할지 정하는 편이 낫다. 2번의 기록이 어느 흐름이 가장 느리고 자주 실패하는지 알려 준다.
- 무엇을. 뚝딱에 없는 범위의 흐름을 서버가 도는 도구 하나로. 자료로 만들기의 갈림을 서버로. 주소를 여는 도구 넷의 정리. 인자의 모양을 엄격하게 검사하는 설정 켜기.
- 끝났다고 볼 확인. 같은 장면에서 모델을 부르는 횟수와 걸리는 시간이 줄고(2번의 기록으로 잰다), 1번 평가의 통과 장면 수가 줄지 않으며, 도구 차례 상한을 8로 되돌려도 통과한다.

### 그다음

- 채점 모델을 사람이 매긴 것과 맞춰 보기, 계열 판정 고치기 (P9).
- README 를 나누고 사고 장부를 한 곳으로 (D3).
- 검사와 평가가 포트와 DB 를 스스로 정하고 남의 것을 건드리지 않게 (D5).
- Gemini 직접 호출로 회귀 평가 돌려 보기, GPT-6.2 로 옮길 때 지시문을 보내는 자리 확인 (P10).

## 10. 확인하지 못한 것

- **실제 선생님의 대화.** 운영이나 배포 서버의 DB 는 읽지 않았다. 사고의 내용은 PR 과 커밋에 적힌 것이다. PR #39 도 그날의 대화를 DB 에서 읽지 못했다고 적는다.
- **12월 5일 밤의 "선생님"이 누구인지.** 바깥의 선생님인지 내부에서 써 본 사람인지, 세 PR 의 일이 한 사람의 한 대화였는지 적혀 있지 않다.
- **부딪칠 수 있는 규칙이 실제로 모델을 얼마나 헷갈리게 하는지.** 문장은 확인했고 과거에 나빠진 기록 둘은 찾았지만, 지금 지시문에서 그 짝들이 문제를 일으키는 빈도는 재지 않았다. 회귀 평가가 있어야 잴 수 있다.
- **낡은 평가 기대가 실제로 떨어지는지.** `scenarios.py:501` 은 돌려 보지 않았다. 그 평가는 기본 포트의 다른 세션 서버를 끝내고 데모 DB 를 비우기 때문이다.
- **Gemini 로 돌렸을 때의 행동.** 직접 호출 기록이 없다. Gemini 가 Gemini 를 채점하게 되는 것은 코드로만 확인했다.
- **`test_lookup.py` 의 흔들림.** PR #31 의 기록(8번에 3번 실패)을 이번에는 재현하지 못했다(따로 8번 모두 통과). 그 뒤에 고쳐졌는지, 컴퓨터가 바쁠 때만 나는지는 가리지 못했고, 의심 가는 재료만 적었다.
- **운영에서의 캐시 재사용과 응답 시간.** 기록이 없어 잴 수 없었다. P8 의 측정은 기억과 대화가 빈 조건이다.
- **공개 자료에서 읽지 못한 것.** Anthropic 글의 그림(도구 응답의 예 등), Google 의 Gemini 4 개발자 가이드(페이지가 읽히지 않았다), Google 백서의 2026년 9월 개정판(2025년 11월판의 비공식 사본으로 읽었다), Context Rot 등 그래프로만 나온 수치. 피클 대표의 인터뷰 영상(받아쓰기로만 읽었다).
- **피클의 하네스 구조와 평가.** 공개된 것이 없다.

## 11. 정해진 것과 정해 주셔야 할 것

### 정해진 것

**일반 개인 비서 기능은 그대로 둔다(2026-12-06).** 드라마·맛집·재고 찾기, 일정과 초대, 아침 브리핑, 목표와 건강 조언이 여기에 든다. 까닭은 선생님이 어디까지 도움을 필요로 할지 미리 알 수 없기 때문이다. 드라마나 맛집을 찾는 일도 수업의 일부일 수 있다.

이 결정으로 계획에서 달라지는 것은 세 가지다.

- 지시문의 "말하는 방식" 절(지시문의 약 30%)과 일반 비서 도구 열 개 남짓은 덜어 내지 않는다. 지시문을 줄이는 일(9절의 4번)은 겹치는 규칙을 모으고 경우별 문장을 원칙으로 바꾸는 것으로만 한다.
- 참고 장면 가운데 일반 비서 장면 18개와 조회 평가 16문항을 회귀 평가에 남긴다. 그래서 한 번 돌리는 비용이 늘어난다(아래 1번).
- 운영 기록(9절의 2번)으로 이 기능이 얼마나 쓰이는지 보게 되더라도, 그것은 줄일지를 정하려는 것이 아니라 어느 장면을 먼저 지킬지를 정하는 데 쓴다.

### 정해 주셔야 할 것

1. **회귀 평가를 언제 돌리고 어디까지 통과해야 합치는지.** 지시문·도구 설명을 건드린 PR 마다 돌릴지, 매일 밤 한 번 돌릴지. 새 장면 30개에 이미 있는 참고 장면 22개와 조회 16문항을 더해 5번씩 돌리면 장면 실행이 340번이고, 장면마다 모델을 여러 번 부르므로 모델 호출은 천 번을 넘는다(어림이다). 비용의 상한과 "몇 번 가운데 몇 번"을 통과로 볼지를 정해야 한다.
2. **운영 대화를 누가 어디까지 읽어도 되는지.** 멈춤 신호에 걸린 대화를 사람이 읽고 평가 장면으로 옮기려면 선생님의 대화를 열람해야 한다. 열람 권한, 기록에 남길 범위(토큰 수와 도구 이름만인지, 답의 글까지인지), 보관 기간을 정해야 한다.
3. **12월 5일 밤의 "선생님"이 누구였는지.** 바깥의 실제 선생님이었다면 이미 선생님 앞에서 틀리고 있는 것이고, 순서를 더 당겨야 한다.
4. **Gemini 를 대화 모델로 실제로 쓸 계획이 있는지.** 있으면 회귀 평가를 두 모델로 돌리고 지시문에서 모델별로 다른 부분을 나눠야 한다. 없으면 한 모델에 맞춘다.
5. **PR 검사에 무엇까지 걸지.** 전체 pytest 를 걸지, 빠른 묶음만 걸고 느린 것은 머지 뒤나 밤에 돌릴지.
6. **윗폴더의 `CLAUDE.md` 를 어떻게 할지.** 이 저장소의 세션에는 관계없는 2만 바이트다. 이 저장소에 지침 문서를 두는 것과 별개로, 윗폴더 문서를 그 서비스들의 폴더로 내릴지 정해야 한다. 메모리에 있는 운영 지식(비밀값이 어디에 있는지 포함)을 저장소 문서로 옮겨도 되는지도 함께다.
7. **열린 PR 둘(#5, #33).** 닫을지 살릴지.
