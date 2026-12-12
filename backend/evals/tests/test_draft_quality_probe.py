"""대화에 쓴 시험지를 재는 스크립트(evals/draft_quality_probe.py)에서 모델 없이 도는 부분."""

from evals import draft_quality_probe as dq

TEXT = "[지문] Plastic waste harms sea animals. / 1. 글의 주제로 가장 알맞은 것은? (- ① 바다의 플라스틱 문제; - ② 재사용 병의 값; 정답 ①. 글 전체가 플라스틱 문제를 다뤄요.)"


def test_a_question_copied_as_written_is_kept_and_a_reworded_one_is_not():
    q = {"passage": "Plastic waste harms sea animals.", "instruction": "글의 주제로 가장 알맞은 것은?", "extra": "", "choices": ["바다의 플라스틱 문제", "재사용 병의 값"]}
    assert dq.faithful(q, TEXT)
    assert not dq.faithful({**q, "passage": "Plastic waste helps sea animals."}, TEXT)      # 지문을 고쳐 적었다(리뷰 #85)
    assert not dq.faithful({**q, "passage": ""}, TEXT)
    assert not dq.faithful({**q, "extra": "Plastic ____ the sea."}, TEXT)      # 카드에 없는 문장을 보탰다
    assert not dq.faithful({**q, "choices": ["바다의 플라스틱 문제"]}, TEXT)      # 선지를 빠뜨렸다(리뷰 #85)
    blank = "[지문] Plastic waste harms sea animals. / 3. 빈칸에 들어갈 말은?: Plastic waste ______ sea animals., ① harms ② helps / 정답: 3번 ①"
    b = {"passage": "Plastic waste harms sea animals.", "instruction": "빈칸에 들어갈 말은?", "extra": "Plastic waste ______ sea animals.", "choices": ["harms", "helps"]}
    assert dq.faithful(b, blank)
    assert not dq.faithful({**b, "extra": ""}, blank)      # 빈칸이 든 문장을 빠뜨렸다(리뷰 #85)
    assert not dq.faithful({**b, "extra": "Plastic waste ______ animals."}, blank)
    labeled = blank.replace("빈칸에 들어갈 말은?: Plastic", "빈칸에 들어갈 말은? · 문맥: Plastic")
    assert dq.faithful(b, labeled)      # 문장 앞의 짧은 이름표는 빼고 옮겨도 된다
    assert not dq.faithful(b, blank.replace("빈칸에 들어갈 말은?: Plastic", "빈칸에 들어갈 말은? · 단, 가장 강한 뜻으로 고를 것: Plastic"))      # 조건을 빠뜨린 것은 안 된다
    assert dq.faithful({**q, "instruction": "글의  주제로 가장 알맞은 것은"}, TEXT)      # 띄어쓰기와 문장 부호는 보지 않는다
    assert not dq.faithful({**q, "choices": ["바다의 플라스틱 문제", "재사용 병의 가격"]}, TEXT)      # 선지를 고쳐 적었다
    assert not dq.faithful({**q, "choices": []}, TEXT)
    assert not dq.faithful({**q, "choices": ["재사용 병의 값", "바다의 플라스틱 문제"]}, TEXT)      # 선지의 순서를 바꿔 적었다. 정답표의 번호가 다른 선지를 가리킨다(리뷰 #85)


def test_cards_are_picked_evenly_across_scenes_and_in_a_fixed_order():
    found = [{"scene": s, "text": f"{s}{i}"} for s in ("b", "a") for i in range(3)]
    assert [c["text"] for c in dq.spread(found, 4)] == ["a0", "b0", "a1", "b1"]
    assert len(dq.spread(found, 10)) == 6


def test_saved_records_hold_cards_to_measure():
    found = dq.cards()
    assert len(found) >= 6 and all("정답" in c["text"] for c in found)
    assert dq.spread(found, 6) == dq.spread(dq.cards(), 6)      # 다시 돌려도 같은 카드를 잰다


def test_a_lesson_plan_adds_up_its_stages_and_not_the_activities_inside():
    card = {"title": "고2 영어 수업 계획안", "summary": "환경 보호 · 50분", "blocks": [
        {"type": "note", "text": "목표: 5분 안에 요지를 말한다."},
        {"type": "rows", "items": [{"title": "도입 · 5분", "detail": [{"type": "note", "text": "사진 보기"}]},
                                   {"title": "전개", "value": "35분", "detail": [{"type": "list", "items": [{"title": "읽기 · 10분"}, {"title": "짝 활동 · 25분"}]}]},
                                   {"title": "정리", "sub": "10분 · 퇴장 카드", "detail": [{"type": "note", "text": "정리"}]}]}]}
    assert dq.plan_minutes(card) == (50, 50)
    assert dq.plan_minutes({"title": "수업 계획안", "blocks": [{"type": "note", "text": "도입 5분"}]}) == (None, None)
    counted = dq.plans()
    assert counted["cards"] >= 20 and counted["read"] == counted["cards"]      # 저장된 계획안은 모두 읽힌다


def test_the_same_question_on_two_cards_is_not_a_duplicate(monkeypatch):
    """카드 두 장은 서로 다른 시험지다. 같은 문항이 두 장에 있어도 겹친 문항으로 보류하지 않고 둘 다 푼다(리뷰 #85)."""
    from app import itemcheck

    q = {"instruction": "글의 주제로 가장 알맞은 것은?", "passage": "Plastic waste harms sea animals.", "choices": ["플라스틱 문제", "병의 값", "바다의 넓이"], "answer": "1", "no": 1}
    monkeypatch.setattr(itemcheck, "_ask", lambda chunk: {no: {"id": str(no), "answer": 1, "also_fits": [], "confidence": "high", "reason": ""} for no, _ in chunk})
    got = dq.measure([[dict(q)], [dict(q)]])
    assert (got["solved"], got["held"]) == (2, [])
    twice = dq.measure([[dict(q), dict(q, no=2)]])      # 한 장 안에서 겹치면 흠이다
    assert [(h["card"], h["no"], h["kind"]) for h in twice["held"]] == [(1, 2, "duplicate")]


def test_the_answer_key_is_read_from_the_card_and_not_from_the_copy():
    """모델이 옮겨 적으며 정답을 고치면 틀린 문항이 맞는 문항으로 세어진다. 정답표는 카드의 글에서 읽는다(리뷰 #85)."""
    assert dq.keys_on_card(TEXT) == {1: 1}
    listed = "1. 주제는? ① 가 ② 나 / 2. 일치하는 것은? ① 다 ② 라 / 정답과 해설: 1번 ② · 주제예요. / - 2번 정답 ①: 일치해요."
    assert dq.keys_on_card(listed) == {1: 2, 2: 1}
    dotted = "1. 주제는? (- ① 가; - ② 나) / 2. 뜻은? (- ① 다; - ② 라) / 정답과 해설 (- 1. ②: 주제예요.; - 2. ①: 뜻이에요.)"
    assert dq.keys_on_card(dotted) == {1: 2, 2: 1}
    inline = "1. 주제는? (- ① 가; - ② 나; 정답 ②. 주제예요.) / 2. 뜻은? (- ① 다; - ② 라; 정답: ① · 뜻이에요.)"
    assert dq.keys_on_card(inline) == {1: 2, 2: 1}
    assert dq.keys_on_card("1. 주제는? ① 가 ② 나") == {}
    for c in dq.cards():      # 저장된 카드는 모두 문항 다섯 개의 정답표가 읽힌다
        assert sorted(dq.keys_on_card(c["text"])) == [1, 2, 3, 4, 5], c["scene"]


def test_the_saved_measurement_still_stands_under_the_rules_as_they_are_now():
    """저장된 결과에는 모델이 옮겨 적은 문항이 그대로 있다. 받아들이는 규칙을 고친 뒤에도 그 문항이 모두 받아들여지는지 모델 없이 다시 본다."""
    import json

    saved = json.loads((dq.ROOT / "evals" / "runs" / "draft-quality" / "result.json").read_text(encoding="utf-8"))
    picked = dq.spread(dq.cards(), len(saved["cards"]))
    assert [(c["label"], c["scene"], c["run"]) for c in picked] == [(c["label"], c["scene"], c["run"]) for c in saved["cards"]]
    kept = 0
    for card, questions in zip(picked, saved["copied"]):
        keys = dq.keys_on_card(card["text"])
        for q in questions:
            assert dq.faithful(q, card["text"]), (card["scene"], q["no"])
            assert keys[q["no"]] == q["answer"], (card["scene"], q["no"])
            kept += 1
    assert kept == saved["questions"] == saved["agree"]
