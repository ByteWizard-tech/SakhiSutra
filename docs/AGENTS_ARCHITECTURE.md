# Agents architecture

SakhiSutra Core is **one orchestrator plus five agents** (Price, Split, Track, Check, Pay), plus the
"My account" (Mera Hisaab) query. This matches the README.

The **orchestrator** (`core/orchestrator.py`) does three things only: it understands the message (intent
from Gemini or the offline rules, or the button value), routes it to one agent, and wraps errors. It holds
no pricing, split or payout maths. Each agent module holds both its maths (pure functions) and its
workflow, exposed as `handle(ctx, action, target=None, fields=None) -> list[OutboundMessage]`.
`ctx` (`core/agents/common.py:Ctx`) carries the store, the event and the sender's member row.

## Agents

| Agent | Module | Does | Inputs | Outputs and side effects |
|---|---|---|---|---|
| Price | `core/agents/price.py` | Fair-price breakdown, quote, leader price change | `new_order` fields (quantity, deadline_days, product); quote buttons; leader reply | Quote message with Approve/Change; `orders` row; ledger `quote_proposed`/`quote_approved`. Hands off to Split on approval. |
| Split | `core/agents/split.py` | Allocates pieces by capacity × working days; leader override | Approved order; split buttons; leader reply "Name N" | Proposal to the leader; `assignments`; each member's task (spoken); ledger `split_*`, `assigned` |
| Track | `core/agents/track.py` | Records progress, detects members behind, proposes reallocation | `progress_update` fields (pieces, delayed); reallocation buttons | Member confirmation; leader proposal; `progress`, `reallocations`; ledger `units_produced`, `reallocated`. Hands off to Pay when all pieces are in. |
| Check | `core/agents/check.py` | Compares a photo with the reference piece; **flags, never rejects** | Photo event; flag buttons | `quality_flags` (status `open`); leader review message; ledger `flag_*`. Hands off to Pay when the last flag is resolved. |
| Pay | `core/agents/pay.py` | Delivery, payout proposal, approval gate, payout change | Delivered order; payout buttons; leader reply "Name amount" | Proposal; on approval only, ledger `payout_approved` + `payout_paid` rows |
| My account | `core/agents/account.py` | A member's own record; the group view for the leader | `account_query` | Spoken reply built only from the sender's rows |

## Routing table

| Trigger | Agent | Action |
|---|---|---|
| intent `new_order` | Price | `new_order` |
| intent `progress_update` | Track | `progress_update` |
| intent `account_query` | My account | `account_query` |
| `kind == "photo"` | Check | `photo` |
| `approve_quote`, `change_quote` | Price | same name |
| `approve_split`, `change_split` | Split | same name |
| `accept_reallocation`, `reject_reallocation` | Track | same name |
| `accept_flag`, `approve_photo`, `reject_flag` | Check | same name |
| `approve_payout`, `change_payout` | Pay | same name |
| leader text while `orders.awaiting` = price / split / payout | Price / Split / Pay | `reply` |

The source of truth for the table is `INTENT_AGENTS`, `BUTTON_AGENTS` and `REPLY_AGENTS` in `core/orchestrator.py`.
`tests/test_routing.py` checks that every button action in `shared/contract.py` routes to an agent.

## Orchestrator implementations and where Lyzr plugs in

`core/orchestrator.py` defines an `Orchestrator` protocol (`handle(event, store)`) and two implementations,
selected by `ORCHESTRATOR=local|lyzr` (default `local`):

- **`LocalOrchestrator`**: the routing above. `understand(text)` calls `core/intents.parse_intent` (Gemini or rules).
- **`LyzrOrchestrator`**: subclasses `LocalOrchestrator` and overrides **only `understand(text)`**. That is the single
  Lyzr plug-in point: a Lyzr agent would receive the English text and must return `{"intent", "fields"}` in the
  same shape as `parse_intent`. Routing, button handling and every money or quantity calculation stay in the Python
  agents, whichever orchestrator is chosen. `core/lyzr.py` calls the Lyzr Agent API (`x-api-key`,
  `LYZR_AGENT_ID`) with the same JSON prompt and the same normalization as Gemini. Construction raises
  `RuntimeError` without `LYZR_API_KEY` and `LYZR_AGENT_ID`. Any Lyzr error, timeout or unusable reply is logged
  and the local parser (Gemini, then rules) answers. Tested with a mocked client only; no live call yet.
