"""비공개 첨부 미리보기는 삭제·계정 전환 뒤 재사용할 수 없도록 캐시하지 않는다."""

from app import db
from evals.tukddak_stub import TEACHER
from tests.test_generation import tk  # noqa: F401
from tests.test_materials import photo, read


def test_attachment_preview_is_not_stored_in_browser_cache(tk):  # noqa: F811
    att = read(tk.c, photo(tk))
    response = tk.c.get(f"/api/attachments/{att['id']}/preview")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"


def test_thread_messages_do_not_expose_internal_model_replay(tk):  # noqa: F811
    tid = db.one("insert into threads (user_id, title) values (:u,'review') returning id", u=TEACHER)["id"]
    db.q("""insert into messages (thread_id, role, content, meta) values
            (:t,'assistant','완료',cast(:m as jsonb))""", t=tid,
         m={"items": [{"type": "function_call_output", "output": "internal transcript"}], "tools": []})
    response = tk.c.get(f"/api/threads/{tid}/messages")
    assert response.status_code == 200
    row = response.json()[0]
    assert row["content"] == "완료" and row["meta"]["tools"] == []
    assert "items" not in row["meta"]
