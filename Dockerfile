# Build and run instructions are in docs/deploy.md.
FROM node:22.23.5-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS web
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html tsconfig.json vite.config.ts ./
COPY public ./public
COPY src ./src
# Type checks and tests run in CI; the image only needs the bundle.
RUN npx vite build

# ---- 2. Runtime ----------------------------------------------------------------------------------------------
FROM python:3.15.2-slim-bookworm@sha256:498829c717b1e59fc42f0e7865eafe4e04ca0f70a3769d4ae70ba218df54507c AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY backend/requirements.lock.txt backend/requirements.lock.txt
RUN python -m pip install --only-binary=:all: --require-hashes -r backend/requirements.lock.txt

COPY backend ./backend
COPY data ./data
COPY public/shelf-inspector.model.json ./public/shelf-inspector.model.json
# Supply the separately exported bundle as a named build context.
COPY --from=shelf_models /manifest.json /owlv2-queries.json /owlv2-image.onnx /dinov2-small.onnx ./models/
COPY tools/verify_models.py ./tools/verify_models.py
RUN python tools/verify_models.py
COPY --from=web /src/dist ./dist
COPY LICENSE ./LICENSE
COPY docs/dataset-register.md ./THIRD-PARTY.md

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin shelf
USER shelf

ENV SHELF_MODE=demo \
    SHELF_HOST=0.0.0.0 \
    SHELF_PORT=8030 \
    SHELF_STATE_DIR=/tmp/shelf-inspector \
    SHELF_MODEL_DIR=/app/models \
    SHELF_DETECTOR_THREADS=2 \
    SHELF_DETECTOR_PROFILE=fast
EXPOSE 8030
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(urllib.request.urlopen('http://127.0.0.1:8030/health/live', timeout=4).status != 200)"]
CMD ["python", "-m", "backend"]
