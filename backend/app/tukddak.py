"""뚝딱을 부르는 곳. 이 서버에서 뚝딱(Supabase REST, Edge Function)으로 나가는 요청은 모두 이 파일을 지난다.

- 선생님의 뚝딱 로그인 토큰(app/vault.py)으로 부른다. 그래서 뚝딱에서 직접 한 것과 똑같이 권한이 걸리고, 크레딧이 차감되고, 자료함에 남는다.
- 나가는 곳은 로그인에 쓰는 바로 그 Supabase 주소(SUPABASE_URL) 하나뿐이다. 지문 본문과 선생님의 정보는 다른 곳으로 가지 않는다.
- 토큰이 거절되면(401) 한 번 새로 받아 다시 부른다. 그래도 안 되면 LoginExpired.
- 여기의 요청 모양은 뚝딱의 공개된 약속이 아니라 뚝딱 웹이 쓰는 내부 모양이다. 뚝딱이 바꾸면 여기가 깨진다.
  모양을 한곳에 모아 두고(아래 '접수' 절), tests/test_tukddak_contract.py 가 뚝딱 저장소의 지금 코드와 맞는지 확인한다.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from . import auth, vault
from .vault import LoginExpired, NotConnected  # noqa: F401  (부르는 쪽이 여기서 가져다 쓴다)

TIMEOUT = 30.0


class TukddakError(Exception):
    """뚝딱이 요청을 받아 주지 않았다. code 는 뚝딱이 준 오류 코드(없으면 HTTP 상태)."""

    def __init__(self, code: str, message: str, status: int = 0, detail: str = "") -> None:
        super().__init__(message)
        self.code, self.status, self.detail = code, status, detail      # detail: 뚝딱이 답에 적어 준 까닭(있을 때만)


def _base() -> str:
    if not auth.cfg.supabase_url:
        raise NotConnected("뚝딱 주소(SUPABASE_URL)가 없어요")
    return auth.cfg.supabase_url


def _send(method: str, path: str, *, json: Any = None, params: dict | None = None, headers: dict | None = None,
          timeout: float = TIMEOUT, content: bytes | None = None) -> httpx.Response:
    """선생님 토큰으로 한 번 부른다. 401 이면 토큰을 새로 받아 한 번 더."""
    for attempt in (0, 1):
        try:
            token = vault.access_token(force_refresh=attempt == 1)
        except vault.Unavailable as e:      # 뚝딱의 로그인 서버가 잠깐 답하지 않는다. 다시 로그인할 일은 아니다
            raise TukddakError("UNREACHABLE", "뚝딱에 닿지 못했어요") from e
        try:
            r = httpx.request(method, f"{_base()}{path}", json=json, params=params, timeout=timeout, content=content,
                              headers={"apikey": auth.cfg.supabase_key, "authorization": f"Bearer {token}", **(headers or {})})
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:      # 요청이 뚝딱에 닿지 않았다. 뚝딱 쪽에서는 아무 일도 일어나지 않았다
            raise TukddakError("UNREACHABLE", "뚝딱에 닿지 못했어요") from e
        except httpx.HTTPError as e:      # 요청은 나갔는데 답을 받지 못했다(시간 초과, 연결 끊김). 뚝딱이 그 일을 했는지 알 수 없다
            raise TukddakError("NO_REPLY", "뚝딱의 답을 받지 못했어요") from e
        if r.status_code != 401:
            return r
    raise LoginExpired("뚝딱 로그인이 만료됐어요")


def _body(r: httpx.Response) -> Any:
    try:
        return r.json()
    except ValueError:
        return None


# ---------------------------------------------------------------- 읽기 (PostgREST)

def rows(table: str, **params: str) -> list[dict]:
    """표를 읽는다. 뚝딱의 RLS 가 선생님 자신의 행만 내준다. params 는 PostgREST 문법(select, 필터, order, limit)."""
    r = _send("GET", f"/rest/v1/{table}", params=params)
    if r.status_code >= 300:
        raise TukddakError(str((_body(r) or {}).get("code") or r.status_code), f"뚝딱에서 {table} 을(를) 읽지 못했어요", r.status_code)
    return _body(r) or []


def rpc(name: str, **args: Any) -> Any:
    r = _send("POST", f"/rest/v1/rpc/{name}", json=args)
    if r.status_code >= 300:
        raise TukddakError(str((_body(r) or {}).get("code") or r.status_code), f"뚝딱의 {name} 을(를) 부르지 못했어요", r.status_code)
    return _body(r)


def insert(table: str, row: dict) -> dict:
    r = _send("POST", f"/rest/v1/{table}", json=row, headers={"prefer": "return=representation"})
    if r.status_code >= 300:
        raise TukddakError(str((_body(r) or {}).get("code") or r.status_code), f"뚝딱의 {table} 에 쓰지 못했어요", r.status_code)
    out = _body(r)
    return out[0] if isinstance(out, list) and out else (out or {})


def update(table: str, row_id: str, changes: dict) -> dict:
    """한 행을 고친다(id 로 고른다). 뚝딱의 RLS 가 선생님 자신의 행만 고치게 한다."""
    r = _send("PATCH", f"/rest/v1/{table}", json=changes, params={"id": f"eq.{row_id}"}, headers={"prefer": "return=representation"})
    out = _body(r)
    if r.status_code >= 300 or not (isinstance(out, list) and out):
        raise TukddakError(str((out or {}).get("code") if isinstance(out, dict) else r.status_code), f"뚝딱의 {table} 을(를) 고치지 못했어요", r.status_code)
    return out[0]


def update_if(table: str, row_id: str, expect: dict[str, Any], changes: dict) -> dict | None:
    """한 행을, 읽었을 때의 값이 그대로일 때만 고친다(뚝딱 웹의 조건부 갱신과 같다: id 와 expect 의 칸이 모두 같아야 한다).
    그 사이 행이 바뀌었거나 없어졌으면 아무것도 고치지 않고 None 을 준다."""
    params = {"id": f"eq.{row_id}", **{k: ("is.null" if v is None else f"eq.{v}") for k, v in expect.items()}}
    r = _send("PATCH", f"/rest/v1/{table}", json=changes, params=params, headers={"prefer": "return=representation"})
    out = _body(r)
    if r.status_code >= 300 or not isinstance(out, list):
        raise TukddakError(str((out or {}).get("code") if isinstance(out, dict) else r.status_code), f"뚝딱의 {table} 을(를) 고치지 못했어요", r.status_code)
    return out[0] if out else None


def upsert_pref(key: str, value: Any) -> dict:
    """뚝딱 웹이 저장해 두는 사용자 설정 한 줄을 쓴다(뚝딱 웹과 같은 길: user_id 와 key 가 같으면 값을 바꾼다). 값은 통째로 바뀌므로 읽어서 합친 것을 준다."""
    r = _send("POST", "/rest/v1/user_preferences", json={"user_id": _subject(), "key": key, "value": value}, params={"on_conflict": "user_id,key"},
              headers={"prefer": "resolution=merge-duplicates,return=representation"})
    if r.status_code >= 300:
        raise TukddakError(str((_body(r) or {}).get("code") or r.status_code), "뚝딱의 설정에 쓰지 못했어요", r.status_code)
    out = _body(r)
    return out[0] if isinstance(out, list) and out else (out or {})


def _subject() -> str:
    """지금 쓰는 뚝딱 토큰의 주인(뚝딱의 사용자 id). 새 행을 만들 때 주인을 적어야 한다."""
    import base64
    import json as _json

    try:
        body = vault.access_token().split(".")[1]
        return str(_json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))["sub"])
    except (IndexError, KeyError, ValueError) as e:
        raise TukddakError("BAD_TOKEN", "뚝딱 로그인 정보를 읽지 못했어요") from e


# ---------------------------------------------------------------- 학교·학년 폴더 (뚝딱 웹이 폴더를 만드는 것과 같은 길)

def schools(name: str, exact: bool = False) -> list[dict]:
    """뚝딱의 학교 목록에서 이름으로 찾는다. exact 면 그 이름 그대로인 학교만."""
    return data_query("highschools", "id,name", [("name", "eq", name) if exact else ("name", "ilike", f"%{name}%")], order=("name", True), limit=20)


def create_project(title: str, school: str | None = None, school_id: int | None = None, grade: str | None = None) -> dict:
    """자료를 담을 프로젝트를 하나 만든다. 학교와 학년을 비우면 아직 어느 폴더에도 속하지 않은 임시 자리다."""
    return insert("projects", {"user_id": _subject(), "title": title, "school": school, "school_id": school_id, "grade": grade,
                               "semester": "기타" if school else None, "status": "draft",
                               "description": f"{school} {grade}학년" if school and grade else None})


def place_project(project_id: str, title: str, school: str, school_id: int | None, grade: str) -> dict:
    """임시 자리에 있던 프로젝트를 학교·학년 폴더에 넣는다(학교와 학년을 채운다)."""
    return update("projects", project_id, {"title": title, "school": school, "school_id": school_id, "grade": grade, "semester": "기타",
                                           "description": f"{school} {grade}학년"})


# ---------------------------------------------------------------- Edge Function

def fn(name: str, body: dict | None = None, timeout: float = 60.0) -> dict:
    """Edge Function 을 부른다. 뚝딱의 함수들은 실패도 200 에 {success:false, error:{code,message}} 로 주는 일이 많아 함께 본다."""
    r = _send("POST", f"/functions/v1/{name}", json=body or {}, timeout=timeout)
    data = _body(r)
    if isinstance(data, dict) and data.get("success") is False:
        err = data.get("error") or {}
        if isinstance(err, str):
            err = {"code": err, "message": err}
        raise TukddakError(str(err.get("code") or r.status_code), str(err.get("message") or "뚝딱이 요청을 받아 주지 않았어요"), r.status_code)
    if r.status_code >= 300 or not isinstance(data, dict):
        raise TukddakError(str(r.status_code), "뚝딱이 요청을 받아 주지 않았어요", r.status_code)
    return data


# ---------------------------------------------------------------- 읽기: 잔액, 폴더, 저장해 둔 것

def balance() -> dict:
    """잔액. 면제 계정이면 exempt 가 True(크레딧이 차감되지 않는다)."""
    d = fn("credit-balance")
    from datetime import datetime, timezone

    exempt = False
    if d.get("exempt_until"):
        try:
            exempt = datetime.fromisoformat(str(d["exempt_until"]).replace("Z", "+00:00")) > datetime.now(timezone.utc)
        except ValueError:
            exempt = False
    return {"balance": int(float(d.get("balance") or 0)), "exempt": exempt}


def data_query(table: str, select: str, filters: list[tuple[str, str, Any]] | None = None, order: tuple[str, bool] | None = None,
               limit: int = 500) -> list[dict]:
    """시험·참조 표(모의고사, 부교재, 유형)는 뚝딱 웹과 같은 길(data-query 함수)로 읽는다."""
    body: dict[str, Any] = {"table": table, "select": select, "limit": limit,
                            "filters": [{"column": c, "op": op, "value": v} for c, op, v in (filters or [])]}
    if order:
        body["order"] = {"column": order[0], "ascending": order[1]}
    r = _send("POST", "/functions/v1/data-query", json=body)
    data = _body(r) or {}
    if r.status_code >= 300 or data.get("error"):
        raise TukddakError(str((data.get("error") or {}).get("code") or r.status_code), f"뚝딱에서 {table} 을(를) 읽지 못했어요", r.status_code)
    out = data.get("data")
    return out if isinstance(out, list) else ([out] if out else [])


def projects() -> list[dict]:
    """선생님의 학교·학년 폴더(프로젝트). 최근에 쓴 것부터."""
    return rows("projects", select="id,title,school,grade,semester,is_shared,updated_at", deleted_at="is.null",
                order="updated_at.desc", limit="100")


def prefs(key_like: str) -> list[dict]:
    """뚝딱 웹이 저장해 둔 값(시험 범위, 지난 유형 조합, 초안). key_like 는 'home_seasons:ranges:%' 처럼."""
    return rows("user_preferences", select="key,value,updated_at", key=f"like.{key_like}", order="updated_at.desc", limit="60")


def sheets(project_ids: list[str] | None = None, limit: int = 12) -> list[dict]:
    params = {"select": "id,project_id,title,type,section_types,created_at", "deleted_at": "is.null",
              "order": "created_at.desc", "limit": str(limit)}
    if project_ids:
        params["project_id"] = f"in.({','.join(project_ids)})"
    return rows("worksheet_sheets", **params)


def running_tasks() -> list[dict]:
    return rows("background_tasks", select="id,task_type,task_name,status,total_count,completed_count,failed_count,created_at",
                status="in.(loading,finalizing)", deleted_at="is.null", order="created_at.desc", limit="10")


def owned_originals(question_ids: list[str]) -> set[str]:
    """이미 열람권을 가진 모의고사 원본. 여기서 만든 변형은 크레딧이 들지 않는다."""
    if not question_ids:
        return set()
    got = rows("question_access", select="question_id", is_free="eq.false", question_id=f"in.({','.join(question_ids)})")
    return {str(r["question_id"]) for r in got}


# ---------------------------------------------------------------- 읽기: 재료(지문)

def mock_exam(grade: int, year: int, month: int) -> dict | None:
    got = data_query("original_exams", "exam_id,year,month,grade,organization",
                     [("year", "eq", year), ("month", "eq", month), ("grade", "eq", grade)], limit=5)
    return got[0] if got else None


def mock_questions(exam_id: str, numbers: list[int] | None = None) -> list[dict]:
    filters: list[tuple[str, str, Any]] = [("exam_id", "eq", exam_id)]
    if numbers:
        filters.append(("number", "in", numbers))
    return data_query("original_questions", "question_id,exam_id,number,instruction,passage_refined,passage_raw,passage_raw_1,passage_raw_2,is_excluded",
                      filters, order=("number", True), limit=60)


def supp_materials(name: str) -> list[dict]:
    return data_query("supplementary_materials", "id,material_name,publisher,series,year,grade_or_level",
                      [("material_name", "ilike", f"%{name}%")], limit=8)


def supp_materials_by_id(ids: list[str]) -> list[dict]:
    return data_query("supplementary_materials", "id,material_name,publisher,series,year,grade_or_level", [("id", "in", ids)]) if ids else []


def supp_lessons(material_ids: list[str] | None = None, ids: list[str] | None = None) -> list[dict]:
    f: list[tuple[str, str, Any]] = [("material_id", "in", material_ids)] if material_ids else [("id", "in", ids or [])]
    return data_query("supplementary_lessons", "id,material_id,lesson_order,lesson_title", f, order=("lesson_order", True), limit=300)


def supp_passages(lesson_ids: list[str] | None = None, ids: list[str] | None = None, with_text: bool = False) -> list[dict]:
    cols = "id,material_id,lesson_id,passage_order,title" + (",passage_raw,passage_refined" if with_text else "")
    f: list[tuple[str, str, Any]] = [("lesson_id", "in", lesson_ids)] if lesson_ids else [("id", "in", ids or [])]
    return data_query("supplementary_passages", cols, f, order=("passage_order", True), limit=300)


def ext_sources(name: str | None = None, ids: list[str] | None = None) -> list[dict]:
    """선생님이 뚝딱에 등록해 둔 외부 지문 묶음."""
    params = {"select": "id,source_name,total_passages,created_at", "deleted_at": "is.null", "order": "created_at.desc", "limit": "40"}
    if name:
        params["source_name"] = f"ilike.*{name}*"
    if ids:
        params["id"] = f"in.({','.join(ids)})"
    return rows("user_passage_sources", **params)


def ext_passages(source_id: str, indices: list[int] | None = None, with_text: bool = False, limit: int = 400) -> list[dict]:
    """등록한 지문 묶음 하나의 지문들. 묶음마다 따로 읽어서, 한 묶음이 길어도 다른 묶음의 지문이 잘리지 않는다."""
    cols = "id,source_id,passage_index,question_number" + (",passage_text,passage_text_2" if with_text else "")
    params = {"select": cols, "source_id": f"eq.{source_id}", "order": "passage_index.asc", "limit": str(limit)}
    if indices:
        params["passage_index"] = f"in.({','.join(str(i) for i in sorted(set(indices)))})"
    return rows("user_passages", **params)


# ---------------------------------------------------------------- 읽기: 글로 지문 찾기 (출처 찾기, 이미 넣은 지문인지 보기)

def mock_by_text(pattern: str) -> list[dict]:
    """본문에 그 토막이 든 모의고사 문항. pattern 은 ilike 모양('%낱말%낱말%')."""
    return data_query("original_questions", "question_id,exam_id,number,instruction,passage_raw,passage_raw_1,passage_raw_2,passage_refined,underlines,choices,correct_answer,is_excluded",
                      [("passage_raw", "ilike", pattern)], limit=3)


def supp_by_text(pattern: str) -> list[dict]:
    return data_query("supplementary_passages", "id,material_id,lesson_id,passage_order,title,passage_raw", [("passage_raw", "ilike", pattern)], limit=3)


def ext_by_text(pattern: str) -> list[dict]:
    """선생님이 자료함에 넣어 둔 외부 지문 가운데 그 토막이 든 것(지운 묶음은 뺀다)."""
    got = rows("user_passages", select="id,source_id,passage_index,passage_text", passage_text=f"ilike.{pattern.replace('%', '*')}", limit="3")
    live = {s["id"] for s in ext_sources(ids=sorted({p["source_id"] for p in got}))} if got else set()
    return [p for p in got if p["source_id"] in live]


def exam(exam_id: str) -> dict | None:
    got = data_query("original_exams", "exam_id,year,month,grade,organization", [("exam_id", "eq", exam_id)], limit=1)
    return got[0] if got else None


# ---------------------------------------------------------------- 외부 지문을 자료함에 넣기: 뚝딱 웹과 같은 길
# 근거(뚝딱 저장소): src/hooks/useExternalPassageWizard.ts(handleExtract → persistExtraction), src/utils/passageAgent.ts(/passage/extract, /passage/select-types),
# src/utils/userPassages.ts(saveExtractResult → rpc create_passage_extraction, saveTypeRecommendations),
# supabase/migrations/20261127120000_create_passage_extraction.sql. 넣는 것 자체에는 크레딧이 들지 않는다(credit-charge-passage 는 변형문제 선차감이다).

AGENT_EXTRACT, AGENT_SELECT_TYPES, PASSAGE_RPC = "/passage/extract", "/passage/select-types", "create_passage_extraction"
PASSAGE_ROW_KEYS = ("id", "question_number", "passage_text", "passage_text_2", "instruction", "question_type", "has_blanks", "has_underlines",
                    "is_complete", "choices", "score", "glossary", "source_metadata", "analysis")
SOURCE_ROW_KEYS = ("id", "user_id", "source_name", "input_type", "raw_content", "file_url", "content_detection", "origin_project_id", "origin_season_key")


def _agent(path: str, body: dict, timeout: float = 180.0, what: str = "뚝딱이 지문을 분석하지 못했어요") -> dict:
    """뚝딱의 지문 분석 서비스를 선생님 토큰으로 부른다(뚝딱 웹이 외부 지문을 넣을 때 부르는 곳이다)."""
    from .config import tukddak_agent

    base = tukddak_agent(_base())
    for attempt in (0, 1):
        try:
            token = vault.access_token(force_refresh=attempt == 1)
        except vault.Unavailable as e:
            raise TukddakError("UNREACHABLE", "뚝딱에 닿지 못했어요") from e
        try:
            r = httpx.post(f"{base}{path}", json=body, timeout=timeout, headers={"authorization": f"Bearer {token}"})
        except (httpx.ConnectError, httpx.ConnectTimeout) as e:
            raise TukddakError("UNREACHABLE", "뚝딱의 지문 분석 서비스에 닿지 못했어요") from e
        except httpx.HTTPError as e:
            raise TukddakError("NO_REPLY", "뚝딱의 지문 분석 서비스가 답하지 않았어요") from e
        if r.status_code != 401:
            break
    else:
        raise LoginExpired("뚝딱 로그인이 만료됐어요")
    data = _body(r)
    if r.status_code >= 300 or not isinstance(data, dict) or data.get("success") is False:
        raise TukddakError(str(r.status_code), what, r.status_code, detail=(r.text or "")[:500])
    return data


# ---------------------------------------------------------------- 학교 기출: 올리기, 문항 추출, 출제 분석 (뚝딱 웹의 '기출 올리기'와 같은 길)

EXAM_BUCKET = "uploads"
EXAM_SIGN_SEC = 3600


def _storage_path(path: str) -> str:
    from urllib.parse import quote

    return "/".join(quote(part, safe="") for part in path.split("/"))


def exam_upload(school_id: int | None, grade: int, data: bytes, mime: str, ext: str) -> str:
    """기출 원본을 선생님의 뚝딱 저장소에 올리고 그 경로를 돌려준다(뚝딱 웹의 uploadSchoolExam 과 같은 자리: school-exams/<학교 id 또는 folder>/<학년>/<uuid>.<확장자>)."""
    import uuid

    path = f"school-exams/{school_id if school_id is not None else 'folder'}/{grade}/{uuid.uuid4()}.{ext}"
    r = _send("POST", f"/storage/v1/object/{EXAM_BUCKET}/{_storage_path(path)}", content=data, headers={"content-type": mime, "x-upsert": "false"}, timeout=120)
    if r.status_code >= 300:
        raise TukddakError(str(r.status_code), "기출을 뚝딱에 올리지 못했어요", r.status_code)
    return path


def exam_signed_url(path: str) -> str:
    """올린 원본을 뚝딱의 생성 서버가 읽을 수 있게, 한 시간짜리 주소를 받는다."""
    r = _send("POST", f"/storage/v1/object/sign/{EXAM_BUCKET}/{_storage_path(path)}", json={"expiresIn": EXAM_SIGN_SEC})
    signed = (_body(r) or {}).get("signedURL") if r.status_code < 300 else None
    if not signed:
        raise TukddakError(str(r.status_code), "올린 기출의 주소를 받지 못했어요", r.status_code)
    return f"{_base().rstrip('/')}/storage/v1{signed}"


def exam_extract_request(extraction_id: str, school_id: int | None, grade: int, paths: list[str], input_type: str, urls: list[str]) -> dict:
    """문항 추출 접수의 본문(뚝딱 웹 schoolExamAgent.ts 의 requestSchoolExamExtraction 과 같은 모양). 학교 이름은 넘기지 않는다(뚝딱 웹과 같다: 시험지에서 읽은 값을 덮지 않게)."""
    return {"extraction_id": extraction_id, "school_id": school_id, "grade": str(grade), "storage_path": ",".join(paths),
            "request": {"input_type": input_type, "content": urls[0] if len(urls) == 1 else urls}}


def exam_extract_start(body: dict, school: str | None = None) -> None:
    """문항 추출을 접수하고, 이 기출의 주인을 적는다(주인 기록이 있어야 선생님의 뚝딱 웹에도 이 기출이 보인다). 학교 목록에 없는 학교면 폴더 이름을 열쇠로 적는다."""
    _agent("/school-exam/extract/background", body, timeout=60, what="뚝딱이 기출을 받지 못했어요")
    owner = {"extraction_id": body["extraction_id"], "user_id": _subject(), **({"scope_key": f"folder:{school}"} if body.get("school_id") is None and school else {})}
    r = _send("POST", "/rest/v1/school_exam_extraction_owners", json=owner, headers={"prefer": "return=minimal"})
    if r.status_code >= 300 and r.status_code != 409:
        raise TukddakError(str(r.status_code), "기출의 주인을 뚝딱에 적지 못했어요", r.status_code)


def exam_extraction(extraction_id: str) -> dict | None:
    got = rows("school_exam_extractions", select="id,status,progress,error,result", id=f"eq.{extraction_id}")
    return got[0] if got else None


def exam_partial_consent(extraction_id: str, partial: dict) -> None:
    """일부만 읽힌 기출을 읽힌 문항만으로 분석해도 된다는 선생님의 동의를 적는다(뚝딱 웹의 schoolExamPartialConsents.ts 와 같은 행)."""
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    row = {"extraction_id": extraction_id, "user_id": _subject(), "missing_question_count": int(partial.get("missing_question_count") or 0),
           "expected_question_count": int(partial.get("expected_question_count") or 0), "missing_page_count": partial.get("missing_page_count"),
           "accepted_at": now, "updated_at": now}
    r = _send("POST", "/rest/v1/school_exam_partial_consents", json=row, params={"on_conflict": "extraction_id"},
              headers={"prefer": "resolution=merge-duplicates,return=minimal"})
    if r.status_code >= 300:
        raise TukddakError(str(r.status_code), "동의를 뚝딱에 적지 못했어요", r.status_code)


def exam_profile_start(extraction_ids: list[str], exam_kind: str, grade: int, accepted_partial: list[str] | None = None) -> dict:
    """출제 분석을 접수한다(뚝딱 웹 schoolExamStage.ts 의 /school-exam/profile/start). 답: {profile_job_id, status, result?, error?}."""
    body = {"extraction_ids": extraction_ids, **({"accepted_partial_extraction_ids": accepted_partial} if accepted_partial else {}),
            "exam_kind": exam_kind, "grade": f"고{int(grade)}"}
    return _agent("/school-exam/profile/start", body, timeout=120, what="뚝딱이 출제 분석을 받지 못했어요")


def exam_profile(job_id: str) -> dict | None:
    got = rows("school_exam_profiles", select="id,status,progress_done,progress_total,progress_phase,error,profile,history_question_count", id=f"eq.{job_id}")
    return got[0] if got else None


def analyze_passage(text: str) -> dict:
    """지문 하나를 뚝딱의 분석 서비스에 넘겨 분석을 받는다(글 입력, 나누지 않음). 뚝딱 웹에서 글을 붙여 넣어 등록할 때와 같은 요청이다."""
    data = _agent(AGENT_EXTRACT, {"input_type": "text", "content": text, "split": False})
    got = (data.get("passages") or [None])[0]
    if not isinstance(got, dict) or not (got.get("passage_text") or "").strip():
        raise TukddakError("NO_PASSAGE", "뚝딱이 지문을 분석하지 못했어요")
    return {**got, "_content_detection": data.get("content_detection")}


def select_types(texts: list[str], styles: list[str | None]) -> list[dict]:
    data = _agent(AGENT_SELECT_TYPES, {"passages": [{"passage_text": t, "passage_index": i, "style_category": styles[i]} for i, t in enumerate(texts)],
                                       "include_open_ended": True}, timeout=90)
    return [r for r in (data.get("recommendations") or []) if isinstance(r, dict)]


def create_passage_extraction(source_id: str, name: str, raw: str, detection: dict | None, passages: list[dict]) -> dict:
    """묶음과 지문을 한 번에 저장한다(뚝딱의 RPC 가 둘을 한 트랜잭션으로 넣는다). 같은 묶음 id 로 다시 부르면 다시 넣지 않고 지금 있는 것을 돌려준다."""
    source = {"id": source_id, "user_id": _subject(), "source_name": name, "input_type": "text", "raw_content": raw, "file_url": None,
              "content_detection": detection, "origin_project_id": None, "origin_season_key": None}
    out = rpc(PASSAGE_RPC, p_source=source, p_passages=[{k: p.get(k) for k in PASSAGE_ROW_KEYS} for p in passages])
    if not isinstance(out, dict):
        raise TukddakError("NO_RESULT", "뚝딱에 저장됐는지 확인하지 못했어요")
    return out if out.get("created") is not True else {"created": True, "source_name": name}


def patch_passage_metadata(passage_id: str, key: str, value: Any) -> None:
    """지문의 source_metadata 에 값 하나를 더한다(뚝딱 웹의 patchPassageMetadata: 읽고, 합쳐서, 고친다)."""
    got = rows("user_passages", select="source_metadata", id=f"eq.{passage_id}")
    if not got:
        return
    update("user_passages", passage_id, {"source_metadata": {**(got[0].get("source_metadata") or {}), key: value}})


def delete_ext_source(source_id: str) -> None:
    """외부 지문 묶음을 지운다(뚝딱 웹의 deleteUserSource 와 같이 deleted_at 을 찍는다). 검증이 끝난 뒤 시험용 묶음을 치울 때 쓴다."""
    from datetime import datetime, timezone

    update("user_passage_sources", source_id, {"deleted_at": datetime.now(timezone.utc).isoformat()})


def recent_task(task_type: str, task_name: str, total: int, since_iso: str) -> dict | None:
    """방금 접수한 작업이 뚝딱에 생겼는지 찾는다. 접수 요청의 답을 받지 못했을 때, 접수가 됐는지 가리는 데 쓴다."""
    got = rows("background_tasks", select="id,task_name,total_count,status,created_at", task_type=f"eq.{task_type}", task_name=f"eq.{task_name}",
               total_count=f"eq.{total}", created_at=f"gte.{since_iso}", order="created_at.desc", limit="1")
    return got[0] if got else None


# ---------------------------------------------------------------- 접수: 뚝딱 웹과 같은 요청 모양
# 근거(뚝딱 저장소 whip-up): supabase/functions/variant-generate-starter/{index,build}.ts, generate-starter/{index,build}.ts,
# cancel-task/index.ts, src/utils/backgroundGeneration.ts. 필드 이름은 tests/test_tukddak_contract.py 가 그 코드와 대조한다.

VARIANT_STARTER = "variant-generate-starter"
WORKBOOK_STARTER = "generate-starter"
VARIANT_ITEM_KEYS = ("passage", "source_kind", "l1", "l2", "axes", "question_type_id", "grade", "difficulty", "variation_step", "seed",
                     "sequence_index", "transform_type", "original_question_id", "supplementary_passage_id", "source")
VARIANT_SOURCE_KEYS = ("source_year", "source_month", "source_grade", "source_organization", "source_question_number")
WORKBOOK_ITEM_KEYS = ("section_type", "variant_id", "source_passage", "question_number", "source_title", "source_exam_id", "source_kind",
                      "source_question_numbers", "grade", "difficulty", "sequence_index")


def start_variant(project_id: str, task_name: str, items: list[dict]) -> dict:
    """변형문제 접수. 크레딧 차감, 작업 기록, 생성 서버 호출은 뚝딱의 접수 기능이 한다. {job_id, total_count} 를 돌려준다."""
    return fn(VARIANT_STARTER, {"projectId": project_id, "taskName": task_name, "items": items}, timeout=90)


def start_workbook(project_id: str, task_name: str, items: list[dict], workbook_source: dict, section_types: list[str]) -> dict:
    return fn(WORKBOOK_STARTER, {"projectId": project_id, "taskType": "WORKBOOK", "taskName": task_name,
                                 "workbookSource": workbook_source, "sectionTypes": section_types, "items": items}, timeout=90)


def cancel(job_id: str) -> dict:
    """그만하기. 이미 만든 문항은 문제지로 남고, 아직 만들지 않은 몫은 환불된다."""
    return fn("cancel-task", {"task_id": job_id})


def task(job_id: str) -> dict | None:
    got = rows("background_tasks", select="id,task_type,task_name,status,total_count,completed_count,failed_count,target_type,target_id,metadata",
               id=f"eq.{job_id}")
    return got[0] if got else None


def failure_reasons(job_id: str) -> list[str]:
    """못 만든 문항에 뚝딱이 붙인 사람이 읽을 이유(예: "이 지문으로는 '글의 주제' 유형의 문항을 만들 수 없어요.")."""
    got = rows("background_task_items", select="status,reason:metadata->result->failure_detail->>reason_display", task_id=f"eq.{job_id}", status="eq.error")
    return list(dict.fromkeys(str(r["reason"]).strip() for r in got if r.get("reason")))[:3]


def sheet_items(sheet_id: str, kind: str) -> list[dict]:
    """만든 문항. 변형문제는 worksheet_sheet_items, 워크북은 workbook_items."""
    if kind == "workbook":
        return rows("workbook_items", select="id,section_type,variant_id,display_order,content,generation_status", sheet_id=f"eq.{sheet_id}",
                    order="display_order.asc", limit="300")
    return rows("worksheet_sheet_items",
                select="id,display_order,type,question_type_id,difficulty,instruction,passage,passage_sub,choices,answer,full_details,"
                       "word_bank,condition_text,answer_space,answer_text,source_year,source_month,source_grade,source_organization,source_question_number",
                sheet_id=f"eq.{sheet_id}", order="display_order.asc", limit="300")


def ledger(charge_ids: list[str]) -> list[dict]:
    """이 작업의 차감과 환불. 차감 행과 환불 행 모두 reference_id 가 차감 id 다."""
    if not charge_ids:
        return []
    return rows("credit_ledger", select="amount,type,reference_id,description,created_at", reference_id=f"in.({','.join(charge_ids)})")


# ---------------------------------------------------------------- 동형모의고사: 접수, 지켜보기, 문제지 조립, 환불 (뚝딱 웹의 '동형모의고사 만들기'와 같은 길)
# 근거(뚝딱 저장소 whip-up): src/utils/schoolExamStage.ts(requestMockExamGeneration, createMockExamTask, dispatchPreparedMockExamTask, assembleMockExam,
# refundSchoolMockCredit), src/utils/schoolExamMockSettle.ts(조립 → 환불 → 닫기), src/utils/schoolExamMockCancel.ts(그만하기),
# supabase/migrations/*prepare_school_exam_mock_task*.sql, supabase/functions/school-mock-assemble/index.ts.
# 뚝딱 웹에서는 이 뒤처리(조립, 환불, 닫기)를 열려 있는 브라우저가 한다. 여기서는 이 서버가 같은 순서로 한다.
# 이름과 필드는 tests/test_tukddak_contract.py 가 그 코드와 대조한다.

MOCK_TASK_TYPE = "SCHOOL_EXAM_MOCK"
MOCK_KIND = "school_mock"                      # 크레딧 단가의 이름(generation_credit_rate). 한 문항 20크레딧
MOCK_PREPARE_RPC = "prepare_school_exam_mock_task"
MOCK_DISPATCHED_RPC = "mark_school_exam_mock_task_dispatched"
MOCK_REJECT_RPC = "reject_school_exam_mock_task"
MOCK_CANCEL_RPC = "cancel_school_exam_mock_task"
MOCK_REFUND_RPC = "refund_generation_credits"
MOCK_ASSEMBLE_FN = "school-mock-assemble"
MOCK_GENERATE_PATH = "/school-exam/mock-generate"
MOCK_FORMAT_PATH = "/school-exam/format/options"
MOCK_REQUEST_KEYS = ("mock_exam_id", "extraction_ids", "accepted_partial_extraction_ids", "passages", "school_id", "school_grade", "exam_kind", "grade",
                     "target_count", "profile_document", "instructions", "teacher_constraints")
MOCK_METADATA_KEYS = ("schoolId", "examFolder", "schoolGrade", "schoolName", "examKind", "instructions", "input_passages", "dispatch_request")


def project_school(project_id: str) -> dict | None:
    """그 폴더(프로젝트)의 학교 번호와 학년. 학교 목록에 없는 학교의 폴더는 school_id 가 비어 있다."""
    got = rows("projects", select="id,school,school_id,grade", id=f"eq.{project_id}")
    return got[0] if got else None


EXAM_LIST_COLS = ("id,status,created_at,exam_meta:result->exam_meta,is_valid:result->is_valid,partial:result->partial,"
                  "errors:result->errors,warnings:result->warnings")


def exam_extractions(school_id: int | None, school: str, grade: str) -> list[dict]:
    """선생님이 뚝딱에 올려 둔 그 학교·학년의 기출(최근에 올린 것부터). 뚝딱의 RLS 가 선생님이 올린 것만 내준다.
    학교 목록에 없는 학교는 폴더 이름을 열쇠로 찾는다(뚝딱 웹의 fetchExamExtractions 와 같다). 문항 본문은 읽지 않는다."""
    if school_id is not None:
        return rows("school_exam_extractions", select=EXAM_LIST_COLS, grade=f"eq.{grade}", school_id=f"eq.{school_id}", order="created_at.desc", limit="30")
    r = _send("POST", "/rest/v1/rpc/read_folder_exam_extractions", json={"p_scope_key": f"folder:{school}", "p_grade": str(grade)},
              params={"select": EXAM_LIST_COLS, "order": "created_at.desc", "limit": "30"})
    if r.status_code >= 300:
        raise TukddakError(str((_body(r) or {}).get("code") or r.status_code), "뚝딱에서 기출을 읽지 못했어요", r.status_code)
    return _body(r) or []


def partial_consents(extraction_ids: list[str]) -> set[str]:
    """일부만 읽힌 기출 가운데 선생님이 '읽힌 문항만으로 진행'에 동의해 둔 것."""
    if not extraction_ids:
        return set()
    got = rows("school_exam_partial_consents", select="extraction_id", extraction_id=f"in.({','.join(extraction_ids)})")
    return {str(r["extraction_id"]) for r in got}


def mock_prepare(mock_exam_id: str, target_count: int, task_name: str, metadata: dict) -> dict:
    """동형모의고사 접수의 첫 걸음: 크레딧 차감, 이 회차의 주인 기록, 작업 기록을 뚝딱이 한 번에 한다. {task_id, charge_id}.
    같은 회차 번호와 같은 요청으로 다시 부르면 두 번 차감하지 않고 같은 값을 돌려준다."""
    out = rpc(MOCK_PREPARE_RPC, p_mock_exam_id=mock_exam_id, p_target_count=int(target_count), p_task_name=task_name, p_metadata=metadata)
    if not isinstance(out, dict) or not out.get("success") or not out.get("task_id"):
        err = (out or {}).get("error") if isinstance(out, dict) else None
        e = TukddakError(str(err or "PREPARE_FAILED"), "뚝딱이 동형모의고사를 접수하지 않았어요", 400)
        e.extra = out if isinstance(out, dict) else {}      # INSUFFICIENT_CREDITS 면 balance, required 가 실려 온다
        raise e
    return {"task_id": str(out["task_id"]), "charge_id": str(out.get("charge_id") or "")}


def mock_dispatch(body: dict, task_id: str, charge_id: str) -> None:
    """생성 서버에 회차를 맡긴다. 본문은 접수 때 뚝딱에 적어 둔 요청(dispatch_request)과 똑같아야 한다."""
    _agent(MOCK_GENERATE_PATH, {**body, "task_id": task_id, "charge_id": charge_id}, timeout=60, what="뚝딱이 동형모의고사를 받지 못했어요")


def mock_mark_dispatched(task_id: str) -> None:
    rpc(MOCK_DISPATCHED_RPC, p_task_id=task_id)


def _accepted(out: Any, code: str) -> dict:
    """환불이 딸린 함수의 답. success 가 참이 아니면 받아들여지지 않은 것이다(뚝딱 웹도 그렇게 본다)."""
    if not isinstance(out, dict) or out.get("success") is not True:
        raise TukddakError(str((out or {}).get("error") or code) if isinstance(out, dict) else code, "뚝딱이 환불을 받아 주지 않았어요", 400)
    return out


def mock_reject(task_id: str) -> dict:
    """생성 서버가 받아 주지 않았다. 차감한 크레딧을 모두 돌려주고 작업을 닫는다."""
    return _accepted(rpc(MOCK_REJECT_RPC, p_task_id=task_id), "REJECT_FAILED")


def mock_cancel_empty(task_id: str) -> dict:
    """한 문항도 받기 전에 그만둔다: 전액 환불하고 작업을 닫는다. 이미 닫히는 중이면 {cancelled: False, status}."""
    return _accepted(rpc(MOCK_CANCEL_RPC, p_task_id=task_id), "CANCEL_FAILED")


def mock_row(mock_exam_id: str, with_result: bool = False) -> dict | None:
    """생성 서버가 적는 회차 기록. delivered_count 는 문항이 하나 채택될 때마다 오른다."""
    cols = "mock_exam_id,status,delivered_count,target_count,error,created_at,updated_at" + (",result" if with_result else "")
    got = rows("school_exam_mock_exams", select=cols, mock_exam_id=f"eq.{mock_exam_id}")
    return got[0] if got else None


def mock_task_status(task_id: str) -> str | None:
    """작업 기록의 상태만 읽는다(지켜볼 때마다 지문과 분석 문서가 든 기록 전체를 읽지 않게)."""
    got = rows("background_tasks", select="status", id=f"eq.{task_id}")
    return got[0]["status"] if got else None


def mock_assemble(mock_exam_id: str, task_id: str, school_name: str | None) -> dict:
    """끝난(또는 그만둔) 회차의 문항을 문제지로 묶는다. {project_id, sheet_id, item_count, already_assembled}.
    이미 묶은 회차를 다시 부르면 같은 문제지를 돌려준다. 못 묶으면 TukddakError(code: MOCK_NOT_READY, NO_RENDERABLE_QUESTIONS, ASSEMBLE_IN_PROGRESS, TASK_NOT_ACTIVE …)."""
    r = _send("POST", f"/functions/v1/{MOCK_ASSEMBLE_FN}", timeout=120,
              json={"mock_exam_id": mock_exam_id, "task_id": task_id, **({"school_name": school_name} if school_name else {})})
    out = _body(r)
    if not isinstance(out, dict) or r.status_code >= 300 or not out.get("success") or not out.get("project_id"):
        err = out.get("error") if isinstance(out, dict) else None
        code = err.get("code") if isinstance(err, dict) else err
        raise TukddakError(str(code or r.status_code), "뚝딱이 문제지를 묶지 못했어요", r.status_code)
    if not isinstance(out.get("item_count"), int) or out["item_count"] <= 0:
        raise TukddakError("ASSEMBLE_IN_PROGRESS", "뚝딱이 문제지를 묶는 중이에요", 409)
    return out


def mock_refund(charge_id: str, kept: int) -> dict:
    """문제지에 실린 문항 수(kept)만 남기고 나머지 크레딧을 돌려받는다. 모두 돌려받으려면 0. {refunded_amount, remaining_balance}.
    같은 차감에 이미 환불이 있으면 다시 하지 않고 그때의 금액을 돌려준다."""
    out = rpc(MOCK_REFUND_RPC, p_charge_id=charge_id, p_kind=MOCK_KIND, p_actual_units=int(kept))
    if not isinstance(out, dict) or not out.get("success"):
        raise TukddakError(str((out or {}).get("error") if isinstance(out, dict) else "REFUND_FAILED"), "뚝딱이 환불을 받아 주지 않았어요", 400)
    return out


def mock_task_patch(task_id: str, changes: dict, only_uncancelled: bool = False) -> bool:
    """동형모의고사 작업 기록을 고친다(진행 수, 닫기). 아직 닫히지 않은 기록만 고쳐진다. 고쳤으면 True, 누가 먼저 닫았으면 False."""
    params = {"id": f"eq.{task_id}", "task_type": f"eq.{MOCK_TASK_TYPE}", "status": "in.(loading,finalizing)"}
    if only_uncancelled:
        params["metadata->>cancelled_at"] = "is.null"
    r = _send("PATCH", "/rest/v1/background_tasks", json=changes, params=params, headers={"prefer": "return=representation"})
    if r.status_code >= 300:
        raise TukddakError(str((_body(r) or {}).get("code") or r.status_code), "뚝딱의 작업 기록을 고치지 못했어요", r.status_code)
    return bool(_body(r))


def mock_material(mock_exam_id: str) -> dict | None:
    """그 회차로 묶어 둔 문제지(조립의 답을 받지 못했을 때 되찾는다). {project_id, sheet_id}."""
    ps = rows("projects", select="id", source_mock_exam_id=f"eq.{mock_exam_id}", deleted_at="is.null", order="created_at.asc", limit="1")
    if not ps:
        return None
    ss = rows("worksheet_sheets", select="id", project_id=f"eq.{ps[0]['id']}", type="eq.mock", deleted_at="is.null", order="created_at.asc", limit="1")
    return {"project_id": ps[0]["id"], "sheet_id": ss[0]["id"] if ss else None}


def mock_ledger(charge_id: str) -> list[dict]:
    """이 회차의 차감과 환불. 차감 행은 그 id 가 차감 번호이고, 환불 행은 reference_id 가 차감 번호다."""
    return rows("credit_ledger", select="id,amount,type,reference_id,description,created_at", **{"or": f"(id.eq.{charge_id},reference_id.eq.{charge_id})"})


def mock_school_paper(mock_exam_id: str) -> dict | None:
    """그 학교 시험지 양식으로 짠 PDF 가 있는지 생성 서버에 묻는다. {status, page_count, pdf_url}. 양식이 없거나 꺼져 있으면 None."""
    from .config import tukddak_agent

    try:
        token = vault.access_token()
    except vault.Unavailable as e:
        raise TukddakError("UNREACHABLE", "뚝딱에 닿지 못했어요") from e
    try:
        r = httpx.get(f"{tukddak_agent(_base())}{MOCK_FORMAT_PATH}", params={"mock_exam_id": mock_exam_id}, timeout=20,
                      headers={"authorization": f"Bearer {token}"})
    except httpx.HTTPError as e:
        raise TukddakError("NO_REPLY", "뚝딱의 생성 서버가 답하지 않았어요") from e
    data = _body(r)
    if r.status_code >= 300 or not isinstance(data, dict) or not data.get("enabled"):
        return None
    paper = data.get("paper")
    return paper if isinstance(paper, dict) else None


# ---------------------------------------------------------------- 읽기: 사용 기록 (뚝딱 담당 app/steward.py 가 쓴다)

def rows_all(table: str, cap: int = 6000, page: int = 1000, **params: str) -> list[dict]:
    """여러 쪽에 걸친 표를 끝까지(또는 cap 까지) 읽는다."""
    out: list[dict] = []
    while len(out) < cap:
        got = rows(table, **params, limit=str(page), offset=str(len(out)))
        out += got
        if len(got) < page:
            break
    return out[:cap]


def usage_sheets(project_ids: list[str], limit: int = 300) -> list[dict]:
    """그 폴더들에 만든 문제지(최근 것부터). 워크북 유형은 문제지에 적힌 것(section_types)을 쓰고, 출력 설정은 화면 설정(view)만 가져온다."""
    if not project_ids:
        return []
    return rows("worksheet_sheets", select="id,project_id,title,type,section_types,created_at,view:material_settings->view", deleted_at="is.null",
                project_id=f"in.({','.join(project_ids)})", order="created_at.desc", limit=str(limit))


def usage_items(sheet_ids: list[str]) -> list[dict]:
    """변형문제 문항의 유형, 난이도, 변형 수준, 출처. 문항 내용은 읽지 않는다."""
    out: list[dict] = []
    for i in range(0, len(sheet_ids), 40):
        out += rows_all("worksheet_sheet_items", select="sheet_id,question_type_id,difficulty,transform_type,source_year,source_month,source_grade",
                        sheet_id=f"in.({','.join(sheet_ids[i:i + 40])})", order="sheet_id.asc,id.asc")      # 쪽을 나눠 읽을 때 순서가 흔들리지 않게
    return out


def usage_tasks(limit: int = 500) -> list[dict]:
    """만들기 작업 기록: 언제, 몇 개를 맡겼고 몇 개가 됐는지."""
    return rows("background_tasks", select="id,task_type,status,total_count,completed_count,failed_count,created_at", deleted_at="is.null",
                order="created_at.desc", limit=str(limit))


def usage_ledger(since_iso: str) -> list[dict]:
    return rows_all("credit_ledger", cap=3000, select="amount,type,created_at", created_at=f"gte.{since_iso}", order="created_at.desc")
