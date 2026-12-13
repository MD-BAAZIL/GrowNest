"""User-initiated contact export. Tokens live only in the signed-in server session."""
import time, threading
from typing import Literal
import httpx
from fastapi import HTTPException, APIRouter, Request
from pydantic import BaseModel, SecretStr
from .db import transaction
from . import engine as en

router = APIRouter()
Provider = Literal["hubspot","zoho"]
hosts = {"in":"www.zohoapis.in","us":"www.zohoapis.com","eu":"www.zohoapis.eu","au":"www.zohoapis.com.au"}
sessions = {}
mutex = threading.Lock()


class Connection(BaseModel):
    token: SecretStr
    region: Literal["in","us","eu","au"]="in"


def session(req):
    import hashlib
    return hashlib.sha256(req.cookies["gn_admin"].encode()).hexdigest()


def clear(req):
    with mutex:
        for p in ("hubspot","zoho"):
            sessions.pop((session(req),p), None)


def cleanup():
    with mutex:
        for key, value in list(sessions.items()):
            if value[2] <= time.time():
                del sessions[key]


def contact_api(provider, token, region, lead=None):
    hub = provider=="hubspot"
    base = "https://api.hubapi.com/crm/v3/objects/contacts" if hub else "https://"+hosts[region]+"/crm/v8/Contacts"
    headers = {"Authorization":("Bearer " if hub else "Zoho-oauthtoken ")+token}
    try:
        if lead is None:
            params={"limit":1,"properties":"email"} if hub else {"fields":"Email","per_page":1}
            res=httpx.get(base,params=params,headers=headers,timeout=10)
        else:
            email=lead["email"].strip().lower()
            parts=lead["name"].strip().rsplit(" ",1)
            first,last=(parts[0],parts[1]) if len(parts)==2 else ("",parts[0])
            if hub:
                props={"email":email,"lastname":last,"phone":lead["phone"]}
                if first: props["firstname"]=first
                body={"inputs":[{"idProperty":"email","id":email,"properties":props}]}
            else:
                props={"Email":email,"Last_Name":last,"Phone":lead["phone"]}
                if first: props["First_Name"]=first
                body={"data":[props],"duplicate_check_fields":["Email"]}
            res=httpx.post(base+("/batch/upsert" if hub else "/upsert"),headers=headers,json=body,timeout=12)
        if res.status_code in (401,403):
            raise HTTPException(409,"Check the CRM region, access token and contact permissions.")
        if not res.is_success:
            raise HTTPException(502,f"CRM returned HTTP {res.status_code}. Check permissions and required contact fields.")
        if lead is None:
            if res.status_code!=204 and not isinstance(res.json().get("results" if hub else "data"),list):
                raise ValueError
            return
        out=res.json()
        if hub:
            record=out["results"][0]["id"]
        else:
            item=out["data"][0]
            if item["status"]!="success": raise ValueError
            record=item["details"]["id"]
        if not record: raise ValueError
        return str(record)
    except (httpx.HTTPError,ValueError,KeyError,IndexError,TypeError,AttributeError):
        raise HTTPException(502,"CRM did not confirm the operation. Check the CRM before retrying.") from None


@router.get("/crm")
def status(req:Request):
    cleanup()
    with mutex:
        return {p:{"region":v[1],"expires":v[2]} for (sid,p),v in sessions.items() if sid==session(req)}


@router.post("/crm/{provider}/connect")
def connect(req:Request,provider:Provider,data:Connection):
    token=data.token.get_secret_value().strip()
    if not token or not token.isascii() or not token.isprintable() or len(token)>4096:
        raise HTTPException(422,"Enter a valid CRM access token")
    contact_api(provider,token,data.region)
    with mutex:
        sessions[(session(req),provider)]=(token,data.region,time.time()+3600)
    return status(req)


@router.post("/crm/{provider}/disconnect")
def disconnect(req:Request,provider:Provider):
    with mutex:
        sessions.pop((session(req),provider),None)
    return status(req)


@router.post("/crm/{provider}/sync/{key}")
def sync(req:Request,provider:Provider,key:str):
    cleanup()
    with mutex:
        connection=sessions.get((session(req),provider))
    if not connection:
        raise HTTPException(409,"Connect the CRM again.")
    with transaction(False) as s:
        lead=s.one("SELECT * FROM leads WHERE id=?",(key,))
        if not lead or lead["request_id"].startswith("sample-") or lead["opted_out"] or lead["control"]=="cancelled" or s.one("SELECT phone FROM blocked_phones WHERE phone=?",(lead["phone"],)):
            raise HTTPException(409,"Select a real contact who has not opted out.")
        if not lead["email"].strip():
            raise HTTPException(422,"An email address is required to match the CRM contact.")
    record=contact_api(provider,connection[0],connection[1],lead)
    with transaction() as s:
        row=en.locked(s,key)
        en.log(s,row,en.uid(),("HubSpot" if provider=="hubspot" else "Zoho CRM")+" · contact synced · "+record)
    return {"record":record}
