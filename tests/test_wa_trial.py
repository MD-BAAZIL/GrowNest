import os
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from fastapi import HTTPException
from .private import isolated
from .test_journey import capture
from backend import db,telephony as tel
from backend.api import detail,sync_twilio,reply_to_customer,OperatorReply

def test_trial_first_message():
    pool=db.ConnectionPool(db.URL,min_size=1,open=False,kwargs={"row_factory":db.dict_row})
    sender="+12025550190"
    phone="+12025550148"
    sid="HXfe5ab5f00277942d4d4200328b4d403c"
    with patch.object(db,"pool",pool),isolated() as e,patch.dict(os.environ,TWILIO_WHATSAPP_MODE="trial",TWILIO_INBOX_SID=sid,TWILIO_WHATSAPP_FROM=sender),patch.object(tel,"client") as provider:
        k=capture(e,48)
        assert detail(k)["lead"]["phase"]=="Calling"
        c=provider.return_value
        c.calls.return_value.fetch.return_value.status="in-progress"
        def messages(from_,to,limit):
            received = from_=="whatsapp:"+phone
            return [SimpleNamespace(from_=from_,to=to,sid="SM"+str(received),body="Hi" if received else "Reminder",status="received" if received else "delivered",date_sent=datetime.now(timezone.utc))]
        c.messages.list.side_effect=messages
        sync_twilio(k)
        req=OperatorReply(id="trial-test",template_sid=sid)
        with pytest.raises(HTTPException):
            reply_to_customer(k,req)
        c.calls.return_value.fetch.return_value.status="completed"
        sync_twilio(k)
        d=detail(k)
        assert d["lead"]["phase"]=="Review"
        assert len(d["wa"]["history"])==2 and d["wa"]["trial"] and not d["wa"]["open"]
        assert not c.messages.create.called
        with pytest.raises(HTTPException):
            reply_to_customer(k,OperatorReply(id="free-text",text="Hello"))
        for _ in range(2):reply_to_customer(k,req)
        e.tick(only=k)
        d=detail(k)
        assert len([i for i in d["interactions"] if i["kind"]=="operator_reply"])==1
        action=next(a for a in d["actions"] if a["kind"]=="operator_reply")
    with patch.dict(os.environ,TWILIO_WHATSAPP_MODE="trial",TWILIO_WHATSAPP_FROM=sender),patch.object(tel,"client") as client:
        tel.deliver(action,{"phone":phone},"preview")
        args=client.return_value.messages.create.call_args.kwargs
        assert args["content_sid"]==sid and "body" not in args and "content_variables" not in args
        assert args["from_"]=="whatsapp:"+sender and args["to"]=="whatsapp:"+phone
