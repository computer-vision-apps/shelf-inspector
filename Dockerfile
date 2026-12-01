# Shelf Inspector: the public demo image.
#   python -m tools.export_models          # once, on any machine with the model-export packages (writes models/)
#   docker build -t shelf-inspector .
#   docker run --rm -p 127.0.0.1:8030:8030 -e SHELF_PUBLIC_ORIGIN=http://localhost:8030 shelf-inspector
# The image runs in demo mode: uploads and results are deleted within 30 minutes and each visitor is rate-limited.
# It has no PyTorch: OWLv2 and DINOv2 run with onnxruntime on the CPU. SKU-110K images and any model trained on
# them are never copied in.

# ---- 1. Build the web app ------------------------------------------------------------------------------------
FROM node:22-slim AS web
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html tsconfig.json vite.config.ts ./
COPY public ./public
COPY src ./src
# Type checks and tests run in CI; the image only needs the bundle.
RUN npx vite build

# ---- 2. Runtime ----------------------------------------------------------------------------------------------
FROM python:3.13-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY backend/requirements.lock.txt backend/requirements.lock.txt
RUN pip install --require-hashes -r backend/requirements.lock.txt

COPY backend ./backend
COPY data ./data
COPY public/shelf-inspector.model.json ./public/shelf-inspector.model.json
# Only the two pretrained Apache-2.0 models and the prompt embeddings, each checked against models/manifest.json.
COPY models/manifest.json models/owlv2-queries.json models/owlv2-image.onnx models/dinov2-small.onnx ./models/
COPY tools/verify_models.py ./tools/verify_models.py
RUN python tools/verify_models.py
COPY --from=web /src/dist ./dist
COPY LICENSE ./LICENSE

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
