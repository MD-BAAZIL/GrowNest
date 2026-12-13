# GrowNest | Customer journeys

## Windows setup

Existing installation: stop all three processes. Extract the ZIP to a new folder. Copy only your existing private .env to the new GrowNest root and reconnect to the same PostgreSQL database. Keep a backup. Do not reset the database or seed again. Folder names including [...path] are literal.

New installation: install Python 3.12, Node 22 or 24 and local PostgreSQL. Create the database grownest. From GrowNest run:

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    npm.cmd --prefix frontend ci

For a fresh install only, run Copy-Item .env.example .env and edit DATABASE_URL, ADMIN_USER and ADMIN_PASSWORD (10+ characters). Start with CHANNEL_MODE=local and optionally run .\.venv\Scripts\python.exe -m backend.seed to create fictional records. Local mode withholds real calls and messages.

## Run from GrowNest in three terminals

    .\.venv\Scripts\python.exe -m uvicorn local_servers:api --host 127.0.0.1 --port 8000 --timeout-keep-alive 30

    .\.venv\Scripts\python.exe -m uvicorn local_servers:hooks --host 127.0.0.1 --port 8001

    npm.cmd --prefix frontend run dev -- --hostname 127.0.0.1

Open http://127.0.0.1:3000 and /admin. Check http://127.0.0.1:8000/api/health. Keep the API running for timers. Publish workflows before creating new enquiries. Existing journeys retain the workflow version under which they started. Existing rules without new settings use the defaults.

## Live settings

Use CHANNEL_MODE=twilio for voice and messaging. Set the account SID, current Auth Token, assigned voice sender and WhatsApp sender in .env. Use a verified recipient and its assigned number. Optional TWILIO_VOICE_MAP is a JSON object mapping international recipient numbers to their assigned trial senders. Use the matching trial WhatsApp Content SID. Set PUBLIC_BASE_URL to the HTTPS tunnel origin pointing only to 8001. Configure Custom POST to that origin plus /api/twilio/whatsapp in Twilio. Restart both Python processes after changes. Set AI_PROVIDER=gemini and GEMINI_API_KEY for intent classification and drafts. Never commit credentials.

## Demonstration

1. Choose India or USA and enter ten digits. Assignment uses product first, then language and default team. In Workflows set the representative for Web solutions to Asha. Submit Website and send a live incoming WhatsApp reply saying I am interested. Inspect Sales tasks, owner and timeline. Live inbound events can supersede an in-progress call. Sync Twilio imports history without replaying it.
2. Enable automatic sales reminders and set delay to 2 minutes. Publish and create a new lead. A request like Call me without a confirmed time creates a pending sales reminder. A newer decision supersedes it. A recognized callback tomorrow at 10 AM uses IST. To schedule a customer-facing follow-up for an unknown response, set the unknown branch to followup with a delay. Configure an appropriate approved follow-up template first. Trial accounts cannot send arbitrary text.
3. Enable reactivation, set inactivity to 3 minutes and keep inactive mapped to reactivate. Publish. For a new waiting lead send a permitted operator template and leave the chat unanswered. The timer starts after dispatch. A no-answer call result can also start the follow-up path. Without an eligible message, the workflow creates a reactivation sales task. Review pending actions and audit entries. An API rejection is recorded separately as a delivery failure.
4. Trial call status is not a transcript or purchase intent. Completed alone goes to review with the starter rules. No recording upload section is displayed. Delete on a Journey row permanently removes that local record after confirmation.

## Verification

Run .\.venv\Scripts\python.exe -m pytest -q and .\.venv\Scripts\python.exe -m tests.load against a test database with schema creation rights. The tests use isolated schemas and mocked providers. See docs/load-results.json and docs/diagrams.html. The 1,000-lead benchmark covers the engine, not provider capacity.

## CRM

In Integrations connect HubSpot with a private app access token or Zoho with an OAuth access token and matching region. Grant contacts read and write. Select an authorized lead with email to upsert name, email and phone. Tokens are in memory for up to an hour. Local deletion does not delete CRM records.
