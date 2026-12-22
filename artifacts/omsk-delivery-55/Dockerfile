FROM node:24-slim AS frontend-build

WORKDIR /workspace
RUN corepack enable && corepack prepare pnpm@10.34.7 --activate

COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY artifacts/omsk-delivery-55/package.json ./artifacts/omsk-delivery-55/package.json
COPY lib/api-client-react/package.json ./lib/api-client-react/package.json
RUN pnpm install --filter @workspace/omsk-delivery-55... --frozen-lockfile

COPY artifacts/omsk-delivery-55 ./artifacts/omsk-delivery-55
COPY lib/api-client-react ./lib/api-client-react
COPY tsconfig.base.json ./tsconfig.base.json
ARG PUBLIC_APP_URL
ARG SITE_URL
ENV PUBLIC_APP_URL=${PUBLIC_APP_URL} SITE_URL=${SITE_URL}
RUN PORT=8080 BASE_PATH=/ pnpm --filter @workspace/omsk-delivery-55 run build

FROM python:3.11-slim AS app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    APP_BASE_PATH=/ \
    STATIC_DIR=/app/static \
    OD_INIT_DB=false \
    OD_SEED_DEMO=false \
    OD_DEMO_ENABLED=false \
    PORT=8080

WORKDIR /app
COPY artifacts/omsk-delivery-55/backend/requirements.txt ./requirements.txt
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r requirements.txt

COPY artifacts/omsk-delivery-55/backend/app ./app
COPY --from=frontend-build /workspace/artifacts/omsk-delivery-55/dist/public ./static

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3)" || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]
