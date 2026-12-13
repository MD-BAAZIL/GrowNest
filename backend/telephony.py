import json
import os
import re
from twilio.rest import Client
from twilio.http.http_client import TwilioHttpClient
from twilio.base.exceptions import TwilioRestException
from .providers import DeliveryUncertain, Rejected, Retryable


def live():
    return os.getenv("CHANNEL_MODE") in ("twilio", "whatsapp")


def voice():
    return (
        live()
        and os.getenv("CHANNEL_MODE") == "twilio"
        and bool(os.getenv("TWILIO_VOICE_FROM", "").strip())
    )


def trial_map():
    if not voice() or os.getenv("TWILIO_VOICE_MODE","custom").strip().lower() != "trial":
        return {}
    try:
        pairs = json.loads(os.getenv("TWILIO_VOICE_MAP","").strip() or "{}")
    except ValueError:
        raise ValueError("TWILIO_VOICE_MAP must be a JSON object") from None
    if not isinstance(pairs,dict) or not all(
        isinstance(n,str) and re.fullmatch(r"\+[1-9][0-9]{7,14}",n)
        for pair in pairs.items() for n in pair
    ):
        raise ValueError("Use international +digits for both numbers in TWILIO_VOICE_MAP")
    return pairs


def sender_for(phone):
    pairs = trial_map()
    if pairs and phone not in pairs:
        raise Rejected("No trial sender assigned in TWILIO_VOICE_MAP for this recipient")
    return pairs.get(phone) or os.environ["TWILIO_VOICE_FROM"]


def template(kind):
    if os.getenv("CHANNEL_MODE") != "twilio":
        return ""
    key = {
        "reactivate": "TWILIO_REACTIVATION_SID",
        "followup": "TWILIO_FOLLOWUP_SID",
    }.get(kind)
    return os.getenv(key, "").strip() if key else ""


TRIAL_REMINDER = "HXfe5ab5f00277942d4d4200328b4d403c"


def wa_trial():
    mode = os.getenv("TWILIO_WHATSAPP_MODE","").strip().lower()
    if mode:
        return mode == "trial"
    # Backwards compatibility with the original Try out WhatsApp project.
    return (wa_sender() == "+17372212163"
            or os.getenv("TWILIO_INBOX_SID","").strip() == TRIAL_REMINDER
            or os.getenv("TWILIO_SANDBOX_JOIN","").strip().lower() == "join twilio-trial")


def wa_sender():
    return os.getenv("TWILIO_WHATSAPP_FROM","").strip()


def inbox_template():
    sid = os.getenv("TWILIO_INBOX_SID", "").strip()
    text = os.getenv("TWILIO_INBOX_TEXT", "").strip()
    if wa_trial() and not sid and wa_sender() == "+17372212163":
        sid = TRIAL_REMINDER
    if wa_trial() and sid == TRIAL_REMINDER:
        text = "Reminder: Your event starts tonight at 7 PM at the scheduled venue. Show this message at the gate. Test message from Twilio."
    if not re.fullmatch(r"HX[0-9a-fA-F]{32}", sid) or not text:
        return None
    keys = sorted(set(re.findall(r"{{([1-9][0-9]*)}}", text)), key=int)
    if wa_trial() and keys:
        return None
    return {"sid": sid, "text": text, "keys": keys}


def base():
    return os.getenv("PUBLIC_BASE_URL", "").rstrip("/")


def client():
    return Client(
        os.environ["TWILIO_ACCOUNT_SID"],
        os.environ["TWILIO_AUTH_TOKEN"],
        http_client=TwilioHttpClient(timeout=6, max_retries=0),
    )


def end_call(sid):
    try:
        client().calls(sid).update(status="completed")
        return "WhatsApp took priority • requested call termination"
    except Exception:
        return "Could not confirm call termination • verify Twilio call log"


def voice_rejection(message, lead):
    """Keep the provider explanation without the number, URL, SID or token."""
    text = " ".join(str(message or "").split())
    for value in [lead.get("phone"), *(os.getenv(key) for key in
            ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_VOICE_FROM", "TWILIO_WHATSAPP_FROM", "PUBLIC_BASE_URL"))]:
        if value:
            text = text.replace(value, "[hidden]")
    text = re.sub(r"https?://\S+|[\w.+-]+@[\w.-]+|[a-zA-Z0-9_-]{28,}", "[hidden]", text, flags=re.I)
    text = re.sub(r"(?:\+|%2[bB])?\d(?:[ .()-]*\d){6,}", "[number]", text)
    return text[:350] or "No description returned. Open Twilio Monitor > Debugger."


def deliver(a, lead, body):
    kind = a["kind"]
    path = base() + "/api/twilio/"
    try:
        if kind in ("call", "callback"):
            mode = os.getenv("TWILIO_VOICE_MODE", "custom").strip().lower()
            params = {
                "to": lead["phone"],
                "from_": sender_for(lead["phone"]),
                "status_callback": path + "status/" + a["id"],
            }
            if mode == "trial":
                # Match the Try Voice sample. Keep the optional final-status callback.
                params["url"] = "https://webhooks.twilio.com/v1/Voice/Template/voice_speech_recognition"
            elif mode == "custom":
                params.update(
                    url=path + "voice/" + a["id"],
                    status_callback_event=["completed"],
                    timeout=30,
                    time_limit=120,
                )
            else:
                raise Rejected("TWILIO_VOICE_MODE must be trial or custom")
            return client().calls.create(**params).sid
        content = template(kind)
        opts = {"content_sid": content} if content else {"body": body}
        if kind == "operator_reply":
            payload = json.loads(a.get("payload") or "{}")
            if payload.get("template_sid"):
                opts = {"content_sid": payload["template_sid"]}
                if payload["variables"]:
                    opts["content_variables"] = json.dumps(payload["variables"])
        if wa_trial() and ("content_sid" not in opts or "content_variables" in opts):
            raise Rejected("Try out WhatsApp requires a Twilio trial template")
        return (
            client()
            .messages.create(
                to="whatsapp:" + lead["phone"],
                from_="whatsapp:" + os.environ["TWILIO_WHATSAPP_FROM"],
                status_callback=path + "status/" + a["id"],
                **opts,
            )
            .sid
        )
    except Rejected:
        raise
    except TwilioRestException as exc:
        if exc.status == 429:
            raise Retryable("Rate limited") from exc
        if 400 <= exc.status < 500 and exc.status != 408:
            hint = {
                8011: "Check account credentials and run check_twilio.py before retrying",
                20003: "Check account SID and the current Auth Token",
                21219: "Verify the destination in the trial account",
                21215: "Check Voice geographic permissions",
                21211: "Check the destination phone number",
                21212: "Check the Twilio Voice sender",
            }.get(exc.code, "Check Twilio Monitor and the account's trial restrictions")
            if kind in ("call","callback") and exc.status == 403:
                hint = voice_rejection(exc.msg,lead)
            raise Rejected(f"Twilio HTTP {exc.status}, error {exc.code}: {hint}") from exc
        raise DeliveryUncertain("Check Twilio before retrying") from exc
    except Exception as exc:
        raise DeliveryUncertain(f"No acknowledgement from Twilio ({type(exc).__name__}). Check Voice logs before retrying") from exc
