# 개인 비서(뚝딱) 한 컨테이너: 화면을 빌드해 백엔드가 같은 포트로 함께 내준다. Cloud Run 에 올린다(ops/deploy-gcloud.sh).

FROM node:20-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
WORKDIR /srv/backend
# requirements.lock 은 시험을 통과한 환경 그대로의 버전이다(uv pip freeze). 컨테이너가 다른 버전을 받아 오지 않게 이것으로 깐다.
COPY backend/requirements.lock ./
# 웹 조회는 Playwright 의 Chromium 으로 한다. 브라우저와 그 시스템 라이브러리를 함께 깐다.
# (libatomic1: Playwright 에 딸려 오는 node 가 필요로 하는데 slim 이미지에는 없다)
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && pip install -r requirements.lock && playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/*
COPY backend/app ./app
COPY --from=web /web/dist /srv/frontend/dist
RUN useradd --create-home app && chown -R app /srv
USER app
# 컨테이너 안에서는 Chromium 자체의 샌드박스를 쓸 수 없다(사용자 네임스페이스가 막혀 있다). 격리는 Cloud Run 의 샌드박스가 맡는다.
ENV BROWSER_NO_SANDBOX=1
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
