"""Short-lived in-memory BLE sessions. Run a single API worker."""

import base64, hashlib, secrets, threading, time, io, logging
from fastapi import Depends, HTTPException, Request, UploadFile, Form
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from .models import PairedPhone, Student, Lesson, User
from collections import deque
from typing import Literal
from . import hybrid


class Start(BaseModel):
    mode: str = "face"
    policy: Literal["smart", "manual", "automatic"] = "smart"
    origin: hybrid.Fix | None = None
    seconds: int = 300
    threshold: int = -70


class Evidence(BaseModel):
    key: str = Field(max_length=256)
    signature: str = Field(max_length=160)
    beacon: str = Field(max_length=40)
    rssi: int = Field(ge=-120, le=-1)
    code: str = Field(default="", max_length=10)


def fingerprint(key):
    return hashlib.sha256(key.encode()).hexdigest()[:12].upper()


def install(a):
    app = a.app
    sessions = {}
    lock = a.lock

    # Campus NAT can put a whole lecture hall behind one address.
    buckets = {}
    guard = threading.Lock()

    def limit(scope, identity, count):
        with guard:
            now = time.monotonic()
            if len(buckets) >= 1024:
                for k in list(buckets):
                    if buckets[k][-1] <= now - 60:
                        del buckets[k]
            key = (scope, identity)
            if key not in buckets and len(buckets) >= 4096:
                raise HTTPException(429, "Bluetooth attendance busy. Retry shortly.")
            q = buckets.setdefault(key, deque())
            while q and q[0] <= now - 60:
                q.popleft()
            if len(q) >= count:
                raise HTTPException(429, "Too many Bluetooth requests. Retry shortly.")
            q.append(now)

    def validate(s, l, job):
        r = a.latest(s, l)
        a.writable(l, r)
        a.check(
            l.teacher == job["teacher"]
            and (r.id if r else None) == job["request"]
            and l.final == job["published"],
            "Session changed",
        )
        return r

    def save(s, l, r, u, marks, action):
        old = a.working(l, r)
        if marks == old:
            return
        version = l.version
        a.save_marks(l, r, marks)
        l.version = version + 1
        a.record(s, l, u, action, old, marks)

    def close(s, l, job):
        sessions.pop(l.id, None)
        if not job["hits"]:
            return
        r = validate(s, l, job)
        u = s.get(User, job["owner"])
        if not u or not u.active or not (u.admin or u.id == l.teacher):
            return
        marks = a.working(l, r)
        if not l.final:
            for student in a.roster(s, l):
                k = str(student.id)
                if job.get("entries", {}).get(k, {}).get("state") == "pending":
                    continue
                if (student.info or {}).get("status") != "Inactive" and marks.get(
                    k, {}
                ).get("status", "Unverified") == "Unverified":
                    marks[k] = dict(
                        status="Absent",
                        manual=False,
                        score=None,
                        unmatched=True,
                        method="No check-in",
                    )
        save(s, l, r, u, marks, "Proximity closed")
        a.commit(s, u, f"Proximity {l.id} closed, {len(job['hits'])} check-ins")

    def expire(id, job):
        with lock, Session(a.engine, expire_on_commit=False) as s:
            if sessions.get(id) is not job:
                return
            try:
                close(s, s.get(Lesson, id), job)
            except HTTPException:
                pass
            except Exception:
                logging.exception("Proximity close failed")

    def rotate(job):
        t = time.monotonic()
        if t - job["issued"] >= 10:
            job["previous"] = job["beacon"]
            job["issued"] = t
            job["beacon"] = "a77e11ce" + secrets.token_hex(12)
        return job["beacon"]

    def member(l, student):
        return (
            student
            and student.group in a.sections(l)
            and (
                str(student.id) in l.marks
                if l.final
                else (student.info or {}).get("status") != "Inactive"
            )
        )

    @app.post("/api/near/{id}/start")
    def start(id: int, p: Start, u=Depends(a.auth), s=Depends(a.db)):
        with lock:
            l = a.lesson(s, u, id)
            r = a.latest(s, l)
            a.writable(l, r)
            a.check(
                p.mode in ("tap", "face", "auto", "hybrid")
                and p.seconds in (30, 60, 120, 300)
                and p.threshold in (-60, -70, -80, -85, -90),
                "Invalid settings",
            )
            a.check(id not in sessions, "A session is already running")
            if p.mode == "hybrid":
                a.check(p.seconds == 300 and p.origin and hybrid.fresh(p.origin)
                        and a.isopen(l), "Open the class and get a fresh lecturer location.")
            job = dict(
                origin=p.origin, policy=p.policy, entries={},
                token=secrets.token_urlsafe(32) if p.mode == "hybrid" else None,
                owner=u.id,
                teacher=l.teacher,
                request=r.id if r else None,
                published=l.final,
                mode=p.mode,
                threshold=p.threshold,
                end=time.monotonic() + p.seconds,
                hits=set(),
                issued=-100,
                beacon="",
                previous="",
            )
            a.commit(s, u, f"Started proximity {id} {p.mode}")
            sessions[id] = job
            timer = threading.Timer(p.seconds, expire, args=(id, job))
            timer.daemon = True
            timer.start()
            return {"beacon": rotate(job)}

    @app.get("/api/near/{id}/status")
    def status(id: int, u=Depends(a.auth), s=Depends(a.db)):
        with lock:
            l = a.lesson(s, u, id)
            job = sessions.get(id)
            phones = [
                dict(id=x.student, approved=x.approved, tag=fingerprint(x.public_key))
                for x in s.scalars(
                    select(PairedPhone)
                    .join(Student, Student.id == PairedPhone.student)
                    .where(Student.group.in_(a.sections(l)))
                )
            ]
            out = dict(phones=phones, active=False)
            if job:
                validate(s, l, job)
                out.update(
                    active=True,
                    mode=job["mode"],
                    seconds=max(0, round(job["end"] - time.monotonic())),
                    hits=len(job["hits"]),
                )
                if job["mode"] == "hybrid":
                    out["hybrid"] = hybrid.summary(a, s, l, job, a.working(l, a.latest(s, l)))
                    if u.id == job["owner"]:
                        out["hybrid"]["token"] = job["token"]
                if u.id == job["owner"]:
                    out["beacon"] = rotate(job)
            return out

    @app.post("/api/near/{id}/stop")
    def stop(id: int, u=Depends(a.auth), s=Depends(a.db)):
        with lock:
            l = a.lesson(s, u, id)
            job = sessions.get(id)
            if job:
                close(s, l, job)
            return {"active": False}

    @app.post("/api/near/{id}/device/{sid}/{action}")
    def device(
        id: int, sid: int, action: str, tag: str, u=Depends(a.auth), s=Depends(a.db)
    ):
        with lock:
            l = a.lesson(s, u, id)
            st = s.get(Student, sid)
            a.need(member(l, st))
            phone = s.get(PairedPhone, sid)
            a.check(
                phone and fingerprint(phone.public_key) == tag, "Refresh device list"
            )
            if action == "approve":
                a.check(
                    st.college_id == phone.code, "ID changed. Remove and pair again."
                )
                phone.approved = True
            elif action == "remove":
                s.delete(phone)
            else:
                raise HTTPException(400, "Unknown action")
            a.commit(s, u, f"Device {action} student {sid}")

    def verify(p, s, scope):
        try:
            key = serialization.load_der_public_key(
                base64.b64decode(p.key, validate=True)
            )
            if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(
                key.curve, ec.SECP256R1
            ):
                raise ValueError()
            key.verify(
                base64.b64decode(p.signature),
                f"{p.beacon}:{p.rssi}:{p.code}".encode(),
                ec.ECDSA(hashes.SHA256()),
            )
        except Exception:
            raise HTTPException(403, "Invalid device signature")
        now = time.monotonic()
        for id, job in sessions.items():
            age = now - job["issued"]
            if (
                now < job["end"]
                and p.beacon
                and (
                    (p.beacon == job["beacon"] and age < 13)
                    or (p.beacon == job["previous"] and age < 3)
                )
            ):
                limit(scope, p.key, 30)
                a.check(
                    p.rssi >= job["threshold"],
                    "Weak signal. Move closer to the lecturer.",
                )
                l = s.get(Lesson, id)
                r = validate(s, l, job)
                return l, r, job
        raise HTTPException(400, "Signal expired. Wait for the next broadcast.")

    def selfie_student(s, l, code):
        st = s.scalar(select(Student).where(Student.college_id == code)) if code else None
        a.check(st is not None and member(l, st) and st.face and (st.expires or 0) > time.time(),
                "Check your class, college ID and active face enrollment.")
        return st

    @app.post("/api/nearby")
    def nearby(p: Evidence, request: Request, s=Depends(a.db)):
        limit("near-ip", request.client.host, 3000)
        with lock:
            l, r, job = verify(p, s, "near")
            a.check(job["mode"] != "hybrid", "Open the lecturer link or scan the QR code.")
            phone = s.scalar(select(PairedPhone).where(PairedPhone.public_key == p.key))
            if job["mode"] == "face":
                if not p.code:
                    return dict(state="pair", mode="face")
                selfie_student(s, l, p.code)
                return dict(state="ready", mode="face", subject=l.subject)
            if not phone:
                if not p.code:
                    return dict(state="pair", mode=job["mode"])
                st = s.scalar(select(Student).where(Student.college_id == p.code))
                a.check(
                    member(l, st) and not s.get(PairedPhone, st.id),
                    "Check your college ID or ask the lecturer to reset your device",
                )
                phone = PairedPhone(student=st.id, public_key=p.key, code=p.code)
                s.add(phone)
                s.commit()
            st = s.get(Student, phone.student)
            a.need(member(l, st) and st.college_id == phone.code)
            return dict(
                state="ready" if phone.approved else "pending",
                tag=fingerprint(phone.public_key),
                mode=job["mode"],
                subject=l.subject,
            )

    @app.post("/api/checkin")
    def checkin(
        request: Request,
        evidence: str = Form(...),
        file: UploadFile | None = None,
        s=Depends(a.db),
    ):
        limit("checkin-ip", request.client.host, 400)
        try:
            p = Evidence.model_validate_json(evidence)
        except ValueError:
            raise HTTPException(400, "Invalid evidence")
        with lock:
            l, r, job = verify(p, s, "checkin")
            a.check(job["mode"] != "hybrid", "Use the classroom link and selfie.")
            if job["mode"] == "face":
                st = selfie_student(s, l, p.code)
            else:
                phone = s.scalar(select(PairedPhone).where(PairedPhone.public_key == p.key))
                a.need(phone and phone.approved)
                st = s.get(Student, phone.student)
                a.need(member(l, st) and st.college_id == phone.code)
            k = str(st.id)
            marks = a.working(l, r)
            old = marks.get(k, {})
            if k in job["hits"] or old.get("status") == "Present":
                return {"state": "Already marked"}
            a.check(
                not old.get("manual"), "Manual decision kept. Contact your lecturer."
            )
            score = None
            if job["mode"] == "face":
                a.check(
                    file and st.face and st.expires > time.time(),
                    "An enrolled face and live selfie are required",
                )
                faces = a.analyze(file, True)
                a.check(
                    len(faces) == 1 and faces[0][1] is not None, "Show one clear face"
                )
                ref = a.np.frombuffer(a.cipher.decrypt(st.face.encode()), a.np.float32)
                sid, score, _ = a.vision.match(faces[0][1], {st.id: ref})
                a.need(sid, "Face did not match. Ask the lecturer to verify.")
            a.check(time.monotonic() < job["end"], "Session expired")
            u = s.get(User, job["owner"])
            a.need(u.active and (u.admin or u.id == l.teacher))
            marks[k] = dict(
                status="Present", manual=False, score=score, method="BLE " + job["mode"]
            )
            save(s, l, r, u, marks, "BLE " + job["mode"])
            a.commit(s, u, f"Proximity check-in {l.id} student {st.id}")
            job["hits"].add(k)
            return {"state": "Present"}

    hybrid.install(a, sessions, validate, save, limit, verify, Evidence, selfie_student, fingerprint)
