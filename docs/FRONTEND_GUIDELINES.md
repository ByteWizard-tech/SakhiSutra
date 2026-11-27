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
8. **`speak=true`** for anything a member must act on or hear (task, own earnings). `speak=false` for leader lists and confirmations.
9. **Buttons:** at most 3, labels of 1–2 words (`Approve`, `Change`, `Accept`, `Reject`). Values follow `<action>:<entity_id>` (see `APP_FLOW.md` §3).
10. **Privacy:** a message to a member never names another member's earnings.

## For Person B (fill in)

Dashboard framework (Streamlit or React): **NOT DECIDED**. It consumes the API in `BACKEND_STRUCTURE.md` §5 and must show the "chain verified" badge from `chain_verified`.
