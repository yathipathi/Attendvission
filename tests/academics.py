import os, tempfile, io
from unittest.mock import patch
from fastapi.testclient import TestClient

with tempfile.TemporaryDirectory() as folder:
    os.environ["AV_HOME"] = folder
    for key in ("DATABASE_URL", "AV_KEY_FILE", "AV_BACKUPS"):
        os.environ.pop(key, None)
    import app as a

    client = TestClient(a.app)
    pw = "fixture-password-123"
    with a.Session(a.engine) as s:
        for name in ["admin", "teacher", "sub"]:
            a.adduser(
                s,
                a.Teacher(name=name, email=name + "@example.test", password=pw),
                name == "admin",
            )
        s.commit()

    def post(path, status=200, **data):
        r = client.post("/api/" + path, json=data)
        assert r.status_code == status, (path, r.text)
        return r.json()

    def login(name):
        client.headers["Authorization"] = (
            "Bearer "
            + post("login", email=name + "@example.test", password=pw)["token"]
        )

    def home():
        return client.get("/api/home").json()

    def batch(kind, rows, status=200):
        b = a.openpyxl.Workbook()
        for row in rows:
            b.active.append(row)
        buf = io.BytesIO()
        b.save(buf)
        r = client.post(
            "/api/batch/" + kind, files={"file": ("data.xlsx", buf.getvalue())}
        )
        assert r.status_code == status, r.text

    login("admin")
    post(
        "campus",
        holidays="2027-01-02",
        breaks="12:00-13:00",
        sections="A,B",
        departments="CSE",
        retention=45,
    )
    post("lecturer/2", name="Faculty", email="teacher@example.test", employee="F001")
    slot = dict(
        day="2027-01-01",
        group="A",
        combined="B",
        teacher=2,
        substitute=3,
        room="Lab 1",
        subject="ML",
        start="09:00",
        end="10:00",
        opens="09:05",
        closes="09:15",
        grace=5,
    )
    assert post("schedule", **slot, repeat="daily", weeks=3) == 2
    assert len(home()["lessons"]) == 2
    for override in [
        dict(teacher=2, substitute=0, group="C", combined=""),
        dict(teacher=2, substitute=0, group="B", combined="", room=""),
        dict(day="2027-01-02"),
        dict(closes="10:00"),
        dict(start="12:00", end="13:00", opens="", closes="", grace=0),
    ]:
        post("schedule", 400, **(slot | override))
    login("teacher")
    assert not home()["lessons"]
    post("campus", 403)
    post("student", 403, group="B", roll="101", name="Test")
    login("sub")
    post("student", group="B", roll="101", name="Test")
    post("student", id=1, group="B", roll="101", name="Updated")
    assert client.get("/api/changes/1").json()[0]["fields"] == ["name"]
    assert home()["notices"]
    for t, ok in [("09:04", False), ("09:05", True), ("09:19", True), ("09:20", False)]:
        with patch.object(
            a, "now", return_value=a.datetime.fromisoformat("2027-01-01T" + t)
        ):
            l = home()["lessons"][0]
            assert l["opened"] == ok
            if t == "09:19":
                post(
                    "review/1",
                    statuses={"1": "Present"},
                    version=l["version"],
                    finalize=True,
                )
    assert home()["lessons"][0]["marks"]["1"]["group"] == "B"
    login("admin")
    post("cancel/1", 400)
    post("cancel/2")
    batch(
        "lecturers", [["email", "password", "name"], ["four@example.test", pw, "Four"]]
    )
    batch(
        "schedule",
        [
            ["teacher", "group", "subject", "day", "start", "end"],
            ["four@example.test", "D", "Math", "2027-01-04", "08:00", "09:00"],
        ],
    )
    assert len(home()["lessons"]) == 2
    a.engine.dispose()
    print(
        "PASS academics, substitutions, holidays, room and section conflicts, windows, changes, cancellation and XLSX imports"
    )
