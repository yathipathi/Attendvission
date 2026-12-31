import io, os, tempfile, sys, secrets
from pathlib import Path
from PIL import Image
import zxingcpp as z
from fastapi.testclient import TestClient

with tempfile.TemporaryDirectory() as folder:
    os.environ["AV_HOME"] = folder
    for k in ("AV_DATABASE","DATABASE_URL","AV_KEY_FILE"):
        os.environ.pop(k,None)
    import app as a
    a.isopen = lambda l: not l.final
    pw = secrets.token_urlsafe(16)
    code = sys.argv[2] if len(sys.argv)>2 else "23281A0507"
    def barcode(text):
        f = io.BytesIO()
        Image.fromarray(a.np.asarray(z.write_barcode(z.BarcodeFormat.Code128,text,600,180))).save(f,"PNG")
        return f.getvalue()
    card = Path(sys.argv[1]).read_bytes() if len(sys.argv)>2 else barcode(code)
    with a.Session(a.engine) as s:
        a.adduser(s,a.Teacher(name="Teacher",email="teacher@example.test",password=pw))
        s.add(a.Student(name="Test",roll=code,group="A",college_id=code))
        for group in ("A","B"):
            s.add(a.Lesson(day="2026-12-28",teacher=1,group=group,subject="AI",start="09:00",end="10:00"))
        s.commit()
    c=TestClient(a.app)
    def scan(data=card, lesson=1):
        return c.post(f"/api/card/{lesson}",files={"file":("card.png",data,"image/png")})
    assert scan().status_code in (401,403)
    c.headers["Authorization"]="Bearer "+c.post("/api/login",json=dict(email="teacher@example.test",password=pw)).json()["token"]
    assert scan(lesson=2).status_code==400
    assert scan(barcode("ZZZZZZZZZZ")).status_code==400
    assert scan(b"invalid").status_code==400
    resp=scan()
    assert resp.json().get("state")=="Present",resp.text
    for fmt in (z.BarcodeFormat.Code128, z.BarcodeFormat.Code39, z.BarcodeFormat.Code93, z.BarcodeFormat.ITF):
        value = "1234567890" if fmt == z.BarcodeFormat.ITF else code
        img = Image.fromarray(a.np.asarray(z.write_barcode(fmt,value,800,180)))
        for angle in (0,90):
            sample = io.BytesIO()
            img.rotate(angle,expand=True).save(sample,"JPEG",quality=93)
            from backend.barcode import read_card
            from types import SimpleNamespace
            assert read_card(SimpleNamespace(file=sample,size=sample.tell())) == value, (fmt,angle)
            if value == code:
                assert scan(sample.getvalue()).json()["state"] == "Already present"
    assert scan().json()["state"]=="Already present"
    with a.Session(a.engine) as s:
        assert s.get(a.Lesson,1).marks["1"]["method"]=="ID barcode"
        assert not s.get(a.Lesson,2).marks
    a.isopen=lambda l:False
    assert scan().status_code==400
    a.engine.dispose()
    print("PASS card attendance, duplicates, authorization, closed session, invalid ID and other class")
