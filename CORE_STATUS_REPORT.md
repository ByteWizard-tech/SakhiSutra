# SakhiSutra Core — Status Report (Person A)

Written 27 Nov 2026 on branch `core` at commit `82cb9b1` (pushed to `origin/core`). Code was not changed while writing this report. All outputs in section 7 come from commands run in this session; the files pasted in sections 3 and 4 were inserted by a script, verbatim. This file is not committed.

---

## 1. Summary

**Works end to end today (offline, in one process):**
1. `python -m core.cli demo/demo_order.json` replays 32 events: quote (₹300/piece), leader approval, split (Lakshmi 40, sum 500), progress, a delay and reallocation (Rekha → Kavya, 11 pieces), a photo flag with manual approval, automatic delivery, payout proposal, leader approval (₹45,000 total), and Lakshmi's account query (₹3,600).
2. It writes 70 hash-chained ledger rows; `verify_chain()` passes, and fails at the right row when one is edited.
3. 52 pytest tests pass in 0.7 s with no network.
4. A read-only FastAPI (4 GET endpoints) serves orders, progress, flags and the ledger with `chain_verified`, tested through TestClient.

**Stubbed, mocked, hard-coded or missing:**
- **Supabase is not connected.** `SupabaseStore` does not exist; `make_store()` raises `NotImplementedError` unless `STORE=memory` (`core/store.py:46`). All state is in-process memory and is lost on restart. `db/schema.sql` and `db/seed.sql` have **never been run** against Postgres or Supabase.
- **Gemini has never been called for real.** No key has been used. The text path (`core/llm.py:complete`) is covered only by monkeypatched tests; the vision path (`core/llm.py:judge_photo`) has **no test at all**. Offline, every photo becomes a "leader please review" flag.
- **The LLM does not write any explanations.** Every message is a Python template. The handoff says the LLM "writes the plain-language explanation"; that is not built. The LLM is used only for intent parsing, and only when a key is set.
- **Lyzr is not used at all.**
- **Group approval = leader only.** Any other `APPROVAL_RULE` raises `NotImplementedError` (`core/orchestrator.py:438-439`).
- **The rules-based intent parser is narrow.** It misses common phrasings (see section 8.1).
- **All costs are hard-coded config defaults** (illustrative): material ₹160, 1.5 h, ₹60/h, overhead ₹15, margin ₹35.
- **The dashboard API has no authentication** and shares nothing with the bot unless both run in the same process.

---

## 2. File tree

Everything below was created by me (Person A, with Claude Code) on branch `core`, except `README.md`, which existed already; I changed only its status line. `.venv/`, `__pycache__/` and `.git/` are excluded. `CORE_STATUS_REPORT.md` (this file) is uncommitted.

```
SakhiSutra/
├── .env.example            key names only (no values)
├── .gitignore              ignores .venv/, .env, __pycache__/, .pytest_cache/, *.pyc
├── AGENTS.md               agent rules for OpenCode (mirror of CLAUDE.md)
├── CLAUDE.md               agent rules for Claude Code: ownership, stack, hard rules, commands
├── README.md               (existed) only the "> Status:" line changed
├── lessons.md              corrections log (2 entries)
├── progress.txt            session bridge: completed / next / known issues
├── requirements.txt        8 pinned packages
├── docs/
│   ├── PRD.md              scope, locked decisions, success criteria, non-goals
│   ├── APP_FLOW.md         dispatch, intents, button actions, demo arc, error cases
│   ├── TECH_STACK.md       pinned versions, config keys and defaults, commands
│   ├── FRONTEND_GUIDELINES.md  rules for outbound message text (Core has no UI)
│   ├── BACKEND_STRUCTURE.md    contract, schema, formulas, ledger, proposed API, seed table
│   └── IMPLEMENTATION_PLAN.md  phased build steps
├── shared/
│   ├── __init__.py         empty
│   └── contract.py         InboundEvent, OutboundMessage, Button, BUTTON_ACTIONS, parse_button()
├── core/
│   ├── __init__.py         empty
│   ├── config.py           env-driven numbers; PLACEHOLDER markers
│   ├── money.py            fmt_inr (Indian grouping), spoken_day ("the 15th"), short_date ("15 Dec")
│   ├── ledger.py           append(), row_hash(), verify_chain(); SHA-256 chain
│   ├── seed.py             12-member demo group; to_sql() generates db/seed.sql
│   ├── store.py            Store protocol, MemoryStore, make_store() (Supabase not implemented)
│   ├── llm.py              Gemini wrapper: complete(), judge_photo(); None when offline or on error
│   ├── intents.py          parse_intent(): Gemini JSON (validated) else parse_rules() regex
│   ├── orchestrator.py     handle_event(): dispatch, all button handlers, ledger writes (518 lines)
│   ├── api.py              FastAPI, 4 GET endpoints
│   ├── cli.py              replays an events JSON file and prints messages plus the chain result
│   └── agents/
│       ├── __init__.py     empty
│       ├── price.py        breakdown() and explain()
│       ├── split.py        allocate(), capacity_note()
│       ├── track.py        expected(), is_behind(), pieces_to_move(), spare(), pick_helper()
│       ├── check.py        judge(): vision verdict or the manual-review fallback
│       ├── pay.py          labour_per_piece(), accepted(), shares()
│       └── account.py      member_reply() text
├── db/
│   ├── schema.sql          8 tables, plus an append-only trigger on ledger
│   └── seed.sql            generated from core/seed.py
├── demo/
│   └── demo_order.json     32 InboundEvents for the finale arc
└── tests/
    ├── __init__.py, helpers.py   shared test helpers (ev, say, tap, approved_order)
    ├── test_contract.py    4 tests: round-trip, naive ts rejected, buttons
    ├── test_ledger.py      4 tests: valid, edit, delete, edit + rehash
    ├── test_store.py       3 tests: seed, copy semantics, seed.sql in sync
    ├── test_money.py       2 tests
    ├── test_price.py       3 tests: 300/265/1,50,000/45,000
    ├── test_intents.py     6 tests (2 with a mocked LLM)
    ├── test_split.py       11 tests (parametrised exact sums, remainder, override)
    ├── test_orchestrator.py 8 tests: quote → split → tasks, idempotency, permissions
    ├── test_phase3.py      8 tests: track, full arc, payout gate, flags, override, account
    ├── test_api.py         2 tests: endpoints, tamper, read-only
    └── test_demo_e2e.py    1 test: plays demo/demo_order.json
```

**Files outside `core/`, `db/`, `tests/`, `shared/`, `demo/`:**
- `docs/*` (6 files), `CLAUDE.md`, `AGENTS.md`, `lessons.md`, `progress.txt`: written because the doc-first setup skill the user asked me to run requires them. They are documentation and agent instructions, not code.
- `requirements.txt` and `.env.example`: listed in the handoff as **(both)**. I drafted them; **Nithin has not reviewed them**.
- `.gitignore`: needed so `.env` and `.venv/` are never committed.
- `README.md`: listed as **(both)**. I changed only the status line; **Nithin has not been told yet**.
- `shared/contract.py` and `demo/demo_order.json` are **(both)** files that I drafted alone. **They have not been agreed with Nithin.**

---

## 3. Contract check (`shared/contract.py`)

```python
"""Binding Core <-> Channel interface. Change only with both people's agreement.

ID prefixes: g_ group, m_ member, o_ order, a_ assignment, p_ progress,
f_ quality flag, r_ reallocation proposal. Ledger rows use integer seq.
Button values: "<action>:<entity_id>" (actions in docs/APP_FLOW.md §3).
"""
from typing import Literal

from pydantic import AwareDatetime, BaseModel

BUTTON_ACTIONS = {
    "approve_quote", "change_quote", "approve_split", "change_split",
    "accept_reallocation", "reject_reallocation", "accept_flag", "reject_flag",
    "approve_photo", "approve_payout", "change_payout",
}


class InboundEvent(BaseModel):
    member_id: str
    group_id: str
    kind: Literal["text", "voice", "photo", "button"]
    text: str = ""
    original_text: str = ""
    lang: str = "kn"
    photo_url: str | None = None
    button_value: str | None = None
    ts: AwareDatetime


class Button(BaseModel):
    label: str
    value: str


class OutboundMessage(BaseModel):
    to_member_id: str
    text: str
    speak: bool = False
    buttons: list[Button] = []


def parse_button(value: str) -> tuple[str, str]:
    action, _, entity_id = value.partition(":")
    if action not in BUTTON_ACTIONS or not entity_id:
        raise ValueError(f"bad button value: {value!r}")
    return action, entity_id
```

**Differences from the spec:**

| Spec item | Implementation | Difference |
|---|---|---|
| `member_id: str` | `str`, required | none |
| `group_id: str` | `str`, required | none |
| `kind: text\|voice\|photo\|button` | `Literal["text","voice","photo","button"]` | none (other values are rejected) |
| `text: str` | `str = ""` | **has a default** (optional) |
| `original_text: str` | `str = ""` | **has a default**; Core never reads it |
| `lang: str` | `str = "kn"` | **defaults to Kannada**; Core never reads it |
| `photo_url: str \| None` | `str \| None = None` | none |
| `button_value: str \| None` | `str \| None = None` | none |
| `ts: ISO 8601 with offset` | `AwareDatetime` | **stricter**: a timestamp without an offset raises `ValidationError` |
| `to_member_id`, `text` | `str` | none |
| `speak: bool` | `bool = False` | has a default |
| `buttons: [{label, value}]` | `list[Button] = []` | none (Button is a pydantic model with label and value) |
| `handle_event(event) -> list[OutboundMessage]` | `handle_event(event, store=None)` in `core/orchestrator.py:24` | **extra optional `store` parameter** (used by tests). Calling `handle_event(event)` uses a process-wide default store. The function lives in `core/orchestrator.py`, not in `shared/contract.py`; the contract file has no stub. |

Additions not in the spec: `BUTTON_ACTIONS`, `parse_button()`.

**Button actions defined (11):** `approve_quote`, `change_quote`, `approve_split`, `change_split`, `accept_reallocation`, `reject_reallocation`, `accept_flag`, `reject_flag`, `approve_photo`, `approve_payout`, `change_payout`. The handoff's suggested `review_flag` is **not** used; it is replaced by `accept_flag`, `reject_flag` and `approve_photo`.

**ID prefixes:** `g_` group, `m_` member, `o_` order, `a_` assignment (format `a_<order_id>_<member_id>`), `p_` progress, `f_` quality flag, `r_` reallocation proposal. Ledger rows use an integer `seq` starting at 1. IDs are generated as `<prefix><count+1>` (see risk 8.2).

---

## 4. Database

**Status: written only. Neither file has been run against Supabase or any Postgres instance.** There is no `psql` on this machine and no Supabase project credentials. The schema has not been syntax-checked by a database. The only automated check is `tests/test_store.py::test_seed_sql_in_sync`, which confirms `db/seed.sql` equals `core.seed.to_sql()`. It does not validate the SQL itself.

### db/schema.sql
```sql
-- SakhiSutra Core schema (Supabase / Postgres). Source: docs/BACKEND_STRUCTURE.md §3.

create table groups (
  group_id text primary key,
  name text not null,
  leader_member_id text not null,
  lang text not null default 'kn',
  reference_photo_url text
);

create table members (
  member_id text primary key,
  group_id text not null references groups,
  telegram_user_id bigint unique,            -- written by Channel
  name text not null,
  lang text not null default 'kn',
  role text not null check (role in ('leader', 'member')),
  capacity_per_day int not null check (capacity_per_day > 0),
  skills text[] not null default '{}',
  rate_per_piece int                         -- NOT DECIDED (piece vs hour); null = order labour rate
);

create table orders (
  order_id text primary key,
  group_id text not null references groups,
  buyer text,                                -- NOT DECIDED whether stored
  product text not null,
  quantity int not null check (quantity > 0),
  created_at timestamptz not null,
  deadline date not null,
  material_per_piece int not null,
  labour_hours_per_piece numeric(4, 2) not null,
  hourly_wage int not null,
  overhead_per_piece int not null,
  margin_per_piece int not null,
  quoted_price_per_piece int not null,
  status text not null check (status in
    ('draft', 'quote_approved', 'split_approved', 'in_production', 'delivered', 'paid')),
  delivered_at date,                         -- on-time delivery record
  awaiting text check (awaiting in ('price', 'split', 'payout')),  -- leader reply expected after a Change tap
  payout_overrides jsonb                     -- {member_id: amount} set by leader via change_payout
);

create table assignments (
  assignment_id text primary key,
  order_id text not null references orders,
  member_id text not null references members,
  pieces int not null check (pieces >= 0),
  due_date date not null,
  overridden boolean not null default false,
  unique (order_id, member_id)
);

create table progress (
  progress_id text primary key,
  order_id text not null references orders,
  member_id text not null references members,
  pieces int not null check (pieces >= 0),
  ts timestamptz not null,
  source text not null check (source in ('text', 'voice', 'photo'))
);

create table quality_flags (
  flag_id text primary key,
  order_id text not null references orders,
  member_id text not null references members,
  photo_url text,
  reason text not null,
  pieces int not null default 0,
  status text not null check (status in ('open', 'accepted', 'rejected_by_group')),
  ts timestamptz not null
);

create table reallocations (
  realloc_id text primary key,
  order_id text not null references orders,
  from_member_id text not null references members,
  to_member_id text not null references members,
  pieces int not null check (pieces > 0),
  status text not null check (status in ('proposed', 'accepted', 'rejected'))
);

create table ledger (
  seq bigint primary key,
  ts timestamptz not null,
  group_id text not null,
  event_type text not null,
  entity_id text not null,
  member_id text,
  payload jsonb not null,
  prev_hash text not null,
  hash text not null unique
);

-- Append-only: block edits and deletes for everyone, including the service role.
create function ledger_append_only() returns trigger language plpgsql as $$
begin
  raise exception 'ledger is append-only';
end $$;
create trigger ledger_no_update_delete before update or delete on ledger
  for each row execute function ledger_append_only();
```

Notes:
- `orders.awaiting` and `orders.payout_overrides` were added during Phases 2 and 3 to hold conversation state. `MemoryStore` doesn't enforce any of these constraints.
- No Row Level Security policies are defined.

### db/seed.sql
```sql
-- Generated from core/seed.py; regenerate with: python -m core.seed > db/seed.sql
insert into groups (group_id, name, leader_member_id, lang) values ('g_sakhi_01', 'Sakhi Sutra SHG', 'm_savitha', 'kn');
insert into members (member_id, group_id, name, lang, role, capacity_per_day, skills) values
  ('m_savitha', 'g_sakhi_01', 'Savitha', 'kn', 'leader', 6, '{stitching}'),
  ('m_kavya', 'g_sakhi_01', 'Kavya', 'kn', 'member', 6, '{stitching}'),
  ('m_lakshmi', 'g_sakhi_01', 'Lakshmi', 'kn', 'member', 4, '{stitching}'),
  ('m_meena', 'g_sakhi_01', 'Meena', 'kn', 'member', 4, '{stitching}'),
  ('m_roopa', 'g_sakhi_01', 'Roopa', 'kn', 'member', 4, '{stitching}'),
  ('m_shanthi', 'g_sakhi_01', 'Shanthi', 'kn', 'member', 4, '{stitching}'),
  ('m_asha', 'g_sakhi_01', 'Asha', 'kn', 'member', 4, '{stitching}'),
  ('m_geetha', 'g_sakhi_01', 'Geetha', 'kn', 'member', 4, '{stitching}'),
  ('m_pushpa', 'g_sakhi_01', 'Pushpa', 'kn', 'member', 4, '{stitching}'),
  ('m_rekha', 'g_sakhi_01', 'Rekha', 'kn', 'member', 4, '{stitching}'),
  ('m_sunitha', 'g_sakhi_01', 'Sunitha', 'kn', 'member', 4, '{stitching}'),
  ('m_bhagya', 'g_sakhi_01', 'Bhagya', 'kn', 'member', 2, '{stitching}');
```

### Seeded members and demo assignments

The order is 500 pieces, created 3 Dec, deadline 23 Dec; members' due date is 15 Dec (`QC_BUFFER_DAYS` = 8), which gives 12 working days. Total capacity is 50/day, so the initial share = 10 × capacity. The "final" column is after the demo's reallocation of 11 pieces from Rekha to Kavya.

| member_id | name | role | capacity/day | initial split | final (after reallocation) |
|---|---|---|---|---|---|
| m_savitha | Savitha | leader | 6 | 60 | 60 |
| m_kavya | Kavya | member | 6 | 60 | 71 |
| m_lakshmi | Lakshmi | member | 4 | 40 | 40 |
| m_meena | Meena | member | 4 | 40 | 40 |
| m_roopa | Roopa | member | 4 | 40 | 40 |
| m_shanthi | Shanthi | member | 4 | 40 | 40 |
| m_asha | Asha | member | 4 | 40 | 40 |
| m_geetha | Geetha | member | 4 | 40 | 40 |
| m_pushpa | Pushpa | member | 4 | 40 | 40 |
| m_rekha | Rekha | member | 4 | 40 | 29 |
| m_sunitha | Sunitha | member | 4 | 40 | 40 |
| m_bhagya | Bhagya | member | 2 | 20 | 20 |
| **total** | | | **50** | **500** | **500** |

The sum of exactly 500 is confirmed both ways: the CLI output in section 7 shows the split, and `tests/test_demo_e2e.py` asserts `sum(assignments) == 500` after the run. That test passed in this session. Names and capacities are invented, not real people. The leader, Savitha, is also assigned pieces.

---

## 5. Agents

**Common facts:**
- **LLM provider:** Google Gemini through `google-genai==3.6.1`, model from `GEMINI_MODEL` (default `gemini-2.5-flash`). Only `core/llm.py` imports it, and the import happens inside the functions.
- **Keys:** `core/config.py:6` calls `load_dotenv()`, then `os.getenv("GEMINI_API_KEY", "")`. No key means `llm.complete()` and `llm.judge_photo()` return `None` immediately.
- **On failure:** both functions catch **every** `Exception` and return `None` (`core/llm.py:13`, `:40`). Callers then fall back (rules parser, or the manual-review flag). Errors are **not logged** anywhere, and no request timeout is set for the Gemini client (the photo download has a 20 s timeout).
- **Real calls:** none made in this session or any other.
- **Lyzr:** not imported, not called, and not in `requirements.txt`. `LYZR_API_KEY` is only listed in `.env.example`. Swapping it in should be moderate work. The agents are plain functions with dict/int inputs, so a Lyzr agent could wrap each one, or replace `intents.parse_intent`, without touching the maths. But today there is no adapter, and the "orchestrator" is a Python dispatch table, not a Lyzr workflow.
- **No money or quantity figure is produced by the LLM anywhere.** The LLM's only output that affects state is the parsed `quantity`, `deadline_days` and `pieces` from a member's message. That is extraction, not calculation, and it is validated as non-negative ints (`core/intents.py:_valid`). It is still a trust point: if Gemini misreads "500" as "50", Python prices 50 pieces. The leader sees the number in the quote before approving.

### 5.1 Orchestrator (`core/orchestrator.py`, `core/intents.py`)
- **Does:** `handle_event(event, store=None)`. It looks up the member (unknown → "not registered"), then routes on `kind`:
  - `button` → `parse_button` → leader check → finds the entity by ID prefix (`o_` orders, `r_` reallocations, `f_` flags) → handler.
  - `photo` → Check.
  - `text`/`voice` → if the leader has a pending "Change" reply, it goes there; otherwise `parse_intent` → `new_order`, `progress_update` or `account_query`, else a help message.
- **In:** `InboundEvent`. **Out:** `list[OutboundMessage]`. Side effects: store writes and ledger appends.
- **LLM:** `intents.parse_intent` (`core/intents.py`) calls `llm.complete` with a JSON-only prompt. The output is validated and falls back to `parse_rules` on any problem. No other LLM use.
- **Maths:** none of its own beyond date arithmetic in `_dates()` (`due = deadline − QC_BUFFER_DAYS`, `working_days = due − start`) and the sums in `_maybe_deliver`.
- **Also contains:** all handler and ledger logic for every agent. It is 518 lines, so agent "modules" hold the maths and the orchestrator holds the workflow. A reviewer may judge that the five-agent boundary is thinner than the deck implies.

### 5.2 Price (`core/agents/price.py`)
- **In:** quantity plus optional overrides. **Out:** a breakdown dict and `explain()` text (template).
- **Formulas:** `labour = round(labour_hours × hourly_wage)`; `fair = material + labour + overhead + margin`; `minimum = fair − margin`; `quote_total = fair × quantity`; `uplift = (fair − guess) × quantity`.
- **Values (config defaults, illustrative):** material 160; labour hours 1.5; hourly wage 60 (**PLACEHOLDER**, source NOT DECIDED); overhead 15 (**PLACEHOLDER**); margin 35 (**PLACEHOLDER**, margin % NOT DECIDED); guess 210.
- **"Minimum viable price"** (NOT DECIDED) = fair − margin = ₹265.
- **Not built:** supplier-quote comparison (optional in the spec). Costs cannot be set per order from the message; only the leader's "Change" price override exists. When the leader overrides, `quoted_price_per_piece` changes, but **payouts still use labour = hours × wage**, not the quote.
- **LLM:** none.

### 5.3 Split (`core/agents/split.py`)
- **In:** quantity, members, working_days, optional `fixed` overrides. **Out:** `{member_id: pieces}`.
- **Formula:** weight = capacity × working_days; share = ⌊left × w / Σw⌋; the remainder is given one piece at a time, highest capacity first, ties by member_id; overridden members are fixed and the rest re-split. `assert sum == quantity`.
- **NOT DECIDED → chosen:** the algorithm is proportional to capacity. **Skills, past output and availability are NOT used** (the spec lists them). Since working_days is the same for everyone, it cancels out.
- **Capacity warning:** short if capacity × days < quantity; "tight" if under 110% (the 1.1 is hard-coded, not in config).
- **LLM:** none.

### 5.4 Track (`core/agents/track.py`)
- **In:** reported, assigned, elapsed/working days, capacity, the "delayed" flag. **Out:** behind (bool), pieces to move, helper.
- **Formulas:** `expected = min(assigned, assigned × elapsed // working_days)`; behind if `reported < assigned` and (said delayed, or `reported < TRACK_BEHIND_RATIO × expected`); `move = max(1, assigned − reported − capacity × days_left)`; `spare = capacity × days_left − (assigned − reported)`; the helper is the member with the largest spare ≥ move.
- **NOT DECIDED → chosen:** `TRACK_BEHIND_RATIO = 0.7` (**PLACEHOLDER**).
- **Limits:** Track runs only when a member reports progress. There is **no scheduled check**, so someone who stops reporting is never flagged. At most one open proposal per member. Only one helper is proposed (no splitting across several members).
- **LLM:** none. "Delayed" detection is a keyword list in `parse_rules` (or Gemini).

### 5.5 Check (`core/agents/check.py`, `core/llm.py:judge_photo`)
- **In:** sample URL, the group's reference URL. **Out:** `(looks_ok, reason)`.
- **Behaviour:** no key, no reference URL, or any error → `(False, "Automatic check unavailable; leader please review.")` → an open flag with buttons `approve_photo` / `reject_flag`. With a Gemini verdict, a mismatch → open flag with `accept_flag` / `reject_flag`; a match → "Looks good", with no flag.
- **The seed has `reference_photo_url = None`**, so even with a key, vision is never called for the demo group.
- **Flag pieces** = the member's reported count at the moment of the photo (my assumption; NOT DECIDED). Pieces reported later aren't covered by that flag.
- **Not tested:** `judge_photo` (no test, no real call). The vision model is `GEMINI_MODEL` (the same model as for text).

### 5.6 Pay (`core/agents/pay.py`, handlers in the orchestrator)
- **Formulas:** `rate = round(labour_hours × hourly_wage)` (₹90); `accepted = max(min(assigned, reported) − pieces under rejected_by_group flags, 0)`; `share = accepted × rate`; leader overrides replace a member's share outright.
- **Flow:** `_maybe_deliver` runs when every assigned piece is reported and no flag is open. It sets status `delivered`, logs `units_accepted` per member plus `delivered` (with `on_time`), and proposes the payout. `approve_payout` (leader only) checks open flags, logs `payout_approved`, then one `payout_paid` per member, and sets status `paid`.
- **NOT DECIDED → chosen:** labour only. Margin (₹35 × 500 = ₹17,500) and overhead are **not distributed or recorded anywhere**. Approval = leader (`APPROVAL_RULE=leader`). `members.rate_per_piece` exists in the schema but is **unused**.
- **Note:** shares are recomputed at approval rather than read from the proposal row. That's equivalent today, because no progress or flags can change after delivery, but it isn't enforced by a check.
- **LLM:** none.

### 5.7 My account (`core/agents/account.py`, `_on_account` in the orchestrator)
- **Member:** reads `progress` rows where `member_id == event.member_id` and `payout_paid` ledger rows where `member_id == mid` and the entity is her assignment. It reports submitted, accepted, amount, rate and approval date for the **latest order only**. There is no all-time total.
- **Leader:** her own line, plus a "Group view" message with total pieces done and ₹ paid for that order.
- **LLM:** none.

---

## 6. Rules check

| Rule | Status | Where |
|---|---|---|
| All money and quantity maths in Python, never the LLM | **PASS**, with a caveat | Maths: `core/agents/price.py:14-20`, `split.py:15-23`, `track.py:5-22`, `pay.py:4-15`. The LLM is used only in `core/intents.py:parse_intent` (extraction of quantity, days and pieces, validated in `_valid`). Caveat: an extracted number is trusted once it validates (5.0). |
| No payout recorded without a group approval event | **PASS**, with group = leader | `payout_paid` is written only at `core/orchestrator.py:448-449`, inside `_approve_payout`, right after `payout_approved` (`:446`). The leader check is at `:177`, delivery at `:436-437`, open flags at `:440`. Tested in `tests/test_phase3.py::test_full_demo_arc` and `::test_payout_needs_delivery_and_leader`. A "group" approval in the sense of majority or all members is not built. |
| My account never returns another member's data | **PASS**, for the member path | `core/orchestrator.py:492-497` filters by `member_id == mid`. The leader gets aggregate totals (`:504-508`), which is by design. Tested by asserting Lakshmi's reply contains no other member name (`test_full_demo_arc`). **PARTIAL overall:** the dashboard API (`core/api.py`) returns all members' rows with **no auth**, so privacy depends on only the leader reaching the API. |
| Quality check only flags, never auto-rejects | **PASS** | Flags are created with `"status": "open"` (`core/orchestrator.py:361`). Only the `reject_flag` button, from the leader, sets `rejected_by_group` (`:370`, `:517`). Tested in `test_full_demo_arc` and `test_rejected_flag_reduces_pay`. |
| The leader can override allocation | **PASS** | `change_split` → `_override_split` (`core/orchestrator.py:148-160`); the override persists as `overridden=True` (`:136`). Tested in `tests/test_orchestrator.py::test_change_split_override`. Only before split approval; afterwards, only through Track reallocation. |
| Ledger append-only, hash-chained, and verify_chain detects edits | **PARTIAL** | Chain: `core/ledger.py:15-23` (`prev_hash` + SHA-256 over canonical JSON); `verify_chain` at `:26`. Edit, delete and edit-plus-rehash are detected (`tests/test_ledger.py`, 4 tests; tamper run in section 7). **Append-only is enforced only by the DB trigger in `db/schema.sql:96-101`, which has never been run.** In memory, the ledger is a plain Python list anyone can mutate. And if every hash from the edited row onward is recomputed, the chain verifies again: there is no external anchor. That is the normal limit of a hash chain. |
| Core imports nothing from Telegram or Bhashini | **PASS** | A grep of the `import`/`from` lines in `core/` and `shared/` finds none. The words appear only in the `core/cli.py:1` docstring and the `telegram_user_id` field name in `core/seed.py:9`. |
| No secrets committed; .env.example has names only | **PASS** | `.env.example` (pasted in section 7) has empty values. A regex scan of tracked files for Google, JWT and `sk-` key patterns found nothing. `.env` is in `.gitignore`, and no `.env` file exists. |

---

## 7. Proof by running things

All of these were run in this session, at commit `82cb9b1`, before this report file was created.

### git status
```
On branch core
Your branch is up to date with 'origin/core'.

nothing to commit, working tree clean
```
(After this report is written, `git status` will also list `CORE_STATUS_REPORT.md` as untracked.)

### git branch -a
```
* core
  main
  remotes/origin/HEAD -> origin/main
  remotes/origin/claude/festive-hopper-a55bsn
  remotes/origin/core
  remotes/origin/main
```
`remotes/origin/claude/festive-hopper-a55bsn` is not mine and I did not inspect it.

### git log --oneline -30
```
82cb9b1 Phase 4: demo order events, CLI replay, end-to-end test
57d2939 Phase 3: track, check, pay, my account, read-only dashboard API
13c4c23 Phase 2: price, split, intents, orchestrator with quote and split approval
ae2ecb2 Phase 1: contract, config, ledger, memory store, schema and seed
2cbb96e Add doc-first scaffold: canonical docs, agent rules, progress tracking
4e3550b Add project README: concept, architecture, research and roadmap
844bcbc Initial commit
```

### Install and Python version
The venv is created by `uv` and has **no `pip` module**, so `pip install -r requirements.txt` cannot run as written. The equivalent `uv pip install -r requirements.txt` was run instead:
```
Python 3.11.15
Checked 8 packages in 62ms
--- via pip:
/Users/omeshsengar/Desktop/SakhiSutra/.venv/bin/python: No module named pip
```
Note: `requirements.txt` pins `httpx==0.28.1`. `docs/TECH_STACK.md` originally said 0.29.0, which is incompatible with `supabase==2.34.1`. Both files were fixed in Phase 1.

### Test suite
```
$ pytest -q
....................................................                     [100%]
52 passed in 0.70s
exit=0
```
52 passed, 0 failed, 0 skipped. No test touches the network.

### CLI demo, end to end (157 lines, not trimmed)
```
$ python -m core.cli demo/demo_order.json

03 Dec 10:00  Savitha (voice): 500 cotton kurtas, delivery in 20 days
   → Savitha: Fair price ₹300 per piece: material ₹160 + labour 1.5 h × ₹60 = ₹90 + overheads ₹15 + group margin ₹35. Minimum (no margin) ₹265. Quote for 500 cotton kurtas: ₹1,50,000. A guess of ₹210 would lose ₹45,000. (Sample costs, illustrative.)
       [Approve: approve_quote:o_1] [Change: change_quote:o_1]

03 Dec 10:00  Savitha (button): [taps approve_quote:o_1]
   → Savitha: Proposed split of 500 cotton kurtas, due 15 Dec. Split by each member's daily capacity over 12 working days.
       Savitha: 60
       Kavya: 60
       Lakshmi: 40
       Meena: 40
       Roopa: 40
       Shanthi: 40
       Asha: 40
       Geetha: 40
       Pushpa: 40
       Rekha: 40
       Sunitha: 40
       Bhagya: 20
       [Approve: approve_split:o_1] [Change: change_split:o_1]

03 Dec 11:00  Savitha (button): [taps approve_split:o_1]
   → Savitha 🔊: Savitha, 60 cotton kurtas for you. Please deliver by the 15th.
   → Kavya 🔊: Kavya, 60 cotton kurtas for you. Please deliver by the 15th.
   → Lakshmi 🔊: Lakshmi, 40 cotton kurtas for you. Please deliver by the 15th.
   → Meena 🔊: Meena, 40 cotton kurtas for you. Please deliver by the 15th.
   → Roopa 🔊: Roopa, 40 cotton kurtas for you. Please deliver by the 15th.
   → Shanthi 🔊: Shanthi, 40 cotton kurtas for you. Please deliver by the 15th.
   → Asha 🔊: Asha, 40 cotton kurtas for you. Please deliver by the 15th.
   → Geetha 🔊: Geetha, 40 cotton kurtas for you. Please deliver by the 15th.
   → Pushpa 🔊: Pushpa, 40 cotton kurtas for you. Please deliver by the 15th.
   → Rekha 🔊: Rekha, 40 cotton kurtas for you. Please deliver by the 15th.
   → Sunitha 🔊: Sunitha, 40 cotton kurtas for you. Please deliver by the 15th.
   → Bhagya 🔊: Bhagya, 20 cotton kurtas for you. Please deliver by the 15th.
   → Savitha: Split approved. Tasks sent to 12 members.

09 Dec 18:00  Savitha (voice): I finished 36 kurtas
   → Savitha 🔊: Noted. You have done 36 of 60 cotton kurtas.

09 Dec 18:00  Kavya (voice): I finished 36 kurtas
   → Kavya 🔊: Noted. You have done 36 of 60 cotton kurtas.

09 Dec 18:00  Lakshmi (voice): I finished 24 kurtas
   → Lakshmi 🔊: Noted. You have done 24 of 40 cotton kurtas.

09 Dec 18:00  Meena (voice): I finished 24 kurtas
   → Meena 🔊: Noted. You have done 24 of 40 cotton kurtas.

09 Dec 18:00  Roopa (voice): I finished 24 kurtas
   → Roopa 🔊: Noted. You have done 24 of 40 cotton kurtas.

09 Dec 18:00  Shanthi (voice): I finished 24 kurtas
   → Shanthi 🔊: Noted. You have done 24 of 40 cotton kurtas.

09 Dec 18:00  Asha (voice): I finished 24 kurtas
   → Asha 🔊: Noted. You have done 24 of 40 cotton kurtas.

09 Dec 18:00  Geetha (voice): I finished 24 kurtas
   → Geetha 🔊: Noted. You have done 24 of 40 cotton kurtas.

09 Dec 18:00  Pushpa (voice): I finished 24 kurtas
   → Pushpa 🔊: Noted. You have done 24 of 40 cotton kurtas.

09 Dec 18:00  Sunitha (voice): I finished 24 kurtas
   → Sunitha 🔊: Noted. You have done 24 of 40 cotton kurtas.

09 Dec 18:00  Bhagya (voice): I finished 12 kurtas
   → Bhagya 🔊: Noted. You have done 12 of 20 cotton kurtas.

09 Dec 19:00  Rekha (voice): I finished 5 kurtas but I am delayed, my child is sick
   → Rekha 🔊: Noted. You have done 5 of 40 cotton kurtas.
   → Savitha: Rekha is behind: 5 done, she reported a delay. Move 11 cotton kurtas to Kavya (spare capacity 12)?
       [Accept: accept_reallocation:r_1] [Reject: reject_reallocation:r_1]

09 Dec 20:00  Savitha (button): [taps accept_reallocation:r_1]
   → Rekha 🔊: Rekha, 11 of your cotton kurtas moved to Kavya. Your task is now 29.
   → Kavya 🔊: Kavya, 11 more cotton kurtas for you, from Rekha. Your task is now 71.
   → Savitha: Done. Moved 11 cotton kurtas from Rekha to Kavya.

10 Dec 12:00  Meena (photo): [sends photo]
   → Meena 🔊: Photo received. The group will look at it.
   → Savitha: Check for Meena (24 cotton kurtas): Automatic check unavailable; leader please review. The group decides.
       [Approve: approve_photo:f_1] [Reject: reject_flag:f_1]

14 Dec 18:00  Savitha (voice): I finished 24 kurtas
   → Savitha 🔊: Noted. You have done 60 of 60 cotton kurtas.

14 Dec 18:00  Kavya (voice): I finished 35 kurtas
   → Kavya 🔊: Noted. You have done 71 of 71 cotton kurtas.

14 Dec 18:00  Lakshmi (voice): I finished 16 kurtas
   → Lakshmi 🔊: Noted. You have done 40 of 40 cotton kurtas.

14 Dec 18:00  Meena (voice): I finished 16 kurtas
   → Meena 🔊: Noted. You have done 40 of 40 cotton kurtas.

14 Dec 18:00  Roopa (voice): I finished 16 kurtas
   → Roopa 🔊: Noted. You have done 40 of 40 cotton kurtas.

14 Dec 18:00  Shanthi (voice): I finished 16 kurtas
   → Shanthi 🔊: Noted. You have done 40 of 40 cotton kurtas.

14 Dec 18:00  Asha (voice): I finished 16 kurtas
   → Asha 🔊: Noted. You have done 40 of 40 cotton kurtas.

14 Dec 18:00  Geetha (voice): I finished 16 kurtas
   → Geetha 🔊: Noted. You have done 40 of 40 cotton kurtas.

14 Dec 18:00  Pushpa (voice): I finished 16 kurtas
   → Pushpa 🔊: Noted. You have done 40 of 40 cotton kurtas.

14 Dec 18:00  Rekha (voice): I finished 24 kurtas
   → Rekha 🔊: Noted. You have done 29 of 29 cotton kurtas.

14 Dec 18:00  Sunitha (voice): I finished 16 kurtas
   → Sunitha 🔊: Noted. You have done 40 of 40 cotton kurtas.

14 Dec 18:00  Bhagya (voice): I finished 8 kurtas
   → Bhagya 🔊: Noted. You have done 20 of 20 cotton kurtas.

14 Dec 20:00  Savitha (button): [taps approve_photo:f_1]
   → Savitha: Meena's sample accepted.
   → Savitha: All 500 cotton kurtas delivered. Proposed payout: accepted pieces × ₹90 labour each. Total ₹45,000.
       Savitha: 60 × ₹90 = ₹5,400
       Kavya: 71 × ₹90 = ₹6,390
       Lakshmi: 40 × ₹90 = ₹3,600
       Meena: 40 × ₹90 = ₹3,600
       Roopa: 40 × ₹90 = ₹3,600
       Shanthi: 40 × ₹90 = ₹3,600
       Asha: 40 × ₹90 = ₹3,600
       Geetha: 40 × ₹90 = ₹3,600
       Pushpa: 40 × ₹90 = ₹3,600
       Rekha: 29 × ₹90 = ₹2,610
       Sunitha: 40 × ₹90 = ₹3,600
       Bhagya: 20 × ₹90 = ₹1,800
       [Approve: approve_payout:o_1] [Change: change_payout:o_1]

15 Dec 10:00  Savitha (button): [taps approve_payout:o_1]
   → Savitha 🔊: Savitha, your payment of ₹5,400 is approved (60 cotton kurtas × ₹90).
   → Kavya 🔊: Kavya, your payment of ₹6,390 is approved (71 cotton kurtas × ₹90).
   → Lakshmi 🔊: Lakshmi, your payment of ₹3,600 is approved (40 cotton kurtas × ₹90).
   → Meena 🔊: Meena, your payment of ₹3,600 is approved (40 cotton kurtas × ₹90).
   → Roopa 🔊: Roopa, your payment of ₹3,600 is approved (40 cotton kurtas × ₹90).
   → Shanthi 🔊: Shanthi, your payment of ₹3,600 is approved (40 cotton kurtas × ₹90).
   → Asha 🔊: Asha, your payment of ₹3,600 is approved (40 cotton kurtas × ₹90).
   → Geetha 🔊: Geetha, your payment of ₹3,600 is approved (40 cotton kurtas × ₹90).
   → Pushpa 🔊: Pushpa, your payment of ₹3,600 is approved (40 cotton kurtas × ₹90).
   → Rekha 🔊: Rekha, your payment of ₹2,610 is approved (29 cotton kurtas × ₹90).
   → Sunitha 🔊: Sunitha, your payment of ₹3,600 is approved (40 cotton kurtas × ₹90).
   → Bhagya 🔊: Bhagya, your payment of ₹1,800 is approved (20 cotton kurtas × ₹90).
   → Savitha: Payout approved: ₹45,000 to 12 members.

16 Dec 09:00  Lakshmi (voice): How much did I earn?
   → Lakshmi 🔊: Lakshmi, you submitted 40 cotton kurtas, 40 accepted. You earned ₹3,600 (40 × ₹90 labour), approved on 15 Dec.

Ledger: 70 rows, chain verified ✓
exit=0
```

### Ledger tamper test
Script: replay the demo, then edit Lakshmi's `payout_paid` amount from 3600 to 36000.
```
before: (True, None) rows: 70
editing seq 61 payload {'amount': 3600, 'accepted': 40, 'rate': 90}
after edit: (False, 61)
```

### Figure confirmation
```
$ python -c "from core.agents.price import breakdown; print(breakdown(500))"   # selected keys
{'material': 160, 'labour': 90, 'overhead': 15, 'margin': 35, 'fair': 300, 'minimum': 265, 'quote_total': 150000, 'guess': 210, 'uplift': 45000}
```
- ₹300 per piece = 160 + 90 + 15 + 35: **confirmed** (shown in the CLI output, the first reply).
- ₹45,000 extra on 500 pieces vs ₹210: **confirmed** (`uplift: 45000`, and "would lose ₹45,000" in the CLI).
- ₹3,600 for Lakshmi (40 × ₹90): **confirmed** (the CLI payout list, her approval message and her account reply).
- The CLI says "per piece", not "per kurta". That was a deliberate change to avoid bad plurals, also made in `docs/APP_FLOW.md`.

### .env.example
```
# Key names only. Copy to .env and fill in; never commit .env.
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash
SUPABASE_URL=
SUPABASE_SERVICE_KEY=
STORE=memory
LYZR_API_KEY=
TELEGRAM_BOT_TOKEN=
BHASHINI_API_KEY=
```

---

## 8. Known issues and risks

### 8.1 Bugs and unhandled edge cases
- **Narrow intent rules (offline).** Verified in this session with `parse_rules`:
  - "We got an order for 500 kurtas within 20 days" → `unknown`
  - "500 kurtas in 3 weeks" → `unknown` (weeks not supported)
  - "I completed ten kurtas" → `unknown` (number words not supported)
  - "how much money did I get" and "My payment?" → `unknown`
  - "I made 10 but my machine broke" → progress, but `delayed=False` (a missed delay)

  With Gemini enabled these may work; that is untested.
- **The pending "Change" reply captures all leader text** (`core/orchestrator.py:69` `_awaiting`, used at `:34`). After the leader taps Change, any text she sends (even "how much did I earn") is treated as the reply. There is no cancel and no timeout. With two orders awaiting, the first one found wins.
- **Leader price override doesn't affect pay.** Payouts always use hours × wage (5.2).
- **Track is reactive only:** a silent member is never flagged (5.4).
- **Flag pieces are a snapshot** at photo time (5.5).
- **The account reply covers only the latest order** (5.7).
- **Margin and overhead money is not tracked or distributed** (5.6).
- **A progress message without a number** (just "I am delayed") records nothing and still runs Track. That works, but reported stays unchanged.
- **The capacity "tight" threshold, 1.1, is hard-coded** (`core/agents/split.py:31`).
- **The API's `behind` uses the real wall clock** (`core/api.py`). Before the order starts, it is always false.
- **Explanations are templates, not LLM-written** (a deviation from the handoff §4.0).

### 8.2 Will break or misbehave when Channel calls `handle_event()`
- **State sharing:** `handle_event(event)` uses a process-global `MemoryStore` (`core/orchestrator.py:15`). If the bot and `core/api.py` run as separate processes (e.g. `uvicorn` and a bot script), **the dashboard sees none of the bot's data**. Restarting the bot loses everything. This is fixed only by `SupabaseStore`.
- **Member identity:** the seed has `telegram_user_id = None` for everyone, and Core has no function to register or map Telegram IDs. Channel must send the exact seed IDs (`m_lakshmi` etc.) and `group_id = "g_sakhi_01"`, or every event gets "not registered".
- **Timestamps:** `ts` must include a UTC offset. A naive datetime raises a pydantic `ValidationError` when the event is built.
- **Concurrency:** IDs and ledger `seq` are `count + 1` (`orchestrator.py:90, 267, 305, 357`; `ledger.py:18`). The store is a non-thread-safe global. Simultaneous events (for example, an async bot handling two members at once in threads) could produce duplicate IDs or a broken chain. Single-threaded sequential calls are safe.
- **Exceptions are not caught** in `handle_event`. Any unexpected error, or `APPROVAL_RULE` set to anything except `leader`, propagates to Channel.
- **Latency:** with a key set, every text or voice message makes one Gemini call with no explicit timeout, before any reply.
- **Photos:** Check needs `groups.reference_photo_url`, which nothing sets. Even with a key, every photo goes to manual review.
- **Contract not agreed:** Nithin hasn't reviewed `shared/contract.py`, the button list or the API paths. Field defaults (`lang="kn"`, `text=""`) may hide missing data from Channel.

### 8.3 Needs real credentials or services to test
- Gemini text intent parsing (`GEMINI_API_KEY`): never called.
- Gemini vision (`judge_photo`): never called, no test, and it also needs a reference photo URL.
- Supabase: the schema, seed, the append-only trigger and `SupabaseStore` (not written).
- An end-to-end run with Nithin's Telegram and Bhashini.
- Lyzr: not integrated.

### 8.4 TODO / FIXME markers
A grep for `TODO|FIXME|XXX` in `core/`, `shared/`, `tests/`, `db/` and `demo/` finds **none**. The explicit stubs are:
- `core/store.py:46`: `raise NotImplementedError("SupabaseStore lands in IMPLEMENTATION_PLAN step 3.6")`
- `core/orchestrator.py:439`: `raise NotImplementedError("only APPROVAL_RULE=leader is built")  # majority: NOT DECIDED`

---

## 9. Phase log

The phases follow `docs/IMPLEMENTATION_PLAN.md`. Phase 0 (kickoff with Nithin) has **not happened**. Everything marked "shared" was drafted by Person A alone.

| Phase | Planned | Delivered | Skipped or deferred |
|---|---|---|---|
| Setup (doc-first) | Interrogation, 6 docs, agent rules, progress files | 4 questions answered (Gemini, plain router, leader approval, repo location); 6 docs plus CLAUDE.md/AGENTS.md/lessons.md/progress.txt (`2cbb96e`) | — |
| 1 Foundation | 1.1 env/requirements; 1.2 contract; 1.3 config; 1.4 ledger; 1.5 MemoryStore; 1.6 schema and seed | All six (`ae2ecb2`), 11 tests | The schema has not been run on Postgres |
| 2 Week-1 agents | 2.1 money; 2.2 Price; 2.3 intents and LLM; 2.4 orchestrator and quote handlers; 2.5 Split; 2.6 split handlers | All six (`13c4c23`), 41 tests | Gemini only mocked; LLM-written explanations not built; Checkpoint 1 (with Nithin's bot) not done |
| 3 Week-2 agents | 3.1 Track; 3.2 Check; 3.3 Pay; 3.4 My account; 3.5 API; 3.6 SupabaseStore | 3.1–3.5 (`57d2939`), 51 tests | **3.6 SupabaseStore not started** (no credentials); vision untested |
| 4 Demo | 4.1 demo JSON; 4.2 CLI; 4.3 e2e test | All three (`82cb9b1`), 52 tests; README status line | Checkpoint 2 (with Channel) not done |
| 5 Polish | README, backup video, submission | README status line only | Video and submission not done |

The field visit is planned, not done. No real-user results exist.
