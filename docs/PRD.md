# PRD — SakhiSutra Core (Person A)

Source: `SAKHISUTRA_HANDOFF_PERSON_A.md` plus the kickoff interrogation on 27 Nov 2026. This file is the contract: "done" is defined here.

## 1. What we are building

Core is the decision-making half of SakhiSutra, a voice-first multi-agent co-manager for women's self-help groups (SHGs) that take bulk orders. It contains one orchestrator, five agents (Price, Split, Track, Check, Pay), a "My account" (Mera Hisaab) query, the money maths, the database schema and a hash-chained ledger.

Core is plain Python 3.11 with no UI. It exposes exactly one function to Channel (Person B):

```python
handle_event(event: InboundEvent) -> list[OutboundMessage]
```

and a read-only FastAPI for the leader dashboard.

## 2. Who it is for

- **Leader**: coordinates one order across 10–15 members. Approves quotes, splits, reallocations, quality reviews and payouts. Sees the group view.
- **Member**: works from home, often low-literacy, uses voice notes. Reports progress, sends photo samples, asks "how much have I earned?" and hears only her own record.
- **Judges** (Tech4Bharat, GAVS 2026): judge technical merit and entrepreneurial potential.

## 3. Locked decisions (kickoff, 27 Nov 2026)

| Topic | Decision |
|---|---|
| LLM | **Gemini free tier** (text and vision), behind `core/llm.py` |
| Orchestration | **Plain Python router** (`LocalOrchestrator`, default) plus five agent modules with explicit hand-offs. `LyzrOrchestrator` (`ORCHESTRATOR=lyzr`) replaces only intent understanding (`core/lyzr.py`, falls back to the local parser on any failure); live 1 Dec 2026: 14/15 phrases, median 2.7 s vs Gemini 0.8 s, so the demo stays on `local`. See `AGENTS_ARCHITECTURE.md`. |
| Payout approval | **Majority** (default, `APPROVAL_RULE=majority`): the leader **and** more than half of the group's members (leader + 7 members of 12; the leader is not counted in the 7) must tap Approve. Any member can tap Query to pause it. `APPROVAL_RULE=leader` (leader alone) still works. Changed 27 Nov 2026 from leader-only. |
| Money maths | Plain Python only, never the LLM. Integer rupees. |
| Offline mode | With no `GEMINI_API_KEY`, the orchestrator uses a deterministic rule-based parser and template explanations. The CLI demo and all tests run this way. |
| Storage | A `Store` interface: `SQLiteStore` (**default**, `STORE=sqlite`, file `data/sakhisutra.db`), `MemoryStore` (tests, CLI default), `SupabaseStore` (`STORE=supabase`; written, not yet run against a real project). |
| Robustness | `handle_event` never raises to Channel (friendly reply + leader notice + log), runs one event at a time per process, and rolls back a failed event on SQLite. Gemini calls time out after 10 s. |
| Identity | Channel's `/join <4-digit code>` → `register_member()`; `member_for_telegram()` maps later messages. |
| Dashboard API | Leader-only bearer token (`DASHBOARD_TOKEN`); no member endpoint (members use the bot). |

## 4. In scope

1. Orchestrator: intent parsing (LLM or rules), routing to agents, direct routing for `button` and `photo` events.
2. Price agent: fair price breakdown, minimum viable price (= fair price without margin), quote total, reason, leader approval.
3. Split agent: allocation by capacity × available days, exact sum to quantity, reason, leader override.
4. Track agent: progress vs expected rate, behind flag, reallocation proposal, leader accept or reject.
5. Check agent: Gemini vision comparison with the reference piece, producing a **flag plus reason, never a rejection**. Fallback: the leader approves manually.
6. Pay agent: share = accepted pieces × labour rate. Approve/Change buttons. **Nothing is written as paid until approval.**
7. My account: a member gets only her own record (latest order + all-time total). The leader gets the group view, including the group fund.
7a. Group fund: on payout, margin × accepted pieces goes to a `group_fund` ledger row and overhead to `overhead_reserved` (demo: ₹17,500 and ₹7,500).
7b. Daily check (`python -m core.daily_check` / `run_daily_check()`): Track for every assigned member, including those who never report.
7c. Leader price change rescales labour and margin in proportion; material and overhead stay fixed.
7d. Reference photo: `REFERENCE_PHOTO_URL`, or the leader sends a photo captioned "reference".
8. Ledger: append-only SHA-256 hash chain plus `verify_chain()`.
9. Supabase schema plus a 12-member seed group.
10. Read-only dashboard API.
11. `python -m core.cli demo/demo_order.json` plays the full order offline.
12. pytest suite for section 6.

## 5. Out of scope (non-goals)

- Telegram, Sarvam AI (speech-to-text, translation, text-to-speech), photo upload, dashboard UI (Person B).
- Supplier-quote comparison.
- Distributing margin or overhead to members (labour is paid; margin and overhead are recorded as group fund and overhead reserve, not paid out).
- All-member (unanimous) voting.
- Weak-network retries (Person B).
- Business-model code. The only hook is keeping deadlines and delivery dates in the schema.
- Calling the ledger a blockchain. Any paid API.

## 6. Success criteria (must pass)

- [ ] Payout needs the leader plus more than half of members (majority rule); each vote is a `payout_vote` ledger row.
- [ ] Tests reproduce ₹300 per piece, ₹45,000 uplift on 500 pieces vs a ₹210 guess, and ₹3,600 for Lakshmi.
- [ ] Assignments sum exactly to the order quantity.
- [ ] Payout shares sum to the amount distributed.
- [ ] No `payout_paid` ledger row without a preceding `payout_approved`.
- [ ] A member's account query never contains another member's data.
- [ ] `verify_chain()` is false if any ledger row is edited.
- [ ] `python -m core.cli demo/demo_order.json` runs from quote to approved payout with no network.
- [ ] Every number sent to a person carries a plain-language reason.

## 7. User stories

- Leader sends "500 cotton kurtas, delivery in 20 days" and gets a fair price with its breakdown.
- Leader approves the quote and split with one tap, and can change any allocation.
- Member hears: "Lakshmi, 40 kurtas for you. Please deliver by the 15th."
- Member reports "I finished 10 today" by voice.
- Leader is warned when someone falls behind and offered a reallocation.
- Member sends a photo; if it differs, the group reviews it. It is never auto-rejected.
- Leader approves payouts; only then are they recorded as paid.
- Member asks "how much did I earn?" and hears only her own amount.

## 8. Placeholders (NOT DECIDED; config, clearly marked)

Wage source · margin % · overhead estimation · Track thresholds · margin/overhead distribution · dashboard API paths (proposed in `BACKEND_STRUCTURE.md` §5, to agree with Nithin) · prototype submission format.

All pricing figures are **illustrative sample costs, not real data**. The SHG field visit is **planned, not done**.

## 9. Dates

Week 1 (29 Nov – 4 Dec) · Checkpoint 1, 5 Dec · Week 2 (6–11 Dec) · Checkpoint 2, 12 Dec · **Submission deadline 13 Dec 2026** (not 15 Dec; aim for the afternoon, not the last minute) · Finale 27 Dec.
