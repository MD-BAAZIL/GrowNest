"""Session-scoped public assistant with durable request limits."""

import hashlib, time
from fastapi import HTTPException
from .db import transaction


def limit(key, cap, seconds):
    now = time.time()
    bucket = hashlib.sha256(f"{int(now // seconds)}:{key}".encode()).hexdigest()
    with transaction() as s:
        s.execute("DELETE FROM quotas WHERE expires<?", (now,))
        row = s.one(
            """INSERT INTO quotas VALUES(?,1,?) ON CONFLICT(bucket) DO UPDATE SET hits=quotas.hits+1 RETURNING hits""",
            (bucket, now + seconds),
        )
    if row["hits"] > cap:
        raise HTTPException(429, "Usage limit reached. Please try again later.")


def address(req):
    return req.client.host if req.client else "local"


def enquiry_limits(ip, phone):
    import os
    from .telephony import trial_map
    # Only opt in for the local development API. Leave login quotas untouched.
    if ip in ("127.0.0.1", "::1") and os.getenv("LOCAL_UNLIMITED_ENQUIRIES", "").strip().lower() == "true":
        return []
    cap = int(os.getenv("TRIAL_ENQUIRIES_PER_DAY","3"))
    testing = phone in trial_map() and cap > 3
    return [
        ("intake:"+ip,int(os.getenv("MAX_ENQUIRIES_HOUR","1200")),3600,"Website hourly"),
        (("test-destination:" if testing else "destination:")+phone,
         cap if testing else 3,86400,"Trial number daily" if testing else "Phone daily"),
        ("calls-total",int(os.getenv("MAX_ENQUIRIES_HOUR","100")),3600,"Workspace hourly")
    ]


def quota_key(key, seconds, now):
    slot = int(now // seconds)
    return hashlib.sha256(f"{slot}:{key}".encode()).hexdigest(), (slot+1)*seconds


def count_enquiry(s, ip, phone):
    """Count only accepted new submissions, in the same transaction as the lead."""
    import math
    from datetime import datetime, timezone, timedelta
    now=time.time()
    for key,cap,seconds,label in enquiry_limits(ip,phone):
        bucket,reset=quota_key(key,seconds,now)
        row=s.one("""INSERT INTO quotas VALUES(?,1,?) ON CONFLICT(bucket)
                     DO UPDATE SET hits=quotas.hits+1 RETURNING hits""",(bucket,reset))
        if row["hits"]>cap:
            when=datetime.fromtimestamp(reset,timezone(timedelta(hours=5,minutes=30))).strftime("%d %b %Y, %I:%M %p IST")
            raise HTTPException(429,f"{label} limit ({cap}) reached. Retry after {when}.",
                                headers={"Retry-After":str(max(1,math.ceil(reset-now)))})
