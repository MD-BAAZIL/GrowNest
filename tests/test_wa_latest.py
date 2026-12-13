import os, time
from unittest.mock import patch
from .private import isolated
from .test_journey import capture
from backend import db,telephony as tel
from backend.api import detail,workspace,reply_to_customer,OperatorReply

def test_missing_mode_and_recent_synced_reply():
    pool=db.ConnectionPool(db.URL,min_size=1,open=False,kwargs={"row_factory":db.dict_row})
    sender="+17372212163"
    with patch.object(db,"pool",pool), isolated() as e, patch.dict(os.environ,CHANNEL_MODE="whatsapp",TWILIO_WHATSAPP_MODE="",TWILIO_INBOX_SID="",TWILIO_INBOX_TEXT="",TWILIO_WHATSAPP_FROM=sender):
        k=capture(e,49)
        d=detail(k)
        assert d["wa"]["trial"] and d["wa"]["template"]["sid"]==tel.TRIAL_REMINDER and d["wa"]["can_template"]
        with db.transaction() as s:
            s.execute("DELETE FROM consent WHERE lead=?",(k,))
            for sid,body,age in [("a","join twilio-trial",200),("b","Hi",87000)]:
                s.execute("INSERT INTO wa_history VALUES(?,?,?,?,true,?,'received')",(sid,k,sender,time.time()-age,body))
        assert not detail(k)["wa"]["can_template"]
        with db.transaction() as s:
            s.execute("UPDATE wa_history SET created=? WHERE sid='b'",(time.time()-90,))
        d=detail(k)
        assert d["wa"]["can_template"] and not d["wa"]["open"]
        assert workspace()["leads"][0]["body"]=="Hi"
        reply_to_customer(k,OperatorReply(id="hello-trial",template_sid=tel.TRIAL_REMINDER))
        e.tick(only=k)
        assert any(i["kind"]=="operator_reply" for i in detail(k)["interactions"])
        with patch.dict(os.environ,TWILIO_WHATSAPP_MODE="sandbox"):
            assert not tel.wa_trial()
