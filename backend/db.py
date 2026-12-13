import os
from contextlib import contextmanager
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

load_dotenv()
URL = os.environ["DATABASE_URL"]
if not URL.startswith(("postgresql://", "postgres://")):
    raise RuntimeError("Set PostgreSQL DATABASE_URL in .env")
pool = ConnectionPool(
    URL, min_size=1, max_size=24, open=False, kwargs={"row_factory": dict_row}
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS workflows (id TEXT PRIMARY KEY, rules TEXT NOT NULL, published INTEGER NOT NULL, created DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS leads (id TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, name TEXT NOT NULL, phone TEXT NOT NULL, email TEXT NOT NULL, product TEXT NOT NULL, language TEXT NOT NULL, team TEXT NOT NULL, owner TEXT NOT NULL, crm TEXT NOT NULL, phase TEXT NOT NULL, control TEXT NOT NULL, workflow TEXT NOT NULL REFERENCES workflows(id), created DOUBLE PRECISION NOT NULL, opted_out INTEGER NOT NULL DEFAULT 0, last_intent DOUBLE PRECISION NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, lead TEXT NOT NULL REFERENCES leads(id), kind TEXT NOT NULL, payload TEXT NOT NULL, occurred DOUBLE PRECISION NOT NULL, received DOUBLE PRECISION NOT NULL, state TEXT NOT NULL, source TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_pending ON events(state,received);
CREATE TABLE IF NOT EXISTS actions (id TEXT PRIMARY KEY, lead TEXT NOT NULL REFERENCES leads(id), kind TEXT NOT NULL, due DOUBLE PRECISION NOT NULL, state TEXT NOT NULL, attempts INTEGER NOT NULL, max_attempts INTEGER NOT NULL, payload TEXT NOT NULL, error TEXT NOT NULL, created DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS actions_pending ON actions(state,due);
CREATE TABLE IF NOT EXISTS interactions (action TEXT PRIMARY KEY REFERENCES actions(id), lead TEXT NOT NULL REFERENCES leads(id), kind TEXT NOT NULL, body TEXT NOT NULL, created DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS sales_tasks (id TEXT PRIMARY KEY, lead TEXT NOT NULL UNIQUE REFERENCES leads(id), owner TEXT NOT NULL, status TEXT NOT NULL, note TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit (id TEXT PRIMARY KEY, lead TEXT NOT NULL REFERENCES leads(id), ref TEXT NOT NULL, message TEXT NOT NULL, created DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS audit_lead ON audit(lead,created);
CREATE INDEX IF NOT EXISTS events_lead ON events(lead);
CREATE INDEX IF NOT EXISTS actions_lead ON actions(lead);
CREATE INDEX IF NOT EXISTS interactions_lead ON interactions(lead);
"""


class Session:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, args=()):
        return self.conn.execute(sql.replace("?", "%s"), args)

    def one(self, sql, args=()):
        row = self.execute(sql, args).fetchone()
        return dict(row) if row else None

    def all(self, sql, args=()):
        return [dict(r) for r in self.execute(sql, args)]


@contextmanager
def transaction(write=True):
    pool.open()
    with pool.connection() as conn:
        yield Session(conn)


def initialize():
    from .studio_store import SCHEMA as EXTRA

    with transaction() as s:
        s.execute("SELECT pg_advisory_xact_lock(314159)")
        for statement in (SCHEMA + EXTRA).split(";"):
            if statement.strip():
                s.execute(statement)
        s.execute("CREATE INDEX IF NOT EXISTS leads_phone ON leads(phone,created)")
