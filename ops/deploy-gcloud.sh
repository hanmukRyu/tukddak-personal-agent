#!/usr/bin/env bash
# 개인 비서(뚝딱)를 Cloud Run 에 올린다. 여러 번 돌려도 되고, 이미 있는 것은 그대로 둔다.
#   ops/deploy-gcloud.sh             # 이미지 빌드 → 배포
#   ops/deploy-gcloud.sh setup       # 처음 한 번: DB 사용자·데이터베이스, 서비스 계정, 비밀값을 만들고 이어서 배포
#   ops/deploy-gcloud.sh secrets     # .env 의 LLM 키가 바뀌었을 때 비밀값만 새로 올린다. 토큰 보관 키와 맡긴 비밀번호를 여는 키가 아직 없으면 이때 만든다
#
# 어디에: 뚝딱 에이전트와 같은 프로젝트·리전의 새 서비스 하나. 기존 서비스는 건드리지 않는다.
# 무엇이 필요한가: gcloud 로그인, 이 폴더의 .env (LLM_BASE_URL, LLM_API_KEY, LLM_MODEL, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY),
#                  그리고 Cloud SQL 인스턴스(아래 INSTANCE). 인스턴스는 한 번 만들어 두면 된다:
#   gcloud sql instances create tukddak-personal-agent-db --project=$PROJECT_ID --region=$REGION --database-version=POSTGRES_16 \
#     --edition=ENTERPRISE --tier=db-f1-micro --storage-type=SSD --storage-size=10GB --backup-start-time=18:00 --deletion-protection
set -euo pipefail
cd "$(dirname "$0")/.."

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
env_of() { grep -E "^$1=" .env | tail -1 | cut -d= -f2- ; }

put_secret() {   # put_secret <이름>  (값은 표준 입력으로)
  G secrets describe "$1" >/dev/null 2>&1 || G secrets create "$1" --replication-policy=automatic >/dev/null
  G secrets versions add "$1" --data-file=- >/dev/null
  G secrets add-iam-policy-binding "$1" --member="serviceAccount:${SA}" --role=roles/secretmanager.secretAccessor >/dev/null
  echo "  비밀값 올림: $1"
}

setup() {
  echo "== 서비스 계정"
  G iam service-accounts describe "$SA" >/dev/null 2>&1 || G iam service-accounts create "$SERVICE" --display-name="뚝딱 개인 비서 (Cloud Run)" >/dev/null
  G projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:${SA}" --role=roles/cloudsql.client --condition=None >/dev/null
  echo "== 데이터베이스와 사용자"
  for db in agent agent_dbos_sys; do
    G sql databases describe "$db" --instance="$INSTANCE" >/dev/null 2>&1 || G sql databases create "$db" --instance="$INSTANCE" >/dev/null
  done
  # DB 암호는 새로 만들어 곧바로 Secret Manager 로 보낸다(화면과 파일에 남기지 않는다).
  local pw; pw="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24), end="")')"
  if G sql users list --instance="$INSTANCE" --format='value(name)' | grep -qx "$DB_USER"; then
    G sql users set-password "$DB_USER" --instance="$INSTANCE" --password="$pw" >/dev/null
  else
    G sql users create "$DB_USER" --instance="$INSTANCE" --password="$pw" >/dev/null
  fi
  echo "== 비밀값"
  printf 'postgresql+psycopg://%s:%s@/agent?host=/cloudsql/%s' "$DB_USER" "$pw" "$CONN" | put_secret "$S_DB"
  printf 'postgresql://%s:%s@/agent_dbos_sys?host=/cloudsql/%s' "$DB_USER" "$pw" "$CONN" | put_secret "$S_DBOS"
  G secrets describe "$S_SESSION" >/dev/null 2>&1 || python3 -c 'import secrets; print(secrets.token_urlsafe(32), end="")' | put_secret "$S_SESSION"
  secrets_only
}

secrets_only() {
  [ -n "$(env_of LLM_API_KEY)" ] || { echo ".env 에 LLM_API_KEY 가 없어요"; exit 1; }
  printf '%s' "$(env_of LLM_API_KEY)" | put_secret "$S_LLM"
  # 토큰 보관 키는 한 번만 만든다(화면과 파일에 남기지 않는다). 이미 있으면 그대로 둔다.
  G secrets describe "$S_TOKEN" >/dev/null 2>&1 || python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode(), end="")' | put_secret "$S_TOKEN"
  # 맡긴 비밀번호를 여는 개인키도 한 번만 만든다. 만든 값은 곧바로 Secret Manager 로 보내고 화면과 파일에 남기지 않는다.
  G secrets describe "$S_SEAL" >/dev/null 2>&1 || openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 2>/dev/null | put_secret "$S_SEAL"
  # 크레딧 충전을 테스트 열쇠로 붙였으면 그 비밀 열쇠를 올린다(.env 에 있을 때만).
  if [ -n "$(env_of TOSS_SECRET_KEY)" ]; then printf '%s' "$(env_of TOSS_SECRET_KEY)" | put_secret "$S_TOSS"; fi
}

deploy() {
  local tag number url toss=""
  tag="$(git rev-parse --short HEAD)$(git diff --quiet || echo -dirty)"
  G secrets describe "$S_TOKEN" >/dev/null 2>&1 || { echo "토큰 보관 키가 없어요. 먼저 ops/deploy-gcloud.sh secrets 를 한 번 돌려 주세요."; exit 1; }
  G secrets describe "$S_SEAL" >/dev/null 2>&1 || { echo "맡긴 비밀번호를 여는 키가 없어요. 먼저 ops/deploy-gcloud.sh secrets 를 한 번 돌려 주세요."; exit 1; }
  # 크레딧 충전(app/credits.py): .env 에 TOSS_CLIENT_KEY 가 없으면 꺼진 채로 올라간다. 테스트 열쇠(test_…)면 비밀 열쇠도 있어야 켜진다.
  case "$(env_of TOSS_CLIENT_KEY)" in
    test_*) G secrets describe "$S_TOSS" >/dev/null 2>&1 || { echo "토스 테스트 비밀 열쇠가 없어요. .env 에 TOSS_SECRET_KEY 를 넣고 ops/deploy-gcloud.sh secrets 를 돌려 주세요."; exit 1; }
            toss=",TOSS_SECRET_KEY=${S_TOSS}:latest" ;;
  esac
  number="$(G projects describe "$PROJECT_ID" --format='value(projectNumber)')"
  url="https://${SERVICE}-${number}.${REGION}.run.app"
  echo "== 이미지 빌드 (${tag})"
  G builds submit --tag "${IMAGE}:${tag}" --timeout=1800 . >/dev/null
  echo "== 배포"
  # --no-cpu-throttling: 답을 보낸 뒤에도 도는 일(기억 정리, 조사 카드, 아침 브리핑)이 멈추지 않게 인스턴스가 떠 있는 동안 CPU 를 준다.
  # --min-instances=0: 아무도 안 쓰면 내려가 비용이 나가지 않는다. --max-instances=1: 스케줄러가 둘이 돌지 않게.
  G run deploy "$SERVICE" --image="${IMAGE}:${tag}" --region="$REGION" --service-account="$SA" \
    --allow-unauthenticated --execution-environment=gen2 --cpu=2 --memory=4Gi --no-cpu-throttling \
    --min-instances=0 --max-instances=1 --concurrency=80 --timeout=3600 \
    --add-cloudsql-instances="$CONN" \
    --set-secrets="DATABASE_URL=${S_DB}:latest,DBOS_SYSTEM_DATABASE_URL=${S_DBOS}:latest,LLM_API_KEY=${S_LLM}:latest,SESSION_SECRET=${S_SESSION}:latest,TOKEN_ENCRYPTION_KEY=${S_TOKEN}:latest,LOGIN_SEAL_PRIVATE_KEY=${S_SEAL}:latest${toss}" \
    --set-env-vars="^|^REQUIRE_LOGIN=1|PUBLIC_BASE_URL=${url}|BROWSER_MODE=playwright|LLM_BASE_URL=$(env_of LLM_BASE_URL)|LLM_MODEL=$(env_of LLM_MODEL)|LLM_SMALL_MODEL=$(env_of LLM_SMALL_MODEL)|SUPABASE_URL=$(env_of SUPABASE_URL)|SUPABASE_PUBLISHABLE_KEY=$(env_of SUPABASE_PUBLISHABLE_KEY)|LOGIN_ALLOWED_EMAILS=${LOGIN_ALLOWED_EMAILS:-}|TOSS_CLIENT_KEY=$(env_of TOSS_CLIENT_KEY)" \
    >/dev/null
  echo "주소: $(G run services describe "$SERVICE" --region="$REGION" --format='value(status.url)')"
  echo "      ${url}"
  echo "소셜 로그인이 돌아오려면 뚝딱 Supabase 의 Redirect URLs 에 위 주소가 들어 있어야 해요."
}

case "${1:-deploy}" in
  setup) setup; deploy ;;
  secrets) secrets_only ;;
  deploy) deploy ;;
  *) echo "쓰는 법: ops/deploy-gcloud.sh [setup|secrets|deploy]"; exit 1 ;;
esac
