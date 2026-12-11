#!/usr/bin/env python3
"""배포할 폴더를 꺼내고, 배포 전후에 볼 것을 한 번에 본다. 서버와 클라우드는 읽기만 한다.

  python3 .claude/skills/deploy-staging/deploy_check.py folder  [--env staging|prod] [--sha <커밋>] [--env-file <경로>]
  cd <배포용 폴더> && python3 <점검 스크립트> before  [--env staging|prod] [--open-login]
  cd <배포용 폴더> && python3 <점검 스크립트> after   [--env staging|prod]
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
대상은 ops/deploy-gcloud.sh 와 같은 환경 변수(PROJECT_ID, REGION, SERVICE, INSTANCE)로 바꾼다. 기본값도 그 스크립트에서 읽는다.
[실패]가 하나라도 있으면 1 로 끝난다. [주의]는 사람이 판단할 것이다.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

ENV_KEYS = ("LLM_MODEL", "LLM_SMALL_MODEL", "SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY")   # 비면 로그인이나 모델이 안 되는 서버가 된다
FROM_ENV_FILE = ENV_KEYS + ("TOSS_CLIENT_KEY",)
SQL_NOTE = "run.googleapis.com/cloudsql-instances"
# stage 서버에 올릴 설정을 개발용 .env 와 따로 둘 때의 자리. stage 에만 켜는 값(크레딧 충전의 TOSS_CLIENT_KEY)이 여기 있다.
# 개발용 .env 에 넣으면 app/config.py 가 그것을 읽어 로컬 테스트와 로컬 서버까지 바뀐다.
STAGE_ENV_FILE = "~/.config/tukddak-personal-agent/stage.env"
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
    text = open(os.path.join(root, "ops", "deploy-gcloud.sh"), encoding="utf-8").read()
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


def read_env(path):
    """스크립트의 env_of 와 같은 방식으로 읽는다: 그 이름으로 시작하는 마지막 줄의 '=' 뒤 전부."""
    if not os.path.exists(path):
        return None
    values = {}
    for line in open(path, encoding="utf-8", errors="replace").read().splitlines():
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line)
        if m:
            values[m.group(1)] = m.group(2)
    return values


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
    return {e["name"]: e["valueFrom"]["secretKeyRef"]["name"] for e in container(spec).get("env", []) if "valueFrom" in e}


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
    return sorted(data or [], key=lambda r: r["metadata"]["creationTimestamp"], reverse=True)


def base_of(root):
    """작업 폴더들이 모이는 맨 위 폴더. scripts/worktree.sh 와 같은 자리다."""
    return root.split("/.worktrees/")[0]


def folder(a, cfg):
    """배포용 폴더는 브랜치도 테스트 DB 도 필요 없어서 scripts/worktree.sh 를 쓰지 않는다. 이름에 시각을 넣어 다른 세션의 것과 겹치지 않는다."""
    base = base_of(cfg["root"])
    run("git", "fetch", "origin", "--quiet", check=False)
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

    # 1. 올릴 커밋
    run("git", "fetch", "origin", "--quiet", check=False)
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
    env = read_env(os.path.join(cfg["root"], ".env"))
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
        say("실패", f"셸의 DEPLOY_ENV={forced} 때문에 스크립트가 모델 키를 {forced} 것으로 골라요. 지금 하려는 것은 {a.env} 배포예요.")

    # 3. 대상
    if a.env == "prod":
        if service == cfg["default_service"]:
            say("실패", f"운영 배포인데 대상이 stage 서비스({service})예요. SERVICE 를 운영 서비스 이름으로 주어야 해요.")
        if instance == cfg["default_instance"]:
            say("실패", f"운영 배포인데 DB 인스턴스가 stage 것({instance})이에요. INSTANCE 를 운영 인스턴스로 주어야 해요.")
        if not os.environ.get("LOGIN_ALLOWED_EMAILS"):
            say("주의" if a.open_login else "실패", "LOGIN_ALLOWED_EMAILS 가 비어 있어요. 이대로 올리면 뚝딱 운영 계정이면 누구나 들어와요."
                + ("" if a.open_login else " 빠뜨린 것이면 변수를 주고, 누구나 들어오게 하기로 정한 것이면 --open-login 을 붙여 주세요."))
    elif service != cfg["default_service"] or instance != cfg["default_instance"]:
        say("주의", f"대상이 기본 stage 것이 아니에요(서비스 {service}, DB {instance}). 셸에 SERVICE 나 INSTANCE 가 남아 있는지 봐 주세요.")

    # 4. 지금 서버
    svc, err = describe(project, region, service)
    if svc is None and "Cannot find service" in err:
        say("주의" if a.env == "prod" else "실패", f"서비스 {service} 가 아직 없어요." + (" 첫 배포예요(setup 이 필요해요)." if a.env == "prod" else ""))
    elif svc is None:
        say("실패", f"서비스 {service} 를 읽지 못했어요. gcloud 로그인이나 권한을 봐 주세요: {err[:160]}")
    else:
        template = svc["spec"]["template"]
        spec = template["spec"]
        revs = revisions(project, region, service)
        if revs:
            newest = revs[0]["metadata"]
            mins = age_minutes(newest["creationTimestamp"])
            when = f"{mins:.0f}분 전" if mins < 120 else f"{mins / 60:.0f}시간 전"
            say("주의" if mins < 60 else "OK", f"마지막 배포: {newest['name']} ({when}, {newest['creationTimestamp'][:16]}Z)"
                + (" — 다른 세션이 방금 올린 것일 수 있어요." if mins < 60 else ""))
        live = image_sha(container(spec)["image"])
        if not live:
            say("주의", "서버의 이미지 태그가 커밋이 아니어서 무엇이 올라가 있는지 알 수 없어요.")
        elif live == sha:
            say("주의", f"서버에 이미 이 커밋({live[:7]})이 올라가 있어요. 다시 올리면 설정만 새로 들어가요.")
        elif not known(live):
            say("주의", f"서버의 커밋 {live[:7]} 이 이 저장소 기록에 없어요(푸시되지 않은 커밋을 올린 것일 수 있어요).")
        elif ancestor(live, sha):
            say("OK", f"서버의 커밋 {live[:7]} 위에 {git('rev-list', '--count', f'{live}..{sha}')}커밋을 더 올려요.")
        else:
            lost = git("rev-list", "--count", f"{sha}..{live}")
            if ancestor(live, main):
                say("주의", f"서버의 커밋 {live[:7]} 이 올리려는 커밋보다 앞서 있어요. 올리면 서버가 {lost}커밋 뒤로 돌아가요. 되돌리려는 것이 맞는지 확인해 주세요.")
            else:
                where = ", ".join(x.strip() for x in git("branch", "-r", "--contains", live).splitlines()[:3])
                say("주의", f"서버에는 main 에 없는 커밋 {live[:7]} 이 올라가 있어요({where or '브랜치 모름'}). 올리면 그 {lost}커밋이 서버에서 빠져요. 다른 세션이 올려 둔 브랜치인지 먼저 확인해 주세요.")
        builds, _ = gcloud_json(project, "builds", "list", "--ongoing", "--limit=20")
        mine = [b for b in builds or [] if any(f"/{service}:" in i for i in b.get("images", []))]
        if mine:
            say("주의", f"이 서비스의 이미지를 지금 빌드하는 중인 것이 {len(mine)}개 있어요. 다른 세션이 배포하는 중일 수 있어요.")
        attached = (template.get("metadata", {}).get("annotations", {}) or {}).get(SQL_NOTE, "")
        want = f"{project}:{region}:{instance}"
        if attached and attached != want:
            say("실패", f"이 서비스는 DB 인스턴스 {attached.split(':')[-1]} 에 붙어 있는데, 이번 배포는 {instance} 를 붙이려 해요.")

        # 5. 이 .env 로 올리면 바뀌는 설정
        if has_env:
            live_env = plain_env(spec)
            changed = [k for k in FROM_ENV_FILE if live_env.get(k, "") != env.get(k, "")]
            if os.environ.get("LOGIN_ALLOWED_EMAILS", "") != live_env.get("LOGIN_ALLOWED_EMAILS", ""):
                changed.append("LOGIN_ALLOWED_EMAILS(셸 환경 변수에서 온다)")
            if "SUPABASE_URL" in changed and live_env.get("SUPABASE_URL"):
                say("실패", "이 .env 로 올리면 이 서비스가 로그인하는 Supabase 가 바뀌어요. stage 와 운영이 섞이는 길이에요.")
            if changed:
                say("주의", "이 .env 로 올리면 서버에서 바뀌는 설정: " + ", ".join(changed) + ". 뜻한 변경인지 확인해 주세요.")
            else:
                say("OK", "이 .env 로 올려도 서버의 설정은 그대로예요.")

    if a.env == "prod" and service != cfg["default_service"]:
        stage, _ = describe(project, region, cfg["default_service"])
        on_stage = image_sha(container(stage["spec"]["template"]["spec"])["image"]) if stage else ""
        if on_stage == sha:
            say("OK", "stage 에 같은 커밋이 올라가 있어요(누가 확인했는지는 이 점검이 알 수 없어요).")
        else:
            say("주의", f"stage 에 올라가 있는 커밋은 {on_stage[:7] or '알 수 없음'} 이에요. 운영에 올리려는 커밋이 stage 에 올라간 적이 있는지 봐 주세요.")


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
    svc, err = describe(project, region, service)
    if svc is None:
        say("실패", f"서비스 {service} 를 읽지 못했어요: {err[:160]}")
        return
    status, spec = svc["status"], svc["spec"]["template"]["spec"]
    rev = status.get("latestCreatedRevisionName", "")
    say("OK", f"점검한 폴더: {cfg['root']}")

    # 1. 새 리비전이 트래픽을 받는가, 올린 커밋인가
    if status.get("latestReadyRevisionName") != rev:
        say("실패", f"새 리비전 {rev} 이 준비되지 않았어요(준비된 것: {status.get('latestReadyRevisionName')}). 트래픽은 앞의 리비전이 받고 있어요.")
    share = sum(t.get("percent", 0) for t in status.get("traffic", []) if t.get("revisionName") == rev or t.get("latestRevision"))
    say("OK" if share == 100 else "실패", f"리비전 {rev} 이 트래픽의 {share}% 를 받아요.")
    live = image_sha(container(spec)["image"])
    say("OK" if live == a.sha else "실패", f"서버의 커밋: {live[:7] or '알 수 없음'} (이 폴더의 커밋: {a.sha[:7]})")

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
    text = lambda e: e.get("textPayload") or json.dumps(e.get("jsonPayload") or "", ensure_ascii=False)   # noqa: E731
    any_line, err = read("", 1)
    auth, _ = read(' AND "AuthenticationError"', 50)
    bad, _ = read(" AND severity>=ERROR", 50)
    if any_line is None or auth is None or bad is None:
        say("주의", f"로그를 읽지 못했어요: {err[:160]}")
    else:
        if auth:
            say("실패", f"새 리비전 로그에 AuthenticationError 가 {len(auth)}줄{' 넘게' if len(auth) == 50 else ''} 있어요. 모델 키가 맞지 않는 서버예요.")
        if bad:
            say("주의", f"새 리비전 로그에 ERROR 이상이 {len(bad)}줄{' 넘게' if len(bad) == 50 else ''} 있어요:")
            for e in bad[:5]:      # 키나 토큰처럼 보이는 긴 토막은 가린다
                line = re.sub(r"[A-Za-z0-9_-]{20,}", "…", text(e))[:160]
                print(f"       {e.get('timestamp', '')[:19]} {line}")
        if not auth and not bad:
            say("OK" if any_line else "주의", "새 리비전 로그에 AuthenticationError 와 ERROR 이상이 없어요(아직 아무도 대화하지 않았으면 모델 키는 확인되지 않은 것이에요)."
                + ("" if any_line else " 아직 로그가 한 줄도 없으니 잠시 뒤에 다시 봐 주세요."))

    # 4. 직전 리비전과 달라진 설정
    revs = revisions(project, region, service)
    older = [r for r in revs if r["metadata"]["name"] != rev]
    if not older:
        say("OK", "직전 리비전이 없어요(첫 배포).")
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
    p.add_argument("--env-file", default="", help=f"folder 에서 .env 로 이을 파일(stage 의 기본: {STAGE_ENV_FILE}, 없으면 맨 위 폴더의 .env. 운영은 꼭 준다)")
    a = p.parse_args()
    try:
        root = git("rev-parse", "--show-toplevel")
        os.chdir(root)
        d = script_defaults(root)
        cfg = {"root": root, "prod_mark": d["PROD_MARK"], "default_service": d["SERVICE"], "default_instance": d["INSTANCE"],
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
