"""Offline checks for the two Brevo transports and event reconciliation."""
import os, tempfile, time
from unittest.mock import patch
import httpx

with tempfile.TemporaryDirectory() as tmp:
    os.environ["AV_HOME"] = tmp
    for name in ("AV_DATABASE","DATABASE_URL","AV_KEY_FILE"):
        os.environ.pop(name,None)
    import setup_brevo
    from backend import brevo as b
    from backend.models import Base, Review
    from backend.runtime import engine
    from sqlalchemy.orm import Session
    Base.metadata.create_all(engine)
    address = "test@example.org"
    ticket = "ab"*32
    with patch.object(b,"client") as factory, patch("smtplib.SMTP") as smtp:
        api = factory.return_value.__enter__.return_value
        relay = smtp.return_value.__enter__.return_value
        with patch("builtins.input",side_effect=[address,"mocklogin","NO"]), patch.object(setup_brevo,"getpass",side_effect=["smtp-test","api-test"]):
            setup_brevo.main()
        config = b.credentials()
        assert config["smtp"] == "smtp-test" and b"api-test" not in b.STORE.read_bytes()
        relay.starttls.assert_called_once()
        def send():
            return b.send(config,address,"test","test",ticket)
        api.post.return_value = httpx.Response(201)
        assert send()=="Sent · Brevo API"
        assert api.post.call_args.kwargs["json"]["tags"]==[b.tag(ticket)]
        for code in (429,400,403,500,503,408):
            api.post.return_value = httpx.Response(code)
            assert not send().startswith("Sent")
        api.post.side_effect = httpx.ReadTimeout("timeout")
        assert send().startswith("Unconfirmed")
        relay.send_message.assert_not_called()
        api.post.side_effect = httpx.ConnectTimeout("timeout")
        assert send()=="Sent · Brevo SMTP"
        assert relay.send_message.call_args.args[0]["X-Mailin-Tag"]==b.tag(ticket)
        relay.send_message.assert_called_once()
        api.post.side_effect=None
        api.post.return_value=httpx.Response(401)
        relay.login.side_effect=b.smtplib.SMTPAuthenticationError(535,b"invalid")
        assert send().startswith("Failed")
        with Session(engine) as s:
            s.add(Review(student=1,ticket=ticket,expires=int(time.time())+300,mail="Unconfirmed · Brevo API"))
            s.commit()
            for event,expected in [("deferred","Deferred"),("softBounce","Soft bounce"),("delivered","Delivered"),("hardBounce","Bounced")]:
                if event=="hardBounce":
                    s.get(Review,1).mail="Sent · Brevo SMTP"
                    s.commit()
                api.get.return_value.json.return_value={"events":[{"tag":b.tag(ticket),"event":event},{"tag":"unrelated","event":"blocked"}]}
                b.reconcile(engine)
                s.expire_all()
                assert s.get(Review,1).mail.startswith(expected)
            s.get(Review,1).ticket="cd"*32
            s.get(Review,1).mail="Sent · Brevo API"
            s.commit()
            b.reconcile(engine)
            assert s.get(Review,1).mail=="Sent · Brevo API"
    engine.dispose()
    print("PASS setup, encrypted storage, API, SMTP fallback, timeout handling, tracking, stale events")
