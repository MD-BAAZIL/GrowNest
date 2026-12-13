"""All state transitions and queue changes are transactional per journey."""

import json
import time
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from .db import transaction, initialize
from .rules import DEFAULT, Config
from . import telephony as tel
from .providers import Rejected, DeliveryUncertain, Retryable

IST = ZoneInfo("Asia/Kolkata")


def uid():
    return uuid.uuid4().hex


def boot():
    initialize()
    with transaction() as s:
        s.execute(
            "INSERT INTO workflows VALUES(?,?,1,0) ON CONFLICT(id) DO NOTHING",
            ("starter", DEFAULT.model_dump_json()),
        )


def locked(s, key):
    row = s.one("SELECT * FROM leads WHERE id=?" + " FOR UPDATE", (key,))
    if not row:
        raise KeyError("Journey not found")
    return row


def clock(lead):
    return time.time()


def log(s, lead, ref, msg):
    s.execute(
        "INSERT INTO audit VALUES(?,?,?,?,?)",
        (uid(), lead["id"], ref, msg, clock(lead)),
    )


def phase(s, lead, value):
    s.execute("UPDATE leads SET phase=?,crm=? WHERE id=?", (value, value, lead["id"]))


def ingest(s, key, eid, kind, payload, occurred, source):
    row = locked(s, key)
    encoded = json.dumps(payload, sort_keys=True)
    inserted = s.execute(
        "INSERT INTO events VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
        (eid, key, kind, encoded, occurred, clock(row), "pending", source),
    ).rowcount
    if not inserted:
        old = s.one("SELECT * FROM events WHERE id=?", (eid,))
        if (old["lead"], old["kind"], old["payload"]) != (key, kind, encoded):
            raise ValueError("Event ID already belongs to different data")
    return bool(inserted)


def question(s, key):
    event = s.one(
        "SELECT payload FROM events WHERE lead=? AND kind='lead_created'", (key,)
    )
    return json.loads(event["payload"]).get("question", "") if event else ""


def capture(data, intake_ip=None):
    with transaction() as s:
        version = s.one(
            "SELECT * FROM workflows WHERE published=1 ORDER BY created DESC,id DESC LIMIT 1"
        )
        cfg = Config.model_validate_json(version["rules"])
        team = (
            cfg.product_teams.get(data.product)
            or cfg.language_teams.get(data.language)
            or cfg.default_team
        )
        if tel.live():
            s.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (data.phone,))
            if s.one("SELECT phone FROM blocked_phones WHERE phone=?", (data.phone,)):
                raise ValueError("Address opted out")
            existing = s.one(
                "SELECT * FROM leads WHERE phone=? AND control!='cancelled' AND phase!='Closed' ORDER BY created DESC LIMIT 1",
                (data.phone,),
            )
            if existing and existing["request_id"] != data.request_id:
                if (
                    existing["request_id"].startswith("wa:")
                    and existing["phase"] in ("New", "Review", "Waiting")
                    and existing["control"] == "active"
                ):
                    # A chat started before the website form. Keep its history on this lead.
                    lead = locked(s, existing["id"])
                    if (
                        lead["phase"] not in ("New", "Review", "Waiting")
                        or lead["control"] != "active"
                        or lead["opted_out"]
                    ):
                        raise ValueError("This journey has already changed")
                    if s.one(
                        "SELECT id FROM events WHERE lead=? AND state='pending'",
                        (lead["id"],),
                    ):
                        raise ValueError(
                            "Your WhatsApp message is processing. Please submit again shortly."
                        )
                    if intake_ip is not None:
                        from .studio import count_enquiry
                        count_enquiry(s, intake_ip, data.phone)
                    now = time.time()
                    s.execute(
                        "UPDATE leads SET request_id=?,name=?,email=?,product=?,language=?,team=?,phase='New',crm='New',workflow=? WHERE id=?",
                        (
                            data.request_id,
                            data.name,
                            data.email,
                            data.product,
                            data.language,
                            team,
                            version["id"],
                            lead["id"],
                        ),
                    )
                    if data.consented:
                        s.execute(
                            "INSERT INTO consent VALUES(?,?,?)",
                            (lead["id"], data.phone, now),
                        )
                    ingest(
                        s,
                        lead["id"],
                        uid(),
                        "lead_created",
                        {"question": data.question, "preferred": data.preferred},
                        now,
                        "website",
                    )
                    return lead["id"]
                raise ValueError("An open enquiry already exists for this phone")
        key = uid()
        created = time.time()
        added = s.execute(
            """INSERT INTO leads(id,request_id,name,phone,email,product,language,team,owner,crm,phase,control,workflow,created)
        VALUES(?,?,?,?,?,?,?,?,?,'New','New','active',?,?) ON CONFLICT(request_id) DO NOTHING""",
            (
                key,
                data.request_id,
                data.name,
                data.phone,
                data.email,
                data.product,
                data.language,
                team,
                "",
                version["id"],
                created,
            ),
        ).rowcount
        if added:
            if tel.live() and intake_ip is not None:
                from .studio import count_enquiry
                count_enquiry(s, intake_ip, data.phone)
            if tel.live() and data.consented:
                s.execute(
                    "INSERT INTO consent VALUES(?,?,?)", (key, data.phone, created)
                )
            ingest(
                s,
                key,
                uid(),
                "lead_created",
                {
                    "question": getattr(data, "question", ""),
                    "preferred": getattr(data, "preferred", "auto"),
                },
                created,
                "website",
            )
        else:
            row = s.one("SELECT * FROM leads WHERE request_id=?", (data.request_id,))
            if any(
                row[k] != getattr(data, k)
                for k in ("name", "phone", "email", "product", "language")
            ):
                raise ValueError("Submission key already used for another enquiry")
            key = row["id"]
        return key


def cancel_pending(s, lead, ref):
    count = s.execute(
        "UPDATE actions SET state='cancelled' WHERE lead=? AND state IN ('pending','failed')",
        (lead["id"],),
    ).rowcount
    if count:
        log(s, lead, ref, f"Cancelled {count} obsolete action(s)")


def schedule(s, lead, ref, kind, due, retries, payload):
    log(
        s,
        lead,
        ref,
        "Scheduled "
        + kind
        + " for "
        + datetime.fromtimestamp(due, IST).strftime("%d %b %H:%M IST"),
    )
    s.execute(
        """INSERT INTO actions VALUES(?,?,?,?,'pending',0,?,?, '',?) ON CONFLICT(id) DO NOTHING""",
        (
            ref + "." + kind,
            lead["id"],
            kind,
            due,
            retries + 1,
            json.dumps(payload),
            clock(lead),
        ),
    )


def intent(kind, p):
    if kind == "call_result":
        return p["outcome"]
    if kind != "whatsapp_reply":
        return kind
    msg = p["text"].strip().lower()
    if msg.strip(" .!?") in (
        "stop",
        "no further contact",
        "stop all",
        "unsubscribe",
        "stop messaging me",
        "stop calling me",
        "do not contact me",
    ):
        return "opt_out"
    if any(
        term in msg
        for term in (
            "not interested",
            "don't want a demo",
            "do not want a demo",
            "no demo",
        )
    ):
        return "declined"
    if msg.strip(" .!?") in ("yes", "yes please", "ஆம்"):
        return "interested"
    if (
        "do not call" in msg
        or "don't call" in msg
        or "stop messaging" in msg
        or "stop calling" in msg
    ):
        return "opt_out"
    if "call back" in msg or "call me" in msg or "callback" in msg:
        return "callback"
    if msg.strip(" .!?") in ("no", "no thanks", "no thank you"):
        return "declined"
    if any(
        x in msg
        for x in (
            "not interested",
            "not looking",
            "do not",
            "don’t",
            "don't",
            "never",
            "no longer",
            "don't call",
        )
    ):
        return "unknown"
    if "demo" in msg or "interested" in msg:
        return "interested"
    return "unknown"


def operator_template_allowed(s, lead):
    if s.one("SELECT lead FROM consent WHERE lead=?", (lead["id"],)) or session_open(s, lead):
        return True
    # Limit synced history to a recent, real customer reply for this sender.
    # Never use history to create standing consent or start a workflow.
    return tel.wa_trial() and bool(s.one(
        """SELECT sid FROM wa_history WHERE lead=? AND sender=? AND incoming
           AND created>? AND created<=? AND left(lower(trim(body)),5) != 'join '
           AND trim(body) NOT IN ('','[No text]') LIMIT 1""",
        (lead["id"],tel.wa_sender(),time.time()-86400,time.time())
    ))


def session_open(s, lead):
    return bool(
        s.one(
            "SELECT sid FROM inbound_wa WHERE phone=? AND created>? LIMIT 1",
            (lead["phone"], time.time() - 86400),
        )
    )


def may_call(s, lead):
    if not tel.voice():
        return False
    row = s.one(
        "SELECT payload FROM events WHERE lead=? AND kind='lead_created'", (lead["id"],)
    )
    return bool(row and json.loads(row["payload"]).get("preferred") != "whatsapp")


def config_for(s,lead):
    return Config.model_validate_json(s.one("SELECT rules FROM workflows WHERE id=?",(lead["workflow"],))["rules"])


def sales_task(s,lead,ref,note,owner=None):
    cfg=config_for(s,lead)
    owner=owner or lead["owner"] or cfg.representatives.get(lead["team"]) or lead["team"]+" desk"
    s.execute("""INSERT INTO sales_tasks VALUES(?,?,?,'Open',?) ON CONFLICT(lead)
        DO UPDATE SET status='Open',owner=excluded.owner,note=excluded.note""",(uid(),lead["id"],owner,note))
    s.execute("UPDATE leads SET owner=? WHERE id=?",(owner,lead["id"]))
    log(s,lead,ref,note+" • assigned to "+owner)


def watch_inactivity(s,lead,ref):
    cfg=config_for(s,lead)
    if cfg.auto_reactivation:
        s.execute("UPDATE actions SET state='cancelled' WHERE lead=? AND kind='inactivity_timer' AND state='pending'",(lead["id"],))
        schedule(s,lead,ref,"inactivity_timer",clock(lead)+cfg.inactivity_minutes*60,0,{})


def process_event(s, lead, e):
    p = json.loads(e["payload"])
    trigger = intent(e["kind"], p)
    from . import agent

    greeting = e["kind"] == "whatsapp_reply" and p.get("text", "").lower().strip(
        " .!"
    ) in (
        "hi",
        "hello",
        "hello grownest",
        "hi grownest",
        "hello grownest, please continue my enquiry",
    )
    if (
        trigger != "opt_out"
        and not lead["opted_out"]
        and lead["control"] == "active"
        and tel.live()
        and agent.connected()
    ):
        if e["source"] == "twilio_whatsapp" and not greeting:
            history = s.all(
                "SELECT payload FROM events WHERE lead=? AND received<? AND kind IN ('lead_created','whatsapp_reply','call_result') ORDER BY received DESC LIMIT 3",
                (lead["id"], e["received"]),
            )
            context = " | ".join(
                json.loads(r["payload"]).get("text")
                or json.loads(r["payload"]).get("question", "")
                for r in reversed(history)
            )
            label = agent.classify(p.get("text", ""), context)
            if label != "unknown" and trigger != "declined":
                trigger = label
            log(
                s,
                lead,
                e["id"],
                agent.provider() + " intent: " + label + " • decision: " + trigger,
            )
        elif trigger == "lead_created" and p.get("question"):
            label = agent.classify(p["question"])
            log(s, lead, e["id"], agent.provider() + " enquiry intent: " + label)
            if label in ("declined", "opt_out"):
                trigger = label
    key = lead["id"]

    def done(reason):
        s.execute("UPDATE events SET state='processed' WHERE id=?", (e["id"],))
        log(s, lead, e["id"], reason)

    if (
        e["kind"] == "whatsapp_reply"
        and lead["phase"] == "Calling"
        and e["occurred"] >= lead["last_intent"]
    ) or trigger == "opt_out":
        receipt = s.one(
            "SELECT r.sid FROM receipts r JOIN actions a ON a.id=r.action WHERE a.lead=? AND a.kind IN ('call','callback') ORDER BY a.created DESC LIMIT 1",
            (key,),
        )
        if receipt and tel.live():
            log(s, lead, e["id"], tel.end_call(receipt["sid"]))
    if trigger == "opt_out":
        if tel.live():
            s.execute(
                "INSERT INTO blocked_phones VALUES(?,?) ON CONFLICT(phone) DO NOTHING",
                (lead["phone"], time.time()),
            )
        cancel_pending(s, lead, e["id"])
        s.execute(
            "UPDATE events SET state='pending' WHERE lead=? AND state='held'", (key,)
        )
        s.execute("UPDATE sales_tasks SET status='Closed' WHERE lead=?", (key,))
        s.execute(
            "UPDATE leads SET opted_out=1,phase='Closed',crm='Opted out',control='cancelled' WHERE id=?",
            (key,),
        )
        done("Opt-out received. Automated outreach closed.")
        return
    if lead["control"] == "cancelled" or lead["opted_out"]:
        done("Recorded after cancellation")
        return
    if (
        e["kind"] == "whatsapp_reply"
        and lead["phase"] == "Closed"
        and not lead["opted_out"]
    ):
        phase(s, lead, "Review")
        done("New message after closure • review required")
        return
    if e["kind"] == "inactive" and (lead["phase"] != "Waiting" or not config_for(s,lead).auto_reactivation):
        done("Expired inactivity timer ignored after customer response")
        return
    if e["kind"] == "call_result":
        call = s.one(
            "SELECT * FROM interactions WHERE action=? AND lead=? AND kind='call'",
            (p.get("call_id", ""), key),
        )
        if not call:
            done("Unmatched call attempt. Retained for review.")
            return
        latest = s.one(
            "SELECT action FROM interactions WHERE lead=? AND kind='call' ORDER BY created DESC LIMIT 1",
            (key,),
        )
        if lead["phase"] != "Calling" or latest["action"] != call["action"]:
            done(
                "Late call result retained. Current customer decision takes precedence."
            )
            return
    if greeting and lead["phase"] == "Waiting" and tel.live():
        if s.one(
            "SELECT action FROM interactions WHERE lead=? AND kind IN ('welcome','followup')",
            (key,),
        ):
            done("Chat already acknowledged")
            return
        if s.one("SELECT lead FROM consent WHERE lead=?", (key,)):
            cfg = Config.model_validate_json(
                s.one("SELECT rules FROM workflows WHERE id=?", (lead["workflow"],))[
                    "rules"
                ]
            )
            cancel_pending(s, lead, e["id"])
            schedule(
                s,
                lead,
                e["id"],
                "welcome",
                clock(lead),
                2,
                {"inactivity": cfg.inactivity_minutes},
            )
            done("Customer opened WhatsApp • acknowledgement queued")
            return
    if lead["phase"] == "Closed" or (
        lead["phase"] == "Interested"
        and trigger in ("no_answer", "inactive", "interested")
    ):
        done("Current CRM state already resolves this event")
        return
    if e["kind"] in ("call_result", "whatsapp_reply"):
        if e["occurred"] < lead["last_intent"] and not (
            e["kind"] == "whatsapp_reply"
            and lead["phase"] == "Waiting"
            and e["occurred"] >= lead["created"]
        ):
            done("Older customer intent retained without changing state")
            return
        s.execute("UPDATE leads SET last_intent=? WHERE id=?", (e["occurred"], key))
    cfg = Config.model_validate_json(
        s.one("SELECT rules FROM workflows WHERE id=?", (lead["workflow"],))["rules"]
    )
    rule = next(
        (
            r
            for r in cfg.rules
            if r.trigger == trigger
            and r.phase in ("*", lead["phase"])
            and (not r.product or r.product == lead["product"])
            and (not r.language or r.language == lead["language"])
        ),
        None,
    )
    cancel_pending(s, lead, e["id"])
    if trigger in ("declined", "callback", "unknown"):
        s.execute("UPDATE sales_tasks SET status='Closed' WHERE lead=?", (key,))
    if not rule:
        phase(s, lead, "Review")
        done("No matching rule. Routed for manual review.")
        return
    due = clock(lead) + rule.delay_minutes * 60
    action = rule.action
    if tel.live() and action in ("call", "callback") and not may_call(s, lead):
        if trigger == "lead_created":
            action = "welcome"
        else:
            action = "review"
            log(
                s,
                lead,
                e["id"],
                "Voice unavailable or WhatsApp only • manual callback review",
            )
    if action == "callback":
        if p.get("callback_at"):
            due = float(p["callback_at"])
        elif "tomorrow at 10 am" in p.get("text", "").lower():
            due = (
                (datetime.fromtimestamp(e["occurred"], IST) + timedelta(days=1))
                .replace(hour=10, minute=0, second=0, microsecond=0)
                .timestamp()
            )
        elif rule.delay_minutes == 0:
            phase(s, lead, "Review")
            if cfg.auto_reminders:
                schedule(s,lead,e["id"],"sales_reminder",clock(lead)+cfg.reminder_minutes*60,0,{"note":"Confirm callback time"})
            done("Callback needs a confirmed time. Routed for manual review.")
            return
    phase(
        s,
        lead,
        {
            "welcome": "Waiting",
            "call": "Calling",
            "followup": "Waiting",
            "reactivate": "Nurturing",
            "callback": "Callback",
            "handoff": "Interested",
            "review": "Review",
            "finish": "Closed",
        }[action],
    )
    if action=="review" and cfg.auto_reminders and trigger in ("unknown","callback"):
        schedule(s,lead,e["id"],"sales_reminder",clock(lead)+cfg.reminder_minutes*60,0,{"note":"Confirm callback time" if trigger=="callback" else "Review customer response"})
    if action not in ("review", "finish"):
        schedule(
            s,
            lead,
            e["id"],
            action,
            due,
            rule.retries,
            {
                "inactivity": cfg.inactivity_minutes,
                "owner": cfg.representatives.get(lead["team"], lead["team"] + " desk"),
            },
        )
    done(f"Rule {trigger} → {action} ({lead['workflow']})")


REMOTE = {
    "welcome",
    "confirmation",
    "call",
    "callback",
    "followup",
    "reactivate",
    "operator_reply",
}


def dispatch(s, lead, a, claimed=False):
    key = lead["id"]
    if lead["control"] != "active" or lead["opted_out"]:
        return
    kind = a["kind"]
    p = json.loads(a["payload"])
    if kind in REMOTE and (not tel.live() or lead["request_id"].startswith("sample-")):
        s.execute(
            "UPDATE actions SET state='offline',error='Local only. No provider request.' WHERE id=?",
            (a["id"],),
        )
        phase(s, lead, "Review")
        log(s, lead, a["id"], "Local mode • " + kind + " withheld")
        return
    if tel.live() and kind in REMOTE:
        if not claimed:
            log(s, lead, a["id"], "Reserved " + kind + " for Twilio")
            s.execute(
                "UPDATE actions SET state='uncertain',error='Reserved for provider dispatch' WHERE id=?",
                (a["id"],),
            )
            return True
        if s.one("SELECT phone FROM blocked_phones WHERE phone=?", (lead["phone"],)):
            log(s, lead, a["id"], "Delivery cancelled after opt-out")
            s.execute(
                "UPDATE actions SET state='cancelled',error='Address opted out' WHERE id=?",
                (a["id"],),
            )
            return
        if kind in ("call", "callback") and not may_call(s, lead):
            phase(s, lead, "Review")
            s.execute(
                "UPDATE actions SET state='cancelled',error='Voice disabled' WHERE id=?",
                (a["id"],),
            )
            log(s, lead, a["id"], "Voice disabled")
            return
        if tel.wa_trial() and kind in ("welcome","followup","reactivate","confirmation") and not tel.template(kind):
            if kind in ("welcome","followup"):
                watch_inactivity(s,lead,a["id"])
                if kind=="followup": sales_task(s,lead,a["id"],"Follow up after missed call")
            elif kind=="reactivate":
                sales_task(s,lead,a["id"],"Reactivate inactive customer")
            reason = "Try out WhatsApp requires a template. Send it from the inbox."
            s.execute("UPDATE actions SET state='cancelled',error=? WHERE id=?", (reason,a["id"]))
            log(s,lead,a["id"],reason)
            return
        if (
            kind in ("welcome", "followup", "reactivate")
            and not tel.template(kind)
            and not session_open(s, lead)
        ):
            if kind=="reactivate": sales_task(s,lead,a["id"],"Reactivate inactive customer")
            else:
                watch_inactivity(s,lead,a["id"])
                if kind=="followup": sales_task(s,lead,a["id"],"Follow up after missed call")
            reason = "Awaiting a customer WhatsApp message • no active 24h window or approved template"
            s.execute(
                "UPDATE actions SET state='cancelled',error=? WHERE id=?",
                (reason, a["id"]),
            )
            phase(s, lead, "Review" if kind == "reactivate" else "Waiting")
            log(s, lead, a["id"], reason)
            return
        if kind == "operator_reply" and lead["phase"] == "Calling":
            s.execute("UPDATE actions SET state='cancelled' WHERE id=?", (a["id"],))
            log(s, lead, a["id"], "Operator reply suppressed during call")
            return
        if kind == "operator_reply" and p.get("template_sid"):
            tpl = tel.inbox_template()
            allowed = tpl and tpl["sid"] == p["template_sid"] and operator_template_allowed(s, lead)
        elif kind == "operator_reply":
            allowed = s.one(
                "SELECT sid FROM inbound_wa WHERE phone=? AND created>? LIMIT 1",
                (lead["phone"], time.time() - 86400),
            )
        else:
            allowed = s.one("SELECT lead FROM consent WHERE lead=?", (key,))
        if not allowed:
            phase(s, lead, "Review")
            s.execute(
                "UPDATE actions SET state='cancelled',error='Consent or messaging window unavailable' WHERE id=?",
                (a["id"],),
            )
            log(s, lead, a["id"], "Delivery suppressed by channel eligibility check")
            return
    if kind == "inactivity_timer":
        ingest(s, key, a["id"] + ".event", "inactive", {}, clock(lead), "scheduler")
    elif kind == "handoff":
        sales_task(s,lead,a["id"],"Contact customer about their enquiry",p["owner"])
    elif kind == "sales_reminder":
        sales_task(s,lead,a["id"],p["note"])
    else:
        body = {
            "welcome": "Thanks for contacting GrowNest! Would you like a demo or help with a question? Reply STOP to opt out.",
            "confirmation": "Booking confirmation " + p.get("slot", ""),
            "operator_reply": p.get("body", ""),
            "call": "Outbound AI call requested",
            "callback": "Scheduled callback requested",
            "followup": "We missed you. When is a good time to talk?",
            "reactivate": "Still interested? Reply to continue your enquiry.",
        }[kind]

        channel = "voice" if kind in ("call", "callback") else "whatsapp"
        try:
            if tel.live():
                if tel.template(kind):
                    body = "Approved " + kind + " template"
                sid = tel.deliver(a, lead, body)
                s.execute(
                    "INSERT INTO receipts VALUES(?,?,?,?) ON CONFLICT(action) DO UPDATE SET sid=excluded.sid,status=excluded.status,updated=excluded.updated",
                    (a["id"], sid, "accepted", time.time()),
                )

        except Retryable as exc:
            n = a["attempts"] + 1
            state = "pending" if n < a["max_attempts"] else "failed"
            s.execute(
                "UPDATE actions SET state=?,attempts=?,due=?,error=? WHERE id=?",
                (state, n, clock(lead) + min(300, 5 * 2**n), str(exc), a["id"]),
            )
            log(s, lead, a["id"], f"Rate limited on attempt {n}: {state}")
            return
        except (DeliveryUncertain, Rejected) as exc:
            state = "uncertain" if isinstance(exc, DeliveryUncertain) else "failed"
            s.execute(
                "UPDATE actions SET state=?,attempts=attempts+1,error=? WHERE id=?",
                (state, str(exc), a["id"]),
            )
            log(s, lead, a["id"], f"Delivery {state}: {exc}")
            return
        source = "Twilio"
        body = f"[{source}] {body}"
        s.execute(
            "INSERT INTO interactions VALUES(?,?,?,?,?) ON CONFLICT(action) DO NOTHING",
            (a["id"], key, "call" if kind == "callback" else kind, body, clock(lead)),
        )
        if kind == "callback":
            phase(s, lead, "Calling")
        if kind in ("followup","welcome"):
            watch_inactivity(s,lead,a["id"])
        if kind=="operator_reply" and lead["phase"] in ("New","Waiting","Review","Nurturing"):
            phase(s,lead,"Waiting")
            watch_inactivity(s,lead,a["id"])
    s.execute(
        "UPDATE actions SET state='done',attempts=attempts+1,error='' WHERE id=?",
        (a["id"],),
    )
    log(s, lead, a["id"], f"Executed {kind}")


def ready_leads(limit=100):
    now = time.time()
    with transaction(False) as s:
        ids = s.all(
            """SELECT DISTINCT e.lead FROM events e JOIN leads l ON l.id=e.lead
          WHERE e.state='pending' AND (l.control!='paused' OR e.kind='whatsapp_reply') LIMIT ?""",
            (limit,),
        )
        jobs = s.all(
            """SELECT DISTINCT a.lead FROM actions a JOIN leads l ON l.id=a.lead
          WHERE a.state='pending' AND l.control='active' AND a.due<=? LIMIT ?""",
            (now, limit),
        )
    return list(dict.fromkeys(r["lead"] for r in ids + jobs))


def tick(limit=100, only=None):
    worked = 0
    reserved = []
    for key in [only] if only else ready_leads(limit):
        with transaction() as s:
            lead = locked(s, key)
            for e in s.all(
                "SELECT * FROM events WHERE lead=? AND state='pending' ORDER BY received,id",
                (key,),
            ):
                if (
                    lead["control"] == "paused"
                    and intent(e["kind"], json.loads(e["payload"])) != "opt_out"
                ):
                    s.execute("UPDATE events SET state='held' WHERE id=?", (e["id"],))
                    continue
                process_event(s, lead, e)
                lead = locked(s, key)
                worked += 1
            if lead["control"] == "active":
                for a in s.all(
                    "SELECT * FROM actions WHERE lead=? AND state='pending' AND due<=? ORDER BY due,id",
                    (key, clock(lead)),
                ):
                    if dispatch(s, lead, a):
                        seen = s.one(
                            "SELECT COUNT(*) AS n FROM events WHERE lead=?", (key,)
                        )["n"]
                        reserved.append((key, a["id"], seen))
                    worked += 1
    for key, aid, seen in reserved:
        with transaction() as s:
            lead = locked(s, key)
            a = s.one("SELECT * FROM actions WHERE id=?", (aid,))
            if (
                a["state"] != "uncertain"
                or a["error"] != "Reserved for provider dispatch"
            ):
                continue
            if lead["control"] != "active" or s.one(
                "SELECT id FROM events WHERE lead=? AND state='pending' LIMIT 1", (key,)
            ):
                s.execute(
                    "UPDATE actions SET state=?,error='' WHERE id=?",
                    ("cancelled" if lead["control"] == "cancelled" else "pending", aid),
                )
            elif (
                s.one("SELECT COUNT(*) AS n FROM events WHERE lead=?", (key,))["n"]
                != seen
            ):
                s.execute(
                    "UPDATE actions SET state='cancelled',error='Superseded before dispatch' WHERE id=?",
                    (aid,),
                )
                log(s, lead, aid, "Suppressed after intervening event")
            else:
                dispatch(s, lead, a, claimed=True)
    return worked
