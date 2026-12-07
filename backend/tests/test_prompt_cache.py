"""지시문은 답마다 같고, 바뀌는 값은 그 뒤의 '지금 상황'에 따로 간다.

지시문 안에 시각이나 기억이 있으면 그 값이 바뀔 때마다 지시문과 도구 정의 전체가 입력 캐시에서 빠진다(docs/harness-review.md 의 P8).
실제로 캐시에서 읽히는지는 가짜 모델로 볼 수 없다. `python -m evals.cache_probe` 가 실제 모델을 몇 번 불러서 잰다."""

from dataclasses import replace
from datetime import datetime, timedelta

from app import agent, config, db, llm, memory
from app.llm import LLMResult
from tests.conftest import new_thread


def gateway(monkeypatch, url: str | None) -> None:
    for module in (llm, config):      # 보낼 모델 이름은 config 가, 모양은 llm 이 정한다
        monkeypatch.setattr(module, "settings", replace(module.settings, llm_base_url=url))


def test_the_instructions_stay_the_same_when_the_clock_memories_and_tasks_change(clean, monkeypatch):
    tid = new_thread()
    noon = datetime(2026, 12, 2, 12, 0, tzinfo=db.KST)
    monkeypatch.setattr(db, "now", lambda: noon)
    fixed, situation, _ = agent.build_prompt(tid, "안녕")
    assert "2026-12-02 12:00 (수요일)" in situation and "2026-12-02" not in fixed

    monkeypatch.setattr(db, "now", lambda: noon + timedelta(days=1, minutes=1))
    m = memory.remember("아침 회의를 싫어한다", "preference", "user_said", None)
    db.q("insert into notes (user_id, title, content) values ('demo','회식 장소 후보','성수동')")
    db.q("insert into tasks (user_id, title, kind, input, status, progress) values ('demo','숙소 조사','research','{}','running',40)")
    later_fixed, later, ids = agent.build_prompt(tid, "안녕")
    assert later_fixed == fixed                                    # 글자 하나 다르지 않아야 캐시에서 읽힌다
    assert "2026-12-03 12:01 (목요일)" in later and f"[mem:{m['id']}]" in later and ids == [m["id"]]
    assert "회식 장소 후보" in later and "숙소 조사" in later
    for value in ("{now}", "{memories}", "{notes}", "{exam_setups}", "{tasks}", "{recent}", "{head}"):
        assert value in agent.SITUATION and value not in agent.SYSTEM


def test_the_model_gets_the_situation_as_the_first_message_of_the_input(clean):
    fake = clean
    tid = new_thread()
    seen: list[dict] = []
    stream = fake.stream

    def spy(*, instructions, input, tools, model=None):
        seen.append({"instructions": instructions, "input": list(input)})
        return stream(instructions=instructions, input=input, tools=tools, model=model)

    fake.stream = spy
    fake.script = [LLMResult("네, 안녕하세요.")]
    list(agent.run_turn(tid, "안녕"))
    fixed, situation, _ = agent.build_prompt(tid, "안녕")
    first, *rest = seen[0]["input"]
    assert seen[0]["instructions"] == fixed
    assert first["role"] == "developer" and first["content"].startswith("# 지금 상황") and "지금은 " in first["content"]
    assert [i.get("role") for i in rest] == ["user"] and rest[0]["content"] == "안녕"
    # 지금 상황은 이번 답에만 쓰고 대화 기록에는 남기지 않는다
    assert "# 지금 상황" not in str(db.q("select content, meta from messages where thread_id=:t", t=tid))


def test_models_called_through_chat_completions_read_the_situation_right_after_the_instructions():
    msgs = llm.to_chat_messages("지시문", [agent.situation_item("# 지금 상황\n지금은 12:00"), {"role": "user", "content": "안녕"}])
    assert msgs == [{"role": "system", "content": "지시문\n\n# 지금 상황\n지금은 12:00"}, {"role": "user", "content": "안녕"}]


def test_openai_gets_the_instructions_as_a_marked_first_message_so_the_situation_after_it_can_change(monkeypatch):
    gateway(monkeypatch, None)
    talk = [agent.situation_item("# 지금 상황\n지금은 12:00"), {"role": "user", "content": "안녕"}]
    sent = llm.cache_layout("지시문", talk, "gpt-6.1-terra")
    # instructions 칸에는 캐시 자리 표시를 달 수 없다. 그 칸에 두면 지금 상황과 한 묶음이 되어 시각이 바뀔 때마다 캐시에서 빠진다
    assert "instructions" not in sent
    assert sent["input"] == [{"role": "developer", "content": [{"type": "input_text", "text": "지시문", "prompt_cache_breakpoint": {"mode": "explicit"}}]}, *talk]


def test_calls_without_a_situation_and_models_that_take_no_cache_mark_keep_the_old_shape(monkeypatch):
    gateway(monkeypatch, None)
    plain = [{"role": "user", "content": "안녕"}]
    talk = [agent.situation_item("# 지금 상황"), *plain]
    assert llm.cache_layout("지시문", plain, "gpt-6.1-terra") == {"instructions": "지시문", "input": plain}      # 조회 담당, 웹 담당
    assert llm.cache_layout("지시문", talk, "gpt-5.5") == {"instructions": "지시문", "input": talk}                # 표시를 받지 않는 모델
    assert [llm.marks_cache(m) for m in ("gpt-5.6", "gpt-6.1-terra", "gpt-6.2-astra", "gpt-5.5", "gpt-4.1", "o4-mini")] == [True, True, True, False, False, False]
    gateway(monkeypatch, "https://gateway.example/v1")                                # 게이트웨이를 거칠 때는 확인하지 못했다
    assert llm.cache_layout("지시문", talk, "gpt-6.1-terra") == {"instructions": "지시문", "input": talk}
