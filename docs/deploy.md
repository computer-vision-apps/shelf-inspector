# Deploying the public demo

The container runs Shelf Inspector in **demo mode**: anyone can try the sample shelves or upload a photo, and
everything they add is deleted within 30 minutes. Nothing here has been deployed yet; these steps were tested only
as a local container (see [Measured needs](#measured-needs)).

## What demo mode changes

| Setting | Local mode (default) | Demo mode (`SHELF_MODE=demo`) |
| --- | --- | --- |
| Listens on | 127.0.0.1 only (this computer) | any interface, behind your reverse proxy |
| Accepted address | `127.0.0.1` / `localhost` | exactly `SHELF_PUBLIC_ORIGIN` (other `Host` or `Origin` headers get 403) |
| Records and previews | 30 days / 24 hours | 30 minutes, in a temporary folder |
| Starts per visitor | not limited | 6 per 10 minutes, then 429 with `Retry-After` |
| Starts overall | one at a time, 20 per minute | same |
| Detector | `accurate` (2 × 2 tiles), 4 threads | `fast` (one pass), 2 threads |
| Analysis time limit | 5 minutes | 2 minutes |
| Cookie and headers | HttpOnly, SameSite=Strict | also Secure, plus HSTS |
| Page banner | none | "Public demo: please don't upload private photos…" |

Upload limits are the same in both modes: 4 MiB and 10 megapixels per photo, checked before decoding (the browser
shrinks larger photos first). The per-visitor limit counts addresses in one container's memory; it is not a defence
against network floods. Use your hosting provider's or Caddy's protections for that.

## Build the image

The image needs the exported ONNX models, which are not in Git. On a machine with the model-export packages:

```powershell
.\.venv\Scripts\python.exe -m pip install --require-hashes -r backend/requirements-models.lock.txt
.\.venv\Scripts\python.exe -m tools.export_models
docker build -t shelf-inspector .
```

The build checks each model file against `models/manifest.json` and stops on a mismatch. On Linux, install PyTorch's
CPU build from `https://download.pytorch.org/whl/cpu` first, because the model-export lock covers Windows only. The
image never contains SKU-110K or any model trained on it.

## Option A: a small Linux VPS with Docker Compose and Caddy (recommended)

1. Point a DNS name, such as `shelf.example.org`, at the server.
2. Copy the repository with its `models/` folder to the server (or build the image elsewhere and
   `docker save shelf-inspector:local | ssh server docker load`).
3. Start the app on port 8030 of the server, reachable only from the server itself:

   ```bash
   SHELF_PUBLIC_ORIGIN=https://shelf.example.org docker compose up -d --build
   ```

4. Install [Caddy](https://caddyserver.com/docs/install) on the host and give it this `/etc/caddy/Caddyfile`:

   ```
   shelf.example.org {
       encode zstd gzip
       request_body {
           max_size 12MB
       }
       reverse_proxy 127.0.0.1:8030
   }
   ```

   Caddy gets and renews the HTTPS certificate. Because Caddy runs on the host and connects from `127.0.0.1`, the
   default `SHELF_TRUSTED_PROXIES=127.0.0.1` lets the app read visitor addresses from `X-Forwarded-For` and trust
   no one else to set it.
5. Check: `curl https://shelf.example.org/health/live` returns `{"project": "shelf-inspector", "status": "ok", "mode": "demo"}`.

Roll back by starting the previous image tag: `docker compose down`, retag, `docker compose up -d`. The demo keeps
no data worth migrating; a restart clears it.

## Option B: Hugging Face Spaces (Docker SDK)

Create a Space with the Docker SDK and push this repository with the `models/` files (Spaces store large files with
Git LFS). Set `SHELF_PUBLIC_ORIGIN` to the Space's URL and `SHELF_PORT=7860` as Space variables, and add
`app_port: 7860` to the Space README. Check the current hardware and pricing for Docker Spaces when you deploy: the
app needs about 3 GB of memory (below), and a free CPU Space may not be available for Docker. Not tested.

## Measured needs

Local container on Windows 11 with WSL 2 (Docker 29.1.3), AMD Ryzen 7 7840HS, Compose limits of 2 CPUs. Measured
2026-12-01 with `compose.yaml`.

| Measure | Result |
| --- | --- |
| Image size | 1.56 GB (about 450 MB are the two ONNX models) |
| Build time (warm Docker cache for base images) | 103 s |
| Time to healthy | about 8 s |
| Memory, idle after start | 736 MiB |
| Memory, peak while analysing the 1,920 × 2,071 sample with the demo planogram | 1.90 GiB (with a 2 GiB limit; the Compose file now sets 3 GB) |
| Time for that inspection (one pass, 2 threads, 162 products embedded) | 41.6 s |

So plan for **2 vCPUs and 3 GB of RAM** per container. A smaller machine will run out of memory on the detector's
attention layers; more CPUs shorten each inspection but the service still runs one at a time.
