"""Admin-only reconciliation. Imported history never triggers outbound actions."""
import time
from fastapi import HTTPException
from . import engine as en, telephony as tel
from .db import transaction

FINAL = {"completed","busy","failed","canceled","no-answer","cancelled"}

def latest_call(s, key):
    return s.one("""SELECT a.id,a.state,r.sid,r.status FROM actions a
        LEFT JOIN receipts r ON r.action=a.id WHERE a.lead=? AND a.kind IN ('call','callback')
        ORDER BY a.created DESC, a.due DESC LIMIT 1""",(key,))

def history(s,key,sender):
    return s.all("""SELECT h.created,h.body,h.incoming,h.status AS state FROM wa_history h
        WHERE h.lead=? AND h.sender=? AND NOT EXISTS(SELECT 1 FROM events e WHERE e.id=h.sid AND e.lead=h.lead AND e.kind='whatsapp_reply')
        AND NOT EXISTS(SELECT 1 FROM receipts r JOIN interactions i ON i.action=r.action WHERE r.sid=h.sid AND i.lead=h.lead) ORDER BY h.created DESC,h.sid""",(key,sender))

def sync(key):
    with transaction(False) as s:
        lead=s.one("SELECT * FROM leads WHERE id=?",(key,))
        if not lead or not tel.live() or lead["request_id"].startswith("sample-"):
            raise HTTPException(409,"Select a live customer")
        call=latest_call(s,key) if lead["phase"]=="Calling" else None
    sender=tel.wa_sender()
    customer="whatsapp:"+lead["phone"]
    business="whatsapp:"+sender
    client=tel.client()
    notes=[]
    terminal=None
    if call:
        if call["sid"]:
            try:
                state=client.calls(call["sid"]).fetch().status
                if state in FINAL:
                    terminal=state
                else:
                    notes.append("Call status: "+str(state))
            except Exception:
                notes.append("Call lookup failed. Check Twilio Voice logs.")
        elif call["state"] in ("failed","cancelled","offline"):
            terminal=call["state"]
        else:
            notes.append("Call pending or unconfirmed")
    elif lead["phase"]=="Calling":
        notes.append("No call record found")
    rows=[]
    for src,dst,incoming in [(customer,business,True),(business,customer,False)]:
        try:
            for m in client.messages.list(from_=src,to=dst,limit=50):
                if m.from_!=src or m.to!=dst or not m.sid:
                    continue
                when=m.date_sent or m.date_created
                if when:
                    rows.append((m.sid,key,sender,when.timestamp(),incoming,m.body or "[No text]",m.status or ""))
        except Exception as exc:
            notes.append(("Incoming" if incoming else "Outgoing")+" logs unavailable ("+str(getattr(exc,"code",None) or "check Twilio")+")")
    with transaction() as s:
        current=en.locked(s,key)
        if current["phone"]!=lead["phone"]:
            raise HTTPException(409,"Contact changed. Refresh.")
        if terminal and current["phase"]=="Calling" and current["control"]=="active" and latest_call(s,key)==call and not s.one(
            "SELECT id FROM events WHERE lead=? AND state='pending'",(key,)):
            if call["sid"]:
                s.execute("UPDATE receipts SET status=?,updated=? WHERE action=?",(terminal,time.time(),call["id"]))
            en.phase(s,current,"Review")
            en.log(s,current,call["id"],"Operator checked call • "+terminal+" • manual WhatsApp review")
            notes.append("Call ended · "+terminal)
        for sid,_,_,ts,incoming,body,state in rows:
            if incoming and en.intent("whatsapp_reply",{"text":body})=="opt_out":
                s.execute("INSERT INTO blocked_phones VALUES(?,?) ON CONFLICT DO NOTHING",(lead["phone"],ts))
            if not incoming:
                rank={"accepted":0,"queued":1,"sending":2,"sent":3,"delivered":4,"read":5,"undelivered":4,"failed":4}
                receipt=s.one("SELECT r.* FROM receipts r JOIN actions a ON a.id=r.action WHERE r.sid=? AND a.lead=?",(sid,key))
                if receipt and rank.get(state,-1)>rank.get(receipt["status"],0):
                    s.execute("UPDATE receipts SET status=?,updated=? WHERE action=?",(state,time.time(),receipt["action"]))
            s.execute("""INSERT INTO wa_history VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(lead,sid) DO UPDATE SET status=excluded.status,body=excluded.body""",
                (sid,key,sender,ts,incoming,body,state))
        notes.append(str(len(rows))+" Twilio messages checked")
        summary=" · ".join(notes)
        en.log(s,current,en.uid(),summary)
        return {"summary":summary}
