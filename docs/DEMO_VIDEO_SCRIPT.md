# Demo video: shot list and narration script

Target length about 6 minutes (cut list at the end for a 3-minute version). The live part follows
docs/DEMO_RUNBOOK.md step for step; this file adds what to show on screen and what to say.

Rules for what we say on camera (from CLAUDE.md): prices are illustrative sample costs; the field visit is planned,
not done; never claim user results; the ledger is "tamper-evident, hash-chained", never "blockchain"; quality is a
flag, not a rejection; the 9 other members are played from the laptop, say so.

---

## 0. Before you press record (15 min)

1. Runbook §1: stop every other bot copy, check `.env` (no `CHANNEL_TEST_SWITCH`, no `GEMINI_MODEL`), then
   `python -m core.preflight` → PREFLIGHT PASSED,
   `python -m core.reset_demo --sqlite data/sakhisutra.db`,
   `python -m app` → log shows `ORCHESTRATOR=local STORE=sqlite` and `running as @...`.
2. Open the dashboard at http://localhost:8000/, paste the token **before** recording (never on screen).
3. **One phone only:** put `CHANNEL_TEST_SWITCH=1` in `.env` before `python -m app` (remove it again after the
   recording). The phone sends `/join <Savitha's code>` before recording. From then on `/switch lakshmi`,
   `/switch rekha`, `/switch savitha` re-link the same phone, and any message sent to a member while the phone was
   someone else is delivered the moment you switch to her (e.g. Savitha's "Move 11 to Kavya?").
4. Screen layout for recording: the phone mirrored to the laptop (Android: `scrcpy`; or film it with a second
   camera) next to the dashboard. Second terminal ready for `core.script_members`.
5. Phone volume up for the 🔊 voice notes; tap-play at least one voice reply on camera.
6. Have a sample kurta photo ready on Lakshmi's phone (step 10).
7. Wait a minute after any Gemini burst before the photo step (free tier is 5 requests/min).

---

## 1. Hook: the problem (0:00 – 0:40)

**Screen:** title card "SakhiSutra" + one-line tagline, then a slide with the 4 pain points.

> "Hi, we're Nithin and Omesh from RV College of Engineering, and this is SakhiSutra, for problem statement 8.1,
> Youth and Women.
> India has over 90 lakh women's self-help groups. When one of them gets a bulk order, say 500 kurtas, one leader
> coordinates 10 to 15 women working from home. Today the work is split verbally, tracked in a notebook, quality is
> checked only at the end, and pay is split by estimate. Groups often underprice because material, labour and margin
> are never worked out. And many members can't read the records, so they can't check them."

## 2. The solution (0:40 – 1:20)

**Screen:** README architecture diagram (or a slide of it).

> "SakhiSutra is an AI co-manager that lives inside Telegram. No new app, and it works by voice in Kannada.
> One orchestrator routes every message to five agents: Price, Split, Track, Check and Pay. Speech and translation
> are done by Sarvam AI, intent and the photo check by Gemini.
> Two design choices matter most. First, all money maths is plain Python on whole rupees; the AI only understands
> what was said and never computes a payout. Second, agents only suggest; people decide. The group approves every
> payout."

## 3. Live demo (1:20 – 5:00)

Introduce the cast once:

> "For this recording one phone plays three people: Savitha, the group leader, and two members, Lakshmi and Rekha.
> We switch between them with a test-only command; in real use each woman has her own phone. The other nine members
> of our twelve-member sample group are played from this laptop terminal, through the same code path the bot uses."

**One-phone order of play** (narration for each agent follows below; the runbook step numbers are in brackets):

| # | Phone is | Do | You should see |
|---|---|---|---|
| 1 | Savitha | voice "500 cotton kurtas, delivery in 14 days" → **Yes** → **Approve** quote → **Approve** split [1–4] | quote, split, "Tasks sent to 12 members" |
| 2 | laptop | `python -m core.script_members progress` [5] | 9 "Noted ..." lines |
| 3 | `/switch lakshmi` | her task arrives ("40 cotton kurtas for you"); voice "I finished 24 kurtas" → **Yes** [6–7] | "24 of 40" |
| 4 | Lakshmi | send the sample photo [10] | "Checking the photo ..." then the result |
| 5 | `/switch rekha` | her task arrives; type "I finished 5 kurtas but I am delayed, my child is sick" [8] | "5 of 40" |
| 6 | `/switch savitha` | held messages arrive: "Rekha is behind ... Move 11 cotton kurtas to Kavya?" → **Accept** [9]; if a photo flag arrived, **Approve** it [11] | the move is done |
| 7 | laptop | `python -m core.script_members finish` [12] | 9 lines |
| 8 | `/switch rekha` | sees "11 moved to Kavya. Your task is now 29."; type "I finished 24 kurtas" [14] | "29 of 29" |
| 9 | `/switch lakshmi` | voice "I finished 16 kurtas" → **Yes** [13] | "40 of 40" |
| 10 | `/switch savitha` | voice "I finished 60 kurtas" → **Yes** [15] | "All 500 delivered. Proposed payout ..." |
| 11 | laptop | `python -m core.script_members votes` [16] | "waiting for the leader" |
| 12 | Savitha | **Approve** the payout [17] | "Payout approved by 8 members ..." |
| 13 | `/switch lakshmi` | held: her share question (₹3,600) and "your payment of ₹3,600 is approved"; then ask by voice "How much did I earn?" [18] | her own record only |
| 14 | laptop | refresh dashboard [19] | o_1 paid, "chain verified" |

Don't tap on the phone while a `script_members` command runs. Narrate each section below at the matching row.

### 3a. Price agent: runbook steps 1–2 (1:20 – 2:00)

**Do:** Savitha sends voice "500 cotton kurtas, delivery in 14 days" → reply "…right?" → taps **Yes**.

> "Savitha just speaks the order. Because it contains numbers, the bot repeats it back and nothing is saved until
> she says yes; a misheard number never becomes a wrong order."

**On the quote (zoom in, play the voice note):**

> "Here's the Price agent. ₹300 per piece, and every part is explained: material ₹160, labour one and a half hours at
> ₹60, overheads, and a group margin. And it shows what a typical guess of ₹210 would have cost: ₹45,000 lost on
> this order. These are illustrative sample costs, not real market data. Savitha also hears this as a voice note."

### 3b. Split agent: steps 3–4 (2:00 – 2:30)

**Do:** Savitha taps **Approve** (quote) → split shown → **Approve** (split). Members' tasks appear when you switch to them (rows 3 and 5).

> "The Split agent divides 500 pieces by each member's daily capacity: 60 for Savitha, 40 for Lakshmi and Rekha.
> Once the leader approves, every member gets her own task as a voice note in Kannada: her name, her count, her
> deadline. No reading needed."

### 3c. Track agent: steps 5–9 (2:30 – 3:30)

**Do:** terminal `python -m core.script_members progress` (show briefly). Lakshmi voice "I finished 24 kurtas" → Yes.

> "Members check in by voice. Lakshmi says she's done 24, confirms, and the record updates: 24 of 40."

**Do:** Rekha types "I finished 5 kurtas but I am delayed, my child is sick". Show Savitha's phone.

> "Rekha is behind and says why. The Track agent works out that she can't finish in the days left, and suggests
> moving 11 pieces to Kavya, who has spare capacity. It's a suggestion with the reason attached; Savitha decides."

**Do:** Savitha taps **Accept** → show Rekha's "Your task is now 29."

> "Rekha is told in her own language. No one is blamed; the work just moves."

### 3d. Check agent: steps 10–11 (3:30 – 4:00)

**Do:** Lakshmi sends a photo → "Checking the photo…" → result. If flagged, Savitha taps **Approve**.

> "Quality is checked while the work is happening, not at the end. Lakshmi sends a photo of a sample piece, and
> Gemini compares it with the reference piece the group agreed on. If something differs, it's a flag for the group,
> never an automatic rejection. Only the group decides."

(If Gemini is busy and it says "The group will look at it": "When the AI isn't available, the photo simply goes to the
group. It never blocks the work.")

### 3e. Pay agent: steps 12–17 (4:00 – 4:40)

**Do:** terminal `script_members finish`; Lakshmi voice "I finished 16 kurtas" → Yes; Rekha types "I finished 24 kurtas";
Savitha voice "I finished 60 kurtas" → Yes. Show the payout proposal and Lakshmi's share question.

> "When all 500 are delivered, the Pay agent proposes the payout from accepted pieces only. Lakshmi is asked:
> 'your share is ₹3,600, 40 pieces at ₹90, do you approve?' Rekha sees ₹2,610 for her 29."

**Do:** terminal `script_members votes` → "waiting for the leader". Savitha taps **Approve**.

> "Payment needs the leader plus more than half the members. Seven members approve, and still nothing is paid until
> the leader approves too. Now it's approved, and each member is told her exact amount, with the group fund and
> overheads shown to the leader."

### 3f. Member account by voice: step 18 (4:40 – 5:00)

**Do:** Lakshmi asks by voice "How much did I earn?" Play the voice reply.

> "Any member can ask 'how much did I earn?' and hear only her own record: pieces submitted, accepted, and ₹3,600,
> approved today. She never sees anyone else's pay."

## 4. Leader dashboard and ledger (5:00 – 5:30)

**Do:** refresh http://localhost:8000/ (token already pasted). Show orders (o_1 paid), progress, checks, ledger
with the "chain verified" badge.

> "The leader also has a dashboard: orders, progress, quality flags, and the ledger. Every event is appended to a
> SHA-256 hash chain, so if anyone edits an old entry the chain breaks and the dashboard shows it. It's tamper-evident
> accounting the whole group can trust."

## 5. Close (5:30 – 6:00)

**Screen:** slide: landscape table (LokOS, eSARAS, EShakti) + business model + roadmap.

> "The government already digitises SHG savings and sells their products online. What's missing is the step in
> between: fulfilling a bulk order fairly. SakhiSutra is that layer. It's free for every SHG; revenue comes later from
> marketplace commissions and federation dashboards.
> Everything you saw runs on free tiers, and if the AI services go down the core still works offline. Next, we're
> planning field sessions with a local SHG to test it on real orders, ahead of the finale on 27 December. Thank you."

---

## Cut list for a 3-minute version

Keep: 1 (shortened to 20 s), 3a, 3b (only one member phone), 3c (only Rekha's delay + Accept), 3e (Lakshmi's share +
final approval), 3f, 4 (10 s). Drop: section 2 (say the architecture in one line over the quote), 3d, step 5's terminal.

## If something breaks while recording

Use runbook §5. Sarvam down: keep typing the same sentences and say "voice falls back to text". Total failure: record
`python -m core.cli demo/demo_order.json` (offline replay, same agents and numbers; it uses 20 days, so Rekha's
reallocation differs) and narrate the same script over it. Reset with `python -m core.reset_demo --sqlite data/sakhisutra.db`
before each new take.
