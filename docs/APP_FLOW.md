# APP_FLOW — Core event flows

Core has no pages. Its "routes" are **intents** and **button actions**. Every flow starts with one `InboundEvent` and ends with zero or more `OutboundMessage`s plus ledger rows. See `BACKEND_STRUCTURE.md` for data and `PRD.md` for scope.

## 1. Dispatch (orchestrator)

```
InboundEvent
 ├─ kind == "button" → parse button_value "<action>:<entity_id>" → action handler (no LLM)
 ├─ kind == "photo"  → Check agent
 └─ kind in (text, voice) → parse_intent(text) → {intent, fields}
       ├─ new_order       → Price agent
       ├─ progress_update → Track agent
       ├─ account_query   → My account
       └─ unknown         → reply "Sorry, I did not understand. You can say: new order, progress, or how much I earned."
```

- `parse_intent` uses Gemini when `GEMINI_API_KEY` is set. Otherwise it uses rules (regex on numbers and keywords). Both return the same dict shape.
- Unknown `member_id` → reply "You are not registered in this group. Please ask your leader." and write no ledger row.
- A non-leader tapping a leader-only button → reply "Only the leader can do this." and change no state.
- Every handler is idempotent on `(button_value)`: a second tap on an already-approved item replies "Already approved."

## 2. Intent inventory

| Intent | Who | Example text | Extracted fields |
|---|---|---|---|
| `new_order` | leader | "500 cotton kurtas, delivery in 20 days" | product, quantity, deadline_days |
| `progress_update` | member | "I finished 10 kurtas today" / "I am delayed" | pieces (int, optional), delayed (bool) |
| `account_query` | anyone | "How much have I earned?" / "How many pieces have I submitted?" | — |

## 3. Button action inventory (`<action>:<entity_id>`)

| Action | Entity | Who may tap | Effect |
|---|---|---|---|
| `approve_quote` | o_ | leader | order status → quoted_approved; ledger `quote_approved`; triggers Split |
| `change_quote` | o_ | leader | reply asking for the new price per piece (next text sets it) |
| `approve_split` | o_ | leader | assignments locked; ledger `split_approved`; each member gets her task |
| `change_split` | o_ | leader | reply asking "<name> <pieces>"; override sets `overridden=true` and rebalances the rest |
| `accept_reallocation` | r_ | leader | move pieces between assignments; ledger `reallocated`; notify both members |
| `reject_reallocation` | r_ | leader | proposal closed, no change |
| `accept_flag` | f_ | leader | flag status → accepted (piece OK) |
| `reject_flag` | f_ | leader | flag status → rejected_by_group; those pieces are not counted as accepted |
| `approve_photo` | f_ | leader | manual fallback when vision is off; same effect as accept_flag |
| `approve_payout` | o_ | leader (`APPROVAL_RULE`) | ledger `payout_paid` per member; notify each member of her own amount |
| `change_payout` | o_ | leader | reply asking which member and amount; recompute and re-propose |

## 4. Order lifecycle (the demo arc)

1. **Quote.** Leader: "500 cotton kurtas, delivery in 20 days" → Price agent creates `o_…` (status `draft`) and replies to the leader:
   "Fair price ₹300 per piece: material ₹160 + labour 1.5 h × ₹60 = ₹90 + overheads ₹15 + group margin ₹35. Minimum (no margin) ₹265. Quote for 500: ₹1,50,000. A guess of ₹210 would lose ₹45,000." Buttons: Approve / Change. Ledger: `quote_proposed`.
2. **Approve quote** → ledger `quote_approved` → Split agent proposes the allocation to the leader (one line per member plus the reason "split by daily capacity over 12 working days"). Buttons: Approve / Change. Ledger: `split_proposed`.
3. **Approve split** → each member gets `speak=true`: "Lakshmi, 40 kurtas for you. Please deliver by the 15th." Ledger: `split_approved`, plus one `assigned` row per member.
4. **Progress.** Members report pieces → `progress` row plus ledger `units_produced`. Track compares the cumulative count with the expected count. If a member is behind (see thresholds) or says "delayed", Track finds members with spare capacity and sends the leader: "Rekha is behind: 5 of 20 expected. Move 15 kurtas to Kavya (spare 24)?" Buttons: Accept / Reject.
5. **Quality.** A member sends a photo → Check compares it with the reference. If it matches, the reply is "Looks good, matches the reference." If it differs, a `quality_flags` row is created, and the leader gets the reason with Accept / Reject buttons. A flag is never an automatic rejection.
6. **Delivery.** Automatic once every assigned piece is reported **and** no quality flag is open (resolving the last flag can trigger it). Accepted = min(assigned, reported) − pieces under `rejected_by_group` flags. Ledger `units_accepted`, `delivered` with the date (keeps the on-time record).
7. **Pay.** Pay agent: share = accepted pieces × ₹90. The leader gets the list plus the total and the reason. Buttons: Approve / Change. Ledger `payout_proposed`. **Only `approve_payout` writes `payout_paid`.** Each member then hears only her own amount.
8. **My account.** Lakshmi: "How much did I earn?" → "You submitted 40 kurtas, 40 accepted. You earned ₹3,600 (40 × ₹90 labour), approved on 22 Dec." Only her rows are queried.

## 5. Error and edge behaviour

| Case | Behaviour |
|---|---|
| Quantity or deadline missing from the order text | Ask "How many pieces, and in how many days?" with no order created |
| Total capacity cannot meet the deadline | Split still allocates, but the reason warns: "Group capacity is 540 in 12 days; tight." If capacity < quantity: "Not enough capacity: short by N pieces. Consider a longer deadline." |
| Progress report exceeds assigned pieces | Clamp to assigned, then reply with the clamped number |
| Gemini error or timeout | Fall back to the rules parser and templates; never fail the event |
| Vision error, offline, or no reference photo | Create a flag with reason "Automatic check unavailable; leader please review" and an `approve_photo` button |
| Payout approval with open flags | Reply "Resolve N open quality flags first." |
| `verify_chain()` false | API reports `chain_verified=false` plus the first bad seq |
