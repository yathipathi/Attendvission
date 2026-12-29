"""Isolated startup checks, with no production credentials or external mail."""
import os
import secrets
import tempfile
from fastapi.testclient import TestClient

with tempfile.TemporaryDirectory() as home:
    for name in ("DATABASE_URL","AV_DATABASE","AV_KEY_FILE","AV_PUBLIC_URL","RENDER","RENDER_EXTERNAL_URL","AV_ADMIN_EMAIL","AV_ADMIN_PASSWORD","AV_BACKUPS"):
        os.environ.pop(name,None)
    os.environ.update(AV_HOME=home,AV_FIRST_RUN="1")
    import app as a
    from backend.approval_mail import public_url
    a.on_render=True
    email="demo@example.test"
    pw=secrets.token_urlsafe(6)  # exactly eight characters
    creds=dict(email=email,password=pw)
    with TestClient(a.app) as c:
        assert c.get("/healthz").status_code == 200
        assert not c.get("/api/first-admin").json()["available"]
    for p in ("",pw[:7], " " + pw[:7], "x"*129):
        os.environ.update(AV_ADMIN_EMAIL=email,AV_ADMIN_PASSWORD=p)
        try:
            a.bootstrap_admin()
            raise AssertionError("Missing or weak password accepted")
        except RuntimeError as exc:
            assert "AV_ADMIN_PASSWORD" in str(exc)
    os.environ.update(AV_ADMIN_EMAIL=email,AV_ADMIN_PASSWORD=pw,
                      RENDER_EXTERNAL_URL="https://test.onrender.com",BREVO_API_KEY="dummy",
                      AV_SMTP_FROM=email)
    for attempt in range(3):
        if attempt==1:
            os.environ.update(AV_ADMIN_EMAIL="another@example.test",AV_ADMIN_PASSWORD=secrets.token_urlsafe(20))
        with TestClient(a.app,base_url="http://127.0.0.1:8000",client=("127.0.0.1",123)) as c:
            assert c.get("/healthz").status_code==200
            assert c.get("/api/first-admin").json()=={"available":False}
            assert c.post("/api/first-admin",json=creds,headers={"origin":"http://127.0.0.1:8000"}).status_code==403
            assert c.post("/api/login",json=creds).status_code==200
            assert "AV_ADMIN_PASSWORD" not in os.environ
            assert public_url()=="https://test.onrender.com"
            assert a.brevo.configured() and a.brevo.credentials()["api"]=="dummy"
            with a.Session(a.engine) as s:
                u=s.query(a.User).one()
                assert u.admin and u.active and u.email==email and u.password!=pw
                assert s.query(a.Audit).count()==1
    with a.Session(a.engine) as s:
        s.query(a.User).update({"admin":False})
        s.commit()
    os.environ.update(AV_ADMIN_EMAIL=email,AV_ADMIN_PASSWORD=pw)
    try:
        a.bootstrap_admin()
        raise AssertionError("Promoted existing user")
    except RuntimeError as exc:
        assert "manual recovery" in str(exc)
    a.engine.dispose()
print("PASS first boot, restart, login, no public registration or escalation, cloud URL and Brevo")
