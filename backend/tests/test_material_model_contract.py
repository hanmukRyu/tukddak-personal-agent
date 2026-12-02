"""가짜 풀이기도 인쇄 번호가 아닌 내부 문항 ID를 그대로 돌려준다."""

import json

from app import materials_fake


def test_fake_solver_echoes_unique_item_ids_for_duplicate_printed_numbers():
    result = materials_fake.answer(
        {"properties": {"answers": {}}},
        json.dumps({"questions": [
            {"id": "101:0", "number": "30", "choices": ["one"], "official_answer": "①"},
            {"id": "102:0", "number": "30", "choices": ["two"], "official_answer": "②"},
        ]}),
        False,
    )
    assert [answer.get("id") for answer in result["answers"]] == ["101:0", "102:0"]
    assert [answer["answer"] for answer in result["answers"]] == ["①", "②"]
