"""Default test databases belong to a physical checkout path, not a branch name."""

import os
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qsl, unquote_to_bytes, urlsplit

_TEST_SERVER = "agent@localhost:55432"
_ADMIN_URL = f"postgresql://{_TEST_SERVER}/postgres"


def database_names(root: Path) -> tuple[str, str]:
    ident = sha256(os.fsencode(root.resolve())).hexdigest()[:32]
    return f"agent_test_app_{ident}", f"agent_test_dbos_{ident}"


def _create_database(name: str) -> None:
    import psycopg

    with psycopg.connect(_ADMIN_URL, autocommit=True) as conn:
        if not conn.execute("select 1 from pg_database where datname = %s", (name,)).fetchone():
            # The identifier comes only from database_names().
            conn.execute(f'create database "{name}"')


def test_urls(root: Path, app_url: str | None, dbos_url: str | None,
              create=_create_database) -> tuple[str, str]:
    if not app_url:
        app_name, dbos_name = database_names(root)
        create(app_name)
        return (f"postgresql+psycopg://{_TEST_SERVER}/{app_name}",
                dbos_url or f"postgresql://{_TEST_SERVER}/{dbos_name}")
    if not dbos_url:
        url = urlsplit(app_url)
        # libpq can prefer a query dbname to the path, and PostgreSQL
        # can truncate long identifiers. Never fall back to the app DB.
        dbos_path = f"{url.path}_dbos"
        if (not url.path[1:] or len(unquote_to_bytes(dbos_path[1:])) > 63
                or any(key == "dbname" for key, _ in parse_qsl(url.query, keep_blank_values=True))):
            raise ValueError("별도 시스템 DB를 정할 수 없는 TEST_DATABASE_URL이에요. TEST_DBOS_URL도 지정해 주세요.")
        dbos_url = url._replace(scheme="postgresql", path=dbos_path).geturl()
    return app_url, dbos_url


def remove_worktree(base: Path, name: str) -> None:
    if name in {"", ".", ".."} or Path(name).name != name:
        raise ValueError("경로가 아닌 작업 폴더 이름만 주세요.")
    managed = base / ".worktrees"
    target = managed / name
    if target.resolve() != target or not target.is_dir():
        raise ValueError(f"관리하는 실제 작업 폴더가 아니에요: {target}")
    registered = subprocess.check_output(["git", "worktree", "list", "--porcelain", "-z"], cwd=base)
    if b"worktree " + os.fsencode(target) not in registered.split(b"\0"):
        raise ValueError(f"Git에 등록된 작업 폴더가 아니에요: {target}")

    status = subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=all"], cwd=target,
    )
    if status:
        raise ValueError(f"커밋하지 않은 것이 있어서 멈춰요: {target}")

    import psycopg

    names = database_names(target)
    # No --force: Git refuses locked worktrees and worktrees with unsaved changes.
    subprocess.run(["git", "worktree", "remove", str(target)], cwd=base, check=True)
    if target.exists() or target.is_symlink():
        raise ValueError(f"삭제한 경로가 다시 생겨서 테스트 DB를 유지해요: {target}")

    # Git has removed the checkout; never drop explicitly configured databases.
    print(f"없앰: {target}")
    with psycopg.connect(_ADMIN_URL, autocommit=True) as conn:
        for db in names:
            conn.execute(f'drop database if exists "{db}" with (force)')
            print("테스트 DB 정리:", db)


if __name__ == "__main__":
    try:
        remove_worktree(Path(sys.argv[1]).resolve(), sys.argv[2])
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except ValueError as exc:
        sys.exit(str(exc))
