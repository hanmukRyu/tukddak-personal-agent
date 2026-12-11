#!/usr/bin/env bash
# 개인 비서(뚝딱)를 Cloud Run 에 올린다. setup 은 새 DB 사용자만 만들고 기존 사용자는 바꾸지 않는다.
#   ops/deploy-gcloud.sh             # 이미지 빌드 → 배포
#   ops/deploy-gcloud.sh setup       # 처음 한 번: DB 사용자·데이터베이스, 서비스 계정, 비밀값을 만들고 이어서 배포
#   ops/deploy-gcloud.sh secrets     # 모델 키(뚝딱 에이전트의 비밀값)를 이 서비스 계정이 읽게 한다. 토큰 보관 키와 맡긴 비밀번호를 여는 키가 아직 없으면 이때 만든다
#   ops/deploy-gcloud.sh check       # 배포 전 확인 두 가지만 돌린다(아무것도 올리지 않는다)
#
# 배포 전 확인: 작업 트리 변경과 이 커밋의 checks.yml 성공을 확인한다(main 푸시 또는 수동 실행).
# ALLOW_DIRTY=1 은 작업 트리 검사만, SKIP_CHECKS=1 은 CI 검사만 건너뛴다. 빌드는 항상 커밋 스냅샷으로 한다.
# 스킬의 승인 상태: DEPLOY_CHECK_SCRIPT, DEPLOY_CHECK_STATE, DEPLOY_CHECK_ENV.
# setup 은 승인 상태가 필수다. 일반 배포도 두 경로를 주면 빌드 전후에 상태 변화를 검사한다.
#
# 어디에: 뚝딱 에이전트와 같은 프로젝트·리전의 새 서비스 하나. 기존 서비스는 건드리지 않는다.
# 무엇이 필요한가: gcloud 로그인, 이 폴더의 .env (LLM_MODEL, LLM_SMALL_MODEL, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY),
#                  그리고 Cloud SQL 인스턴스(아래 INSTANCE). 인스턴스는 한 번 만들어 두면 된다:
#   gcloud sql instances create tukddak-personal-agent-db --project=$PROJECT_ID --region=$REGION --database-version=POSTGRES_16 \
#     --edition=ENTERPRISE --tier=db-f1-micro --storage-type=SSD --storage-size=10GB --backup-start-time=18:00 --deletion-protection
set -euo pipefail
cd "$(dirname "$0")/.."

deploy_mode="${1:-deploy}"
snapshot=""
input_snapshot=""
if [ "$deploy_mode" = deploy ] || [ "$deploy_mode" = setup ]; then
  # 공유 stage.env 를 다시 읽지 않는다. 검사와 실제 배포는 이 호출만의 같은 사본을 쓴다.
  input_snapshot="$(mktemp -d "${TMPDIR:-/tmp}/tukddak-deploy-input.XXXXXXXX")"
  trap '[ -z "$snapshot" ] || rm -rf -- "$snapshot"; rm -rf -- "$input_snapshot"' EXIT
  cp -- "${DEPLOY_ENV_FILE:-.env}" "$input_snapshot/.env"
  chmod 400 "$input_snapshot/.env"
  export DEPLOY_ENV_FILE="$input_snapshot/.env"
  DEPLOY_CANDIDATE_SHA="$(git rev-parse --verify HEAD)"
  export DEPLOY_CANDIDATE_SHA
fi

PROJECT_ID="${PROJECT_ID:-gen-lang-client-0669769536}"
REGION="${REGION:-asia-northeast3}"
SERVICE="${SERVICE:-tukddak-personal-agent}"
INSTANCE="${INSTANCE:-tukddak-personal-agent-db}"
DB_USER=agent
SA="${SERVICE}@${PROJECT_ID}.iam.gserviceaccount.com"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/cloud-run-source-deploy/${SERVICE}"
CONN="${PROJECT_ID}:${REGION}:${INSTANCE}"
# 비밀값 이름. 값은 Secret Manager 에만 두고 이 저장소와 명령 기록에는 남기지 않는다.
S_LLM="${SERVICE}-llm-api-key"; S_DB="${SERVICE}-database-url"; S_DBOS="${SERVICE}-dbos-url"; S_SESSION="${SERVICE}-session-secret"
S_TOKEN="${SERVICE}-token-key"   # 선생님의 뚝딱 로그인 토큰과 맡긴 사이트의 로그인 상태를 DB 에 암호화해 둘 때 쓰는 키(Fernet). 바꾸면 모두 다시 로그인해야 한다
S_SEAL="${SERVICE}-login-seal-key"   # 선생님이 맡긴 사이트 비밀번호(화면에서 암호화한 봉투)를 여는 개인키(RSA-3072). 로그인 부품(backend/app/loginbox)만 읽는다. 바꾸면 모두 다시 맡겨야 한다
S_TOSS="${SERVICE}-toss-secret-key"   # 토스 테스트 비밀 열쇠(test_…). 테스트 열쇠로 충전 화면을 붙였을 때만 쓴다. 라이브 결제의 승인은 뚝딱이 하므로 비밀 열쇠가 필요 없다
G() { gcloud --project="$PROJECT_ID" --quiet "$@"; }
env_of() { grep -E "^$1=" "${DEPLOY_ENV_FILE:-.env}" | tail -1 | cut -d= -f2- ; }

# 모델 키. 뚝딱 에이전트처럼 OpenAI 와 Gemini 를 직접 부르고, 키도 뚝딱 에이전트의 비밀값을 그대로 읽는다(.env 의 키를 따로 올리지 않는다).
#   OpenAI: stage 는 tukddak-staging-openai-key, 운영은 exam-agent-openai-key (Doppler tukddak 의 stg·prd OPENAI_API_KEY 와 같은 값)
#   Gemini: exam-agent-gemini-key (stage 와 운영이 같다)
# 어느 쪽 키를 쓸지는 .env 의 SUPABASE_URL 로 가린다(운영 Supabase 로 로그인하는 서버면 prod). DEPLOY_ENV=staging|prod 로 바꿀 수 있다.
if [ -z "${DEPLOY_ENV:-}" ]; then
  case "$(env_of SUPABASE_URL)" in *wrkrikojpklgpqeytkou*) DEPLOY_ENV=prod ;; *) DEPLOY_ENV=staging ;; esac
fi
model_keys="$(python3 ops/deploy_config.py model-secrets "$DEPLOY_ENV")"
read -r S_OPENAI S_GEMINI <<< "$model_keys"

put_secret() {   # put_secret <이름>  (값은 표준 입력으로)
  if [ "$deploy_mode" = setup ]; then
    # 계정이 지워진 부분 설치여도 남아 있는 연결 비밀값에 새 암호를 덮지 않는다.
    G secrets create "$1" --replication-policy=automatic >/dev/null
  else
    G secrets describe "$1" >/dev/null 2>&1 || G secrets create "$1" --replication-policy=automatic >/dev/null
  fi
  G secrets versions add "$1" --data-file=- >/dev/null
  G secrets add-iam-policy-binding "$1" --member="serviceAccount:${SA}" --role=roles/secretmanager.secretAccessor >/dev/null
  echo "  비밀값 올림: $1"
}

setup() {
  # 이미 설치됐거나 다른 세션이 설치 중이면 중단한다. 부분 설치 복구는 별도로 판단한다.
  local users
  users="$(G sql users list --instance="$INSTANCE" --format='value(name)')"
  if printf '%s\n' "$users" | grep -qx "$DB_USER"; then
    echo "DB 사용자 ${DB_USER} 가 이미 있어요. setup 은 암호를 바꾸지 않아요. 부분 설치 복구는 따로 확인해 주세요."
    exit 1
  fi
  echo "== 서비스 계정"
  # 프로젝트·서비스별 첫 설치를 원자적으로 선점한다. DB 인스턴스가 다른 경쟁 설치도 막는다.
  # 기존 계정은 부분 설치/복구일 수 있으므로 자동 재사용하지 않는다.
  G iam service-accounts create "$SERVICE" --display-name="뚝딱 개인 비서 (Cloud Run)" >/dev/null
  G projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${SA}" --role=roles/cloudsql.client --condition=None >/dev/null
  echo "== 데이터베이스와 사용자"
  for db in agent agent_dbos_sys; do
    G sql databases describe "$db" --instance="$INSTANCE" >/dev/null 2>&1 || G sql databases create "$db" --instance="$INSTANCE" >/dev/null
  done
  # DB 암호는 새로 만들어 곧바로 Secret Manager 로 보낸다(화면과 파일에 남기지 않는다).
  local pw; pw="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24), end="")')"
  # 조회 뒤 다른 세션이 먼저 만들었어도 create 가 실패한다. 기존 사용자의 암호는 절대 바꾸지 않는다.
  G sql users create "$DB_USER" --instance="$INSTANCE" --password="$pw" >/dev/null
  echo "== 비밀값"
  printf 'postgresql+psycopg://%s:%s@/agent?host=/cloudsql/%s' "$DB_USER" "$pw" "$CONN" | put_secret "$S_DB"
  printf 'postgresql://%s:%s@/agent_dbos_sys?host=/cloudsql/%s' "$DB_USER" "$pw" "$CONN" | put_secret "$S_DBOS"
  python3 -c 'import secrets; print(secrets.token_urlsafe(32), end="")' | put_secret "$S_SESSION"
  secrets_only
}

secrets_only() {
  # 모델 키는 뚝딱 에이전트의 비밀값을 읽기만 한다. 이 서비스 계정에 읽기 권한만 준다(이미 있으면 그대로다).
  local s
  for s in "$S_OPENAI" "$S_GEMINI"; do
    G secrets add-iam-policy-binding "$s" --member="serviceAccount:${SA}" --role=roles/secretmanager.secretAccessor >/dev/null
    echo "  읽기 권한: $s"
  done
  # OpenGateway 는 잠시 꺼 둔다. 다시 켜려면 아래 두 줄과 deploy() 의 게이트웨이 두 줄의 주석을 푼다.
  # [ -n "$(env_of LLM_API_KEY)" ] || { echo ".env 에 LLM_API_KEY 가 없어요"; exit 1; }
  # printf '%s' "$(env_of LLM_API_KEY)" | put_secret "$S_LLM"
  # 토큰 보관 키는 한 번만 만든다(화면과 파일에 남기지 않는다). 이미 있으면 그대로 둔다.
  if [ "$deploy_mode" = setup ] || ! G secrets describe "$S_TOKEN" >/dev/null 2>&1; then
    python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode(), end="")' | put_secret "$S_TOKEN"
  fi
  # 맡긴 비밀번호를 여는 개인키도 한 번만 만든다. 만든 값은 곧바로 Secret Manager 로 보내고 화면과 파일에 남기지 않는다.
  if [ "$deploy_mode" = setup ] || ! G secrets describe "$S_SEAL" >/dev/null 2>&1; then
    openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 2>/dev/null | put_secret "$S_SEAL"
  fi
  # 크레딧 충전을 테스트 열쇠로 붙였으면 그 비밀 열쇠를 올린다(.env 에 있을 때만).
  if [ -n "$(env_of TOSS_SECRET_KEY || true)" ]; then printf '%s' "$(env_of TOSS_SECRET_KEY)" | put_secret "$S_TOSS"; fi
}

# 추적되는 변경이나 새 이미지 파일이 있으면 기본적으로 멈춘다. 실제 업로드는 Git 스냅샷만 사용한다.
IMAGE_PATHS=(Dockerfile backend/app backend/requirements.lock frontend)

preflight() {
  local repo tracked untracked
  tracked="$(git status --porcelain --untracked-files=no)"
  untracked="$(git ls-files --others --exclude-standard -- "${IMAGE_PATHS[@]}")"
  if [ -n "$tracked$untracked" ]; then
    echo "커밋하지 않은 변경은 커밋 ${sha:0:7}의 이미지에 들어가지 않아요:"
    printf '%s\n' "$tracked" "$untracked" | sed -n '1,20{s/^/  /;p;}'
    if [ "${ALLOW_DIRTY:-}" = 1 ]; then
      echo "  ALLOW_DIRTY=1: 커밋에 저장된 내용만 올려요."
    else
      echo "커밋하거나 치운 뒤에 다시 돌려 주세요. (커밋만 올리려면 ALLOW_DIRTY=1)"
      exit 1
    fi
  fi
  if [ "${SKIP_CHECKS:-}" = 1 ]; then
    echo "SKIP_CHECKS=1: 자동 검사 결과를 보지 않습니다."
    return 0
  fi
  repo="$(git remote get-url origin | sed -E 's#^(https://github.com/|git@github.com:|ssh://git@github.com/)##; s#\.git$##')"
  if [[ ! "$repo" =~ ^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$ ]]; then
    echo "origin 에서 GitHub 저장소를 찾지 못했어요. (알고도 올리려면 SKIP_CHECKS=1)"
    exit 1
  fi
  python3 ops/check-deploy-ci.py "$repo" "$sha"
}

check_approved_state() {
  if [ -z "${DEPLOY_CHECK_SCRIPT:-}${DEPLOY_CHECK_STATE:-}" ]; then
    if [ "$deploy_mode" = setup ]; then
      echo "setup 은 DEPLOY_CHECK_SCRIPT 와 DEPLOY_CHECK_STATE 로 첫 설치 승인을 확인해야 해요."
      exit 1
    fi
    return 0
  fi
  if [ ! -f "${DEPLOY_CHECK_SCRIPT:-}" ] || [ ! -f "${DEPLOY_CHECK_STATE:-}" ]; then
    echo "DEPLOY_CHECK_SCRIPT 와 DEPLOY_CHECK_STATE 의 파일을 모두 주어야 해요."
    exit 1
  fi
  local args=(before --env "${DEPLOY_CHECK_ENV:-staging}" --expect-state "$DEPLOY_CHECK_STATE")
  if [ "$deploy_mode" = setup ]; then args+=(--setup); fi
  if [ "${DEPLOY_OPEN_LOGIN:-}" = 1 ]; then args+=(--open-login); fi
  python3 "$DEPLOY_CHECK_SCRIPT" "${args[@]}"
}

prepare_deployment() {
  # 검사 우회 변수도 승인 입력이다. CI/dirty 검사에서 사용하기 전에 바뀌지 않았는지 본다.
  check_approved_state
  preflight
  # 작업 폴더, ignored 파일(.env, .local 등), 이후의 HEAD 변경이 빌드에 섞이지 않게 한다.
  snapshot="$(mktemp -d "${TMPDIR:-/tmp}/tukddak-deploy.XXXXXXXX")"
  git archive --format=tar "$sha" | tar -xf - -C "$snapshot"
}

deploy() {
  local tag="$sha" number url secrets envs
  G secrets describe "$S_TOKEN" >/dev/null 2>&1 || { echo "토큰 보관 키가 없어요. 먼저 ops/deploy-gcloud.sh secrets 를 한 번 돌려 주세요."; exit 1; }
  G secrets describe "$S_SEAL" >/dev/null 2>&1 || { echo "맡긴 비밀번호를 여는 키가 없어요. 먼저 ops/deploy-gcloud.sh secrets 를 한 번 돌려 주세요."; exit 1; }
  echo "== 이미지 빌드 (${tag}) · 모델 키: ${DEPLOY_ENV} (${S_OPENAI}, ${S_GEMINI})"
  G builds submit --tag "${IMAGE}:${tag}" --timeout=1800 "$snapshot" >/dev/null
  # 빌드하는 동안 다른 세션이 배포했거나 설정 파일이 바뀌었으면 Cloud Run 을 덮지 않는다.
  check_approved_state
  # 아래 값은 재검증한 호출 전용 사본에서만 읽는다. 공유 .env 의 이후 저장은 섞이지 않는다.
  # 크레딧 충전(app/credits.py): .env 에 TOSS_CLIENT_KEY 가 없으면 꺼진 채로 올라간다. 테스트 열쇠(test_…)면 비밀 열쇠도 있어야 켜진다.
  # (.env 에 그 줄이 아예 없으면 env_of 의 grep 이 실패한다. set -e 아래에서 스크립트가 말없이 멈추지 않게 || true 를 붙인다.)
  case "$(env_of TOSS_CLIENT_KEY || true)" in
    test_*) G secrets describe "$S_TOSS" >/dev/null 2>&1 || { echo "토스 테스트 비밀 열쇠가 없어요. .env 에 TOSS_SECRET_KEY 를 넣고 ops/deploy-gcloud.sh secrets 를 돌려 주세요."; exit 1; } ;;
  esac
  number="$(G projects describe "$PROJECT_ID" --format='value(projectNumber)')"
  url="https://${SERVICE}-${number}.${REGION}.run.app"
  secrets="$(python3 ops/deploy_config.py secrets -- "$DEPLOY_ENV_FILE" "$SERVICE" "$url" "$DEPLOY_ENV" "${LOGIN_ALLOWED_EMAILS:-}")"
  envs="$(python3 ops/deploy_config.py env -- "$DEPLOY_ENV_FILE" "$SERVICE" "$url" "$DEPLOY_ENV" "${LOGIN_ALLOWED_EMAILS:-}")"
  # OpenGateway 는 잠시 꺼 둔다. 다시 켜려면 아래 두 줄의 주석을 푼다(주소가 들어가면 앱은 모든 모델을 게이트웨이로 보낸다).
  # secrets="${secrets},LLM_API_KEY=${S_LLM}:latest"
  # envs="${envs}|LLM_BASE_URL=$(env_of LLM_BASE_URL)"
  echo "== 배포"
  # --no-cpu-throttling: 답을 보낸 뒤에도 도는 일(기억 정리, 조사 카드, 아침 브리핑)이 멈추지 않게 인스턴스가 떠 있는 동안 CPU 를 준다.
  # --min-instances=0: 아무도 안 쓰면 내려가 비용이 나가지 않는다. --max-instances=1: 스케줄러가 둘이 돌지 않게.
  G run deploy "$SERVICE" --image="${IMAGE}:${tag}" --region="$REGION" --service-account="$SA" \
    --allow-unauthenticated --execution-environment=gen2 --cpu=2 --memory=4Gi --no-cpu-throttling \
    --min-instances=0 --max-instances=1 --concurrency=80 --timeout=3600 \
    --add-cloudsql-instances="$CONN" \
    --set-secrets="$secrets" \
    --set-env-vars="$envs" \
    >/dev/null
  echo "주소: $(G run services describe "$SERVICE" --region="$REGION" --format='value(status.url)')"
  echo "      ${url}"
  echo "소셜 로그인이 돌아오려면 뚝딱 Supabase 의 Redirect URLs 에 위 주소가 들어 있어야 해요."
}

case "$deploy_mode" in
  setup) sha="$DEPLOY_CANDIDATE_SHA"; prepare_deployment; setup; deploy ;;
  secrets) secrets_only ;;
  deploy) sha="$DEPLOY_CANDIDATE_SHA"; prepare_deployment; deploy ;;
  check) sha="$(git rev-parse --verify HEAD)"; preflight ;;
  *) echo "쓰는 법: ops/deploy-gcloud.sh [setup|secrets|deploy|check]"; exit 1 ;;
esac
