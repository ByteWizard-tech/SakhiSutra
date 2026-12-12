# SakhiSutra

**A voice-first, multi-agent AI co-manager that helps women's self-help groups (SHGs) price, split, track and pay bulk orders fairly.**

Tech4Bharat 2026 (GAVS) · Theme: Youth and Women · Problem statement 8.1
Team: Nithin Eashwar and Omesh Sengar, RV College of Engineering, Bengaluru

> Status: prototype in progress. Runs locally with `python -m app`; deployment planned for the finale. One process serves the API, the leader dashboard and the Telegram bot. Core (orchestrator + five agents, pricing and payout maths, majority payout approval, hash-chained ledger, SQLite storage) also runs end to end offline: `python -m core.cli demo/demo_order.json`. Prototype deadline 13 Dec 2026. All pricing figures are illustrative sample costs.
>
> **Live (run with real keys):** Gemini intent parsing and the Gemini photo check (free tier); Sarvam AI voice in and out (spoken numbers need a Yes before they are saved); Supabase Storage for photos; the Telegram bot; the leader dashboard.
>
> **Not live:** the Supabase database store (`STORE=supabase`) is written but has never been run; data stays in local SQLite. Lyzr is optional and off by default (`ORCHESTRATOR=local`); it was tried once with a test key and was slower than the local path.

---

## The problem

When an SHG takes on a bulk order for garments, food or crafts, one leader coordinates 10–15 members working from home. Today:

- work is divided verbally and tracked in a notebook
- quality is checked only when all output comes together, when it is too late to fix
- payment is split by estimate
- members underprice by 30–40% because material, labour and margin are never calculated

The result is missed deadlines, rejected batches and members who stop trusting the accounts. Many members have low literacy, so they cannot check their own records.

## The solution

SakhiSutra runs inside Telegram (WhatsApp is planned) and works through voice notes in local languages. There is no new app to install, and no reading or typing is needed. Five agents, coordinated by an orchestrator, follow an order through its full lifecycle:

| Agent | What it does |
|---|---|
| **Price** | Breaks down material, labour at fair local wages, overheads and margin, then suggests a fair quote with its reasoning |
| **Split** | Divides the order by each member's daily capacity, and sends each task as a voice note |
| **Track** | Takes voice check-ins, spots members falling behind and suggests moving pieces to someone with spare capacity |
| **Check** | Compares photo samples with a reference piece the group agreed on, and flags differences for the group to review |
| **Pay** | Calculates each member's share from accepted output and proposes the payout for group approval |

Any member can ask by voice "How much have I earned?" and hear her own record, in her own language.

### Design principles

- The group approves every payout. Agents suggest; people decide.
- Each member sees and hears only her own record. The leader sees the group view.
- Every price, share and warning comes with a plain-language explanation.
- Quality is a flag for the group, never an automatic rejection.
- The ledger is append-only and hash-chained, so any change is visible.

## Architecture

```
1 orchestrator (routing only) · 5 agents + account · Telegram · Sarvam AI voice · Gemini free tier · SQLite + hash-chained ledger
```

### How one message moves through the system

```mermaid
flowchart TB
    PHONE["📱 Member's phone<br/>Telegram: voice note, text, photo or button tap"]

    subgraph IN["Channel in · channel/"]
        direction TB
        STT["Sarvam speech-to-text<br/>saaras:v4"]
        TRIN["Sarvam translate → English<br/>mayura:v1"]
        UP["Photo upload<br/>Supabase Storage"]
    end

    EV["InboundEvent<br/>shared/contract.py"]

    subgraph CORE["Core · core/"]
        direction TB
        ORCH["Orchestrator<br/>plain Python, routing only"]
        INT["Intent<br/>Gemini · rules parser offline<br/>Lyzr optional"]
        VC["Voice numbers?<br/>'You said 24 kurtas, right?'<br/>nothing saved until Yes"]
        AG["Agent handle()<br/>Price · Split · Track · Check · Pay · Account<br/>all maths in plain Python, whole ₹"]
        LED["Ledger append<br/>SHA-256 hash chain"]
    end

    STORE[("SQLite store<br/>orders · members · progress<br/>flags · votes · ledger")]
    DASH["Leader dashboard<br/>orders · progress · flags<br/>ledger 'chain verified'"]
    VIS["Gemini vision<br/>photo vs reference piece"]

    subgraph OUT["Channel out · channel/"]
        direction TB
        TROUT["Translate → Kannada<br/>number guard: English kept<br/>if an amount changes"]
        SPK["Short spoken line<br/>numbers as Kannada words"]
        TTS["Sarvam text-to-speech<br/>bulbul:v3"]
    end

    REPLY["📱 Reply on her phone<br/>Kannada text + buttons + voice note"]

    PHONE -- "voice" --> STT --> TRIN
    PHONE -- "text" --> TRIN
    PHONE -- "photo" --> UP
    TRIN --> EV
    UP --> EV
    PHONE -- "button" --> EV
    EV --> ORCH
    ORCH -. "what does she mean?" .-> INT
    ORCH --> VC --> AG
    AG -. "Check agent" .-> VIS
    AG --> LED --> STORE
    STORE --> DASH
    AG -- "OutboundMessage" --> TROUT
    TROUT --> SPK --> TTS
    TROUT -- "text + buttons" --> REPLY
    TTS -- "voice note" --> REPLY
```

### Components

| Component | Built with | When it is unavailable |
|---|---|---|
| Member interface | Telegram Bot API over httpx (`channel/telegram.py`) | Retries on a weak network |
| Speech and translation | Sarvam AI: saaras:v4 (STT), mayura:v1 (translate), bulbul:v3 (TTS) | Replies go out as text; members type instead of speaking |
| Intent parsing | Gemini free tier, falls back to a second model on 429/503/504 | Deterministic rules parser |
| Photo check | Gemini vision vs the group's reference photo | The photo goes to the leader to review |
| Orchestration | Plain Python router (`ORCHESTRATOR=local`); Lyzr optional | Lyzr falls back to the local parser |
| Storage | SQLite (default); Supabase Postgres written but never run | — |
| Photos | Supabase Storage | Leader reviews without the AI check |
| Ledger | Append-only rows, each hashed with SHA-256 over the previous hash | — |
| Leader dashboard | Static HTML/CSS served by the same FastAPI process | — |

### The agents

| Agent | Input | What it computes (plain Python) | Who decides |
|---|---|---|---|
| **Price** | quantity, deadline | material + labour (hours × wage) + overheads + margin per piece; total quote; loss at a guessed price | Leader approves or changes |
| **Split** | members' daily capacity | pieces per member ∝ capacity × working days, exact sum; capacity warning | Leader approves or changes one member |
| **Track** | check-ins, delay notes | done vs expected pace; pieces she cannot finish; helper with the most spare capacity | Leader accepts or rejects the move |
| **Check** | photo | Gemini compares it with the reference piece and writes a reason | The group; a flag is never a rejection |
| **Pay** | accepted pieces | each share = accepted pieces × labour per piece; group fund; overhead reserve | Leader + more than half of members |
| **Account** | "How much did I earn?" | her pieces submitted, accepted, and earnings | Shows only her own record |

### Order lifecycle

```mermaid
flowchart TB
    subgraph S1["1 · Quote and split"]
        direction LR
        A["🎙️ Leader: '500 cotton kurtas,<br/>delivery in 14 days'"] --> B["Price<br/>₹300/piece with breakdown"]
        B -- "Approve" --> C["Split<br/>by daily capacity"]
        C -- "Approve" --> D["Each member gets<br/>her task as a voice note"]
    end
    subgraph S2["2 · Make and check"]
        direction LR
        E["Track<br/>voice check-ins"] -- "behind" --> F["Move pieces to a member<br/>with spare capacity?"]
        F -- "Accept" --> E
        E --> G["Check<br/>photo → flag for the group"]
    end
    subgraph S3["3 · Pay"]
        direction LR
        H["All pieces delivered"] --> I["Pay<br/>shares from accepted pieces"]
        I -- "leader + more than half approve" --> J["Payout paid<br/>logged in the ledger"]
        J --> K["Account<br/>'How much did I earn?'"]
    end
    S1 --> S2 --> S3
```

### Repository structure

| Path | Purpose |
|---|---|
| `app.py` | One process: Core API, leader dashboard at `/`, and the Telegram bot in a background thread |
| `core/orchestrator.py` | Routes each event or button to one agent; no maths |
| `core/agents/` | `price`, `split`, `track`, `check`, `pay`, `account`; each exposes `handle()` |
| `core/intents.py`, `core/llm.py` | Intent parsing: Gemini when a key is set, rules otherwise (only `llm.py` imports Gemini) |
| `core/voice_confirm.py` | Spoken numbers wait for a Yes before anything is stored |
| `core/ledger.py`, `core/store.py` | Hash-chained ledger; SQLite / memory / Supabase stores |
| `channel/bot.py` | Telegram updates → `InboundEvent`; `OutboundMessage` → text, buttons and voice notes |
| `channel/sarvam.py`, `channel/spoken.py`, `channel/numwords.py` | Speech, translation with the number guard, short spoken lines, Kannada number words |
| `dashboard/` | Leader dashboard (orders, progress, flags, ledger check) |
| `shared/contract.py` | The `InboundEvent` / `OutboundMessage` contract between Channel and Core |
| `demo/demo_order.json` | One full order replayed offline by `python -m core.cli` |
| `tests/`, `channel/tests/` | Offline tests; they never call Gemini, Sarvam or Telegram |

### Engineering notes

- **The AI never touches money.** Gemini only turns a sentence into an intent and checks photos; every price, share and piece count is integer Python, so the same input always gives the same rupees.
- **Spoken numbers are confirmed.** A number heard in a voice note is read back ("…right?") and stored only after Yes, because speech-to-text can mishear (a live test heard ₹3,640 for ₹3,600).
- **Translation can't change an amount.** If a translated reply loses or changes a number, the English text is sent alongside it.
- **Only one place pays.** `payout_paid` is written only by the Pay agent, after the leader and more than half of members approve.
- **Tamper-evident, not a blockchain.** Each ledger row stores the SHA-256 of its content plus the previous row's hash; editing any old row breaks the chain, and the dashboard shows it.
- **Runs offline.** With no API keys, a rules parser and text templates replace Gemini and Sarvam, and the whole order still runs end to end.

## Run it

Python 3.11 via [uv](https://docs.astral.sh/uv/).

```
uv venv --python 3.11
source .venv/bin/activate            # Windows: .venv\Scripts\activate
uv pip install -r requirements.txt
cp .env.example .env                 # add keys; with none, it runs offline (rules parser, text replies)

pytest -q                                      # tests never hit the network
python -m core.cli demo/demo_order.json        # offline replay of one full order, quote to payout
python -m core.preflight                       # checks keys and services before a live run
python -m core.reset_demo --sqlite data/sakhisutra.db   # fresh demo group; prints join codes
python -m app                                  # API + leader dashboard (http://localhost:8000/) + Telegram bot
```

The live demo, step by step, is in [docs/DEMO_RUNBOOK.md](docs/DEMO_RUNBOOK.md). Design docs: [PRD](docs/PRD.md),
[app flow](docs/APP_FLOW.md), [agents](docs/AGENTS_ARCHITECTURE.md), [backend](docs/BACKEND_STRUCTURE.md),
[tech stack](docs/TECH_STACK.md).

## Where SakhiSutra fits in the existing landscape

| System | What it does | What it does not do |
|---|---|---|
| [LokOS](https://www.civilsdaily.com/news/lokos-digital-backbone-for-rural-livelihoods/) (DAY-NRLM) | Digitises SHG members, savings, loans and repayments for 10 crore+ members | Bulk-order pricing, work allocation or production payouts |
| [eSARAS](https://www.pib.gov.in/FactsheetDetails.aspx?id=150656) (DAY-NRLM) | Online marketplace for SHG products, on ONDC; premium collection for institutional and corporate buyers (2026) | Helping a group fulfil a large order reliably |
| [NABARD EShakti](https://www.teriin.org/news/nabard-commences-digitisation-shgs) | Digitised SHG records to make groups bankable | Order fulfilment |

**The gap:** the government already digitises SHG finances and sells their products. Nothing manages the step in between: splitting a bulk order fairly across members and paying them transparently. SakhiSutra is that fulfilment layer, and it complements these systems.

## Research references

- **Scale:** Ministry of Rural Development (Oct 2025): 90.9 lakh SHGs and 10 crore+ rural households mobilised under DAY-NRLM. [PIB document](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/oct/doc20251023672401.pdf)
- **Constraints of SHG enterprises:** Singh, Jirli and Rai, *Study of Perceived Constraints Faced By Women Self Help Group Entrepreneurs*, Indian Journal of Extension Education (2014). Price fluctuation and dependence on intermediaries ranked among the most serious constraints. This motivates the Price agent. [Link](https://epubs.icar.org.in/index.php/IJEE/article/view/144293)
- **Voice for low-literacy users:** Mudliar, Donner and Thies, *Emergent Practices Around CGNet Swara, A Voice Forum for Citizen Journalism in Rural India*, ICTD 2012 (Microsoft Research India). Phone-based voice forums worked for low-literacy rural users. This supports our voice-first design. [Paper](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/ictd12-swara.pdf)

## Technology

- [Sarvam AI](https://www.sarvam.ai): Indian-language speech-to-text, translation and text-to-speech (₹100 free credits, then paid; tests never call it, spoken replies are cached)
- Background research only (not used): [Bhashini / ULCA](https://github.com/bhashini-dibd/ulca), Government of India language AI; we dropped it for Sarvam AI
- [Lyzr AI](https://www.lyzr.ai): agent orchestration (hackathon credits; `ORCHESTRATOR=lyzr`, falls back to the local parser)
- [Gemini](https://ai.google.dev) free tier: intent parsing and the photo check
- [Telegram Bot API](https://core.telegram.org/bots/api): member-facing interface
- [Supabase Storage](https://supabase.com/docs/guides/storage): photos (Supabase database optional)
- SQLite: the default store, including the hash-chained ledger

## Credits

Kurta photos: Gautam Daniel, CC BY 4.0, Wikimedia Commons.

## Business model

1. **Free for every SHG**, which drives adoption.
2. **Marketplace commission:** groups with a strong on-time record become verified suppliers for bulk buyers (corporate gifting, retailers, D2C brands), and we earn a small fee per order.
3. **Federation dashboards:** paid monitoring for SHG federations and livelihood missions.
4. **Credit history (later):** verified delivery and payment records that banks linked to SHGs can lend against.

## Roadmap

| When | Milestone |
|---|---|
| 15 Nov 2026 | Idea submitted |
| 23 Nov – 13 Dec 2026 | Working prototype: Telegram bot with Kannada and Hindi voice, all five agents, ledger and leader dashboard |
| During the build | Planned field sessions with a local SHG to test pricing, splitting and payouts on real orders |
| 27 Dec 2026 | Live demo at the finale: one full order, from quote to group-approved payout |
