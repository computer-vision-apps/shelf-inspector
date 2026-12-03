# Run the demo container

The demo is a Linux x64 image. It includes an ONNX detector and crop matcher and serves the review screen.
The project has no deployed instance.

## Export the models

Use Windows x64, Python 3.13 and the project checkout. The export environment is separate from the serving
environment. Its first run needs network access to two pinned Hugging Face model revisions and downloads
about 708 MB of Safetensors weights. Later exports can reuse the download cache.

```powershell
py -3.13 -m venv .local/model-export
.\.local\model-export\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r backend/requirements-models.lock.txt
.\.local\model-export\Scripts\python.exe -m tools.export_models --output-dir .local/shelf-models
.\.local\model-export\Scripts\python.exe tools/verify_models.py .local/shelf-models
```

The exporter checks upstream weight hashes, compares ONNX against PyTorch on a fixed input and writes the
file hashes into the new bundle. Give each new export a fresh output path. It produces OWLv2 (366,067,473 bytes), DINOv2 (89,770,329 bytes) and the prompt
vectors (41,125 bytes). The [dataset and model register](dataset-register.md#models) lists their Apache-2.0 terms
and pinned sources. Exported graphs can have different hashes between runs. The build verifies the exact files
against the manifest from that export.

To use the export with the source build, point the app at it in the same PowerShell terminal:

```powershell
$env:SHELF_MODEL_DIR = '.local/shelf-models'
npm run serve
```

Open the app, choose **Real photo · vitamin shelves with gaps** and select **Run inspection**.

## Start Docker locally

Use Docker with BuildKit and Compose v2. If Docker Engine runs in WSL, enter the distribution and run these
commands from the project folder. The base images are pinned by digest, npm uses its lockfile and pip checks
the runtime wheel hashes. The image and build cache need several gigabytes of disk space.

```sh
docker compose build --no-cache
docker compose up -d --no-build
docker compose ps
```

Open <http://localhost:8030/>. For a complete analysis, choose **Real photo · household bay, mostly empty**,
select **Household bay · demo layout** in **Planogram**, then select **Run inspection**. The completed report
shows products, gaps and placement flags. Stop the demo with `docker compose down`.

For a remote host, keep the application port private behind an HTTPS reverse proxy. Configure
`SHELF_PUBLIC_ORIGIN` to the exact browser origin and `SHELF_TRUSTED_PROXIES` to the trusted proxy address if
you need per-visitor limits to use forwarded addresses. Verify forwarding, TLS, a completed inspection and
retention on that host before allowing visitors. Public hosting and rollback were not tested.

## Measured needs

See the [container check record](evidence/checks.md#container-and-registered-models) for the 2-CPU, 4-GiB run
and the cold sample measurement. Compose applies those limits, uses a read-only root and runs as an
unprivileged user with a temporary 256 MiB filesystem. A restart clears stored demo inspections. While the
container runs, it deletes inspections and previews after 30 minutes. One inspection runs at a time.

Installation relies on registry availability the first time. The December 2 review saw failed index requests.
The hash-checked package installed during the December 3 clean build.
