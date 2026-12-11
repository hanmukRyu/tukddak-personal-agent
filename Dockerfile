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
# 파일 받기(app/export.py)는 이 Chromium 으로 뚝딱 웹의 인쇄 화면을 PDF 로 찍는다. 뚝딱의 한글 글꼴은 웹 글꼴이라 따로 깔 것이 없지만,
# 영어 글꼴은 그 컴퓨터에 깔린 Times New Roman 을 쓴다(뚝딱 웹 index.css 의 'Tukttak Print Latin', 지문의 font-family).
# 이것이 없으면 영어가 다른 글꼴로 찍혀 선생님이 PC 에서 뽑은 것과 달라지므로 Microsoft 의 core fonts 를 깐다(contrib 의 ttf-mscorefonts-installer, 사용 조건 동의 필요).
# 대화에서 글로 써 드린 자료를 PDF 로 찍을 때(app/draftfile.py)는 웹 글꼴을 받아 오지 않는다(밖으로 나가는 요청을 모두 막고 찍는다).
# 한글 글꼴이 이 컴퓨터에 있어야 해서 나눔 글꼴(fonts-nanum)을 깐다. 없으면 한글이 Chromium 에 딸려 온 대체 글꼴로 찍힌다.
RUN sed -i 's/^Components: main$/Components: main contrib/' /etc/apt/sources.list.d/debian.sources \
    && echo "ttf-mscorefonts-installer msttcorefonts/accepted-mscorefonts-eula select true" | debconf-set-selections \
    && apt-get update && apt-get install -y --no-install-recommends libatomic1 ttf-mscorefonts-installer fontconfig fonts-nanum \
    && fc-list | grep -qi "Times New Roman" && fc-list | grep -qi "Nanum" \
    && pip install -r requirements.lock && playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/*
COPY backend/app ./app
COPY --from=web /web/dist /srv/frontend/dist
RUN useradd --create-home app && chown -R app /srv
USER app
# 컨테이너 안에서는 Chromium 자체의 샌드박스를 쓸 수 없다(사용자 네임스페이스가 막혀 있다). 격리는 Cloud Run 의 샌드박스가 맡는다.
ENV BROWSER_NO_SANDBOX=1
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
