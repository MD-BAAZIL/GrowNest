from .private import isolated
from .test_journey import receive,due,capture,query
from backend import db
from unittest.mock import patch
import os

def test_sales_reminder_and_trial_inactivity():
    pool=db.ConnectionPool(db.URL,min_size=1,open=False,kwargs={"row_factory":db.dict_row})
    with patch.object(db,"pool",pool),isolated() as e,patch.dict(os.environ,TWILIO_WHATSAPP_MODE="trial",TWILIO_REACTIVATION_SID="",TWILIO_FOLLOWUP_SID=""):
        k=capture(e,63)
        receive(e,k,"Please explain")
        assert query(k,"select kind from actions where lead=? and state='pending'")["kind"]=="sales_reminder"
        due(e,k)
        assert query(k,"select note from sales_tasks where lead=?")["note"]=="Review customer response"
        receive(e,k,"I am interested")
        assert query(k,"select owner from leads where id=?")["owner"]=="Asha"
        k=capture(e,64)
        receive(e,k)
        due(e,k)
        due(e,k)
        e.tick(only=k)
        assert query(k,"select note from sales_tasks where lead=?")["note"]=="Reactivate inactive customer"
