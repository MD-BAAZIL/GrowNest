from .private import isolated
from concurrent.futures import ThreadPoolExecutor
import json, time, platform
from pathlib import Path
from backend.api import LeadInput

# Pool opens only after isolation is established.
with isolated() as e:
    from backend.db import transaction

    def submit(i):
        data = LeadInput(
            request_id=f"load-{i:06}",
            name=f"Test {i}",
            phone=f"+1555{i:07}",
            product="Website",
            language="English",
            consented=True,
        )
        t = time.perf_counter()
        k = e.capture(data)
        return k, 1000 * (time.perf_counter() - t)

    def advance(k):
        e.tick(only=k)

    def receive(item):
        i, (k, _) = item
        with transaction() as s:
            aid = s.one("select action from interactions where lead=?", (k,))["action"]
            call = (
                s,
                k,
                "late" + k,
                "call_result",
                dict(outcome="no_answer", call_id=aid),
                time.time() - 10,
                "test",
            )
            if i % 4 != 1:
                text = ["I want a demo", "", "Stop", "Call me tomorrow at 10 AM"][i % 4]
                e.ingest(
                    s,
                    k,
                    "wa" + k,
                    "whatsapp_reply",
                    dict(text=text),
                    time.time(),
                    "test",
                )
            if i % 4 in (0, 1):
                e.ingest(*call)
            if i % 4 == 0:
                assert not e.ingest(*call)
        advance(k)

    start = time.perf_counter()
    with ThreadPoolExecutor(16) as pool:
        results = list(pool.map(submit, range(1000)))
        intake = time.perf_counter() - start
        list(pool.map(advance, [x[0] for x in results]))
        list(pool.map(receive, enumerate(results)))
    elapsed = time.perf_counter() - start
    with transaction() as s:
        states = {
            i["phase"]: i["n"]
            for i in s.all("select phase,count(*) n from leads group by phase")
        }

        def n(q):
            return s.one("select count(*) n from " + q)["n"]

        checks = {
            "unique_calls": s.one(
                "select count(distinct lead) n from interactions where kind='call'"
            )["n"],
            "interactions": n("interactions"),
            "sales": n("sales_tasks"),
            "followups_due": n("actions where kind='followup' and state='pending'"),
            "callbacks_due": n("actions where kind='callback' and state='pending'"),
            "unprocessed": n("events where state!='processed'"),
            "errors": n("actions where state in ('failed','uncertain')"),
        }
        assert states == dict(Interested=250, Waiting=250, Closed=250, Callback=250), (
            states
        )
        assert list(checks.values()) == [1000, 1000, 250, 250, 250, 0, 0], checks
        report = dict(
            environment=platform.system()
            + " Python "
            + platform.python_version()
            + " PostgreSQL "
            + s.one("show server_version")["server_version"],
            scope="Direct engine calls, 16 threads, local PostgreSQL. Mocked provider, no network delivery or HTTP. Delayed jobs checked before due time.",
            leads=len(results),
            seconds=round(elapsed, 3),
            intake_seconds=round(intake, 3),
            capture_p95_ms=round(sorted(x[1] for x in results)[949], 2),
            duplicate_events_rejected=250,
            states=states,
            checks=checks,
        )
        print(report)
        Path("docs/load-results.json").write_text(json.dumps(report, indent=2))
