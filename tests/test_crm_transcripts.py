import os
from unittest.mock import patch
from fastapi.testclient import TestClient
import httpx
from .private import isolated
from .test_journey import capture
from backend import api,db,agent,connectors

def test_crm_and_transcripts():
    pool=db.ConnectionPool(db.URL,min_size=1,open=False,kwargs={"row_factory":db.dict_row})
    with patch.object(db,"pool",pool), isolated() as engine,patch.dict(os.environ,ADMIN_PASSWORD="test-password-only",ADMIN_USERNAME="admin"):
        key=capture(engine,53)
        with db.transaction() as s:
            s.execute("UPDATE leads SET email='signup@example.org' WHERE id=?",(key,))
        client=TestClient(api.app,headers={"X-GrowNest-Console":"1"})
        assert client.get("/api/admin/crm").status_code==401
        assert client.post("/api/login",json={"username":"admin","password":"test-password-only"}).is_success
        root="/api/admin/leads/"+key
        detail=client.get(root).json()
        action=detail["interactions"][0]["action"]
        assert "settings" not in client.get("/api/admin/workspace").json()
        for provider in ("hubspot","zoho"):
            url="/api/admin/crm/"+provider
            hub=provider=="hubspot"
            result={"results":[{"id":"45"}]} if hub else {"data":[{"status":"success","details":{"id":"45"}}]}
            with patch.object(connectors.httpx,"get",return_value=httpx.Response(200,json=result)),patch.object(connectors.httpx,"post",return_value=httpx.Response(200,json=result)) as send:
                res=client.post(url+"/connect",json={"token":"fake-local-crm","region":"in"})
                assert provider in res.json() and "fake-local-crm" not in res.text
                assert not send.called
                res=client.post(url+"/sync/"+key)
                assert res.json()["record"]=="45"
                sent=send.call_args.kwargs["json"]
                assert "signup@example.org" in str(sent) and "transcript" not in str(sent)
                assert client.post(url+"/disconnect").json()=={}
                assert client.post(url+"/sync/"+key).status_code==409
        files={"audio":("test.wav",b"RIFF0000WAVE"+bytes(100),"audio/wav")}
        with patch.dict(os.environ,AI_PROVIDER="gemini",GEMINI_API_KEY="test"),patch.object(agent,"gemini",return_value="Agent: Hi") as ai:
            res=client.post(root+"/transcribe",data={"action":action,"permission":"false"},files=files)
            assert res.status_code==422 and not ai.called
            res=client.post(root+"/transcribe",data={"action":action,"permission":"true"},files=files)
            assert res.json()["text"]=="Agent: Hi"
            assert ai.call_args.kwargs["audio"]["mimeType"]=="audio/wav"
        assert not client.get(root).json()["transcripts"]
        data={"action":action,"revision":0,"text":"Reviewed conversation"}
        for _ in range(2): assert client.post(root+"/transcript",json=data).is_success
        data["text"]="other"
        assert client.post(root+"/transcript",json=data).status_code==409
        assert client.get(root).json()["transcripts"][0]["revision"]==1
        assert client.get("/api/admin/workspace").json()["calls"][0]["transcript"]=="Reviewed conversation"
