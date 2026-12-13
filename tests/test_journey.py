import time, os, pytest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from .private import isolated
from backend.api import control, Command, LeadInput
from backend.db import transaction
from backend.providers import Retryable
from backend.channel_routes import router
from twilio.request_validator import RequestValidator
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def engine():
    with isolated() as e:
        yield e


def capture(e, num):
    x = LeadInput(
        name="Test",
        phone=f"+120255501{num:02}",
        product="Website",
        language="English",
        request_id="submission-" + str(num),
        consented=True,
    )
    k = e.capture(x)
    assert e.capture(x) == k
    e.tick(only=k)
    return k


def query(k, q):
    with transaction() as s:
        return s.one(q, (k,))


def phase(k):
    return query(k, "select phase from leads where id=?")["phase"]


def call(k):
    return query(k, "select action from interactions where lead=? and kind='call'")[
        "action"
    ]


def due(e, k):
    with transaction() as s:
        s.execute("update actions set due=0 where lead=? and state='pending'", (k,))
    e.tick(only=k)


def receive(e, k, text="", offset=0):
    payload = dict(text=text) if text else dict(call_id=call(k), outcome="no_answer")
    with transaction() as s:
        e.ingest(
            s,
            k,
            e.uid(),
            "whatsapp_reply" if text else "call_result",
            payload,
            time.time() + offset,
            "test",
        )
    e.tick(only=k)


def test_race(engine):
    e = engine
    k = capture(e, 1)
    with ThreadPoolExecutor(2) as p:
        list(
            p.map(
                lambda text: receive(e, k, text, 0 if text else -5),
                ["", "I want a demo"],
            )
        )
    assert phase(k) == "Interested"
    assert query(k, "select count(*) n from sales_tasks where lead=?")["n"] == 1
    assert not query(k, "select id from actions where lead=? and state='pending'")
    receive(e, k, "Call me tomorrow at 10 AM", -10)
    assert phase(k) == "Interested"


def test_pause_resume_cancel(engine):
    e = engine
    k = capture(e, 2)
    control(k, Command(op="pause"))
    receive(e, k, "Call me tomorrow at 10 AM")
    assert phase(k) == "Calling"
    control(k, Command(op="resume"))
    e.tick(only=k)
    assert phase(k) == "Callback"
    control(k, Command(op="cancel"))
    due(e, k)
    assert query(k, "select count(*) n from interactions where lead=?")["n"] == 1


def test_reactivate(engine):
    e = engine
    k = capture(e, 3)
    receive(e, k)
    due(e, k)
    due(e, k)
    e.tick(only=k)
    assert phase(k) == "Nurturing"
    receive(e, k, "Interested")
    assert phase(k) == "Interested"


def test_retry(engine):
    with patch.object(engine.tel, "deliver", side_effect=Retryable()):
        k = capture(engine, 4)
        due(engine, k)
        due(engine, k)
    a = query(k, "select * from actions where lead=?")
    assert a["state"] == "failed" and a["attempts"] == 3
    control(k, Command(op="retry", action_id=a["id"]))
    engine.tick(only=k)
    assert call(k)


def test_twilio(engine):
    k = capture(engine, 5)
    app = FastAPI()
    app.include_router(router)
    c = TestClient(app)
    with patch.dict(
        os.environ,
        TWILIO_ACCOUNT_SID="ACtest",
        TWILIO_AUTH_TOKEN="test",
        TWILIO_WHATSAPP_FROM="+12025550190",
        PUBLIC_BASE_URL="https://example.org",
    ):

        def post(path, **data):
            data.update(AccountSid="ACtest")
            path = "/api/twilio/" + path
            sig = RequestValidator("test").compute_signature(
                "https://example.org" + path, data
            )
            r = c.post(path, data=data, headers={"X-Twilio-Signature": sig})
            assert r.status_code == 200, r.text
            return r

        aid = call(k)
        assert "<Gather" in post("voice/" + aid, CallSid="CA" + aid).text
        assert c.post("/api/twilio/whatsapp").status_code == 403
        for _ in range(2):
            post(
                "whatsapp",
                From="whatsapp:+12025550105",
                To="whatsapp:+12025550190",
                Body="I'd like a demo",
                MessageSid="SMtest",
            )
        engine.tick(only=k)
        post("status/" + aid, CallSid="CA" + aid, CallStatus="no-answer")
        engine.tick(only=k)
        assert phase(k) == "Interested" and engine.tel.end_call.called
        assert (
            query(
                k,
                "select count(*) n from events where lead=? and kind='whatsapp_reply'",
            )["n"]
            == 1
        )
        control(k, Command(op="pause"))
        receive(engine, k, "STOP")
        assert phase(k) == "Closed"


def test_sandbox_without_voice_or_sids(engine):
    from backend.channel_routes import incoming
    from backend.api import reply_to_customer, OperatorReply
    from backend import agent

    e = engine
    with patch.dict(
        os.environ,
        CHANNEL_MODE="whatsapp",
        TWILIO_WHATSAPP_FROM="+12025550190",
        TWILIO_VOICE_FROM="",
        TWILIO_FOLLOWUP_SID="",
        TWILIO_REACTIVATION_SID="",
        AI_PROVIDER="gemini",
        GEMINI_API_KEY="mock",
    ):
        k = capture(e, 6)
        assert phase(k) == "Waiting"
        assert not query(k, "select action from interactions where lead=?")

        def inbound(sid, text):
            incoming(
                {
                    "To": "whatsapp:+12025550190",
                    "From": "whatsapp:+12025550106",
                    "MessageSid": sid,
                    "Body": text,
                }
            )
            e.tick(only=k)

        inbound("SM1", "Hello GrowNest, please continue my enquiry")
        inbound("SM1", "Hello GrowNest, please continue my enquiry")
        assert (
            query(
                k, "select count(*) n from interactions where lead=? and kind='welcome'"
            )["n"]
            == 1
        )
        with patch.object(
            agent, "gemini", return_value='{"intent":"interested"}'
        ) as ai:
            inbound("SM2", "unga team kitta pesanum")
            assert ai.called and phase(k) == "Interested"
        reply_to_customer(k, OperatorReply(id="reply-001", text="We can help."))
        e.tick(only=k)
        assert query(
            k, "select action from interactions where lead=? and kind='operator_reply'"
        )
        with transaction() as s:
            s.execute("update inbound_wa set created=0 where lead=?", (k,))
        from fastapi import HTTPException

        with pytest.raises(HTTPException):
            reply_to_customer(k, OperatorReply(id="reply-002", text="Test"))


def test_chat_first(engine):
    from backend.channel_routes import incoming

    e = engine
    with patch.dict(
        os.environ,
        CHANNEL_MODE="twilio",
        TWILIO_WHATSAPP_FROM="+12025550190",
        TWILIO_VOICE_FROM="",
        TWILIO_FOLLOWUP_SID="",
        TWILIO_REACTIVATION_SID="",
    ):
        incoming(
            {
                "To": "whatsapp:+12025550190",
                "From": "whatsapp:+12025550107",
                "MessageSid": "SM3",
                "Body": "Hi",
            }
        )
        k = query("SM3", "select lead from inbound_wa where sid=?")["lead"]
        e.tick(only=k)
        assert capture(e, 7) == k
        assert query(
            k, "select action from interactions where lead=? and kind='welcome'"
        )
        assert not call_or_none(k)
        due(e, k)
        e.tick(only=k)
        assert phase(k) == "Nurturing"


def call_or_none(k):
    return query(k, "select action from interactions where lead=? and kind='call'")


def test_voice_enabled_customer_choice(engine):
    e = engine
    with patch.dict(os.environ, TWILIO_FOLLOWUP_SID="", TWILIO_REACTIVATION_SID=""):
        k = capture(e, 8)
        assert call(k)
        receive(e, k)
        due(e, k)
        assert not query(
            k, "select action from interactions where lead=? and kind='followup'"
        )
        k = e.capture(
            LeadInput(
                name="Test",
                phone="+12025550109",
                product="Website",
                language="English",
                request_id="submission-9",
                consented=True,
                preferred="whatsapp",
            )
        )
        e.tick(only=k)
        assert not call_or_none(k) and phase(k) == "Waiting"


def test_webhook_only_listener(engine):
    from backend.webhooks import app

    with TestClient(app) as client:
        assert client.get("/api/admin/workspace").status_code == 404
        assert client.post("/api/enquiries").status_code == 404
        assert client.get("/docs").status_code == 404
        with patch.dict(
            os.environ,
            TWILIO_AUTH_TOKEN="test",
            TWILIO_ACCOUNT_SID="ACtest",
            PUBLIC_BASE_URL="https://example.org",
            TWILIO_WHATSAPP_FROM="+12025550190",
            CHANNEL_MODE="whatsapp",
        ):
            path = "/api/twilio/whatsapp"
            data = {
                "AccountSid": "ACtest",
                "From": "whatsapp:+12025550110",
                "To": "whatsapp:+12025550190",
                "MessageSid": "SMhook",
                "Body": "Hi",
            }
            sig = RequestValidator("test").compute_signature(
                "https://example.org" + path, data
            )
            assert (
                client.post(
                    path, data=data, headers={"X-Twilio-Signature": sig}
                ).status_code
                == 200
            )
            assert client.post(path, data=data).status_code == 403
