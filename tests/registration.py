import os, tempfile, io
from unittest.mock import patch
from fastapi.testclient import TestClient
from PIL import Image

with tempfile.TemporaryDirectory() as tmp:
    os.environ["AV_HOME"] = tmp
    for k in ["AV_KEY_FILE", "DATABASE_URL", "AV_BACKUPS"]:
        os.environ.pop(k, None)
    import app as a

    c = TestClient(a.app)
    guest = TestClient(a.app)
    pw = "private-test-only"
    with a.Session(a.engine) as s:
        for n in ["admin", "lecturer", "other"]:
            a.adduser(
                s, a.Teacher(name=n, email=n + "@test.net", password=pw), n == "admin"
            )
        s.add(
            a.Lesson(
                group="A",
                teacher=2,
                day="2026-12-23",
                start="10:00",
                end="11:00",
                subject="Test",
            )
        )
        s.commit()

    def post(path, code=200, client=c, **body):
        r = client.post("/api/" + path, json=body)
        assert r.status_code == code, (path, r.text)
        return r.json()

    def login(name):
        c.headers["Authorization"] = (
            "Bearer " + post("login", email=name + "@test.net", password=pw)["token"]
        )

    login("other")
    post("links", 403, group="A", action="create")
    login("lecturer")
    one = "0123456789"
    two = "22B81A0501"
    post("student", group="A", roll="01", college_id=one, name="Sample")
    post("student", group="A", roll=two, name="Second")
    post("student", 409, group="A", roll="03", college_id=two, name="Duplicate")
    post("student", 400, group="A", roll="04", college_id="123abc", name="Invalid")

    def link(action):
        return post("links", group="A", action=action)["link"]["token"]

    post("links",group="A",action="manual")
    token = link("create")

    def lookup(code, status=200):
        return post("join/check", status, guest, token=token, college_id=code)

    lookup(one)
    lookup(two.lower())
    lookup("1234567890", 400)
    link("disable")
    lookup(one, 400)
    link("enable")
    buf = io.BytesIO()
    Image.new("RGB", (256, 256)).save(buf, "JPEG")
    files = [("file", ("photo.jpg", buf.getvalue()))] * 5
    v = a.np.zeros(128, dtype="float32")
    v[0] = 1

    def submit(code, status, consent=True):
        with patch.object(
            a.vision,
            "scan",
            side_effect=[[([0, 0, 1, 1], v, x, y)] for x,y in [(0,.5),(.2,.5),(-.2,.5),(0,.35),(0,.65)]],
        ):
            r = guest.post(
                "/api/join/submit",
                files=files,
                data=dict(token=token, college_id=code, consent=consent),
            )
            assert r.status_code == status, r.text

    for step in (1,2):
        assert a.pose_hint(step, ([],v,0,.5), 0,.5)
    for step in (3,4):
        assert not a.pose_hint(step, ([],v,0,.5),0,.5)
    assert a.pose_hint(3, ([],v,0,.7),0,.5)
    assert a.pose_hint(4, ([],v,0,.3),0,.5)
    submit(one, 403, False)
    submit(one, 200)
    submit(one, 400)
    submit(two, 400)
    assert not c.get("/api/home").json()["students"][0]["registered"]
    login("other")
    post("registration/1/approve", 403)
    login("lecturer")
    post("registration/1/approve")
    assert c.get("/api/home").json()["students"][0]["registered"]
    submit(two, 400)
    lookup(one, 400)
    post("registration/1/reset")
    submit(two.lower(), 200)
    post("registration/2/reject")
    lookup(two, 400)
    post("registration/2/reset")
    lookup(two)
    assert post("links",group="A",action="hybrid")["hybrid"]
    submit(one,200)
    assert post("links",group="A",action="view")["entries"][0]["state"]=="Pending"
    post("registration/1/reset")
    with a.Session(a.engine) as s:
        s.get(a.Student,1).info={"email":"student@example.test"}
        s.commit()

    def reference(vec):
        with patch.object(a.vision,"scan",return_value=[([],vec)]):
            r=c.post("/api/reference/1", files=files[:1], data={"consent":"true"})
            assert r.status_code==200,r.text

    other=a.np.roll(v,1)
    reference(other)
    submit(one,200)
    assert "uncertain" in post("links",group="A",action="view")["reviews"]["1"]["reason"]
    post("registration/1/reset")
    reference(v)
    with patch.dict(os.environ,AV_PUBLIC_URL="https://example.test",AV_SMTP_HOST="smtp.example.test",
                    AV_SMTP_FROM="sender@example.test",AV_SMTP_PORT="587",AV_SMTP_USER=""), patch("smtplib.SMTP") as server:
        submit(one,200)
        mail=server.return_value.__enter__.return_value
        mail.starttls.assert_called_once()
        message=mail.send_message.call_args.args[0]
        assert message["To"]=="student@example.test"
        ticket=message.get_content().split("#verify=")[1].split()[0]
        assert post("links",group="A",action="view")["entries"][0]["state"]=="Approved"

    def verify(ticket,vec,status=200):
        with patch.object(a.vision,"scan",return_value=[([],vec)]):
            r=guest.post("/api/verify-registration",files=files[:1],data={"token":ticket})
            assert r.status_code==status,r.text
            return r.json().get("match")

    assert verify(ticket,v) and not verify(ticket,other)
    submit(two,200)
    assert "duplicate" in post("links",group="A",action="view")["reviews"]["2"]["reason"]
    post("registration/2/approve",400)
    post("registration/2/reset")
    with patch.object(a,"deliver",side_effect=OSError()):
        replacement=post("registration/1/resend")["token"]
    verify(ticket,v,400)
    assert verify(replacement,v)
    with a.Session(a.engine) as s:
        s.get(a.Review,1).expires=1
        s.commit()
    verify(replacement,v,400)
    post("registration/1/reset")
    print("PASS hybrid approval, duplicate review, SMTP simulation, selfie match, link rotation and expiry")
    fresh = link("create")
    lookup(one, 400)
    token = fresh
    with a.Session(a.engine) as s:
        s.get(a.Invite, "A").expires = 1
        s.commit()
    lookup(one, 400)
    a.engine.dispose()
    print(
        "PASS roster ID formats, access, consent, pending, duplicates, approvals, rejection, reset, disabled, rotated and expired links"
    )
