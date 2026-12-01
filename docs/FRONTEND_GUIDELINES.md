# FRONTEND_GUIDELINES — Core's share

Core has **no visual UI**. The Telegram bot and the leader dashboard belong to Person B, whose design system belongs in their own section of this file (dashboard framework NOT DECIDED). Core's "front end" is the **text of OutboundMessages**, which Channel translates and speaks. These rules lock that text.

## Message text rules

1. **English, short, spoken-first.** One idea per sentence. At most 3 sentences per message for members; the leader may get a list.
2. **Name first, number second, reason third.** "Lakshmi, 40 kurtas for you. Please deliver by the 15th."
3. **Every number has a reason** (PRD §6). Price → breakdown. Share → pieces × rate. Delay → reported vs expected.
4. **Money format:** `₹` + Indian digit grouping, no decimals: `₹1,50,000`, `₹3,600`. One helper: `fmt_inr(int) -> str`.
5. **Dates:** "the 15th" for members (spoken), `15 Dec` for the leader. Timezone Asia/Kolkata.
6. **No jargon:** say "group margin", not "markup"; "check", not "QC"; never "blockchain".
7. **Quality wording is never a verdict:** "This looks different from the reference: <reason>. The group will decide." Never "rejected".
8. **`speak=true`** for anything a person must hear or act on, leader included: quote, split proposal, tasks, reallocation proposal and moves, delay notices, check flags, payout proposal and result, payout query, account answers, voice-number confirmations. `speak=false` only for pure confirmations ("Split approved", "Thank you. 3 of 7 approved", "Already decided") and help/error prompts. (Changed 30 Nov 2026 after Nithin's integration testing: the leader hears the quote.) Tested in `tests/test_spoken.py`.
9. **Buttons:** at most 3, labels of 1–2 words (`Approve`, `Change`, `Accept`, `Reject`). Values follow `<action>:<entity_id>` (see `APP_FLOW.md` §3).
10. **Privacy:** a message to a member never names another member's earnings.

## For Person B: leader dashboard (`dashboard/`)

**Framework:** none. Static `index.html` + `dashboard.css` (vanilla JS, no build, no new package). Proposed by
Nithin 28 Nov (instead of Streamlit or React); to confirm with Omesh. It reads the four GET endpoints in
`BACKEND_STRUCTURE.md` §6 and shows the "chain verified" badge from `chain_verified`.

**Look (Loom theme, `tokens.css`):** ecru paper, near-black ink, one deep indigo for the primary button, the
selected order and the "expected by now" line; square corners, thin rules, no shadows. Hanken Grotesk for text and
tables, Libre Caslon Display only for the quote total (never under 32px), DM Mono only for hashes. Every colour
and font is a token in `tokens.css`; `base.css` holds the shared base rules.

**Rules:**
1. Same text rules as above: rupees with `₹` and Indian grouping (`₹1,50,000`), dates as `15 Dec`, "check" not "QC", never "blockchain".
2. Every number shows its reason: payout rows say `40 × ₹90`, the quote says `for 500 at ₹300 a piece`.
3. Each region has loading, empty, error and full states; a failed background refresh keeps the last good view.
4. API text (names, reasons) goes in as text, never as HTML.
5. The leader key lives in `sessionStorage` only, and is sent only to the API address fixed in `index.html`, never one read from the URL.
6. "Behind" and a broken chain use the error colour plus words; colour is never the only signal.
7. `?order=o_2` picks an order; `?as_of=YYYY-MM-DD` replays the progress view on a past day (demo rehearsals).
