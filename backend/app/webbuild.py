"""빌드된 화면을 내주고, 그 화면이 어느 빌드인지 알려 준다.

배포하면 서버는 곧바로 새것이 되지만, 선생님이 열어 둔 화면은 브라우저가 받아 둔 예전 것 그대로다.
화면이 스스로 새것으로 바뀌려면 두 가지가 필요하다.
- 서버가 지금 내주는 화면의 빌드 번호를 화면이 알 수 있어야 한다. 빌드할 때 index.html 에 적어 둔 번호(frontend/vite.config.ts)를
  여기서 읽고, main 이 API 응답마다 그 번호를 실어 보낸다. 화면은 자기 번호와 다르면 새로 고친다(frontend/src/fresh.ts).
- 새로 고칠 때 브라우저가 index.html 을 다시 받아야 한다. 그래서 index.html 은 올 때마다 서버에 새것인지 묻게 한다.
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

HEADER = "x-web-build"
_META = re.compile(r'<meta name="build" content="([0-9a-f]+)"')


def build_id(dist: Path) -> str | None:
    """빌드된 화면의 번호. 빌드가 없거나 번호를 적지 않은 빌드면 None."""
    try:
        found = _META.search((dist / "index.html").read_text(encoding="utf-8"))
    except OSError:
        return None
    return found.group(1) if found else None


class _Files(StaticFiles):
    def file_response(self, full_path, stat_result, scope, status_code=200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        path = Path(full_path)
        if path.suffix == ".html":
            response.headers["cache-control"] = "no-cache"
        elif path.parent.name == "assets":      # 이름에 내용의 해시가 든 파일. 내용이 바뀌면 이름도 바뀐다
            response.headers["cache-control"] = "public, max-age=31536000, immutable"
        return response


def mount(app: FastAPI, dist: Path) -> None:
    app.mount("/", _Files(directory=str(dist), html=True), name="web")
