# IMPLEMENTATION_PLAN — Core build order

Each step ends with tests green and a commit on `core`. Merge to `main` at least every two days. **Deadline: submit by 13 Dec 2026** (all dates below work back from it). Refs: `PRD.md`, `APP_FLOW.md`, `BACKEND_STRUCTURE.md`, `TECH_STACK.md`.

## Phase 0 — Kickoff (28 Nov, with Nithin)
- 0.1 Agree `shared/contract.py` (BACKEND_STRUCTURE §1) and the button actions (APP_FLOW §3).
- 0.2 Agree the proposed API paths (BACKEND_STRUCTURE §6).
- 0.3 Get keys: Gemini, Supabase (into `.env`, never committed). Lyzr is reserved.

## Phase 1 — Foundation (29 Nov – 1 Dec)
- 1.1 `uv venv --python 3.11`; `requirements.txt` per TECH_STACK; `.env.example`; `.gitignore` (.venv, .env, __pycache__).
- 1.2 `shared/contract.py` plus a test that the models round-trip JSON.
- 1.3 `core/config.py` with all defaults and PLACEHOLDER comments.
- 1.4 `core/ledger.py`: append and verify_chain. Tests: valid chain; editing a payload → false with the right seq; deleting a row → false.
- 1.5 `core/store.py`: Store protocol plus MemoryStore loaded from the seed (Python dict mirroring `db/seed.sql`).
- 1.6 `db/schema.sql` and `db/seed.sql` per BACKEND_STRUCTURE §3 and §8.

## Phase 2 — Week 1 agents (2 – 4 Dec)
- 2.1 `core/money.py` fmt_inr. Tests: 150000 → "₹1,50,000"; 3600 → "₹3,600".
- 2.2 `agents/price.py`. Tests: 300, 265, ₹1,50,000, ₹45,000.
- 2.3 `core/intents.py` rules parser (new_order, progress_update, account_query) plus a Gemini path in `llm.py` with a JSON-only prompt.
- 2.4 `core/orchestrator.py` dispatch (APP_FLOW §1) and the approve_quote/change_quote handlers.
- 2.5 `agents/split.py`. Tests: seed → Lakshmi 40, sum 500; a remainder case (e.g. 501) still sums exactly; an override rebalances.
- 2.6 approve_split / change_split handlers; task messages with `speak=true`.
- **Checkpoint 1 (5 Dec):** text in → fair quote out, through Nithin's bot.

## Phase 3 — Week 2 agents (6 – 11 Dec)
- 3.1 `agents/track.py` plus progress handling. Tests: Rekha behind → proposal; accept moves pieces and the sum stays 500.
- 3.2 `agents/check.py` with Gemini vision; offline/error → flag plus `approve_photo`. Tests: the flag never sets a rejection status by itself.
- 3.3 `agents/pay.py` plus approve/change_payout. Tests: Lakshmi ₹3,600; Σ shares == distributed; no `payout_paid` before approval; open flags block approval.
- 3.4 `agents/account.py`. Tests: Lakshmi sees only herself; the leader sees the group.
- 3.5 `core/api.py` plus TestClient tests (chain_verified true, then false after tampering).
- 3.6 `SupabaseStore` against the free project; run the seed.

## Phase 4 — Demo (by 12 Dec)
- 4.1 `demo/demo_order.json`: the full arc (APP_FLOW §4) as InboundEvents.
- 4.2 `core/cli.py`: replay, print each OutboundMessage, end with a verify_chain result.
- 4.3 An end-to-end test running the demo file and asserting the final state.
- **Checkpoint 2 (12 Dec):** full order end to end.

## Phase 5 — Polish (12 – 13 Dec)
- 5.1 Update the README status line.
- 5.2 Backup video support (CLI output is deterministic).
- 5.3 Submit by 13 Dec 2026 (the real deadline, not 15 Dec); aim for the afternoon.

Cut order: retries (B) → Hindi → Check vision (manual approve). Never cut: payout approval or My account.

## Phase 7 — Live + deploy prep (28 Nov – 1 Dec 2026)
- 7.1 Gemini live fixes (done 29 Nov); Sarvam AI replaces Bhashini (docs, 30 Nov).
- 7.2 Photo URL rule + `core.vision_check` (live run waits on a reference photo URL).
- 7.3 `python -m app`, `/healthz`, Dockerfile, `docs/DEPLOY.md`; pick a host by 5 Dec (Checkpoint 1).
- 7.4 Lyzr adapter (live run when credits arrive); `core.reset_demo` + `core.preflight` before 12 Dec, the video and 27 Dec.

## Phase 6 — Review fixes (27 Nov 2026)
Items 1–21 of the reviewer's fix list: persistence (SQLite default, Supabase), Telegram identity, robustness,
parser + Gemini check, majority payout, agent modules, Lyzr-ready orchestrator, API auth, and smaller bugs.
Status per item: `CORE_FIX_REPORT.md` (uncommitted) and `progress.txt`.
