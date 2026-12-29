"""Run as python test_flow.py in an isolated process."""

import tempfile, os, io
from unittest.mock import patch

tmp = tempfile.TemporaryDirectory()
os.environ["AV_HOME"] = tmp.name
for name in ("DATABASE_URL", "AV_KEY_FILE", "AV_BACKUPS"):
    os.environ.pop(name, None)
import app as a
from fastapi.testclient import TestClient

client = TestClient(a.app)
pw = "for-tests-only-123"
with a.Session(a.engine) as s:
    a.adduser(s, a.Teacher(name="Admin", email="a@example.test", password=pw), True)
    s.commit()


def login(x):
    r = client.post("/api/login", json=dict(email=x + "@example.test", password=pw))
    client.headers["Authorization"] = "Bearer " + r.json()["token"]


def post(path, expected=200, **p):
    r = client.post("/api/" + path, json=p)
    assert r.status_code == expected, r.text


def home():
    return client.get("/api/home").json()


login("a")
for x in ["b", "c"]:
    post("teachers", email=x + "@example.test", password=pw, name=x)
slot = dict(
    day=a.now().date().isoformat(),
    start="00:00",
    end="23:59",
    teacher=2,
    group="CSE A",
    subject="ML",
)
post("schedule", **slot)
post("schedule", 400, **slot)
login("c")
assert home()["lessons"] == []
post("student", 403, group="CSE A", roll="001", name="Test")
login("b")
post("schedule", 403, **slot)
post("student", group="CSE A", roll="001", name="Test")
post("student", 409, group="CSE A", roll="001", name="Test")
b = a.openpyxl.Workbook()
b.active.append(["roll", "name"])
b.active.append(["002", "Two"])
buf = io.BytesIO()
b.save(buf)
assert (
    client.post(
        "/api/import?group=CSE%20A", files={"file": ("students.xlsx", buf.getvalue())}
    ).status_code
    == 200
)
assert len(home()["students"]) == 2
vector = a.np.zeros(128, dtype="float32")
vector[0] = 1
assert not a.vision.match(vector, {1: vector, 2: vector})[0]
with patch.object(a, "isopen", return_value=True):
    with patch.object(a.vision, "scan", return_value=[([0, 0, 1, 1], vector)]):
        files = {"file": ("test.jpg", b"test")}
        assert client.post("/api/face/1?consent=false", files=files).status_code == 403
        assert client.post("/api/face/1?consent=true", files=files).status_code == 200
        pair = list(files.items()) * 2
        assert client.post("/api/face/1?consent=true", files=pair).status_code == 200
        assert client.post("/api/face/2?consent=true", files=files).status_code == 400

        def motion_url():
            with patch.object(a.secrets, "choice", return_value=1):
                return (
                    "/api/motion/1?ticket="
                    + client.post("/api/challenge/1").json()["ticket"]
                )

        front = [([0, 0, 1, 1], vector, 0)]
        turn = [([0, 0, 1, 1], vector, 0.25)]
        with patch.object(
            a.vision,
            "scan",
            side_effect=[front, front, front, turn, [([0, 0, 1, 1], vector)]],
        ):
            assert client.post(motion_url(), files=pair).status_code == 400
            assert client.post(motion_url(), files=pair).json()[0]["sid"] == 1

        def current():
            return home()["lessons"][0]

        assert (
            client.post("/api/scan/1", files=files).json()[0]["label"]
            == "Already marked"
        )
        assert client.get("/api/history/1").json()[0]["action"] == "Scan"
        v = current()["version"]
        post("reset/1", action="undo", version=v)
        assert current()["marks"] == {}
        post("reset/1", 400, action="all", version=v)
        post(
            "review/1",
            statuses={"1": "Present", "2": "Absent"},
            version=current()["version"],
        )
        post("reset/1", action="one", student=1, version=current()["version"])
        assert list(current()["marks"]) == ["2"]
        post("reset/1", action="all", version=current()["version"])
        assert not current()["marks"]
        with patch.object(a.vision, "scan", return_value=[]):
            assert client.post("/api/scan/1?complete=true", files=files).is_success
        assert all(current()["marks"][k]["status"] == "Absent" for k in ("1", "2"))
        assert client.post("/api/scan/1?complete=true", files=files).is_success
        assert current()["marks"]["1"]["status"] == "Present"
        assert current()["marks"]["2"]["status"] == "Absent"
        post("reset/1", action="all", version=current()["version"])
        print("PASS photo absence and later recognition")
        assert client.get("/api/storage").status_code == 403
        print(
            "PASS undo, individual reset, full reset, stale edits, duplicates and history"
        )
        for _ in range(2):
            assert client.post("/api/scan/1", files=files).json()[0]["sid"] == 1
    l = home()["lessons"][0]
    assert len(l["marks"]) == 1
    post(
        "review/1", 400, statuses={"1": "Present"}, version=l["version"], finalize=True
    )
    post("review/1", statuses={"1": "Present", "2": "Absent"}, version=l["version"])
    l = home()["lessons"][0]
    post(
        "review/1",
        statuses={"1": "Present", "2": "Absent"},
        version=l["version"],
        finalize=True,
    )
assert home()["lessons"][0]["marks"]["1"]["roll"] == "001"
assert client.get("/api/report/1/pdf").content.startswith(b"%PDF")
assert client.get("/api/report/1/xlsx").content.startswith(b"PK")
assert client.delete("/api/face/1").is_success
assert not home()["students"][0]["registered"]


def request(i):
    post(f"reopen/{i}", reason="Correct attendance after review")


def session(i):
    return next(l for l in home()["lessons"] if l["id"] == i)


def published():
    r = client.get("/api/report/1/xlsx")
    return list(a.openpyxl.load_workbook(io.BytesIO(r.content)).active.values)[1][5]


login("c")
post("reopen/1", 403, reason="Other class")
assert not home()["requests"]
login("b")
request(1)
post("reopen/1", 400, reason="Duplicate request")
post("decision/1", 403, approve=True)
login("a")
post("decision/1", 400, approve=False)
post("decision/1", approve=False, note="Please clarify")
login("b")
assert home()["requests"][0]["state"] == "Rejected"
request(1)
login("a")
post("decision/2", approve=True, minutes=5)
post("decision/2", 400, approve=True)
login("b")
assert session(1)["opened"]
post("student", group="CSE A", name="Late addition", roll="003")
changes = {"1": "Absent", "2": "Present"}
post("review/1", statuses=changes, version=session(1)["version"])
assert published() == "Present"
with a.Session(a.engine) as db:
    db.get(a.Reopen, 2).deadline = 1
    db.commit()
assert session(1)["final"] and session(1)["marks"]["1"]["status"] == "Present"
post("review/1", 400, statuses=changes, version=session(1)["version"], finalize=True)
request(1)
login("a")
post("decision/3", approve=True)
login("b")
post("review/1", statuses=changes, version=session(1)["version"], finalize=True)
assert published() == "Absent" and len(session(1)["marks"]) == 2
assert not session(1)["opened"] and home()["requests"][0]["state"] == "Completed"
login("a")
slot["day"] = (a.now().date() - a.timedelta(days=1)).isoformat()
post("schedule", **slot)
login("b")
request(2)
login("a")
post("decision/4", approve=True)
login("b")
post(
    "review/2",
    statuses={**changes, "3": "Absent"},
    version=session(2)["version"],
    finalize=True,
)
assert session(2)["final"]
print(
    "PASS: reopen permissions, rejection, expiry, report preservation, correction and missed class"
)

assert client.get("/api/events").status_code == 403
assert client.get("/").status_code == 200
post("password/1", 403, password=pw)
old = client.headers["Authorization"]
login("a")
assert client.get("/api/events").json()
name = client.post("/api/backup").json()
assert name in client.get("/api/storage").json()["backups"]
folder = client.post("/api/restore/" + name).json()
assert (a.data / folder / "attendance.db").exists()
print("PASS dashboard backup and isolated restore")
post("password/2", password=pw + "new")
assert client.get("/api/home", headers={"Authorization": old}).status_code == 401
post("password/1", 400, password=pw, current="wrong")
post("password/1", password=pw + "changed", current=pw)
assert client.get("/api/home").status_code == 401

import subprocess, sys, sqlite3
from backend.maintenance import snapshot
from contextlib import closing

snapshot(a.engine, a.data)
backup = next((a.data / "backups").glob("*.sqlite"))
subprocess.run(
    [sys.executable, "restore.py", backup, a.key, a.data / "restored"], check=True
)
with closing(sqlite3.connect(a.data / "restored" / "attendance.db")) as restored:
    assert restored.execute("select count(*) from lessons").fetchone() == (2,)
from PIL import Image

frame = io.BytesIO()
Image.new("RGB", (640, 480)).save(frame, "JPEG")
assert a.vision.scan(frame.getvalue()) == []
print(
    "PASS: multi-photo, duplicate, simulated turn, password reset, audit, restore, real detector on empty frame"
)
a.engine.dispose()
tmp.cleanup()
print(
    "PASS: RBAC, schedule, roster, import, consent, matching with synthetic vectors, review, exports, withdrawal"
)
