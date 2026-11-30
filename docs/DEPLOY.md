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
