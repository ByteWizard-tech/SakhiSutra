# DEPLOY — one process on a free host

`python -m app` (root `app.py`) runs the Core API, the leader dashboard (`dashboard/` at `/`, API at `/api/...`,
open `/healthz`) and the Telegram bot thread in **one process sharing one SQLite file** (`SQLITE_PATH`). The
`Dockerfile` (python:3.11-slim, non-root user `sakhi`) keeps that file, and the Sarvam AI spoken-reply cache (`SARVAM_CACHE_DIR=/data/sarvam_cache`), on the `/data` volume, owned by `sakhi`. Outside Docker, set `SARVAM_CACHE_DIR` to a folder that survives restarts, or every restart re-buys the audio. The image includes ffmpeg for Channel's voice output; text replies work without it. Nothing is deployed
and no account is created yet.

```
docker build -t sakhisutra .
docker run -p 8000:8000 -v sakhi-data:/data --env-file .env sakhisutra
curl localhost:8000/healthz      # {"ok": true, "chain_verified": true, "store": "SQLiteStore"}
```

The bot uses long polling, so the host must keep the process running (no sleep on idle) and keep `/data` across
restarts. Without a volume, every restart loses the orders and the ledger.

## Hosts (limits NOT verified on the official pricing pages: **check** before choosing)

| Host | Long-running process | Persistent volume | Notes (secondary sources, Nov 2026) |
|---|---|---|---|
| Fly.io | yes (machines) | yes (volumes) | **check**: reports say no free tier for new users (pay as you go, card needed; trial only) |
| Railway | yes | yes | **check**: reports conflict between a one-time $5 credit and a small monthly allowance |
| Render (free web service) | sleeps after ~15 min idle | **check**: disks appear to be paid only | a sleeping service stops the bot's polling, so it fits only with `STORE=supabase` and a pinger |

Fallback that is surely free: run `python -m app` on a laptop for the demo and expose it with a free tunnel
(**check** terms), or keep data in Supabase (`STORE=supabase`, never run yet) so the host needs no volume.

## Dashboard on a deployed URL

Agreed with Nithin (30 Nov 2026); the change is in **his PR** to `dashboard/index.html`:

```js
const API = location.port === "8501" || location.protocol === "file:" ? `http://${location.hostname || "127.0.0.1"}:8000` : location.origin;
```

So the dashboard calls the server that served it. Serving `dashboard/` from `app.py` at `/` with the API at
`/api/...` on the same origin is **required** (tested in `tests/test_app_runner.py`). Only a local dev page (port
8501 or a `file:` page) still points at `:8000`.

## Chosen host: Fly.io Free plan (terms checked 1 Dec 2026)

Official pages: https://docs.fly.io/about/free-plan and https://docs.fly.io/about/pricing.

- Free plan: **$5 of usage every month with a card on file** (without a card: a one-time $1 that expires after 7 days).
  Machines (up to 3) and volumes (up to 5 GB each) are covered.
- Our cost: one shared-cpu-1x 512MB Machine $3.69/month + a 1 GB volume $0.15/month ≈ **$3.84/month, under the $5**.
- **Risk:** past $5, Fly moves the org to Pay As You Go and bills the whole month. Run exactly one Machine
  (`--ha=false`), one 1 GB volume, nothing else. Check usage in the dashboard weekly.
- Why not Railway: its Free plan (https://railway.com/pricing) has $1/month, which its docs say covers about
  100 MB of RAM around the clock; our process needs more, so it would stop mid-month.

### Steps (Omesh; nothing here has been run)

1. Install flyctl (`brew install flyctl`), then `fly auth signup` (add a card to get the $5/month).
2. From the repo root: `fly launch --no-deploy --name sakhisutra --region sin` (the Dockerfile is detected;
   answer no to Postgres/Redis). In `fly.toml` set `internal_port = 8000`, `auto_stop_machines = "off"`,
   `min_machines_running = 1` (the bot long-polls, so the Machine must not stop), and add:
   ```toml
   [mounts]
     source = "sakhi_data"
     destination = "/data"
   [[vm]]
     size = "shared-cpu-1x"
     memory = "512mb"
   ```
3. Volume: `fly volumes create sakhi_data --size 1 --region sin`
4. Secrets (values from your `.env`, never committed):
   ```
   fly secrets set GEMINI_API_KEY=... TELEGRAM_BOT_TOKEN=... SARVAM_API_KEY=... DASHBOARD_TOKEN=... \
     REFERENCE_PHOTO_URL=... SUPABASE_URL=... SUPABASE_SERVICE_KEY=... SUPABASE_PHOTO_BUCKET=photos \
     STORE=sqlite SQLITE_PATH=/data/sakhisutra.db SARVAM_CACHE_DIR=/data/sarvam_cache
   ```
   Optional: `LYZR_API_KEY`, `LYZR_AGENT_ID`, `ORCHESTRATOR`, `GEMINI_MODELS`.
5. Deploy: `fly deploy --ha=false` (start command is the Dockerfile's `python -m app`).
6. Check: `curl https://sakhisutra.fly.dev/healthz` → `{"ok": true, "chain_verified": true, "store": "SQLiteStore"}`.
   Open `https://sakhisutra.fly.dev/` for the dashboard (HTTPS is automatic on `*.fly.dev`) and enter `DASHBOARD_TOKEN`.
7. Only one bot may poll a token: stop any local `python -m app` first. Logs: `fly logs`. Before the demo:
   `fly ssh console -C "python -m core.preflight"`.
