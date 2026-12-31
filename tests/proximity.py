import tempfile, os, json, base64
from unittest.mock import patch
from fastapi.testclient import TestClient
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import hashes, serialization

with tempfile.TemporaryDirectory() as folder:
    os.environ["AV_HOME"] = folder
    for k in ("DATABASE_URL", "AV_KEY_FILE", "AV_BACKUPS"):
        os.environ.pop(k, None)
    import app as a

    a.isopen = lambda l: not l.final
    c = TestClient(a.app)
    guest = TestClient(a.app)
    v = a.np.eye(1, 128, dtype="float32")[0]
    with a.Session(a.engine) as s:
        a.adduser(
            s,
            a.Teacher(
                name="Demo", email="demo@example.test", password="temporary-demo-123"
            ),
            True,
        )
        for i in (1, 2):
            s.add(
                a.Student(
                    name=str(i),
                    group="A",
                    roll=str(i),
                    college_id="012345678" + str(i),
                    face=a.cipher.encrypt(v.tobytes()).decode(),
                    expires=2100000000,
                )
            )
        for mode in ("face", "auto", "tap"):
            s.add(
                a.Lesson(
                    day="2026-12-27",
                    teacher=1,
                    group="A",
                    subject=mode,
                    start="09:00",
                    end="10:00",
                )
            )
        s.commit()
    c.headers["Authorization"] = (
        "Bearer "
        + c.post(
            "/api/login",
            json={"email": "demo@example.test", "password": "temporary-demo-123"},
        ).json()["token"]
    )
    key = ec.generate_private_key(ec.SECP256R1())

    def b64(x):
        return base64.b64encode(x).decode()

    def evidence(code="", db=-55):
        return dict(
            code=code,
            rssi=db,
            beacon=beacon,
            key=b64(
                key.public_key().public_bytes(
                    serialization.Encoding.DER,
                    serialization.PublicFormat.SubjectPublicKeyInfo,
                )
            ),
            signature=b64(
                key.sign(f"{beacon}:{db}:{code}".encode(), ec.ECDSA(hashes.SHA256()))
            ),
        )

    def submit(photo=False, code=""):
        return guest.post(
            "/api/checkin",
            data={"evidence": json.dumps(evidence(code))},
            files={"file": ("test.jpg", b"img")} if photo else None,
        )

    for i, mode in enumerate(("face", "auto", "tap"), 1):
        prefix = f"/api/near/{i}/"
        threshold = int(os.environ.get("TEST_BLE_THRESHOLD") or (-60, -70, -80)[i-1])
        options = {"mode": mode, "threshold": threshold}
        assert c.post(prefix+"start", json=options | {"seconds":301}).status_code == 400
        assert c.post(prefix+"start", json=options | {"threshold":-95}).status_code == 400
        if i != 1:
            options["seconds"] = 300
        beacon = c.post(prefix + "start", json=options).json()["beacon"]
        assert 297 <= c.get(prefix+"status").json()["seconds"] <= 300
        for db in (threshold-1, threshold, threshold+1):
            r = guest.post("/api/nearby", json=evidence(db=db))
            assert r.status_code == (400 if db < threshold else 200), r.text
        if i == 1:
            assert guest.post("/api/nearby", json=evidence(db=-94)).status_code == 400
            assert (
                guest.post(
                    "/api/nearby", json=evidence() | {"signature": "bad"}
                ).status_code
                == 403
            )
            assert guest.post("/api/nearby", json=evidence("9999999999")).status_code == 400
            assert submit(True).status_code == 400
            assert submit(False, "0123456781").status_code == 400
            with patch.object(a.vision, "scan", return_value=[([], -v)]):
                assert submit(True, "0123456781").status_code == 403
        if i == 2:
            pending = guest.post("/api/nearby", json=evidence("0123456781")).json()
            assert pending["state"] == "pending" and submit().status_code == 403
            assert c.post(prefix + "device/1/approve?tag=" + pending["tag"]).is_success
        code = "0123456781" if i == 1 else ""
        ready = guest.post("/api/nearby", json=evidence(code)).json()
        assert ready["state"] == "ready" and ready["mode"] == mode
        with patch.object(a.vision, "scan", return_value=[([], v)]):
            result = submit(i == 1, code)
            assert result.json().get("state") == "Present", result.text
        assert submit(code=code).json()["state"] == "Already marked"
        assert c.post(prefix + "stop").is_success
        assert submit().status_code == 400
        lesson = next(x for x in c.get("/api/home").json()["lessons"] if x["id"] == i)
        assert (
            lesson["marks"]["1"]["status"] == "Present"
            and lesson["marks"]["2"]["status"] == "Absent"
        )
        print("PASS", mode)
    # 100 distinct approved devices behind the same campus NAT.
    from backend.models import PairedPhone
    from concurrent.futures import ThreadPoolExecutor
    with a.Session(a.engine) as s:
        hall = a.Lesson(day="2026-12-27", teacher=1, group="Hall", subject="Hall", start="09:00", end="10:00")
        s.add(hall)
        keys = [ec.generate_private_key(ec.SECP256R1()) for _ in range(100)]
        for i, key in enumerate(keys):
            roll = f"H{i:09d}"
            st = a.Student(name=roll, group="Hall", roll=roll, college_id=roll)
            s.add(st)
            s.flush()
            s.add(PairedPhone(student=st.id, public_key=evidence()["key"], code=roll, approved=True))
        s.commit()
        hid = hall.id
    prefix = f"/api/near/{hid}/"
    beacon = c.post(prefix+"start", json={"mode":"auto","threshold":-90}).json()["beacon"]
    proofs = []
    for key in keys:
        proofs.append(evidence(db=-89))
    def attend(proof):
        client = guest
        assert client.post("/api/nearby",json=proof).json()["state"] == "ready"
        result = client.post("/api/checkin",data={"evidence":json.dumps(proof)})
        assert result.json().get("state") == "Present", result.text
    with ThreadPoolExecutor(max_workers=10) as pool:
        list(pool.map(attend,proofs))
    assert c.get(prefix+"status").json()["hits"] == 100
    assert c.post(prefix+"stop").is_success
    print("PASS 100 approved devices on one IP")
    a.engine.dispose()
