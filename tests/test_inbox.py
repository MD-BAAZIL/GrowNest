import os, json
from unittest.mock import patch
import pytest
from fastapi import HTTPException
from .private import isolated
from .test_journey import capture
from backend.api import detail, reply_to_customer, OperatorReply
from backend.channel_routes import incoming, status
from backend import telephony as tel

def test_inbox():
    sender="+12025550190"
    phone="+12025550147"
    sid="HX"+"a"*32
    from backend import db
    pool=db.ConnectionPool(db.URL,min_size=1,open=False,kwargs={"row_factory":db.dict_row})
    with patch.object(db,"pool",pool), isolated() as e, patch.dict(os.environ, CHANNEL_MODE="whatsapp",TWILIO_WHATSAPP_FROM=sender,TWILIO_INBOX_SID=sid,TWILIO_INBOX_TEXT="Appointment for {{1}} at {{2}}",PUBLIC_BASE_URL="https://example.org"):
        k=capture(e,47)
        w=detail(k)["wa"]
        assert not w["open"] and w["template"]["keys"]==["1","2"]
        with pytest.raises(HTTPException):
            reply_to_customer(k,OperatorReply(id="free-test",text="Hello"))
        with pytest.raises(HTTPException):
            reply_to_customer(k,OperatorReply(id="bad-input",template_sid=sid))
        req=OperatorReply(id="appt-test",template_sid=sid,variables={"1":"Sam","2":"10 AM"})
        for _ in range(2): reply_to_customer(k,req)
        e.tick(only=k)
        d=detail(k)
        assert len(d["interactions"])==1 and "Sam at 10 AM" in d["interactions"][0]["body"]
        r=d["receipts"][0]
        for state in ("delivered","sent","read"):
            status(r["action"],{"MessageSid":r["sid"],"MessageStatus":state})
        assert detail(k)["receipts"][0]["status"]=="read"
        for body in ("Hi","STOP"):
            incoming({"From":"whatsapp:"+phone,"To":"whatsapp:"+sender,"Body":body,"MessageSid":"SM"+body})
            e.tick(only=k)
            assert detail(k)["wa"]["open"]
            if body=="Hi":
                reply_to_customer(k,OperatorReply(id="open-test",text="Welcome"))
                e.tick(only=k)
                assert any("Welcome" in i["body"] for i in detail(k)["interactions"])
            else:
                with pytest.raises(HTTPException):
                    reply_to_customer(k,OperatorReply(id="stop-test",text="Welcome"))
        action=next(a for a in d["actions"] if a["kind"]=="operator_reply")
    with patch.dict(os.environ,TWILIO_WHATSAPP_FROM=sender),patch.object(tel,"client") as client:
        tel.deliver(action,{"phone":phone},"preview")
        args=client.return_value.messages.create.call_args.kwargs
        assert args["content_sid"]==sid and "body" not in args
        assert json.loads(args["content_variables"])==req.variables
        assert args["to"]=="whatsapp:"+phone
