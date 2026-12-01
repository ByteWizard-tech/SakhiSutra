# SakhiSutra — agent rules (mirrored in CLAUDE.md; keep both identical)

Session start: read `progress.txt`, then `lessons.md`. After any correction, update `lessons.md` and this file (and AGENTS.md). After each feature, update `progress.txt`.

Source of truth: docs/PRD.md, docs/APP_FLOW.md, docs/TECH_STACK.md, docs/FRONTEND_GUIDELINES.md, docs/BACKEND_STRUCTURE.md, docs/IMPLEMENTATION_PLAN.md. If code and docs disagree, stop and ask; don't silently pick one.

## Ownership
- Person A (Omesh, Core): `core/`, `db/`, `tests/`. Branch `core`.
- Person B (Nithin, Channel): `channel/`, `dashboard/`. Branch `channel`.
- Shared, change only by agreement: `shared/contract.py`, `demo/demo_order.json`, `requirements.txt`, `.env.example`, `README.md`.

## Stack
Python 3.11 via `uv` (machine default 3.14 is wrong). FastAPI, pydantic v2, supabase-py, google-genai (Gemini), pytest. Exact pins in docs/TECH_STACK.md; add nothing unlisted.

## Hard rules
- All money and quantity maths in plain Python, integer ₹. The LLM only parses intent and writes explanation text.
- Core never imports Telegram or Sarvam AI (speech/translation is Channel's). Only `core/llm.py` imports google.genai, and only `core/store.py` imports supabase.
- Everything runs offline: no `GEMINI_API_KEY` means rules parser plus templates. Default `STORE=sqlite` (`data/`, gitignored); tests force `STORE=memory` and empty keys (`tests/conftest.py`) and never hit the network.
- Undecided values go in `core/config.py` marked `# PLACEHOLDER: NOT DECIDED`. Never invent them as facts.
- Quality is a flag, never a rejection. Only the group/leader rejects.
- `payout_paid` is written only by `core/agents/pay.py:_pay`, after the approval rule (default: leader + more than half of members) is met.
- A member's account reply contains only her own data.
- Ledger is append-only, SHA-256 hash-chained, "tamper-evident". Never call it a blockchain.
- Every number sent to a person carries a plain-language reason (docs/FRONTEND_GUIDELINES.md).
- Pricing figures are illustrative. The field visit is planned, not done. Never claim user results.
- Keep the visible structure: one orchestrator (routing only, <150 lines) + five agents (price, split, track, check, pay) + account; each agent exposes `handle()`. See docs/AGENTS_ARCHITECTURE.md.
- Never commit .env or .venv/. Free APIs or free credits only (Sarvam AI: free credits; on exhaustion fall back to text replies). Never add a paid plan or top-up.
- Gate every commit on the check script's own exit code (`check.sh && git commit`), never on a pipe or a later command.

## Commands
```
uv venv --python 3.11 && source .venv/bin/activate && uv pip install -r requirements.txt
pytest -q
python -m core.cli demo/demo_order.json
```
