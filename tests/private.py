"""All test writes are isolated in a fresh schema."""

import os, uuid, psycopg
from dotenv import load_dotenv
from contextlib import contextmanager
from unittest.mock import patch

load_dotenv()


@contextmanager
def isolated():
    schema = "test_" + uuid.uuid4().hex
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as db:
        db.execute("CREATE SCHEMA " + schema)
        try:
            with patch.dict(
                os.environ,
                PGOPTIONS="-c search_path=" + schema,
                CHANNEL_MODE="twilio",
                TWILIO_VOICE_FROM="+12025550100",
                TWILIO_FOLLOWUP_SID="HXtest",
                TWILIO_REACTIVATION_SID="HXtest2",
                GEMINI_API_KEY="",
                OPENAI_API_KEY="",
            ):
                from backend import engine as e
                from backend.db import pool

                with (
                    patch.object(e.tel, "live", return_value=True),
                    patch.object(
                        e.tel, "deliver", side_effect=lambda a, l, b: "CA" + a["id"]
                    ),
                    patch.object(e.tel, "end_call", return_value="Call stopped"),
                ):
                    e.boot()
                    yield e
                pool.close()
        finally:
            db.execute("DROP SCHEMA " + schema + " CASCADE")
