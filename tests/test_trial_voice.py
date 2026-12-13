from unittest.mock import patch
import os
import pytest
from backend import telephony as t
from twilio.base.exceptions import TwilioRestException

def send():
    return t.deliver({"kind":"call","id":"test.call"},{"phone":"+12025550123"},"")

@pytest.mark.parametrize("mode",["custom","trial"])
def test_voice_params(mode):
    with patch.dict(os.environ,TWILIO_VOICE_MODE=mode,TWILIO_VOICE_FROM="+12025550100",PUBLIC_BASE_URL="https://example.org"),patch.object(t,"client") as client:
        create=client.return_value.calls.create
        create.return_value.sid="CAexample"
        assert send()=="CAexample"
        args=create.call_args.kwargs
        assert args["status_callback"]=="https://example.org/api/twilio/status/test.call"
        if mode=="trial":
            assert set(args)=={"url","to","from_","status_callback"}
            assert args["url"]=="https://webhooks.twilio.com/v1/Voice/Template/voice_speech_recognition"
        else:
            assert args["url"]=="https://example.org/api/twilio/voice/test.call"

def test_rejection_message():
    with patch.dict(os.environ,TWILIO_VOICE_MODE="trial",TWILIO_VOICE_FROM="+12025550100"), patch.object(t,"client") as client:
        client.return_value.calls.create.side_effect=TwilioRestException(401,"/","private",code=20003)
        with pytest.raises(t.Rejected,match="20003") as err:send()
        assert "private" not in str(err.value)
