# Demo runbook: real-phone run (3 phones)

Checkpoint 1: 10 Dec. Checkpoint 2 and the video: 11–12 Dec. Runs locally with `python -m app`; nothing is deployed.

Three people use real phones: **Savitha** (leader), **Lakshmi** and **Rekha**. The other 9 members are played from
the laptop by `python -m core.script_members`, which sends their messages through the same `handle_event` the bot uses.
The same flow is covered by `tests/test_script_members.py`.

All prices are illustrative sample costs. Say so on camera.

## 1. Pre-run (laptop)

1. **Only one bot may poll the token.** Stop every other copy of the bot: Nithin's laptop, any old terminal, any
   deployed copy. If two copies poll, Telegram returns 409 Conflict and messages go to one of them at random.
2. Check `.env`: `CHANNEL_TEST_SWITCH` must be absent (it is only for testing alone on one phone), and
   `GEMINI_MODEL` must be absent.
3. Run these from the repo with the venv active:
   ```
   python -m core.preflight                                # must end with PREFLIGHT PASSED
   python -m core.reset_demo --sqlite data/sakhisutra.db   # old file is moved aside, not deleted; prints join codes
   python -m app                                           # log must show ORCHESTRATOR=local STORE=sqlite and "running as @..."
   ```
4. Open the dashboard at http://localhost:8000/ and paste `DASHBOARD_TOKEN` from `.env` when it asks.
   Don't show the token on screen.
5. Keep a second terminal open (venv active) for `core.script_members`.

## 2. Join (each phone, once)

Each phone opens the bot and sends `/join <code>`, using the codes printed by `reset_demo`:

| Phone | Member | Expected reply |
|---|---|---|
| Phone 1 | Savitha (leader) | "Welcome Savitha! You are registered in Sakhi Sutra SHG." |
| Phone 2 | Lakshmi | "Welcome Lakshmi! ..." |
| Phone 3 | Rekha | "Welcome Rekha! ..." |

Replies come in Kannada (text, plus a voice note where marked 🔊). The English below is the source text.

## 3. The run, in order

Don't tap on any phone while a `script_members` command is running.

| # | Who | Says or taps | Expected reply |
|---|---|---|---|
| 1 | Savitha | **voice:** "500 cotton kurtas, delivery in 14 days" | Savitha: "You said a new order of 500 cotton kurtas in 14 days, right?" [Yes] [No] |
| 2 | Savitha | taps **Yes** | Savitha 🔊: "Fair price ₹300 per piece: material ₹160 + labour 1.5 h × ₹60 = ₹90 + overheads ₹15 + group margin ₹35 ... Quote for 500 cotton kurtas: ₹1,50,000. A guess of ₹210 would lose ₹45,000 ..." [Approve] [Change] |
| 3 | Savitha | taps **Approve** | Savitha 🔊: "Proposed split of 500 cotton kurtas ... Savitha: 60, Kavya: 60, Lakshmi: 40 ... Rekha: 40 ..." [Approve] [Change] |
| 4 | Savitha | taps **Approve** | Each phone: "<name>, N cotton kurtas for you. Please deliver by ..." (Savitha 60, Lakshmi 40, Rekha 40); Savitha: "Split approved. Tasks sent to 12 members." |
| 5 | laptop | `python -m core.script_members progress` | 9 lines "Noted. You have done N of M cotton kurtas." |
| 6 | Lakshmi | **voice:** "I finished 24 kurtas" | Lakshmi: "You said 24 cotton kurtas finished, right?" [Yes] [No] |
| 7 | Lakshmi | taps **Yes** | Lakshmi 🔊: "Noted. You have done 24 of 40 cotton kurtas." |
| 8 | Rekha | **types:** "I finished 5 kurtas but I am delayed, my child is sick" | Rekha 🔊: "Noted. You have done 5 of 40 cotton kurtas." Savitha 🔊: "Rekha is behind: 5 done, she reported a delay. Move 11 cotton kurtas to Kavya (spare capacity 12)?" [Accept] [Reject] |
| 9 | Savitha | taps **Accept** | Rekha 🔊: "Rekha, 11 of your cotton kurtas moved to Kavya. Your task is now 29." |
| 10 | Lakshmi | sends a **photo** of a sample piece | Lakshmi: "Thank you. Checking the photo, please wait a moment." (about 10 s) then either "Looks good, it matches the reference piece." or "Photo received. The group will look at it." |
| 11 | Savitha | (only if flagged) sees "Check for Lakshmi (...): <reason> The group decides." and taps **Approve** | The flag is closed. A flag is never a rejection; only the group decides. |
| 12 | laptop | `python -m core.script_members finish` | 9 lines; Kavya also finishes the 11 moved to her. |
| 13 | Lakshmi | **voice:** "I finished 16 kurtas", then taps **Yes** | "Noted. You have done 40 of 40 cotton kurtas." |
| 14 | Rekha | **types:** "I finished 24 kurtas" | "Noted. You have done 29 of 29 cotton kurtas." |
| 15 | Savitha | **voice:** "I finished 60 kurtas", then taps **Yes** | Savitha 🔊: "All 500 cotton kurtas delivered. Proposed payout ... Needs the leader's approval plus 7 member approvals ..." [Approve] [Change]. Lakshmi 🔊: "Lakshmi, your share is ₹3,600 (40 × ₹90). Do you approve the group payout?" Rekha: her share, ₹2,610 (29 × ₹90). |
| 16 | laptop | `python -m core.script_members votes` | 7 votes; the last line says "All 7 member approvals in; waiting for the leader." Lakshmi and Rekha may also tap Approve; that is fine. |
| 17 | Savitha | taps **Approve** on the payout message from step 15 | Lakshmi 🔊: "Lakshmi, your payment of ₹3,600 is approved (40 cotton kurtas × ₹90)." Savitha 🔊: "Payout approved by 8 members: ... Group fund ... overhead reserved ..." |
| 18 | Lakshmi | **voice or text:** "How much did I earn?" | Lakshmi 🔊: "Lakshmi, you submitted 40 cotton kurtas, 40 accepted. You earned ₹3,600 (40 × ₹90 labour), approved on <date>." Only her own data. |
| 19 | laptop | refresh the dashboard | Orders shows o_1 paid; ledger shows "chain verified". |

Why "14 days": the whole run happens on one day, so Rekha is behind only by what she cannot finish in the days
left. With 14 days the system moves 11 pieces to Kavya, which is easy to see on camera; with 20 days it moves only 1.

Why Rekha types in steps 8 and 14: a voice message with a number first asks "right?". Typing keeps her delay
sentence in one step and saves a Sarvam call. Lakshmi and Savitha show the voice path.

## 4. Screenshot checklist

- [ ] Each phone's "Welcome ..." after /join
- [ ] Step 1: voice order and the "right?" question
- [ ] Step 2: ₹300 quote with its breakdown and the ₹45,000 loss line
- [ ] Step 3: split proposal
- [ ] Step 4: each member's task message
- [ ] Step 7: Lakshmi's "24 of 40"
- [ ] Step 8: Savitha's "Move 11 to Kavya?"
- [ ] Step 9: Rekha's "Your task is now 29."
- [ ] Step 10: "Checking the photo" and the result
- [ ] Step 11: the flag and Savitha's Approve (if flagged)
- [ ] Step 15: payout proposal (leader) and Lakshmi's share question
- [ ] Step 16: terminal output "waiting for the leader"
- [ ] Step 17: payment approved messages
- [ ] Step 18: Lakshmi's ₹3,600 reply
- [ ] Step 19: dashboard with "chain verified" (no token visible)

## 5. If something fails mid-run

| Failure | What you see | What to do |
|---|---|---|
| Sarvam credits run out, or Sarvam is down | Replies arrive as text only, no voice notes; voice messages aren't understood | Carry on by typing the same sentences. Numbers and buttons work the same. Never buy credits. Say on camera that voice falls back to text. |
| Gemini rate limit or 5xx | Log lines like "Gemini text ... busy" and then a fallback | Nothing to do for text: Core falls back to the rules parser and templates, so the sentences in this runbook still work. Wait a minute before the photo step: the photo check needs Gemini, and without it the photo goes to the group to decide. |
| Telegram stops delivering | No replies; the log shows errors or 409 Conflict | Check that no other bot copy is running (409). Stop the app (Ctrl+C) and start `python -m app` again. State is in SQLite, so the run resumes where it stopped. Don't reset the DB. |
| A wrong number is heard from voice | The "right?" question shows the wrong number | Tap **No** and say it again. Nothing is saved until Yes. |
| A Yes tap is too late | "Please say or type the number again." | Questions expire after 30 minutes. Send the message again. |
| Anything else breaks badly | — | Stop the app and show the same flow with the offline replay: `python -m core.cli demo/demo_order.json`. Reset with `python -m core.reset_demo --sqlite data/sakhisutra.db` before the next try. |
