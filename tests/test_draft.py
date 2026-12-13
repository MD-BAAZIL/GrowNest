import os,time
from unittest.mock import patch
from .private import isolated
from .test_journey import capture
from backend import db, agent
from backend.api import gemini_draft,DraftRequest,detail

def test_review_draft():
    pool=db.ConnectionPool(db.URL,min_size=1,open=False,kwargs={"row_factory":db.dict_row})
    with patch.object(db,"pool",pool), isolated() as e, patch.dict(os.environ,CHANNEL_MODE="whatsapp",TWILIO_WHATSAPP_FROM="+12025550190",AI_PROVIDER="gemini"):
        k=capture(e,50)
        with db.transaction() as s:
            s.execute("INSERT INTO wa_history VALUES(?,?,?,?,true,?,'received')",("SMdraft",k,"+12025550190",time.time(),"Okey call +12025550150"))
        before=detail(k)
        with patch.dict(os.environ,GEMINI_API_KEY="test"),patch.object(agent,"gemini",return_value="Thanks!") as model:
            assert gemini_draft(k,DraftRequest(text="Thanks"))["text"]=="Thanks!"
            prompt=model.call_args.args[0][1]["content"]
            assert "Okey" in prompt and "+12025550150" not in prompt
        after=detail(k)
        assert before["actions"]==after["actions"] and before["interactions"]==after["interactions"]
