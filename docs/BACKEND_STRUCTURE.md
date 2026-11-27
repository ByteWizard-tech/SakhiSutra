# BACKEND_STRUCTURE — Core data, maths, ledger, API

Flows are in `APP_FLOW.md`, versions in `TECH_STACK.md`.

## 1. Contract (`shared/contract.py`, pydantic v2) — change only with Nithin

```python
class InboundEvent(BaseModel):
    member_id: str              # m_…
    group_id: str               # g_…
    kind: Literal["text", "voice", "photo", "button"]
    text: str = ""              # English
    original_text: str = ""
    lang: str = "kn"
    photo_url: str | None = None
    button_value: str | None = None   # "<action>:<entity_id>"
    ts: datetime                # tz-aware, e.g. 2026-12-03T10:12:00+05:30

class Button(BaseModel):
    label: str
    value: str

class OutboundMessage(BaseModel):
    to_member_id: str
    text: str                   # English
    speak: bool = False
    buttons: list[Button] = []

def handle_event(event: InboundEvent) -> list[OutboundMessage]: ...
```

**ID prefixes:** `g_` group · `m_` member · `o_` order · `a_` assignment · `p_` progress · `f_` quality flag · `r_` reallocation proposal · ledger rows use an integer `seq`.

**Button actions:** listed in `APP_FLOW.md` §3.

## 2. Code layout (Core)

```
core/
  orchestrator.py   handle_event(): dispatch only, no maths
  intents.py        parse_intent(): Gemini or rules → {"intent", "fields"}
  llm.py            Gemini wrapper: complete(prompt)->str, judge_photo(sample, reference)->(ok, reason). Returns None when offline.
  config.py         all numbers in TECH_STACK.md §Config
  store.py          Store protocol + MemoryStore + SupabaseStore
  ledger.py         append(), verify_chain()
  money.py          fmt_inr()
  agents/price.py split.py track.py check.py pay.py account.py
  api.py            FastAPI read-only
  cli.py            replay demo json
```

Agents receive a `Store` and plain values and return `list[OutboundMessage]`. Only `store.py` imports `supabase`, only `llm.py` imports `google.genai`, and no module imports Telegram or Bhashini code.

## 3. Database (`db/schema.sql`, Postgres / Supabase)

```sql
create table groups (
  group_id text primary key, name text not null,
  leader_member_id text not null, lang text not null default 'kn',
  reference_photo_url text);                         -- agreed reference piece

create table members (
  member_id text primary key, group_id text not null references groups,
  telegram_user_id bigint unique,                    -- written by Channel
  name text not null, lang text not null default 'kn',
  role text not null check (role in ('leader','member')),
  capacity_per_day int not null check (capacity_per_day > 0),
  skills text[] not null default '{}',
  rate_per_piece int);                               -- NOT DECIDED (piece vs hour); null = use order labour rate

create table orders (
  order_id text primary key, group_id text not null references groups,
  buyer text,                                        -- optional, NOT DECIDED
  product text not null, quantity int not null check (quantity > 0),
  created_at timestamptz not null, deadline date not null,
  material_per_piece int not null, labour_hours_per_piece numeric(4,2) not null,
  hourly_wage int not null, overhead_per_piece int not null, margin_per_piece int not null,
  quoted_price_per_piece int not null,
  status text not null check (status in
    ('draft','quote_approved','split_approved','in_production','delivered','paid')),
  delivered_at date,                                 -- on-time record hook
  awaiting text,                                     -- 'price' / 'split' / 'payout' after a Change tap
  payout_overrides jsonb);                           -- {member_id: amount} set by leader

create table assignments (
  assignment_id text primary key, order_id text not null references orders,
  member_id text not null references members,
  pieces int not null check (pieces >= 0), due_date date not null,
  overridden boolean not null default false, unique (order_id, member_id));

create table progress (
  progress_id text primary key, order_id text not null references orders,
  member_id text not null references members, pieces int not null check (pieces >= 0),
  ts timestamptz not null, source text not null check (source in ('text','voice','photo')));

create table quality_flags (
  flag_id text primary key, order_id text not null references orders,
  member_id text not null references members, photo_url text, reason text not null,
  pieces int not null default 0,                     -- pieces under this flag
  status text not null check (status in ('open','accepted','rejected_by_group')),
  ts timestamptz not null);

create table reallocations (
  realloc_id text primary key, order_id text not null references orders,
  from_member_id text not null, to_member_id text not null, pieces int not null,
  status text not null check (status in ('proposed','accepted','rejected')));

create table ledger (
  seq bigint primary key, ts timestamptz not null, group_id text not null,
  event_type text not null, entity_id text not null, member_id text,
  payload jsonb not null, prev_hash text not null, hash text not null unique);
-- append-only: a trigger raises on any update or delete (see db/schema.sql)
```

## 4. Maths (plain Python, integer ₹)

**Price** — `labour = round(labour_hours × hourly_wage)`; `fair = material + labour + overhead + margin`; `minimum = fair − margin`; `quote_total = fair × quantity`; `uplift = (fair − guess) × quantity`. Demo: 160 + 90 + 15 + 35 = **300**; minimum 265; total ₹1,50,000; uplift **₹45,000**.

**Split** — `working_days = (deadline − QC_BUFFER_DAYS) − start` (demo: 3 Dec → 15 Dec = 12). Weight = `capacity_per_day × working_days`. Each share = floor(quantity × w / Σw). The remainder goes one piece at a time to the highest capacity, with ties broken by member_id. Assert sum == quantity. A leader override fixes one member; the rest are re-split over the remaining members.

**Track** — `expected(t) = assigned × elapsed_days / working_days`. Behind if `reported < TRACK_BEHIND_RATIO × expected` or the member said "delayed". `spare(m) = capacity × days_left − (assigned − reported)`. Propose moving `assigned − reported − capacity_behind × days_left` pieces (min 1) to the member with the largest spare.

**Pay** — `accepted = min(assigned, reported) − Σ pieces of rejected_by_group flags`. `share = accepted × labour_per_piece` (demo ₹90). `distributed = Σ shares`; assert equal. Margin and overhead are not distributed (NOT DECIDED). Demo Lakshmi: 40 × 90 = **₹3,600**. Group total ₹45,000.

## 5. Ledger

- `hash = sha256(canonical_json({seq, ts, group_id, event_type, entity_id, member_id, payload}) + prev_hash).hexdigest()`
- Genesis `prev_hash = "0" * 64`. `seq` starts at 1, no gaps.
- `verify_chain(rows) -> (ok: bool, first_bad_seq: int | None)` recomputes every hash and link.
- Event types: `quote_proposed, quote_approved, split_proposed, split_approved, assigned, units_produced, flag_raised, flag_resolved, reallocated, units_accepted, delivered, payout_proposed, payout_approved, payout_paid`.
- `payout_paid` is only written inside the `approve_payout` handler, immediately after `payout_approved`.
- It is tamper-evident, not a blockchain.

## 6. Read-only dashboard API (`core/api.py`) — paths PROPOSED, agree with Nithin

| Method + path | Returns |
|---|---|
| `GET /api/groups/{group_id}/orders` | orders with status, quote and deadline |
| `GET /api/orders/{order_id}/progress` | per member: assigned, reported, accepted, due_date, behind |
| `GET /api/orders/{order_id}/flags` | quality flags |
| `GET /api/groups/{group_id}/ledger` | `{rows: [...], chain_verified: bool, first_bad_seq}` |

GET only, so there are no writes. It is meant for the leader dashboard (the leader view; auth is NOT DECIDED, so the demo has none).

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
