"""One open classroom link per lesson. Only the lecturer fix lives in memory."""
import base64
import hashlib
import math
import secrets
import time
from typing import Literal

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from fastapi import Depends, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from .models import Lesson, PairedPhone, Student, User


class Fix(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    accuracy: float = Field(gt=0, le=100000)
    at: float = Field(gt=0, allow_inf_nan=False)


class Claim(BaseModel):
    token: str = Field(min_length=43, max_length=43)
    code: str = Field(pattern="^[A-Z0-9]{10}$")
    fix: Fix | None = None
    key: str = Field(max_length=200)
    signature: str = Field(max_length=100)
    radio: dict | None = None


class Decision(BaseModel):
    request: str
    action: Literal["approve", "reject"]


def fresh(fix):
    return -10 <= time.time() - fix.at <= 45


def proximity(origin, point):
    if not point or not fresh(point):
        return "Location unavailable"
    lat, lon = map(math.radians, (origin.lat, origin.lon))
    y, x = map(math.radians, (point.lat, point.lon))
    n = math.sin((lat-y)/2)**2 + math.cos(lat)*math.cos(y)*math.sin((lon-x)/2)**2
    distance = 12742000 * math.asin(math.sqrt(min(1, n)))
    if distance > 20:
        return "Outside"
    if distance + origin.accuracy + point.accuracy > 20:
        return "GPS uncertain"
    return "Inside"


def verify_device(claim, photo):
    try:
        raw = base64.b64decode(claim.key, validate=True)
        key = serialization.load_der_public_key(raw)
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            raise ValueError()
        der = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        if base64.b64encode(der).decode() != claim.key:
            raise ValueError()
        sig = base64.b64decode(claim.signature, validate=True)
        if len(sig) == 64:
            sig = utils.encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
        msg = f"{claim.token}:{claim.code}:{hashlib.sha256(photo).hexdigest()}"
        key.verify(sig, msg.encode(), ec.ECDSA(hashes.SHA256()))
    except Exception:
        raise HTTPException(403, "Device check failed. Reopen the link on your phone.")


def summary(a, s, lesson, job, marks):
    rows = []
    counts = dict(present=0, pending=0, outside=0, waiting=0, rejected=0)
    for st in a.roster(s, lesson):
        if (st.info or {}).get("status") == "Inactive":
            continue
        k = str(st.id)
        entry = job["entries"].get(k, {})
        state = "present" if marks.get(k, {}).get("status") == "Present" else entry.get("state", "waiting")
        counts[state] += 1
        if state != "waiting":
            rows.append(dict(roll=st.roll, name=st.name, state=state,
                             reason=entry.get("reason"), request=entry.get("request"),
                             tag=entry.get("tag")))
    return dict(policy=job["policy"], total=sum(counts.values()), counts=counts, rows=rows)


def install(a, sessions, validate, save, limit, verify, evidence, selfie_student, fingerprint):
    def current(token):
        for lid, job in sessions.items():
            if job.get("token") == token and job["mode"] == "hybrid" and time.monotonic() < job["end"]:
                return lid, job
        raise HTTPException(410, "Attendance link closed or expired.")

    def require_open(s, lesson, job):
        r = validate(s, lesson, job)
        a.check(a.isopen(lesson) and time.monotonic() < job["end"], "Attendance closed.")
        return r

    def mark(s, lesson, job, st, entry, actor):
        r = require_open(s, lesson, job)
        k = str(st.id)
        marks = a.working(lesson, r)
        old = marks.get(k, {})
        a.check(not old.get("manual") and old.get("status") != "Present", "Check the existing mark.")
        phone = s.get(PairedPhone, st.id)
        a.check((phone.public_key if phone else None) == entry["old"], "Phone changed. Retry check-in.")
        other = s.scalar(select(PairedPhone).where(PairedPhone.public_key == entry["key"]))
        a.check(not other or other.student == st.id, "Device already bound to another student.")
        a.check(hashlib.sha256(st.face.encode()).digest() == entry["face"], "Enrollment changed. Retry check-in.")
        if not phone:
            phone = PairedPhone(student=st.id)
            s.add(phone)
        phone.public_key, phone.code, phone.approved = entry["key"], st.college_id, True
        marks[k] = dict(status="Present", manual=False, score=entry["score"], method="Hybrid selfie")
        save(s, lesson, r, actor, marks, "Hybrid check-in")
        a.commit(s, actor, f"Hybrid {lesson.id} student {k} {job['policy']} {entry['reason']}")
        job["hits"].add(k)
        entry["state"] = "present"
        job["entries"][k] = entry

    @a.app.post("/api/hybrid/status")
    def receipt(data: dict, request: Request, s=Depends(a.db)):
        limit("hybrid-status", request.client.host, 2400)
        with a.lock:
            lid, job = current(data.get("token"))
            if not data.get("receipt"):
                require_open(s, s.get(Lesson, lid), job)
            if data.get("receipt"):
                for entry in job["entries"].values():
                    if entry["receipt"] == data["receipt"]:
                        return {"state": entry["state"]}
                raise HTTPException(410, "Request replaced. Check with the lecturer.")
            return {"seconds": max(0, int(job["end"] - time.monotonic()))}

    @a.app.post("/api/hybrid/checkin")
    def submit(request: Request, file: UploadFile, data: str = Form(...), s=Depends(a.db)):
        limit("hybrid-ip", request.client.host, 400)
        try:
            p = Claim.model_validate_json(data)
            radio = evidence.model_validate(p.radio) if p.radio else None
        except ValidationError:
            raise HTTPException(400, "Invalid check-in. Try again.")
        with a.lock:
            lid, job = current(p.token)
        photo = file.file.read(1500001)
        a.check(0 < len(photo) <= 1500000, "Retake your selfie.")
        verify_device(p, photo)
        limit("hybrid-device", p.key, 12)
        file.file.seek(0)
        with a.lock:
            lid, job = current(p.token)
            lesson = s.get(Lesson, lid)
            r = require_open(s, lesson, job)
            st = selfie_student(s, lesson, p.code)
            k = str(st.id)
            old = a.working(lesson, r).get(k, {})
            if old.get("status") == "Present":
                previous = job["entries"].get(k)
                a.need(previous and previous["key"] == p.key, "Check your device and class with your lecturer.")
                return {"state": "present"}
            a.check(not old.get("manual"), "Lecturer decision kept.")
            prior = job["entries"].get(k)
            a.check(not prior or prior["state"] not in ("pending", "rejected"),
                    "Already reviewed or pending. Ask your lecturer.")
            loc = proximity(job["origin"], p.fix)
            if radio and loc not in ("Inside", "Outside") and radio.code == p.code and radio.key == p.key:
                try:
                    if verify(radio, s, "fallback")[2] is job:
                        loc = "Bluetooth fallback"
                except HTTPException:
                    pass  # Missing/weak signals still require in-person review.
            faces = a.analyze(file, True)
            a.check(len(faces) == 1 and faces[0][1] is not None, "Show one clear face.")
            ref = a.np.frombuffer(a.cipher.decrypt(st.face.encode()), a.np.float32)
            sid, score, _ = a.vision.match(faces[0][1], {st.id: ref})
            a.need(sid, "Selfie did not match.")
            require_open(s, lesson, job)
            actor = s.get(User, job["owner"])
            a.need(actor.active and (actor.admin or actor.id == lesson.teacher))
            phone = s.get(PairedPhone, st.id)
            known = phone and phone.approved and phone.public_key == p.key and phone.code == p.code
            reason = loc + (" / trusted" if known else " / replacement" if phone else " / new device")
            entry = dict(receipt=secrets.token_urlsafe(24), request=secrets.token_hex(16),
                         code=p.code, key=p.key, tag=fingerprint(p.key), face=hashlib.sha256(st.face.encode()).digest(),
                         old=phone.public_key if phone else None, score=float(score), reason=reason)
            policy = job["policy"]
            if loc == "Outside":
                entry["state"] = "outside"
            elif (loc not in ("Inside", "Bluetooth fallback")
                  or (not known and policy == "manual")
                  or (policy == "smart" and not known and (phone or loc != "Inside"))):
                entry["state"] = "pending"
            else:
                mark(s, lesson, job, st, entry, actor)
            job["entries"][k] = entry
            return dict(state=entry["state"], receipt=entry["receipt"], tag=entry["tag"])

    @a.app.post("/api/near/{id}/review")
    def review(id: int, p: Decision, u=Depends(a.auth), s=Depends(a.db)):
        with a.lock:
            lesson = a.lesson(s, u, id)
            job = sessions.get(id)
            a.need(job and job["owner"] == u.id and job["mode"] == "hybrid")
            require_open(s, lesson, job)
            for k, entry in job["entries"].items():
                if entry["request"] == p.request and entry["state"] == "pending":
                    if p.action == "reject":
                        a.commit(s, u, f"Rejected hybrid {id} student {k}")
                        entry["state"] = "rejected"
                    else:
                        st = selfie_student(s, lesson, entry["code"])
                        a.need(str(st.id) == k)
                        mark(s, lesson, job, st, entry, u)
                    return {"state": entry["state"]}
            raise HTTPException(409, "Refresh the review list.")
