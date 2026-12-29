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
    files = [("file", ("photo.jpg", buf.getvalue()))] * 3
    v = a.np.zeros(128, dtype="float32")
    v[0] = 1

    def submit(code, status, consent=True):
        with patch.object(
            a.vision,
            "scan",
            side_effect=[[([0, 0, 1, 1], v, x)] for x in [0, -0.2, 0.2]],
        ):
            r = guest.post(
                "/api/join/submit",
                files=files,
                data=dict(token=token, college_id=code, consent=consent),
            )
            assert r.status_code == status, r.text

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
