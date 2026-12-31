import os, time, tempfile, json, base64, hashlib
from unittest.mock import patch
from fastapi.testclient import TestClient
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils

with tempfile.TemporaryDirectory() as folder:
    os.environ["AV_HOME"] = folder
    for name in ("DATABASE_URL", "AV_DATABASE", "AV_KEY_FILE", "AV_BACKUPS"):
        os.environ.pop(name, None)
    import app as a
    from backend.models import PairedPhone
    a.isopen = lambda l: not l.final
    c = TestClient(a.app)
    guest = TestClient(a.app)
    code = "1234567890"
    v = a.np.eye(1,128,dtype="float32")[0]
    with a.Session(a.engine) as s:
        a.adduser(s,a.Teacher(name="Test",email="hybrid@example.test",password="temporary-demo-123"),True)
        s.add(a.Student(name="Example",group="G",college_id=code,roll=code,
                        face=a.cipher.encrypt(v.tobytes()).decode(),expires=2100000000))
        for n in range(9):
            s.add(a.Lesson(day="2026-12-27",teacher=1,group="G",subject=str(n),start="09:00",end="10:00"))
        s.commit()
    c.headers["Authorization"]="Bearer "+c.post("/api/login",json=dict(email="hybrid@example.test",password="temporary-demo-123")).json()["token"]
    fix=dict(lat=17,lon=79,accuracy=3,at=time.time())
    def b64(data):return base64.b64encode(data).decode()
    def new():return ec.generate_private_key(ec.SECP256R1())
    def start(n,policy="smart"):
        global prefix,token,beacon
        prefix=f"/api/near/{n}/"
        options=dict(mode="hybrid",origin=fix)
        if policy!="smart":options["policy"]=policy
        assert c.post(prefix+"start",json=options|{"seconds":60}).status_code==400
        beacon=c.post(prefix+"start",json=options).json()["beacon"]
        d=c.get(prefix+"status").json()
        assert 297<=d["seconds"]<=300 and d["hybrid"]["policy"]==policy
        token=d["hybrid"]["token"]
    def submit(key,point=fix,ble=False,vector=v):
        data=dict(code=code,token=token,fix=point,key=b64(key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)))
        sign=lambda m:key.sign(m.encode(),ec.ECDSA(hashes.SHA256()))
        sig=sign(token+":"+code+":"+hashlib.sha256(b"test").hexdigest())
        data["signature"]=b64(sig if ble else b"".join(i.to_bytes(32,"big") for i in utils.decode_dss_signature(sig)))
        if ble:
            data["radio"]=dict(code=code,key=data["key"],beacon=beacon,rssi=-55,signature=b64(sign(beacon+":-55:"+code)))
            assert guest.post("/api/checkin",data={"evidence":json.dumps(data["radio"])}).status_code==400
        with patch.object(a.vision,"scan",return_value=[([],vector)]):
            return guest.post("/api/hybrid/checkin",data={"data":json.dumps(data)},files={"file":("f.jpg",b"test")})
    def decide(action):
        room=c.get(prefix+"status").json()["hybrid"]
        assert room["counts"]["pending"]==1
        payload=dict(request=room["rows"][0]["request"],action=action)
        assert guest.post(prefix+"review",json=payload).status_code in (401,403)
        assert c.post(prefix+"review",json=payload).is_success
        assert not c.post(prefix+"review",json=payload).is_success
    def stop():
        assert c.post(prefix+"stop").is_success
        assert guest.post("/api/hybrid/status",json={"token":token}).status_code==410
    try:
        one,two=new(),new()
        start(1)
        assert submit(one,vector=-v).status_code==403
        assert submit(one,fix|{"lat":17.0003},True).json()["state"]=="outside"
        assert submit(one).json()["state"]=="present"
        assert submit(one).json()["state"]=="present"
        stop()
        start(2)
        resp=submit(two).json()
        assert resp["state"]=="pending",resp
        decide("reject")
        assert guest.post("/api/hybrid/status",json={"token":token,"receipt":resp["receipt"]}).json()["state"]=="rejected"
        stop()
        start(3,"manual")
        assert submit(one).json()["state"]=="present"
        stop()
        start(4,"manual")
        assert submit(two).json()["state"]=="pending"
        decide("approve")
        stop()
        start(5,"automatic")
        assert submit(one,None,True).json()["state"]=="present"
        stop()
        start(6)
        assert submit(one,fix|{"accuracy":50}).json()["state"]=="pending"
        decide("approve")
        stop()
        start(7)
        with patch("backend.hybrid.time.monotonic",return_value=time.monotonic()+301):
            assert guest.post("/api/hybrid/status",json={"token":token}).status_code==410
        stop()
        start(8)
        assert submit(one,None,True).json()["state"]=="present"
        stop()
        start(9,"automatic")
        assert submit(two,fix|{"at":1}).json()["state"]=="pending"
        stop()
        print("PASS hybrid policies, boundary, face rejection, duplicate, review, fallback, expiry")
    finally:
        a.engine.dispose()
