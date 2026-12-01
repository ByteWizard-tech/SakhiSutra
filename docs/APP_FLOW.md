# APP_FLOW — Core event flows

Core has no pages. Its "routes" are **intents** and **button actions**. Every flow starts with one `InboundEvent` and ends with zero or more `OutboundMessage`s plus ledger rows. See `BACKEND_STRUCTURE.md` for data and `PRD.md` for scope.

## 1. Dispatch (orchestrator)

```
InboundEvent
 ├─ kind == "button" → parse button_value "<action>:<entity_id>" → action handler (no LLM)
 ├─ kind == "photo"  → Check agent (leader + caption "reference" → sets the group's reference piece)
 ├─ leader text while an order awaits a Change reply → see "Pending replies" below
 └─ kind in (text, voice) → understand(text) → {intent, fields}   (LocalOrchestrator: Gemini or rules)
       ├─ new_order       → Price agent
       ├─ progress_update → Track agent
       ├─ account_query   → My account
       └─ unknown         → reply "Sorry, I did not understand. You can say: new order, progress, or how much I earned."
```

- `parse_intent` uses Gemini when `GEMINI_API_KEY` is set. Otherwise it uses rules (regex on numbers and keywords). Both return the same dict shape.
- Unknown `member_id` → reply "You are not registered in this group. Please ask your leader." and write no ledger row.
- A non-leader tapping a leader-only button → reply "Only the leader can do this." and change no state. Members may tap `approve_payout` and `query_payout`.
- Any exception inside an agent → the member gets "Sorry, something went wrong. The leader has been told.", the leader gets a short error notice, the error is logged, and (on SQLite) the event's writes are rolled back. `handle_event` never raises.
- One event at a time per process (lock); IDs come from store counters.

**Pending replies (after a Change tap).** The leader's next text is the reply, except:
cancel words (`cancel`, `ರದ್ದು`, `रद्द`, in `text` or `original_text`) clear it; a message the offline rules
clearly read as another intent (new order, progress, account) is handled as that intent and the change stays
pending; after 30 minutes (`PENDING_REPLY_TIMEOUT_MIN`) it expires; with two orders waiting, Core asks
"Which order?" and expects the reply to start with the order id (`o_2 280`).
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
| `approve_payout` | o_ | any member (majority) / leader (leader rule) | ledger `payout_vote`; when the leader **and** more than half of members have voted since the latest proposal → `payout_approved`, `payout_paid` per member, `group_fund`, `overhead_reserved`; each member hears her own amount. A leader vote also resumes a paused payout. |
| `query_payout` | o_ | any member | pauses the payout; ledger `payout_query`; leader gets Approve (resume) / Change |
| `change_payout` | o_ | leader | reply asking "<name> <amount>"; re-proposes, which resets the votes |
| `confirm_voice` | vp_ | the member who spoke | Yes to "You said …, right?": the parked intent runs exactly as the original voice event (its ts); only now is anything stored or ledgered |
| `reject_voice` | vp_ | the member who spoke | No: nothing stored; reply "Please say or type the number again." |

## 4. Order lifecycle (the demo arc)

1. **Quote.** Leader: "500 cotton kurtas, delivery in 20 days" → Price agent creates `o_…` (status `draft`) and replies to the leader:
   "Fair price ₹300 per piece: material ₹160 + labour 1.5 h × ₹60 = ₹90 + overheads ₹15 + group margin ₹35. Minimum (no margin) ₹265. Quote for 500: ₹1,50,000. A guess of ₹210 would lose ₹45,000." Buttons: Approve / Change. Ledger: `quote_proposed`.
2. **Approve quote** → ledger `quote_approved` → Split agent proposes the allocation to the leader (one line per member plus the reason "split by daily capacity over 12 working days"). Buttons: Approve / Change. Ledger: `split_proposed`.
3. **Approve split** → each member gets `speak=true`: "Lakshmi, 40 kurtas for you. Please deliver by the 15th." Ledger: `split_approved`, plus one `assigned` row per member.
4. **Progress.** Members report pieces → `progress` row plus ledger `units_produced`. Track compares the cumulative count with the expected count. If a member is behind (see thresholds) or says "delayed", Track finds members with spare capacity and sends the leader: "Rekha is behind: 5 of 20 expected. Move 15 kurtas to Kavya (spare 24)?" Buttons: Accept / Reject.
5. **Quality.** A member sends a photo → Check compares it with the reference. If it matches, the reply is "Looks good, matches the reference." If it differs, a `quality_flags` row is created, and the leader gets the reason with Accept / Reject buttons. A flag is never an automatic rejection.
6. **Delivery.** Automatic once every assigned piece is reported **and** no quality flag is open (resolving the last flag can trigger it). Accepted = min(assigned, reported) − pieces under `rejected_by_group` flags. Ledger `units_accepted`, `delivered` with the date (keeps the on-time record).
7. **Pay.** Pay agent: share = accepted pieces × labour per piece (₹90). The leader gets the full list, the total and the rule (the leader plus 7 member approvals, more than half of the 12), with Approve / Change. Each other member gets **only her own line** ("Lakshmi, your share is ₹3,600 (40 × ₹90). Do you approve the group payout?") with Approve / Query. Ledger `payout_proposed`, then one `payout_vote` per approval. In the demo 7 members approve, then the leader: `payout_approved`, 12 × `payout_paid`, `group_fund` ₹17,500, `overhead_reserved` ₹7,500.
8. **My account.** Lakshmi: "How much did I earn?" → "Lakshmi, you submitted 40 cotton kurtas, 40 accepted. You earned ₹3,600 (40 × ₹90 labour), approved on 15 Dec. All orders so far: ₹3,600 from 1 order." Only her rows are read. The leader also gets the group view (pieces done, paid, group fund, overhead reserved).
9. **Daily check.** `run_daily_check(group_id, as_of)` (or `python -m core.daily_check`) runs Track for every assigned member, so a member who never reports is still flagged to the leader.

## 5. Error and edge behaviour

| Case | Behaviour |
|---|---|
| Quantity or deadline missing from the order text | Ask "How many pieces, and in how many days?" with no order created |
| Total capacity cannot meet the deadline | Split still allocates, but the reason warns: "Group capacity is 540 in 12 days; tight." If capacity < quantity: "Not enough capacity: short by N pieces. Consider a longer deadline." |
| Progress report exceeds assigned pieces | Clamp to assigned, then reply with the clamped number |
| Delay with no number ("I am delayed") | `progress` row with pieces 0 and the note; ledger `delay_reported`; leader told; counts unchanged; Track may propose a reallocation |
| Leader changes the quote | Labour and margin rescale in proportion (`price.rescale`); material and overhead fixed; a price that does not cover material + overhead is refused |
| Gemini error or timeout | Fall back to the rules parser and templates; never fail the event |
| Vision error, offline, or no reference photo | Create a flag with reason "Automatic check unavailable; leader please review" and an `approve_photo` button |
| Payout approval with open flags | Reply "Resolve N open quality flags first." |
| `verify_chain()` false | API reports `chain_verified=false` plus the first bad seq |

## For Nithin (Channel integration)

**Agreed with Nithin (30 Nov 2026).**
- `app.py` stays at the repo root and starts `channel.bot.main()` in a thread (`python -m app`).
- The deployed dashboard calls `location.origin` (his PR to `dashboard/index.html`); only a local dev page on port
  8501 or `file:` uses `http://<host>:8000`. So `app.py` must serve `dashboard/` at `/` and the API at `/api/...`.
- Sarvam AI: after the **first out-of-credits error**, Channel stops calling Sarvam and falls back to text replies
  (no paid plan, no top-up).
- `SARVAM_CACHE_DIR` (spoken-reply cache) must be on the persistent volume; Docker sets `/data/sarvam_cache`.

**Contract change, 30 Nov 2026: voice confirmation.** `shared/contract.py:BUTTON_ACTIONS` gains `confirm_voice`
and `reject_voice`. When an event has `kind="voice"` and carries a number Core would store (progress pieces; a
leader's new order quantity and deadline), Core stores nothing yet and replies `speak=true` "You said 10 cotton
kurtas finished, right?" with buttons `Yes` → `confirm_voice:vp_<n>` and `No` → `reject_voice:vp_<n>`. Yes runs the
original event (original ts); No replies "Please say or type the number again." Only the member who spoke can answer.
One open confirmation per member (a newer spoken number replaces it; tapping the old Yes then asks again); it
expires after `PENDING_REPLY_TIMEOUT_MIN` (default 30). `kind="text"` is unchanged: no confirmation. So send typed
messages as `kind="text"` and transcribed voice notes as `kind="voice"`. `demo/demo_order.json` now uses
`kind="text"` (it replays typed messages), so the demo output is unchanged.

**New on 30 Nov 2026 (affects Channel).**
- **One process:** `python -m app` runs the Core API, the dashboard (`dashboard/` at `/`, API at `/api/...`) and your
  `channel.bot.main()` loop in a thread, sharing one store (one `SQLITE_PATH` file). No `TELEGRAM_BOT_TOKEN` = bot
  off. A bot crash is logged and restarted after 30 s; it never stops the API. Docker: `Dockerfile`, `docs/DEPLOY.md`.
- **`GET /healthz`** (no auth): `{"ok", "chain_verified", "store"}` for host health probes.
- **Telegram file URLs are refused:** a photo event whose `photo_url` is not https, or is on `*.telegram.org`, gets
  "Sorry, I could not use that photo link. Please send the photo again." and nothing is stored. A photo with **no**
  URL still goes to the leader for review (`approve_photo`). Upload to Supabase Storage and send that public URL.
- **Sarvam AI** replaces Bhashini for speech-to-text, translation and text-to-speech (`SARVAM_API_KEY`; the
  `BHASHINI_*` keys are gone from `.env.example`). ₹100 free credits, then paid: tests must never call it, and cache
  spoken replies. Core still imports nothing speech-related.
- **`python -m core.reset_demo --sqlite data/sakhisutra.db`** before each demo (stop the app first): backs up the
  file with a timestamp, reseeds, prints the join codes. `python -m core.preflight` then checks keys and the store.

**Import.** `from core import handle_event, register_member, member_for_telegram, telegram_for_member, member_lang, set_member_lang, run_daily_check`.
Signatures are documented in `shared/contract.py:CoreAPI`. Core never imports Telegram or Sarvam AI.

**Every message.** Build an `InboundEvent` and call `handle_event(event)`. It returns `list[OutboundMessage]`,
**never raises**, and is safe to call from several threads (one event at a time). Send each message to
`to_member_id`; translate `text`; if `speak` is true also send a voice note; render `buttons` as inline
buttons whose callback data is `value`.

**Required `InboundEvent` fields.**

| Field | Required | Notes |
|---|---|---|
| `member_id` | yes | from `member_for_telegram(tg_user_id)` |
| `group_id` | yes | same call |
| `kind` | yes | `text` \| `voice` \| `photo` \| `button` |
| `lang` | **yes (changed 27 Nov)** | no default any more; missing → `ValidationError` |
| `ts` | yes | ISO 8601 **with offset**; naive → `ValidationError` |
| `text` | no (default "") | English; for a photo, put the caption here (`reference` sets the reference piece) |
| `original_text` | no (default "") | member's own language; also checked for cancel words |
| `photo_url` | for photos | a **Supabase Storage URL** (bucket `SUPABASE_PHOTO_BUCKET`), **never a Telegram file URL**: those contain the bot token, and Core writes `photo_url` to the quality flag and the ledger |
| `button_value` | for buttons | the button's `value` exactly |

**Registration (`/join 1234`).** Call `register_member(telegram_user_id, "1234")`. Note: the second argument is
the member's **join code**, not a member_id (a member_id would let anyone claim anyone). Codes:
`python -m core.seed --codes`. On success `to_member_id` is the member; on failure (wrong code, code used by
another phone, phone already linked to someone else) `to_member_id` is `"tg:<telegram_user_id>"`: reply to that
chat. After that, `member_for_telegram(tg_user_id)` returns `(member_id, group_id)` or `None` (ask them to /join).

**Button actions (14).** `approve_quote`, `change_quote`, `approve_split`, `change_split`, `accept_reallocation`,
`reject_reallocation`, `accept_flag`, `reject_flag`, `approve_photo`, `approve_payout`, `change_payout`,
`query_payout` (**new 27 Nov**), `confirm_voice`, `reject_voice` (**new 30 Nov**). Value grammar
`<action>:<entity_id>`; entity prefixes `o_`, `r_`, `f_`, `vp_`.

**Daily check.** Call `run_daily_check("g_sakhi_01")` once a day (e.g. 09:00 IST) and send the messages it returns.

**Sending to a member.** `telegram_for_member(member_id)` returns her Telegram user id (= private chat id), or
`None` if she hasn't joined: skip and log. `member_lang(member_id)` returns the language for her messages (her
`members.lang`, else the group's, else `kn`); use it for `InboundEvent.lang` and for translating replies.

**Language (`/lang hi`).** Call `set_member_lang(member_id, "hi")` and send the returned message. Allowed codes are
`core.config.SUPPORTED_LANGS`: `kn` (Kannada), `hi` (Hindi), `en` (English). It writes `members.lang` and a
`lang_changed` ledger row and replies in plain English ("Done. Your messages will now be in Hindi."). A bad code
gets a friendly reply listing the options; nothing is written.

**Environment (`.env.example`).** Channel keys: `TELEGRAM_BOT_TOKEN`, `SARVAM_API_KEY`,
`CHANNEL_DEFAULT_LANG=kn`, `SUPABASE_PHOTO_BUCKET` (plus Core's `SUPABASE_URL` / `SUPABASE_SERVICE_KEY` for uploads).

**Agreed decisions (CHANNEL_PLAN §5, 28 Nov 2026).**
- `photo_url` is a Supabase Storage URL, never a Telegram file URL (it contains the bot token).
- The API paths stay as the four existing GETs below.
- The leader dashboard is static HTML (`dashboard/`), not Streamlit or React.

**Dashboard API (leader only).** Every request needs `Authorization: Bearer $DASHBOARD_TOKEN`; otherwise 401.
If `DASHBOARD_TOKEN` is unset the API refuses everyone. CORS origins: `DASHBOARD_ORIGINS` (comma-separated).
There is no member endpoint: members hear their own record through the bot.

| Method + path | Returns |
|---|---|
| `GET /api/groups/{group_id}/orders` | orders + `group_fund`, `overhead_reserved` |
| `GET /api/orders/{order_id}/progress?as_of=YYYY-MM-DD` | per member: assigned, reported, accepted, due_date, as_of, expected, behind |
| `GET /api/orders/{order_id}/flags` | quality flags |
| `GET /api/groups/{group_id}/ledger` | `{rows, chain_verified, first_bad_seq}` |

**Shared state.** Bot and API must use the same store: default `STORE=sqlite` with the same `SQLITE_PATH`
(run `python -m core.db init` once), or `STORE=supabase`.
