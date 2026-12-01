# BACKEND_STRUCTURE — Core data, maths, ledger, API

Flows are in `APP_FLOW.md`, versions in `TECH_STACK.md`.

## 1. Contract (`shared/contract.py`, pydantic v2) — change only with Nithin

The file is the source of truth. Summary:

- `InboundEvent`: `member_id`, `group_id`, `kind` (`text|voice|photo|button`), `lang` (**required since 27 Nov**),
  `ts` (`AwareDatetime`: an offset is required), `text=""`, `original_text=""`, `photo_url=None`, `button_value=None`.
- `OutboundMessage`: `to_member_id`, `text`, `speak=False`, `buttons: list[Button(label, value)] = []`.
- `BUTTON_ACTIONS` (12, including `query_payout`, added 27 Nov) and `parse_button()`.
- `CoreAPI` protocol: `handle_event(event)`, `register_member(telegram_user_id, join_code)`,
  `member_for_telegram(telegram_user_id)`. Implemented in `core/` and re-exported from `core/__init__.py`
  (together with `run_daily_check`). `handle_event` takes an optional `store` (tests use it).

**ID prefixes:** `g_` group · `m_` member · `o_` order · `a_` assignment (`a_<order>_<member>`) · `p_` progress ·
`f_` quality flag · `r_` reallocation. Numbers come from `store.next_id(prefix)` (a counters table), not row counts.
Ledger rows use an integer `seq` (1, 2, 3 … no gaps). Failed registrations reply to `tg:<telegram_user_id>`.

## 2. Code layout (Core)

```
core/
  __init__.py       public API for Channel
  orchestrator.py   Orchestrator protocol, LocalOrchestrator, LyzrOrchestrator (stub), handle_event (lock, errors, transaction)
  pending.py        leader replies after a Change tap (timeout, cancel, which-order)
  intents.py        parse_intent(): Gemini or rules -> {"intent", "fields", "source"}; parse_rules(); words_to_numbers()
  llm.py            Gemini wrapper (10 s timeout, failures logged): complete(), judge_photo()
  llm_check.py      python -m core.llm_check: live intent check
  identity.py       register_member(), member_for_telegram()
  daily_check.py    run_daily_check(), python -m core.daily_check
  config.py         every tunable number (PLACEHOLDER markers)
  store.py          Store protocol + MemoryStore + SQLiteStore + SupabaseStore
  db.py             python -m core.db init [--reset]
  ledger.py         build(), append(), record(), verify_chain()
  seed.py           demo group, join codes; python -m core.seed [--codes]
  money.py          fmt_inr(), spoken_day(), short_date()
  agents/common.py  Ctx and shared helpers
  agents/price.py split.py track.py check.py pay.py account.py   each: maths + handle()
  api.py            FastAPI, GET only, bearer token
  cli.py            replay an events file (memory or --sqlite)
```

Only `store.py` imports `supabase`, only `llm.py` imports `google.genai`, and nothing imports Telegram or Sarvam AI.
Agents and routing: `AGENTS_ARCHITECTURE.md`.

## 3. Database

Two schema files kept in step: `db/schema.sql` (Postgres / Supabase) and `db/schema_sqlite.sql` (SQLite: JSON/BOOLEAN
declared types, `if not exists`, `raise(abort)` triggers). Seed: `core/seed.py` (also generates `db/seed.sql`).
`python -m core.db init` creates tables and loads the seed for the configured store (for Supabase, run
`db/schema.sql` in the SQL editor first; the API cannot create tables).

Tables: `groups`, `members`, `orders`, `assignments`, `progress`, `quality_flags`, `reallocations`, `voice_pending` (spoken numbers waiting for Yes/No; nothing is ledgered until Yes), `counters`, `ledger`.
Columns added on 27 Nov: `members.join_code` (unique), `orders.labour_per_piece`, `orders.awaiting_since`,
`orders.payout_paused`, `progress.note`, the `counters` table (and a Postgres `next_id(counter)` function).
In Postgres, `orders.created_at` and `ledger.ts` are `text` so the ISO string with its offset is kept exactly
(the ledger hash covers `ts`; date maths uses the local date).

**Append-only ledger:** both schemas have triggers that raise on any `update` or `delete` of `ledger`.
**Status:** the SQLite schema is exercised by the tests; `db/schema.sql` has **never been run** on Postgres/Supabase.

## 4. Maths (plain Python, integer ₹)

**Price** — `labour = round(labour_hours × hourly_wage)`; `fair = material + labour + overhead + margin`; `minimum = fair − margin`; `quote_total = fair × quantity`; `uplift = (fair − guess) × quantity`. Demo: 160 + 90 + 15 + 35 = **300**; minimum 265; total ₹1,50,000; uplift **₹45,000**.

**Split** — `working_days = (deadline − QC_BUFFER_DAYS) − start` (demo: 3 Dec → 15 Dec = 12). Weight = `capacity_per_day × working_days`. Each share = floor(quantity × w / Σw). The remainder goes one piece at a time to the highest capacity, with ties broken by member_id. Assert sum == quantity. A leader override fixes one member; the rest are re-split over the remaining members.

**Track** — `expected(t) = assigned × elapsed_days / working_days`. Behind if `reported < TRACK_BEHIND_RATIO × expected` or the member said "delayed". `spare(m) = capacity × days_left − (assigned − reported)`. Propose moving `assigned − reported − capacity_behind × days_left` pieces (min `MIN_REALLOCATION_PIECES`) to the member with the largest spare.

**Pay** — `accepted = min(assigned, reported) − Σ pieces of rejected_by_group flags`. `share = accepted × orders.labour_per_piece` (demo ₹90). `distributed = Σ shares`. Demo Lakshmi: 40 × 90 = **₹3,600**. Group total ₹45,000.
On payout: `group_fund = margin_per_piece × Σ accepted` (demo 35 × 500 = **₹17,500**) and `overhead_reserved = overhead_per_piece × Σ accepted` (15 × 500 = ₹7,500), each a ledger row. How the fund is later used is NOT DECIDED.

**Approval** — majority rule: approve when the leader has voted **and** at least `group_size // 2 + 1` other members have voted (12 → leader + 7 members = 8 approvals), counting votes since the latest `payout_proposed`. The leader's vote does not count toward the 7. A `query_payout` pauses; the leader's vote resumes. `APPROVAL_RULE=leader`: the leader's tap alone.

**Leader price change** — `left = price − material − overhead` (must be > 0); `labour = round(fair_labour × left / (fair_labour + fair_margin))`; `margin = left − labour`. Demo ₹280 → labour ₹76, margin ₹29.

## 5. Ledger

- `hash = sha256(canonical_json({seq, ts, group_id, event_type, entity_id, member_id, payload}) + prev_hash).hexdigest()`
- Genesis `prev_hash = "0" * 64`. `seq` starts at 1, no gaps; `ledger.record(store, …)` appends through any store.
- `verify_chain(rows) -> (ok: bool, first_bad_seq: int | None)` recomputes every hash and link.
- Event types: `quote_proposed, quote_approved, split_proposed, split_approved, assigned, units_produced,
  delay_reported, flag_raised, flag_resolved, reference_set, reallocated, units_accepted, delivered,
  payout_proposed, payout_vote, payout_query, payout_approved, payout_paid, group_fund, overhead_reserved`.
- `payout_paid` is only written by `core/agents/pay.py:_pay`, right after `payout_approved`, and only once the
  approval rule is met (majority: the leader and more than half of members voted since the latest `payout_proposed`).
- It is tamper-evident, not a blockchain.

## 6. Read-only dashboard API (`core/api.py`) — paths PROPOSED, agree with Nithin

Leader-only: every request needs `Authorization: Bearer $DASHBOARD_TOKEN` (401 otherwise; an unset token locks
the API). CORS origins come from `DASHBOARD_ORIGINS`. There is no member endpoint by design: members hear their
own record through the bot.

| Method + path | Returns |
|---|---|
| `GET /api/groups/{group_id}/orders` | orders with status, quote, deadline, `group_fund`, `overhead_reserved` |
| `GET /api/orders/{order_id}/progress?as_of=YYYY-MM-DD` | per member: assigned, reported, accepted, due_date, `as_of` (clamped to the order's start…due), `expected`, `behind` |
| `GET /api/orders/{order_id}/flags` | quality flags |
| `GET /api/groups/{group_id}/ledger` | `{rows: [...], chain_verified: bool, first_bad_seq}` |

## 7. Privacy rule

`account.py` queries only rows where `member_id == event.member_id`. The leader asking gets the group view. Test: Lakshmi's reply contains no other member's name or amount.

## 8. Seed group (`db/seed.sql`, `g_sakhi_01`, illustrative)

Order: 500 cotton kurtas, created 3 Dec 2026, deadline 23 Dec, member due 15 Dec (12 working days). Σ capacity = 50/day, so share = 10 × capacity.

| member_id | name | role | capacity/day | share |
|---|---|---|---|---|
| m_savitha | Savitha | leader | 6 | 60 |
| m_kavya | Kavya | member | 6 | 60 |
| m_lakshmi | Lakshmi | member | 4 | **40** |
| m_meena | Meena | member | 4 | 40 |
| m_roopa | Roopa | member | 4 | 40 |
| m_shanthi | Shanthi | member | 4 | 40 |
| m_asha | Asha | member | 4 | 40 |
| m_geetha | Geetha | member | 4 | 40 |
| m_pushpa | Pushpa | member | 4 | 40 |
| m_rekha | Rekha | member | 4 | 40 |
| m_sunitha | Sunitha | member | 4 | 40 |
| m_bhagya | Bhagya | member | 2 | 20 |
| | | | **50** | **500** |

All have skill `stitching`. The demo delay: Rekha. The demo flag: Meena, accepted by the group (so all 500 are paid).
