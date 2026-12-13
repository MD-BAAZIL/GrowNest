import os
from unittest.mock import patch
from twilio.rest.api.v2010.account.call import CallInstance
from voice_config import apply
import check_twilio

def test_lookup(tmp_path,capsys):
    env=tmp_path/'.env'
    env.write_text("CHANNEL_MODE=twilio\nTWILIO_ACCOUNT_SID=AC"+"a"*32+"\nTWILIO_AUTH_TOKEN="+"b"*32+"\nTWILIO_WHATSAPP_FROM=+12025550120\nTWILIO_VOICE_FROM=+12025550121\n")
    with patch.dict(os.environ,TWILIO_AUTH_TOKEN="old"),patch("check_twilio.apply",lambda:apply(env)),patch("builtins.input",return_value="CA"+"c"*32),patch("backend.telephony.client") as t,patch("backend.db.transaction") as tx:
        t.return_value.calls.return_value.fetch.return_value=CallInstance(None,{"from":"+12025550121","to":"+12025550122"},"AC"+"a"*32)
        tx.return_value.__enter__.return_value.one.return_value={"phone":"+12025550122"}
        check_twilio.main()
        out=capsys.readouterr().out
        assert out.count("True")==2 and "b"*32 not in out
        assert os.environ["TWILIO_AUTH_TOKEN"]=="b"*32
        t.return_value.calls.create.assert_not_called()
