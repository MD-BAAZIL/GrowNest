from unittest.mock import patch
import os
from backend import telephony as tel


def test_freeform_sender():
    with (
        patch.dict(
            os.environ,
            CHANNEL_MODE="whatsapp",
            TWILIO_WHATSAPP_FROM="+12025550190",
            TWILIO_FOLLOWUP_SID="",
            TWILIO_REACTIVATION_SID="",
            PUBLIC_BASE_URL="https://example.org",
        ),
        patch.object(tel, "client") as provider,
    ):
        for kind in ("welcome", "followup", "reactivate", "operator_reply"):
            tel.deliver(
                {"id": "attempt", "kind": kind}, {"phone": "+12025550101"}, "Hello"
            )
            args = provider.return_value.messages.create.call_args.kwargs
            assert args["body"] == "Hello" and "content_sid" not in args
            assert args["from_"] == "whatsapp:+12025550190"
            assert (
                args["status_callback"]
                == "https://example.org/api/twilio/status/attempt"
            )
        assert not provider.return_value.calls.create.called
