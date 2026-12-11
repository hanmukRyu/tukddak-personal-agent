#!/usr/bin/env python3
"""배포할 폴더를 꺼내고, 배포 전후에 볼 것을 한 번에 본다. 서버와 클라우드는 읽기만 한다.

  python3 .claude/skills/deploy-staging/deploy_check.py folder  [--env staging|prod] [--sha <커밋>] [--env-file <경로>]
  cd <배포용 폴더> && python3 <점검 스크립트> before  [--env staging|prod] [--open-login] [--setup] [--record-state FILE | --expect-state FILE]
  cd <배포용 폴더> && python3 <점검 스크립트> after   [--env staging|prod] [--open-login] [--expect-state FILE]
  python3 <점검 스크립트> cleanup <배포용 폴더>

folder : 올릴 커밋을 .worktrees/deploy-… 에 따로 꺼내고 .env 를 잇는다(stage 는 ~/.config/tukddak-personal-agent/stage.env 가 있으면 그것,
         없으면 맨 위 폴더의 .env. 운영은 --env-file 로 준다). 만든 폴더와 이 스크립트의 절대 경로를 찍는다
         (올릴 커밋에는 이 스크립트가 없을 수 있어서, 뒤의 명령은 그 절대 경로로 돌린다).
before : (돌린 폴더의) 올릴 커밋과 origin/main 의 관계, .env, 지금 서버에 올라가 있는 커밋, 이 .env 로 올리면 바뀌는 설정.
after  : 새 리비전이 트래픽을 받는지, 올린 커밋인지, 로그인 설정이 비지 않았는지, 로그의 오류, 직전 리비전과 달라진 설정.
cleanup: folder 가 만든 폴더를 지운다.

before 와 after 는 돌린 폴더의 HEAD 와 .env 를 본다. 배포 스크립트도 자기가 들어 있는 폴더의 HEAD 와 .env 를 쓴다.
그래서 셋은 같은 폴더에서 돌려야 한다(cd <폴더> && … 로 한 줄에).
값(.env, 서버 환경 변수)은 찍지 않는다. 있는지와 같은지만 말한다.
--record-state 는 확인한 입력을 0600 파일에 기록할 뿐, [주의]를 승인하지 않는다. 검토한 뒤 --expect-state 로 다시 확인한다.
대상은 ops/deploy-gcloud.sh 와 같은 환경 변수(PROJECT_ID, REGION, SERVICE, INSTANCE)로 바꾼다. 기본값도 그 스크립트에서 읽는다.
[실패]가 하나라도 있으면 1 로 끝난다. [주의]는 사람이 판단할 것이다.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import runpy
import stat
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

MANIFEST_PATH = Path("ops/deploy_config.py")
MANIFEST = Path(__file__).resolve().parents[3] / MANIFEST_PATH
MANIFEST_DIGEST = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
CONFIG = runpy.run_path(str(MANIFEST))
ENV_KEYS = CONFIG["ENV_KEYS"]
FROM_ENV_FILE = CONFIG["FROM_ENV_FILE"]
read_env = CONFIG["read_env"]
SQL_NOTE = "run.googleapis.com/cloudsql-instances"
SECRET_ALIASES = "run.googleapis.com/secrets"
# stage 서버에 올릴 설정을 개발용 .env 와 따로 둘 때의 자리. stage 에만 켜는 값(크레딧 충전의 TOSS_CLIENT_KEY)이 여기 있다.
# 개발용 .env 에 넣으면 app/config.py 가 그것을 읽어 로컬 테스트와 로컬 서버까지 바뀐다.
STAGE_ENV_FILE = "~/.config/tukddak-personal-agent/stage.env"
HELPER_DIGEST = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
FAILED = []


def say(level, text):
    print(f"[{level}] {text}")
    if level == "실패":
        FAILED.append(text)


def run(*cmd, check=True):
    out = subprocess.run(cmd, capture_output=True, text=True)
    if check and out.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:4])} …: {out.stderr.strip()[:300]}")
    return out


def git(*args, check=True):
    return run("git", *args, check=check).stdout.strip()


def script_defaults(root):
    """대상 서비스와 '운영 Supabase' 표시는 배포 스크립트가 정한다. 여기에 따로 적어 두면 어긋난다."""
    text = deploy_script(root)
    found = {}
    for key in ("PROJECT_ID", "REGION", "SERVICE", "INSTANCE"):
        m = re.search(rf'^{key}="\$\{{{key}:-([^}}]+)\}}"', text, re.M)
        if not m:
            raise RuntimeError(f"ops/deploy-gcloud.sh 에서 {key} 의 기본값을 읽지 못했어요. 스크립트가 바뀌었으면 이 점검도 고쳐야 해요.")
        found[key] = m.group(1)
    m = re.search(r"in \*([a-z0-9]+)\*\) DEPLOY_ENV=prod", text)
    if not m:
        raise RuntimeError("ops/deploy-gcloud.sh 에서 운영 Supabase 를 가리는 줄을 읽지 못했어요.")
    found["PROD_MARK"] = m.group(1)
    return found


def deploy_script(root):
    return (Path(root) / "ops" / "deploy-gcloud.sh").read_text(encoding="utf-8")


def read_deploy_env(root):
    return read_env(os.environ.get("DEPLOY_ENV_FILE") or Path(root) / ".env")


def gcloud_json(project, *args):
    out = run("gcloud", f"--project={project}", *args, "--format=json", check=False)
    if out.returncode != 0:
        return None, out.stderr.strip()
    return json.loads(out.stdout or "null"), ""


def container(spec):
    return spec["containers"][0]


def plain_env(spec):
    return {e["name"]: e.get("value", "") for e in container(spec).get("env", []) if "valueFrom" not in e}


def secret_env(spec):
    refs = {}
    for env in container(spec).get("env", []):
        if "valueFrom" in env:
            ref = env["valueFrom"]["secretKeyRef"]
            refs[env["name"]] = f"{ref['name']}:{ref.get('key', '')}"
    return refs


def env_projection(spec):
    return {"env": plain_env(spec), "secrets": secret_env(spec)}


def check_projection(state, live):
    """The deployer supports one container and bare, same-project environment secrets."""
    specs = [state["template"], *(rev["spec"] for rev in live.values())]
    aliases = [state["annotations"].get(SECRET_ALIASES), *(rev["secret_aliases"] for rev in live.values())]
    supported = True
    if any(len(spec.get("containers", [])) != 1 for spec in specs):
        say("실패", "서비스 템플릿과 트래픽을 받는 리비전마다 컨테이너가 하나여야 해요.")
        supported = False
    if any("secret" in volume for spec in specs for volume in spec.get("volumes", [])):
        say("실패", "서비스 템플릿 또는 트래픽을 받는 리비전에 비밀값 볼륨이 있어요. 이 배포 스크립트는 비밀값 볼륨을 보존하지 않아요.")
        supported = False
    if any(value not in (None, "") for value in aliases):
        say("실패", "서비스 템플릿 또는 트래픽을 받는 리비전에 비밀값 별칭이 있어요. 이 배포 스크립트는 같은 프로젝트의 비밀값 이름만 지원해요.")
        supported = False
    return supported


def config_diff(previous, desired):
    before, after = set(previous["env"]) | set(previous["secrets"]), set(desired["env"]) | set(desired["secrets"])
    removed = sorted(before - after)
    updated = sorted(
        key for key in after
        if any(previous[kind].get(key) != desired[kind].get(key) for kind in desired)
    )
    return updated, removed


def image_sha(image):
    tag = image.rsplit(":", 1)[-1] if "@" not in image else ""
    return tag if re.fullmatch(r"[0-9a-f]{40}", tag) else ""


def known(sha):
    return run("git", "cat-file", "-e", f"{sha}^{{commit}}", check=False).returncode == 0


def ancestor(a, b):
    return run("git", "merge-base", "--is-ancestor", a, b, check=False).returncode == 0


def age_minutes(stamp):
    then = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return (datetime.datetime.now(datetime.timezone.utc) - then).total_seconds() / 60


def describe(project, region, service):
    return gcloud_json(project, "run", "services", "describe", service, f"--region={region}")


def revisions(project, region, service):
    data, _ = gcloud_json(project, "run", "revisions", "list", f"--service={service}", f"--region={region}", "--limit=5")
    if not isinstance(data, list):
        raise RuntimeError("서비스 리비전 목록을 읽지 못했어요. gcloud 로그인이나 권한을 확인해 주세요.")
    return sorted(data, key=lambda r: r["metadata"]["creationTimestamp"], reverse=True)


def revision_sha(rev):
    if len(rev["spec"].get("containers", [])) != 1:
        return ""
    image = container(rev["spec"])["image"]
    source = rev["metadata"].get("annotations", {}).get("client.knative.dev/user-image", "")
    return image_sha(image) or image_sha(source)


def service_state(svc):
    status = svc["status"]
    traffic = {}
    unresolved = False
    for target in status.get("traffic", []):
        # A traffic tag may have its own URL without serving default URL traffic.
        share = target.get("percent", 0)
        if not share:
            continue
        name = target.get("revisionName") or (status.get("latestReadyRevisionName") if target.get("latestRevision") else None)
        if not name:
            unresolved = True
        else:
            traffic[name] = traffic.get(name, 0) + share
    template = svc["spec"]["template"]
    return {
        "template": template["spec"],
        "annotations": template.get("metadata", {}).get("annotations", {}),
        "created": status.get("latestCreatedRevisionName", ""),
        "ready": status.get("latestReadyRevisionName", ""),
        "conditions": readiness(status),
        "traffic": traffic, "unresolved_traffic": unresolved,
        "routes": sorted(
            (t.get("revisionName", ""), t.get("percent", 0), t.get("latestRevision", False), t.get("tag", ""))
            for t in status.get("traffic", [])
        ),
    }


def readiness(status):
    return sorted((c["type"], c["status"], c.get("reason", "")) for c in status.get("conditions", []))


def serving(project, region, state):
    live = {}
    for name in sorted(state["traffic"]):
        rev, _ = gcloud_json(project, "run", "revisions", "describe", name, f"--region={region}")
        if not rev or rev["metadata"]["name"] != name:
            raise RuntimeError(f"트래픽을 받는 리비전 {name} 을 읽지 못했어요.")
        live[name] = {
            "sha": revision_sha(rev), "spec": rev["spec"], "conditions": readiness(rev.get("status", {})),
            "secret_aliases": rev["metadata"].get("annotations", {}).get(SECRET_ALIASES),
        }
    return live


def ready(rev, name, state):
    condition = next((s for t, s, _ in rev["conditions"] if t == "Ready"), None)
    return condition == "True" if condition is not None else name == state["ready"]


def current_revision(state, live):
    """기본 서비스 트래픽을 모두 받는 준비된 리비전 하나만 현재 버전으로 본다."""
    if state["unresolved_traffic"] or len(live) != 1:
        return ""
    name, rev = next(iter(live.items()))
    return name if state["traffic"][name] == 100 and ready(rev, name, state) else ""


def intended_config(a, cfg, env):
    data, _ = gcloud_json(cfg["project"], "projects", "describe", cfg["project"])
    number = str(data.get("projectNumber", "")) if isinstance(data, dict) else ""
    if not re.fullmatch(r"[0-9]+", number):
        raise RuntimeError("배포 대상 프로젝트 번호를 읽지 못했어요.")
    url = f"https://{cfg['service']}-{number}.{cfg['region']}.run.app"
    return CONFIG["build_config"](
        env, cfg["service"], url, os.environ.get("DEPLOY_ENV") or a.env,
        os.environ.get("LOGIN_ALLOWED_EMAILS", ""),
    )


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def bypasses():
    return {name: os.environ.get(name) == "1" for name in ("SKIP_CHECKS", "ALLOW_DIRTY")}


def deployment_input(a, cfg, env, desired, script):
    return {
        "root": cfg["root"], "env": a.env, "open_login": a.open_login, "candidate": a.sha,
        "target": [cfg[key] for key in ("project", "region", "service", "instance")],
        "stage": [cfg[key] for key in ("default_project", "default_region", "default_service")],
        "config": digest([env, desired, os.environ.get("DEPLOY_ENV") or a.env]),
        "bypasses": bypasses(), "manifest": MANIFEST_DIGEST,
        "deployer": hashlib.sha256(script.encode()).hexdigest(), "checker": HELPER_DIGEST,
    }


def candidate_module_matches(root):
    path = Path(root) / MANIFEST_PATH
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == MANIFEST_DIGEST


def load_state(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, encoding="utf-8") as f:
            mode = os.fstat(f.fileno()).st_mode
            if not stat.S_ISREG(mode) or stat.S_IMODE(mode) != 0o600:
                raise ValueError
            state = json.load(f)
            if not isinstance(state, dict) or state.get("version") != 2:
                raise ValueError
            if not isinstance(state["input"], dict) or type(state["setup"]) is not bool or not isinstance(state["revision"], str):
                raise ValueError
            if not re.fullmatch(r"[a-f0-9]{64}", state["review"]):
                raise ValueError
            return state
    except (OSError, KeyError, TypeError, ValueError):
        raise RuntimeError("검토 상태 파일을 안전하게 읽지 못했어요(0600 일반 파일이 필요해요).") from None


def save_state(path, state):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        os.fchmod(f.fileno(), 0o600)
        json.dump(state, f, sort_keys=True)
        f.write("\n")


def fetch_origin():
    try:
        run("git", "fetch", "origin", "--quiet")
    except RuntimeError:
        raise RuntimeError("git fetch origin 에 실패했어요. 이전 origin/main 으로 계속하지 않아요.") from None


def base_of(root):
    """작업 폴더들이 모이는 맨 위 폴더. scripts/worktree.sh 와 같은 자리다."""
    return root.split("/.worktrees/")[0]


def folder(a, cfg):
    """배포용 폴더는 브랜치도 테스트 DB 도 필요 없어서 scripts/worktree.sh 를 쓰지 않는다. 이름에 시각을 넣어 다른 세션의 것과 겹치지 않는다."""
    base = base_of(cfg["root"])
    fetch_origin()
    sha = git("rev-parse", "--verify", f"{a.sha or 'origin/main'}^{{commit}}")
    if a.env == "prod" and not a.env_file:
        say("실패", "운영 배포용 폴더에는 --env-file 로 운영 .env 를 알려 주어야 해요. 폴더를 만들지 않았어요.")
        return
    stage_file = os.path.expanduser(STAGE_ENV_FILE)
    picked = a.env_file or (stage_file if os.path.isfile(stage_file) else os.path.join(base, ".env"))
    source = os.path.realpath(os.path.expanduser(picked))
    if not os.path.isfile(source):
        say("실패", f".env 로 이을 파일이 없어요: {source}. 폴더를 만들지 않았어요." + ("" if a.env_file else f" {STAGE_ENV_FILE} 도 맨 위 폴더의 .env 도 없으면 --env-file 로 알려 주세요."))
        return
    name = f"deploy-{'prod-' if a.env == 'prod' else ''}{sha[:7]}-{datetime.datetime.now():%H%M%S}"
    path = os.path.join(base, ".worktrees", name)
    run("git", "worktree", "add", "--detach", path, sha)
    os.symlink(source, os.path.join(path, ".env"))
    say("OK", f"커밋 {sha[:7]} {git('log', '-1', '--format=%s', sha)[:70]}")
    say("OK", f".env 로 이은 파일: {source}")
    print(f"배포용 폴더: {path}")
    print(f"점검 스크립트: {os.path.realpath(__file__)}")
    print("이 뒤의 명령은 모두 cd <배포용 폴더> && python3 <점검 스크립트> … 로 한 줄에 돌려요. 끝나면 cleanup 으로 지워요.")


def cleanup(a, cfg):
    """folder 가 만든 모양(deploy-[prod-]<커밋 7자>-<시각>, 브랜치 없는 HEAD, .env 는 링크)일 때만 지운다. 일하던 폴더를 지우지 않게."""
    base = base_of(cfg["root"])
    path = os.path.realpath(a.path) if a.path else ""
    link = os.path.join(path, ".env")
    mine = (path and os.path.dirname(path) == os.path.join(os.path.realpath(base), ".worktrees")
            and re.fullmatch(r"deploy-(prod-)?[0-9a-f]{7}-[0-9]{6}", os.path.basename(path))
            and run("git", "-C", path, "symbolic-ref", "-q", "HEAD", check=False).returncode != 0
            and (os.path.islink(link) or not os.path.lexists(link)))
    if not mine:
        say("실패", f"folder 가 만든 배포용 폴더가 아니에요: {a.path or '(경로를 주지 않았어요)'}")
        return
    if os.path.islink(link):
        os.unlink(link)
    os.chdir(base)
    out = run("git", "worktree", "remove", path, check=False)
    if out.returncode != 0:
        say("실패", f"지우지 못했어요: {out.stderr.strip()[:200]}")
    else:
        say("OK", f"지웠어요: {path}")


def before(a, cfg):
    project, region, service, instance = cfg["project"], cfg["region"], cfg["service"], cfg["instance"]
    sha = a.sha
    script = deploy_script(cfg["root"])
    if a.record_state or a.expect_state:
        active = "\n".join(line for line in script.splitlines() if not line.lstrip().startswith("#"))
        if (str(MANIFEST_PATH) not in active or not re.search(r"^check_approved_state\(\) \{", active, re.M)
                or len(re.findall(r"^  check_approved_state$", active, re.M)) != 2):
            raise RuntimeError("이 커밋의 ops/deploy-gcloud.sh 는 검토 상태를 배포 전에 확인하지 않아요.")
        if not candidate_module_matches(cfg["root"]):
            raise RuntimeError("올릴 커밋의 배포 설정 모듈이 점검 쪽과 달라요.")
    baseline = load_state(a.expect_state) if a.expect_state else None
    pinned = os.environ.get("DEPLOY_CANDIDATE_SHA")
    if pinned and pinned != sha:
        say("실패", "배포 스크립트가 고정한 커밋과 현재 HEAD 가 달라요.")
        return
    if a.record_state:
        for name, enabled in bypasses().items():
            if enabled:
                say("주의", f"{name}=1 로 배포 전 검사를 건너뛰어요. 뜻한 변경인지 확인해 주세요.")

    # 1. 올릴 커밋
    fetch_origin()
    main = git("rev-parse", "origin/main")
    say("OK", f"점검한 폴더: {cfg['root']}")
    say("OK", f"올릴 커밋: {sha[:7]} {git('log', '-1', '--format=%s', sha)[:70]}")
    if sha == main:
        say("OK", "origin/main 의 맨 끝 커밋이에요.")
    elif ancestor(sha, main):
        say("주의", f"origin/main 보다 {git('rev-list', '--count', f'{sha}..{main}')}커밋 뒤예요. main 의 맨 끝을 올리려던 것이면 폴더를 다시 꺼내야 해요.")
    else:
        say("주의", f"main 에 없는 커밋이에요({git('rev-list', '--count', f'{main}..{sha}')}커밋 앞). 올리면 그동안 서버에는 main 이 없어요.")

    # 2. 이 폴더의 .env
    env = read_deploy_env(cfg["root"])
    has_env = env is not None
    if not has_env:
        say("실패", ".env 가 없어요. 이대로 올리면 로그인과 모델 설정이 빈 서버가 돼요. folder 로 배포용 폴더를 꺼내 주세요.")
        env = {}
    else:
        empty = [k for k in ENV_KEYS if not env.get(k)]
        if empty:
            say("실패", f".env 에 비어 있는 값: {', '.join(empty)}")
        else:
            say("OK", ".env 에 " + ", ".join(ENV_KEYS) + " 가 모두 있어요.")
        login = "prod" if cfg["prod_mark"] in env.get("SUPABASE_URL", "") else "staging"
        if login != a.env:
            say("실패", f"이 폴더의 .env 는 {login} Supabase 로 로그인해요. 지금 하려는 것은 {a.env} 배포예요.")
        else:
            say("OK", f".env 의 로그인: {login} Supabase")
    forced = os.environ.get("DEPLOY_ENV", "")
    if forced and forced != a.env:
        say("실패", f"셸의 DEPLOY_ENV 가 {a.env} 배포와 맞지 않아요.")
    desired = intended_config(a, cfg, env)

    # 3. 대상
    if a.env == "prod":
        if service == cfg["default_service"]:
            say("실패", f"운영 배포인데 대상이 stage 서비스({service})예요. SERVICE 를 운영 서비스 이름으로 주어야 해요.")
        if instance == cfg["default_instance"]:
            say("실패", f"운영 배포인데 DB 인스턴스가 stage 것({instance})이에요. INSTANCE 를 운영 인스턴스로 주어야 해요.")
        if not any(email.strip() for email in desired["env"]["LOGIN_ALLOWED_EMAILS"].split(",")):
            say("주의" if a.open_login else "실패", "LOGIN_ALLOWED_EMAILS 가 비어 있어요. 이대로 올리면 뚝딱 운영 계정이면 누구나 들어와요."
                + ("" if a.open_login else " 빠뜨린 것이면 변수를 주고, 누구나 들어오게 하기로 정한 것이면 --open-login 을 붙여 주세요."))
    else:
        overrides = [
            key for key, name in (("PROJECT_ID", "project"), ("REGION", "region"), ("SERVICE", "service"), ("INSTANCE", "instance"))
            if cfg[name] != cfg[f"default_{name}"]
        ]
        if overrides:
            say("주의", f"대상이 기본 stage 것이 아니에요({', '.join(overrides)}). 프로젝트 {project}, 리전 {region}, 서비스 {service}, DB {instance} 가 맞는지 봐 주세요.")

    # 4. 지금 서버
    svc, err = describe(project, region, service)
    state, live, history, stage_state, stage_live = None, {}, [], None, {}
    if svc is None and "Cannot find service" in err:
        say("주의" if a.setup else "실패", f"서비스 {service} 가 아직 없어요. 첫 배포에는 --setup 으로 점검해야 해요.")
    elif svc is None:
        say("실패", f"서비스 {service} 를 읽지 못했어요. gcloud 로그인이나 권한을 봐 주세요.")
    elif a.setup:
        say("실패", f"서비스 {service} 가 이미 있어요. 첫 배포 setup 은 할 수 없어요.")
    else:
        state = service_state(svc)
        live = serving(project, region, state)
        if not check_projection(state, live):
            return
        revs = revisions(project, region, service)
        history = [r["metadata"]["name"] for r in revs]
        if revs:
            newest = revs[0]["metadata"]
            mins = age_minutes(newest["creationTimestamp"])
            when = f"{mins:.0f}분 전" if mins < 120 else f"{mins / 60:.0f}시간 전"
            say("주의" if mins < 60 else "OK", f"마지막 배포: {newest['name']} ({when}, {newest['creationTimestamp'][:16]}Z)"
                + (" — 다른 세션이 방금 올린 것일 수 있어요." if mins < 60 else ""))
        if not state["created"]:
            say("실패", "서비스의 마지막 리비전 이름을 읽지 못했어요.")
        if not current_revision(state, live):
            say("주의", "준비된 리비전 하나에 트래픽 100% 가 가지 않아요. 기존 트래픽 배분을 확인해 주세요.")
        if state["created"] != state["ready"]:
            say("주의", f"마지막 리비전 {state['created']} 은 아직 준비되지 않았어요.")
        for name, rev in live.items():
            show_serving_commit(name, state["traffic"][name], rev["sha"], sha, main)
        attached = state["annotations"].get(SQL_NOTE, "")
        want = f"{project}:{region}:{instance}"
        if attached and attached != want:
            say("실패", f"이 서비스는 DB 인스턴스 {attached.split(':')[-1]} 에 붙어 있는데, 이번 배포는 {instance} 를 붙이려 해요.")

        # 5. 이 .env 로 올리면 바뀌는 설정
        if has_env:
            existing = [env_projection(spec) for spec in (state["template"], *(r["spec"] for r in live.values()))]
            changed, removed = set(), set()
            for current in existing:
                altered, dropped = config_diff(current, desired)
                changed.update(altered)
                removed.update(dropped)
            if any(v["env"].get("SUPABASE_URL") not in ("", None, desired["env"]["SUPABASE_URL"]) for v in existing):
                say("실패", "이 .env 로 올리면 이 서비스가 로그인하는 Supabase 가 바뀌어요. stage 와 운영이 섞이는 길이에요.")
            if changed:
                say("주의", "이 .env 로 올리면 서버에서 바뀌거나 추가되는 설정: " + ", ".join(sorted(changed)) + ". 뜻한 변경인지 확인해 주세요.")
            if removed:
                say("주의", "배포하면 서버에서 삭제되는 환경 변수: " + ", ".join(sorted(removed)) + ". 뜻한 삭제인지 확인해 주세요.")
            if not changed and not removed:
                say("OK", "확인한 환경 변수나 비밀값 연결 변경은 없어요.")

    builds, _ = gcloud_json(project, "builds", "list", "--ongoing")
    if not isinstance(builds, list):
        say("실패", "진행 중인 이미지 빌드 목록을 읽지 못했어요.")
        builds = []
    mine = sorted(b["id"] for b in builds if any(f"/{service}:" in i for i in b.get("images", [])))
    if mine:
        say("주의", f"이 서비스의 이미지를 지금 빌드하는 중인 것이 {len(mine)}개 있어요. 다른 세션이 배포하는 중일 수 있어요.")

    if a.env == "prod" and service != cfg["default_service"]:
        stage_project, stage_region = cfg["default_project"], cfg["default_region"]
        stage, err = describe(stage_project, stage_region, cfg["default_service"])
        if stage is None and "Cannot find service" not in err:
            say("실패", "stage 의 트래픽을 확인할 수 없어요. gcloud 로그인이나 권한을 봐 주세요.")
        if stage:
            stage_state = service_state(stage)
            stage_live = serving(stage_project, stage_region, stage_state)
        stage_rev = current_revision(stage_state, stage_live) if stage_state else ""
        on_stage = stage_live[stage_rev]["sha"] if stage_rev else ""
        if on_stage == sha:
            say("OK", "stage 에 같은 커밋이 올라가 있어요(누가 확인했는지는 이 점검이 알 수 없어요).")
        elif on_stage:
            say("주의", f"stage 에 트래픽 100% 를 받는 커밋은 {on_stage[:7]} 이에요. 운영에 올리려는 커밋이 stage 에 올라간 적이 있는지 봐 주세요.")
        else:
            stage_traffic = ", ".join(f"{r['sha'][:7] or '?'} {stage_state['traffic'][n]}%" for n, r in stage_live.items())
            say("주의", "stage 에 트래픽 100% 를 받는 준비된 커밋을 확인하지 못했어요"
                + (f"({stage_traffic})." if stage_traffic else "."))

    if a.record_state or baseline:
        reviewed = {
            "version": 2, "input": deployment_input(a, cfg, env, desired, script), "setup": a.setup,
            "revision": state["created"] if state else "",
            "review": digest([main, state, live, history, mine, stage_state, stage_live]),
        }
        if baseline and baseline != reviewed:
            say("실패", "검토했던 배포 입력이나 서버 상태가 바뀌었어요. 새 점검으로 다시 검토해야 해요.")
        if a.record_state and not FAILED:
            save_state(a.record_state, reviewed)
            say("OK", "검토 상태를 기록했어요. 배포 전에 [주의]를 읽고 판단해 주세요.")


def show_serving_commit(name, share, live, sha, main):
    label = f"{name} (트래픽 {share}%)"
    if not live:
        say("주의", f"{label}: 이미지 태그에서 서버의 커밋을 알 수 없어요.")
    elif live == sha:
        say("주의", f"{label}: 이미 이 커밋({live[:7]})이 올라가 있어요. 다시 올리면 설정만 새로 들어가요.")
    elif not known(live):
        say("주의", f"{label}: 커밋 {live[:7]} 이 이 저장소 기록에 없어요(푸시되지 않은 커밋을 올린 것일 수 있어요).")
    elif ancestor(live, sha):
        say("OK", f"{label}: 커밋 {live[:7]} 위에 {git('rev-list', '--count', f'{live}..{sha}')}커밋을 더 올려요.")
    else:
        lost = git("rev-list", "--count", f"{sha}..{live}")
        if ancestor(live, main):
            say("주의", f"{label}: 커밋 {live[:7]} 이 올리려는 커밋보다 앞서 있어요. 올리면 서버가 {lost}커밋 뒤로 돌아가요. 되돌리려는 것이 맞는지 확인해 주세요.")
        else:
            where = ", ".join(x.strip() for x in git("branch", "-r", "--contains", live).splitlines()[:3])
            say("주의", f"{label}: main 에 없는 커밋 {live[:7]} 이 올라가 있어요({where or '브랜치 모름'}). 올리면 그 {lost}커밋이 서버에서 빠져요. 다른 세션이 올려 둔 브랜치인지 먼저 확인해 주세요.")


def fetch(url, timeout=90):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as res:
            return res.status, res.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return 0, str(e)


def after(a, cfg):
    project, region, service = cfg["project"], cfg["region"], cfg["service"]
    env = read_deploy_env(cfg["root"])
    if env is None or any(not env.get(k) for k in ENV_KEYS):
        say("실패", "이 폴더의 .env 에서 의도한 배포 설정을 확인하지 못했어요.")
        return
    baseline = load_state(a.expect_state) if a.expect_state else None
    desired = intended_config(a, cfg, env)
    if baseline and (not candidate_module_matches(cfg["root"])
                     or baseline["input"] != deployment_input(a, cfg, env, desired, deploy_script(cfg["root"]))
                     or (a.setup and not baseline["setup"])):
        say("실패", "커밋, 폴더, 대상 또는 설정이 검토했던 배포 입력과 달라요.")
        return
    svc, _ = describe(project, region, service)
    if svc is None:
        say("실패", f"서비스 {service} 를 읽지 못했어요. gcloud 로그인이나 권한을 봐 주세요.")
        return
    status, state = svc["status"], service_state(svc)
    rev = state["created"]
    say("OK", f"점검한 폴더: {cfg['root']}")

    # 1. 새 리비전이 트래픽을 받는가, 올린 커밋인가
    if not rev or state["ready"] != rev:
        say("실패", f"새 리비전 {rev or '(알 수 없음)'} 이 준비되지 않았어요(준비된 것: {state['ready']}).")
    if baseline and baseline["revision"] == rev:
        say("실패", f"검토할 때와 같은 리비전({rev})이에요. 새 리비전이 없어 배포를 확인할 수 없어요.")
    elif not baseline:
        say("주의", "배포 전 검토 상태가 없어 새 리비전인지 확인할 수 없어요. 현재 서비스만 확인해요.")
    live = serving(project, region, state)
    if not check_projection(state, live):
        return
    current = current_revision(state, live)
    share = state["traffic"].get(rev, 0)
    say("OK" if current and current == rev else "실패", f"리비전 {rev} 이 트래픽의 {share}% 를 받아요. (준비된 단일 리비전 100% 필요)")
    if not current or current != rev:
        return
    live_sha = live[current]["sha"]
    spec = live[current]["spec"]
    say("OK" if live_sha == a.sha else "실패", f"서버의 커밋: {live_sha[:7] or '알 수 없음'} (이 폴더의 커밋: {a.sha[:7]})")
    changed, removed = config_diff(env_projection(spec), desired)
    mismatch = sorted(set(changed + removed))
    if mismatch:
        say("실패", "트래픽을 받는 리비전의 설정이 배포 입력과 달라요: " + ", ".join(mismatch))
    else:
        say("OK", "트래픽을 받는 리비전의 환경 변수와 비밀값 연결이 배포 입력과 맞아요.")
    revs = revisions(project, region, service)

    # 2. 로그인 설정과 첫 화면
    url = status.get("url", "")
    code, body = fetch(f"{url}/api/auth/config")
    try:
        conf = json.loads(body) if code == 200 else {}
    except ValueError:
        conf = {}
    if code != 200:
        say("실패", f"/api/auth/config 가 {code or '응답 없음'}")
    elif not conf.get("supabase_url") or not conf.get("supabase_key"):
        say("실패", "/api/auth/config 의 supabase_url 또는 supabase_key 가 비어 있어요. 로그인이 되지 않는 서버예요.")
    else:
        say("OK", f"/api/auth/config: 로그인 설정이 들어 있어요(required={conf.get('required')}).")
    code, _ = fetch(f"{url}/")
    say("OK" if code == 200 else "실패", f"첫 화면: {code or '응답 없음'} ({url})")

    # 3. 새 리비전의 로그. 모델은 누가 대화를 해야 불리므로, 여기서 오류가 없다고 모델 키가 맞는 것은 아니다.
    #    줄 수에 잘리지 않게 오류만 골라서 묻는다(최근 하루).
    of_rev = f'resource.type="cloud_run_revision" AND resource.labels.revision_name="{rev}"'
    read = lambda more, limit: gcloud_json(project, "logging", "read", of_rev + more, f"--limit={limit}", "--freshness=1d")   # noqa: E731
    any_line, _ = read("", 1)
    auth, _ = read(' AND "AuthenticationError"', 50)
    bad, _ = read(" AND severity>=ERROR", 50)
    if any_line is None or auth is None or bad is None:
        say("주의", "로그를 읽지 못했어요. gcloud 권한을 확인해 주세요.")
    else:
        if auth:
            say("실패", f"새 리비전 로그에 AuthenticationError 가 {len(auth)}줄{' 넘게' if len(auth) == 50 else ''} 있어요. 모델 키가 맞지 않는 서버예요.")
        if bad:
            say("주의", f"새 리비전 로그에 ERROR 이상이 {len(bad)}줄{' 넘게' if len(bad) == 50 else ''} 있어요. 로그 본문은 출력하지 않아요.")
        if not auth and not bad:
            say("OK" if any_line else "주의", "새 리비전 로그에 AuthenticationError 와 ERROR 이상이 없어요(아직 아무도 대화하지 않았으면 모델 키는 확인되지 않은 것이에요)."
                + ("" if any_line else " 아직 로그가 한 줄도 없으니 잠시 뒤에 다시 봐 주세요."))

    # 4. 직전 리비전과 달라진 설정
    older = [r for r in revs if r["metadata"]["name"] != rev]
    if not older:
        if baseline and baseline["revision"]:
            say("주의", "리비전 목록에서 직전 설정을 확인할 수 없어요.")
        else:
            say("OK", "리비전 목록에 직전 리비전이 없어요.")
        return
    old, new = older[0]["spec"], spec
    diff = [k for k in sorted(set(plain_env(old)) | set(plain_env(new))) if plain_env(old).get(k) != plain_env(new).get(k)]
    diff += [f"{k}(비밀값 이름)" for k in sorted(set(secret_env(old)) | set(secret_env(new))) if secret_env(old).get(k) != secret_env(new).get(k)]
    if container(old).get("resources") != container(new).get("resources"):
        diff.append("CPU·메모리")
    if diff:
        say("주의", f"직전 리비전({older[0]['metadata']['name']})과 달라진 설정: " + ", ".join(diff))
    else:
        say("OK", f"설정은 직전 리비전({older[0]['metadata']['name']})과 같아요.")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("when", choices=("folder", "before", "after", "cleanup"))
    p.add_argument("path", nargs="?", help="cleanup 에서 지울 배포용 폴더")
    p.add_argument("--env", choices=("staging", "prod"), default="staging")
    p.add_argument("--sha", default="", help="folder 에서 꺼낼 커밋이나 브랜치(기본 origin/main). before·after 는 돌린 폴더의 HEAD 를 본다")
    p.add_argument("--open-login", action="store_true", help="운영에서 LOGIN_ALLOWED_EMAILS 를 비워 두기로 정했을 때")
    p.add_argument("--setup", action="store_true", help="첫 배포: 대상 서비스가 아직 없어야 해요")
    state = p.add_mutually_exclusive_group()
    state.add_argument("--record-state", help="배포 전 검토한 입력을 새 0600 파일에 기록")
    state.add_argument("--expect-state", help="기록한 입력과 검토 상태를 배포 전에 다시 확인하거나, 배포 후 새 리비전을 확인")
    p.add_argument("--env-file", default="", help=f"folder 에서 .env 로 이을 파일(stage 의 기본: {STAGE_ENV_FILE}, 없으면 맨 위 폴더의 .env. 운영은 꼭 준다)")
    a = p.parse_args()
    if a.record_state and a.when != "before":
        p.error("--record-state 는 before 에서만 쓸 수 있어요.")
    if (a.expect_state or a.setup) and a.when not in ("before", "after"):
        p.error("--expect-state 와 --setup 은 before/after 에서만 쓸 수 있어요.")
    try:
        root = git("rev-parse", "--show-toplevel")
        os.chdir(root)
        d = script_defaults(root)
        cfg = {"root": root, "prod_mark": d["PROD_MARK"], "default_service": d["SERVICE"], "default_instance": d["INSTANCE"],
               "default_project": d["PROJECT_ID"], "default_region": d["REGION"],
               "project": os.environ.get("PROJECT_ID") or d["PROJECT_ID"], "region": os.environ.get("REGION") or d["REGION"],
               "service": os.environ.get("SERVICE") or d["SERVICE"], "instance": os.environ.get("INSTANCE") or d["INSTANCE"]}
        if a.when in ("folder", "cleanup"):
            (folder if a.when == "folder" else cleanup)(a, cfg)
        else:
            if a.sha:
                raise RuntimeError("before 와 after 는 돌린 폴더의 HEAD 를 봐요. 다른 커밋은 folder --sha 로 꺼낸 폴더에서 돌려 주세요.")
            a.sha = git("rev-parse", "--verify", "HEAD^{commit}")
            print(f"== 배포 {'전' if a.when == 'before' else '후'} 확인 · {a.env} · 서비스 {cfg['service']} ({cfg['project']}, {cfg['region']})")
            (before if a.when == "before" else after)(a, cfg)
    except (RuntimeError, OSError, KeyError, ValueError) as e:
        say("실패", f"끝내지 못했어요: {e}")
    if a.when in ("before", "after"):
        print(f"== 실패 {len(FAILED)}개" if FAILED else "== 실패 없음. [주의]가 있으면 읽고 판단해 주세요.")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
