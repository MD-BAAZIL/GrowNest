import os, time
from fastapi import APIRouter, Request, Response, Depends, HTTPException
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import VoiceResponse
from . import engine as en, telephony as tel, agent
from .db import transaction

router = APIRouter(prefix="/api/twilio")


async def verified(req: Request):
    if not tel.live():
        raise HTTPException(403)
    form = await req.form()
    url = tel.base() + req.url.path
    if (
        not RequestValidator(os.environ["TWILIO_AUTH_TOKEN"]).validate(
            url, form, req.headers.get("X-Twilio-Signature", "")
        )
        or form.get("AccountSid") != os.environ["TWILIO_ACCOUNT_SID"]
    ):
        raise HTTPException(403)
    return dict(form)


def xml(v):
    return Response(str(v), media_type="application/xml")


@router.post("/whatsapp")
def incoming(p=Depends(verified)):
    if p.get("To") != "whatsapp:" + os.environ["TWILIO_WHATSAPP_FROM"]:
        raise HTTPException(403)
    phone = p["From"].removeprefix("whatsapp:")
    sid = p["MessageSid"]
    text = p.get("Body", "").strip()[:1600] or "Attachment"
    now = time.time()
    with transaction() as s:
        s.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (phone,))
        if s.one("SELECT sid FROM inbound_wa WHERE sid=?", (sid,)):
            return xml("<Response/>")
        lead = s.one(
            "SELECT * FROM leads WHERE phone=? ORDER BY created DESC LIMIT 1", (phone,)
        )
        if not lead:
            version = s.one(
                "SELECT id FROM workflows WHERE published=1 ORDER BY created DESC LIMIT 1"
            )
            key = en.uid()
            s.execute(
                """INSERT INTO leads(id,request_id,name,phone,email,product,language,team,owner,crm,phase,control,workflow,created)
              VALUES(?,?,?,?,?,'WhatsApp','English','Inbox','','New','New','active',?,?)""",
                (
                    key,
                    "wa:" + sid,
                    p.get("ProfileName") or phone,
                    phone,
                    "",
                    version["id"],
                    now,
                ),
            )
        else:
            key = lead["id"]
        en.locked(s, key)
        s.execute("INSERT INTO inbound_wa VALUES(?,?,?,?)", (sid, phone, key, now))
        if en.intent("whatsapp_reply", {"text": text}) == "opt_out":
            s.execute(
                "INSERT INTO blocked_phones VALUES(?,?) ON CONFLICT DO NOTHING",
                (phone, now),
            )
        en.ingest(s, key, sid, "whatsapp_reply", {"text": text}, now, "twilio_whatsapp")
    return xml("<Response/>")


def match(s, aid, p):
    a = s.one("SELECT * FROM actions WHERE id=?", (aid,))
    if not a:
        raise HTTPException(404)
    lead = en.locked(s, a["lead"])
    r = s.one("SELECT * FROM receipts WHERE action=?", (aid,))
    if not r or r["sid"] != (p.get("CallSid") or p.get("MessageSid")):
        raise HTTPException(409)
    return lead, r


@router.post("/status/{aid}")
def status(aid: str, p=Depends(verified)):
    state = p.get("CallStatus") or p.get("MessageStatus")
    ranks = {
        "accepted": 0,
        "queued": 1,
        "sending": 2,
        "sent": 3,
        "delivered": 4,
        "read": 5,
        "failed": 4,
        "undelivered": 4,
        "completed": 6,
        "busy": 6,
        "no-answer": 6,
        "canceled": 6,
    }
    with transaction() as s:
        l, r = match(s, aid, p)
        if ranks.get(state, -1) <= ranks.get(r["status"], 0):
            return {"ignored": True}
        s.execute(
            "UPDATE receipts SET status=?,updated=? WHERE action=?",
            (state, time.time(), aid),
        )
        en.log(s, l, aid, "Twilio • " + state)
        if p.get("CallSid") and not s.one(
            "SELECT id FROM events WHERE id=?", ("speech." + aid,)
        ):
            outcome = "no_answer" if state in ("no-answer", "busy") else "unknown"
            en.ingest(
                s,
                l["id"],
                "result." + aid,
                "call_result",
                {"call_id": aid, "outcome": outcome},
                time.time(),
                "twilio_voice",
            )
        elif state in ("failed", "undelivered") and l["phase"] in (
            "Waiting",
            "Nurturing",
        ):
            en.cancel_pending(s, l, aid)
            en.phase(s, l, "Review")
    return {"ok": True}


@router.post("/voice/{aid}")
@router.post("/speech/{aid}")
def voice(req: Request, aid: str, p=Depends(verified)):
    v = VoiceResponse()
    with transaction() as s:
        l, r = match(s, aid, p)
        if (
            l["phase"] != "Calling"
            or l["control"] != "active"
            or s.one(
                "SELECT id FROM events WHERE lead=? AND state='pending' AND kind='whatsapp_reply'",
                (l["id"],),
            )
        ):
            v.hangup()
            return xml(v)
        if "/voice/" in req.url.path:
            gather = v.gather(
                input="speech",
                language="en-IN",
                timeout=6,
                speech_timeout="auto",
                action=tel.base() + "/api/twilio/speech/" + aid,
                action_on_empty_result=True,
            )
            gather.say(
                "Hi, this is Nila, GrowNest's AI assistant about your enquiry. Would you like a demo, a callback tomorrow at ten A M India time, or no further contact?"
            )
            return xml(v)
        text = p.get("SpeechResult", "")[:1200]
        outcome = en.intent("whatsapp_reply", {"text": text})
        if text and outcome not in ("opt_out", "declined") and agent.connected():
            label = agent.classify(
                text,
                "Asked whether the customer wants a demo or callback tomorrow at 10 AM India time",
            )
            if label != "unknown":
                outcome = label
            en.log(
                s,
                l,
                aid,
                agent.provider()
                + " voice intent: "
                + label
                + " • decision: "
                + outcome,
            )
        if not text:
            outcome = "no_answer"
        if outcome == "callback" and text.lower().strip(" .!") in (
            "callback",
            "a callback",
            "call back",
            "a call back",
        ):
            text += " tomorrow at 10 AM"
        en.ingest(
            s,
            l["id"],
            "speech." + aid,
            "call_result",
            {"text": text, "speech": p.get("SpeechResult", "")[:1200], "outcome": outcome, "call_id": aid},
            time.time(),
            "twilio_voice",
        )
    v.say("Thank you. Goodbye.")
    v.hangup()
    return xml(v)
