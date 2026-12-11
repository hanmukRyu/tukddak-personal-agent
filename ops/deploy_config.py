#!/usr/bin/env python3
"""The Cloud Run environment replacement shared by the checker and deployer."""

import argparse
import re
import sys
from pathlib import Path


ENV_KEYS = ("LLM_MODEL", "LLM_SMALL_MODEL", "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY")
FROM_ENV_FILE = ENV_KEYS + ("TOSS_CLIENT_KEY",)


def read_env(path):
    """Use the last literal KEY= line, as deploy-gcloud.sh's env_of does."""
    try:
        text = Path(path).read_bytes().decode("utf-8")
    except FileNotFoundError:
        return None
    return dict(
        match.groups() for line in text.split("\n")
        if (match := re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)", line))
    )


def model_secrets(deploy_env):
    openai = {"staging": "tukddak-staging-openai-key", "prod": "exam-agent-openai-key"}
    if deploy_env not in openai:
        raise ValueError("DEPLOY_ENV 는 staging 또는 prod 여야 해요.")
    return openai[deploy_env], "exam-agent-gemini-key"


def build_config(env, service, public_url, deploy_env, login_allowed_emails):
    openai, gemini = model_secrets(deploy_env)
    plain = {
        "REQUIRE_LOGIN": "1",
        "PUBLIC_BASE_URL": public_url,
        "BROWSER_MODE": "playwright",
        **{key: env.get(key, "") for key in FROM_ENV_FILE},
        "LOGIN_ALLOWED_EMAILS": login_allowed_emails,
    }
    refs = {
        "DATABASE_URL": f"{service}-database-url",
        "DBOS_SYSTEM_DATABASE_URL": f"{service}-dbos-url",
        "OPENAI_API_KEY": openai,
        "GEMINI_API_KEY": gemini,
        "SESSION_SECRET": f"{service}-session-secret",
        "TOKEN_ENCRYPTION_KEY": f"{service}-token-key",
        "LOGIN_SEAL_PRIVATE_KEY": f"{service}-login-seal-key",
    }
    if plain["TOSS_CLIENT_KEY"].startswith("test_"):
        refs["TOSS_SECRET_KEY"] = f"{service}-toss-secret-key"
    invalid = [key for key, value in plain.items() if any(c in value for c in "|\n\x00")]
    if invalid:
        raise ValueError("배포 환경 변수의 구분 문자 또는 널 문자가 설정값에 있어요: " + ", ".join(invalid))
    return {"env": plain, "secrets": {key: f"{name}:latest" for key, name in refs.items()}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="kind", required=True)
    keys = commands.add_parser("model-secrets")
    keys.add_argument("deploy_env")
    for kind in ("env", "secrets"):
        config = commands.add_parser(kind)
        for name in ("env_file", "service", "public_url", "deploy_env", "login_allowed_emails"):
            config.add_argument(name)
    a = p.parse_args()
    try:
        if a.kind == "model-secrets":
            print(*model_secrets(a.deploy_env))
        else:
            env = read_env(a.env_file)
            if env is None:
                raise ValueError("배포 환경 파일을 읽지 못했어요.")
            config = build_config(env, a.service, a.public_url, a.deploy_env, a.login_allowed_emails)
            prefix, separator = ("^|^", "|") if a.kind == "env" else ("", ",")
            print(prefix + separator.join(f"{k}={v}" for k, v in config[a.kind].items()))
    except (OSError, ValueError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
