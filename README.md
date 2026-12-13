# GrowNest

GrowNest is an event-driven customer journey platform built with Next.js, FastAPI and PostgreSQL. It connects website enquiries, voice calls, WhatsApp conversations and sales tasks in a single customer timeline.

A customer can reply on WhatsApp while a call is still ringing. GrowNest uses the reply to update the journey, requests that the call stop when possible, and checks later call events before scheduling more outreach.

[Quick start](#quick-start) · [Architecture](#architecture) · [Sequence diagrams](#sequence-diagrams) · [Demo data](#demo-data) · [Integrations](#integrations) · [Tests](#tests)

## What you can do

- Capture enquiries with India or US phone validation and route leads by product, language and team.
- Publish workflows with conditions, delays, retries, callback scheduling and inactivity rules.
- Monitor journeys, inspect delivery outcomes and audit decisions, pause or resume automation, and cancel pending work.
- Review WhatsApp history, draft replies with Gemini and assign interested leads to sales representatives.
- Export selected contacts to HubSpot or Zoho CRM.

## Quick start

The commands below use Windows PowerShell. Install Git, Python 3.12, Node.js 22 or 24 with npm, and PostgreSQL. No separate message broker is required.

### 1. Clone the repository

Copy the HTTPS URL from **Code → HTTPS** on this GitHub page.

```powershell
$repo = Read-Host "Paste the repository HTTPS URL"
git clone $repo GrowNest
Set-Location GrowNest
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
```

### 2. Configure PostgreSQL

For a new installation, create a database in pgAdmin or run the following command with a PostgreSQL role that can create databases.

```powershell
psql -U postgres -c "CREATE DATABASE grownest;"
```

Create the local configuration once. If you already have a private `.env`, keep it and check that it points to the intended database. Back up existing data before updating.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Replace the placeholders below. Use a unique admin password of at least 10 characters. URL-encode special characters in the database password.

```dotenv
DATABASE_URL=postgresql://postgres:YOUR_DB_PASSWORD@127.0.0.1:5432/grownest
ADMIN_USER=admin
ADMIN_PASSWORD=REPLACE_WITH_A_PRIVATE_PASSWORD
CHANNEL_MODE=local
LOCAL_UNLIMITED_ENQUIRIES=false
```

Local mode keeps real Twilio calls and messages disabled. Leave provider credentials empty for an offline walkthrough. The API initializes its tables on startup.

> [!IMPORTANT]
> Keep `.env`, database exports, real customer data and credentials out of Git. Commit only placeholder values in `.env.example`. If a credential has been shared or committed, rotate it before reconnecting the integration.

### 3. Start the application

Open three PowerShell terminals in the repository root. Start the API first.

**Terminal 1 · API and background worker**

```powershell
.\.venv\Scripts\python.exe -m uvicorn local_servers:api --host 127.0.0.1 --port 8000 --timeout-keep-alive 30
```

**Terminal 2 · Twilio webhook receiver**

```powershell
.\.venv\Scripts\python.exe -m uvicorn local_servers:hooks --host 127.0.0.1 --port 8001
```

**Terminal 3 · Next.js**

```powershell
npm.cmd --prefix frontend run dev -- --hostname 127.0.0.1
```

| Page | Local address |
| --- | --- |
| Website and enquiry form | [Open website](http://127.0.0.1:3000/) |
| Admin dashboard | [Sign in](http://127.0.0.1:3000/admin) |
| API health | [Check readiness](http://127.0.0.1:8000/api/health) |

Sign in with the admin credentials from `.env`. Keep the API running for scheduled actions. Restart both Python processes after changing channel settings.

## Architecture

PostgreSQL stores incoming events and scheduled actions in durable tables. The API runs a background worker that polls for ready journeys. The webhook receiver accepts provider callbacks through a separate port.

```mermaid
flowchart TD
    U[Website visitor or admin] --> UI[Next.js on 3000]
    UI -->|API requests| API[FastAPI on 8000]
    API -->|Enquiries and admin commands| DB[(PostgreSQL)]
    API -->|Starts| W[Background worker]
    W -->|Poll ready journeys| DB
    W --> E[Workflow engine]
    E <-->|Lock lead and update state| DB
    E -->|Voice and WhatsApp| T[Twilio]
    T -->|HTTPS callbacks| H[Webhook receiver on 8001]
    H -->|Events and receipts| DB
    E -->|Optional intent classification| G[Gemini]
    API -->|Draft replies| G
    API -->|Manual contact upsert| C[HubSpot or Zoho]
```

| Component | Responsibility |
| --- | --- |
| [Frontend](frontend/app/) | Public enquiry form, admin dashboard, workflows and inbox |
| [API](backend/api.py) | Admin sessions, lead intake, workflow publishing and worker lifecycle |
| [Engine](backend/engine.py) | Per-lead locking, event processing, scheduling and provider dispatch |
| [Workflow rules](backend/rules.py) | Conditions, routing and configuration validation |
| [Webhook routes](backend/channel_routes.py) | Incoming WhatsApp messages, voice events and delivery status |
| [Database](backend/db.py) and [channel storage](backend/studio_store.py) | Leads, workflows, events, actions, receipts, interactions and audit logs |

### How the engine handles competing events

- **Versioning** — Publishing changes the rules for new enquiries. Existing journeys keep their original workflow version.
- **Concurrency** — The worker locks a lead row while applying events. Different leads can progress concurrently.
- **Idempotency** — Request and event identifiers help prevent duplicate work. The worker reserves a provider action and rechecks journey state before dispatch.
- **Recovery** — Retryable errors follow the configured retry policy. If a delivery outcome is uncertain, check the provider logs before retrying to avoid contacting the customer twice.
- **Opt-out** — A STOP request cancels pending outreach and closes the journey, including when automation is paused.

## Sequence diagrams

These diagrams show example branches with live channels configured. The delivery steps depend on customer consent, workflow settings and provider eligibility.

### 1. Enquiry to sales handoff

```mermaid
sequenceDiagram
    actor Customer
    participant API as Website and API
    participant DB as PostgreSQL
    participant W as Journey worker
    participant T as Twilio
    participant H as Webhooks
    Customer->>API: Submit enquiry and consent
    API->>API: Validate phone and select team
    API->>DB: Store lead, workflow version and lead_created
    API-->>Customer: 202 Accepted
    W->>DB: Process event and reserve call
    W->>T: Request outbound call
    T-->>H: Call outcome or status
    H->>DB: Record event and receipt
    W->>DB: Evaluate outcome against saved rules
    alt Confirmed interest
        W->>DB: Assign representative and open sales task
    else No answer
        W->>DB: Schedule WhatsApp follow-up
    else Completed without an intent signal
        W->>DB: Route to review under starter rules
    end
```

### 2. WhatsApp reply during a call

```mermaid
sequenceDiagram
    actor Customer
    participant T as Twilio
    participant H as Webhooks
    participant DB as PostgreSQL
    participant W as Journey worker
    W->>T: Start voice call
    Customer->>T: WhatsApp message requesting a demo
    T->>H: Forward inbound message
    H->>DB: Insert event with unique message ID
    W->>DB: Lock lead and evaluate recent intent
    opt Live call receipt available
        W->>T: Request call termination
    end
    W->>DB: Cancel superseded work and assign sales owner
    T-->>H: Late call result
    H->>DB: Record call result
    W->>DB: Preserve newer customer decision and audit result
    opt Duplicate WhatsApp delivery
        T->>H: Repeat same message ID
        H->>DB: Skip duplicate event
    end
```

### 3. Follow-up, callback and reactivation

```mermaid
sequenceDiagram
    participant W as Journey worker
    participant DB as PostgreSQL
    participant T as Twilio
    participant H as Webhooks
    W->>T: Dispatch eligible WhatsApp follow-up
    W->>DB: Save receipt and schedule inactivity check
    alt Customer confirms a callback time
        T->>H: Call me tomorrow at 10 AM
        H->>DB: Save reply
        W->>DB: Replace inactivity check with callback in IST
        W->>T: Request call when due
    else Customer requests a call without a time
        T->>H: Call me
        H->>DB: Save reply
        W->>DB: Schedule internal reminder if enabled
    else Inactivity deadline passes
        W->>DB: Process inactivity event and check eligibility
        alt Eligible template available
            W->>T: Send reactivation message
        else No eligible message
            W->>DB: Create reactivation sales task
        end
    end
    opt Customer later sends STOP
        T->>H: Forward opt-out
        H->>DB: Save opt-out event
        W->>DB: Cancel outreach and close journey
    end
```

## Demo data

Use a separate local demo database. Existing installations can skip seeding.

**Small sample** — With `CHANNEL_MODE=local`, run the following command for 16 fictional contacts.

```powershell
.\.venv\Scripts\python.exe -m backend.seed
```

## Integrations

### Twilio Voice and WhatsApp

1. Keep the admin API private. Route a public HTTPS tunnel to port **8001** only. Set `PUBLIC_BASE_URL` to the tunnel origin without a path.
2. Set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_WHATSAPP_FROM`. Use international phone numbers with a leading plus sign and digits only.
3. For voice, set `TWILIO_VOICE_FROM`. In trial mode, use the sender assigned to the verified recipient. If assignments vary, set `TWILIO_VOICE_MAP` to a JSON object mapping each recipient number to its assigned sender.
4. Configure the incoming WhatsApp webhook as **POST** to `https://YOUR-TUNNEL-HOST/api/twilio/whatsapp`. For Sandbox testing, join the Sandbox from the recipient device first.
5. Choose `TWILIO_VOICE_MODE` and `TWILIO_WHATSAPP_MODE` for your account. For trial messaging, configure the matching `TWILIO_INBOX_SID`. Set `TWILIO_FOLLOWUP_SID` and `TWILIO_REACTIVATION_SID` where the workflow requires approved templates.
6. Switch to `CHANNEL_MODE=twilio` when ready for real deliveries. Restart both Python processes and use a consenting test recipient.

**Sync Twilio** imports past messages into the inbox without replaying historical automation. New incoming messages need the webhook. A completed call status alone does not establish purchase intent.

### Gemini and CRM

Set `AI_PROVIDER=gemini` and `GEMINI_API_KEY` for intent classification and suggested replies. Review drafts before sending.

In **Integrations**, connect HubSpot with a private app token or Zoho with an OAuth access token and the matching region. Grant contact read and write access. Choose an authorized lead with an email address to create or update the contact. Tokens stay in memory for up to one hour. Deleting a local enquiry leaves the external CRM contact intact.

## Try a workflow

Publish changes in **Workflows** before submitting each new test enquiry.

| Scenario | Configuration and expected result |
| --- | --- |
| Sales routing | Assign Web solutions to Asha. Submit a Website enquiry and send “I am interested” through the live WhatsApp webhook. Check the owner, sales task and timeline. |
| Reminder | Enable automatic sales reminders with a two-minute delay. Send “Call me” without a time. Inspect the pending reminder. A newer decision can supersede it. |
| Reactivation | Enable reactivation, set inactivity to three minutes and map `inactive` to `reactivate`. Send a permitted operator template to a new waiting lead and leave it unanswered. Check the timer and resulting message or sales task. |

## Tests

Point `DATABASE_URL` at a dedicated test database with permission to create schemas. The test harness uses temporary schemas and mocked providers.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
