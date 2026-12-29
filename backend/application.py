import os, time, secrets, io, threading
from pathlib import Path
from datetime import datetime, timedelta, timezone, date
from backend.runtime import on_render
import jwt, numpy as np, openpyxl
from fastapi import FastAPI, HTTPException, Depends, UploadFile, Header, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import (
    select,
)
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from argon2 import PasswordHasher
from cryptography.fernet import Fernet
from pydantic import BaseModel, Field
from reportlab.pdfgen.canvas import Canvas
import vision

from backend.runtime import root, data, key, cipher, secret, ph, engine
from backend.models import Base, User, Student, Lesson, Reopen, Audit
from backend.maintenance import lifespan

from backend.models import (
    Invite,
    Submission,
    RollEvent,
    Campus,
    Notice,
    Change,
    migrate,
)
from backend.academic import (
    Settings,
    settings,
    validate,
    plan,
    Slot,
    groups as sections,
    window,
    notify,
    spreadsheet,
)

Base.metadata.create_all(engine)
migrate(engine)
app = FastAPI(
    title="AttendVision",
    lifespan=lifespan(engine, data, cleanup_callback=lambda s: cleanup(s),
                      startup=lambda: bootstrap_admin() if on_render else None),
)
lock = threading.RLock()


def now():
    return datetime.now(timezone(timedelta(hours=5, minutes=30)))


def need(ok, msg="Access denied", code=403):
    if not ok:
        raise HTTPException(code, msg)


def check(ok, msg):
    need(ok, msg, 400)


def db():
    with Session(engine, expire_on_commit=False) as s:
        yield s


def commit(s, u, event):
    s.add(Audit(actor=u.id, event=event, stamp=int(time.time())))
    try:
        s.commit()
    except StaleDataError:
        s.rollback()
        raise HTTPException(409, "Session changed. Refresh and retry.")
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, "Duplicate college ID, roll number or email")


def auth(authorization: str = Header(""), s: Session = Depends(db)):
    try:
        claims = jwt.decode(
            authorization.removeprefix("Bearer "), secret, algorithms=["HS256"]
        )
        uid = int(claims["sub"])
    except Exception:
        raise HTTPException(401, "Sign in again")
    u = s.get(User, uid)
    need(
        u and u.active and claims.get("rev") == revision(u), "Account unavailable", 401
    )
    return u


def lesson(s, u, id):
    l = s.get(Lesson, id)
    need(l and (u.admin or l.teacher == u.id))
    return l


def allowed(s, u, g):
    need(
        u.admin
        or any(
            g in sections(l)
            for l in s.scalars(select(Lesson).where(Lesson.teacher == u.id))
        )
    )


def roster(s, l):
    return list(
        s.scalars(
            select(Student).where(Student.group.in_(sections(l))).order_by(Student.roll)
        )
    )


def cleanup(s):
    s.query(Review).filter(Review.until <= time.time()).update({"reference": None})
    s.query(Review).filter(Review.expires <= time.time()).update({"ticket": None})
    s.query(Submission).filter(
        Submission.state == "Pending", Submission.stamp < time.time() - 7 * 86400
    ).delete()
    s.query(Student).filter(Student.expires <= time.time()).update(
        {"face": None, "expires": None}
    )
    s.commit()


def public(x, *keys):
    return {k: getattr(x, k) for k in keys}


def isopen(l):
    t = now()
    return (
        not l.final
        and l.day == t.date().isoformat()
        and window(l)[0] <= t.strftime("%H:%M") < window(l)[1]
    )


def latest(s, l):
    return s.scalar(
        select(Reopen)
        .where(Reopen.lesson_id == l.id)
        .order_by(Reopen.id.desc())
        .limit(1)
    )


def state(r):
    if r and r.state == "Approved" and r.deadline <= time.time():
        return "Expired"
    return r.state if r else None


def eligible(l):
    t = now()
    return l.final or (l.day, window(l)[1]) <= (
        t.date().isoformat(),
        t.strftime("%H:%M"),
    )


def writable(l, r):
    check(
        isopen(l) or state(r) == "Approved",
        "Attendance locked. Refresh to see request options.",
    )


def working(l, r):
    source = r.draft if l.final and state(r) == "Approved" else l.marks
    return {k: dict(v) for k, v in source.items()}


def save_marks(l, r, marks, final=False):
    writable(l, r)
    if state(r) == "Approved":
        l.version += 1
        if final:
            r.state = "Completed"
            r.draft = None
        elif l.final:
            r.draft = marks
            return
    l.marks = marks
    l.final = final


class Reason(BaseModel):
    reason: str = Field(min_length=5, max_length=400)


@app.post("/api/reopen/{id}")
def request_reopen(id: int, p: Reason, u=Depends(auth), s=Depends(db)):
    l = lesson(s, u, id)
    need(not u.admin)
    check(eligible(l), "Only finished or missed sessions can be reopened")
    check(len(p.reason.strip()) >= 5, "Enter the reason for reopening")
    check(
        state(latest(s, l)) not in ("Pending", "Approved"),
        "An active request already exists",
    )
    l.version += 1
    s.add(
        Reopen(
            lesson_id=id,
            requester=u.id,
            created=int(time.time()),
            reason=p.reason.strip(),
        )
    )
    commit(s, u, f"Requested reopening {id}")


class Decision(BaseModel):
    approve: bool
    minutes: int = Field(default=15, ge=5, le=60)
    note: str = Field(default="", max_length=400)


@app.post("/api/decision/{id}")
def decide(id: int, p: Decision, u=Depends(auth), s=Depends(db)):
    need(u.admin)
    r = s.get(Reopen, id)
    check(r and r.state == "Pending", "Request is no longer pending")
    l = lesson(s, u, r.lesson_id)
    check(l.teacher == r.requester and eligible(l), "Assignment changed")
    check(p.approve or p.note.strip(), "Give a rejection reason")
    r.state = "Approved" if p.approve else "Rejected"
    r.note = p.note.strip()
    r.reviewer = u.id
    if p.approve:
        r.deadline = int(time.time()) + 60 * p.minutes
        r.original = l.marks
        r.draft = l.marks if l.final else None
    l.version += 1
    notify(s, r.requester, f"{r.state} · {l.subject} {l.day}")
    commit(s, u, f"{r.state} reopening {l.id} request {id}")


class Login(BaseModel):
    email: str
    password: str = Field(max_length=128)


class Profile(BaseModel):
    name: str
    email: str
    employee: str = ""
    mobile: str = ""
    department: str = ""
    designation: str = ""
    joined: str = ""
    photo: str = Field(default="", max_length=150000)


class Teacher(Login, Profile):
    pass


def profile(s, p, uid=0):
    check(p.name.strip() and "@" in p.email, "Check name and email")
    if p.employee.strip():
        check(
            not any(
                (t.info or {}).get("employee", "").upper() == p.employee.strip().upper()
                for t in s.scalars(select(User).where(User.id != uid))
            ),
            "Employee ID already used",
        )
    if p.photo:
        check(p.photo.startswith("data:image/jpeg;base64,"), "Use a JPEG photo")
    return p.model_dump(exclude={"name", "email", "password"})


def adduser(s, p, admin=False):
    check(
        len(p.password) >= 8 and "@" in p.email and p.name.strip(),
        "Enter a name, email and password of at least 8 characters",
    )
    user = User(
        name=p.name.strip(),
        email=p.email.strip().lower(),
        password=ph.hash(p.password),
        info=profile(s, p),
        admin=admin,
    )
    s.add(user)
    return user


import hashlib
from fastapi import Request
from backend.maintenance import throttle


def revision(u):
    return hashlib.sha256(u.password.encode()).hexdigest()[:24]


def lock_users(s):
    if s.bind.dialect.name == "postgresql":
        s.connection().exec_driver_sql("LOCK TABLE users IN EXCLUSIVE MODE")
    else:
        s.connection().exec_driver_sql("BEGIN IMMEDIATE")


def bootstrap_admin():
    """One-time startup only. Never change an existing user or grant extra rights."""
    email = os.environ.pop("AV_ADMIN_EMAIL", "").strip().lower()
    password = os.environ.pop("AV_ADMIN_PASSWORD", "")
    if not email and not password:
        return
    with Session(engine) as s:
        if s.scalar(select(User.id).where(User.admin.is_(True)).limit(1)) is not None:
            return
        lock_users(s)
        if s.scalar(select(User.id).where(User.admin.is_(True)).limit(1)) is not None:
            return
        if s.scalar(select(User.id).limit(1)) is not None:
            raise RuntimeError("Existing accounts without an administrator require manual recovery")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+[.][^@\s]+", email) or len(password.strip()) < 12 or len(password) > 128:
            raise RuntimeError("First deployment requires AV_ADMIN_EMAIL and AV_ADMIN_PASSWORD (12-128 characters)")
        user = adduser(s, Teacher(name="Administrator", email=email, password=password), True)
        s.flush()
        commit(s, user, "Created first administrator at cloud startup")


@app.get("/healthz")
def health():
    return {"status": "ok"}


def local_setup(request):
    return (not on_render and os.getenv("AV_FIRST_RUN") == "1" and request.client.host == "127.0.0.1"
            and request.headers.get("host") in ("127.0.0.1:8000", "localhost:8000")
            and not request.headers.get("x-forwarded-for")
            and not request.headers.get("forwarded"))


@app.get("/api/first-admin")
def setup_status(request: Request, response: Response, s=Depends(db)):
    response.headers["Cache-Control"] = "no-store"
    return {"available": local_setup(request) and s.scalar(select(User.id).limit(1)) is None}


@app.post("/api/first-admin")
def first_admin(p: Login, request: Request, s=Depends(db)):
    need(local_setup(request) and request.headers.get("origin") == str(request.base_url).rstrip("/"),
         "Use the local setup page.")
    with lock:
        lock_users(s)
        check(s.scalar(select(User.id).limit(1)) is None, "Setup already completed. Sign in.")
        user = adduser(s, Teacher(name="Administrator", email=p.email, password=p.password), True)
        s.flush()
        commit(s, user, "Created first administrator")
    return login(p, request, s)


@app.post("/api/login")
def login(p: Login, request: Request, s: Session = Depends(db)):
    throttle(request.client.host)
    u = s.scalar(select(User).where(User.email == p.email.strip().lower()))
    try:
        valid = u and u.active and ph.verify(u.password, p.password)
    except Exception:
        valid = False
    need(valid, "Invalid credentials", 401)
    return dict(
        token=jwt.encode(
            dict(sub=str(u.id), rev=revision(u), exp=int(time.time()) + 28800),
            secret,
            algorithm="HS256",
        )
    )


@app.get("/api/home")
def home(u=Depends(auth), s=Depends(db)):
    cleanup(s)
    ls = (
        list(s.scalars(select(Lesson).order_by(Lesson.day, Lesson.start)))
        if u.admin
        else list(
            s.scalars(
                select(Lesson)
                .where(Lesson.teacher == u.id)
                .order_by(Lesson.day, Lesson.start)
            )
        )
    )
    groups = {g for l in ls for g in sections(l)}
    requests = list(
        s.scalars(
            select(Reopen)
            .where(Reopen.lesson_id.in_([l.id for l in ls]))
            .order_by(Reopen.id.desc())
        )
    )
    last = {}
    for r in requests:
        last.setdefault(r.lesson_id, r)
    return dict(
        activity=[
            public(a, "actor", "event", "stamp")
            for a in s.scalars(select(Audit).order_by(Audit.id.desc()).limit(5))
        ]
        if u.admin
        else [],
        me=public(u, "id", "admin", "name"),
        campus=settings(s),
        clock=now().strftime("%H:%M"),
        notices=[
            public(n, "stamp", "message")
            for n in s.scalars(
                select(Notice)
                .where(Notice.recipient == u.id)
                .order_by(Notice.id.desc())
                .limit(50)
            )
        ],
        requests=[
            dict(
                **public(
                    r,
                    "id",
                    "lesson_id",
                    "requester",
                    "created",
                    "reason",
                    "deadline",
                    "note",
                ),
                state=state(r),
            )
            for r in requests
        ],
        today=now().date().isoformat(),
        teachers=[
            public(t, "id", "name", "email", "active", "info")
            for t in s.scalars(select(User))
            if u.admin or t.id == u.id
        ],
        lessons=[
            dict(
                **public(
                    l,
                    "id",
                    "teacher",
                    "group",
                    "subject",
                    "start",
                    "end",
                    "day",
                    "version",
                ),
                info=l.info or {},
                sections=sections(l),
                marks=working(l, last.get(l.id)),
                publishedMarks=l.marks if l.final else {},
                final=l.final and state(last.get(l.id)) != "Approved",
                published=l.final,
                requested=l.id in last,
                can_request=not u.admin
                and eligible(l)
                and state(last.get(l.id)) not in ("Pending", "Approved"),
                opened=isopen(l) or state(last.get(l.id)) == "Approved",
            )
            for l in ls
        ],
        students=[
            dict(
                **public(a, "id", "group", "name", "roll", "expires", "college_id"),
                registered=bool(a.face),
                info=a.info or {},
            )
            for a in s.scalars(select(Student).order_by(Student.roll))
            if u.admin or a.group in groups
        ],
    )


@app.post("/api/teachers")
def create(p: Teacher, u=Depends(auth), s=Depends(db)):
    need(u.admin)
    adduser(s, p)
    commit(s, u, "Lecturer added")


@app.post("/api/toggle/{id}")
def toggle(id: int, u=Depends(auth), s=Depends(db)):
    need(u.admin)
    a = s.get(User, id)
    check(a and not a.admin, "Select a lecturer")
    a.active = not a.active
    commit(s, u, f"Account status changed {id}")


@app.post("/api/campus")
def campus(p: Settings, u=Depends(auth), s=Depends(db)):
    need(u.admin)
    validate(p)
    s.merge(Campus(id=1, settings=p.model_dump()))
    commit(s, u, "Academic settings updated")


@app.post("/api/lecturer/{id}")
def lecturer(id: int, p: Profile, u=Depends(auth), s=Depends(db)):
    need(u.admin)
    t = s.get(User, id)
    check(t and not t.admin, "Choose a lecturer")
    t.info = profile(s, p, id)
    t.name = p.name.strip()
    t.email = p.email.lower().strip()
    commit(s, u, f"Lecturer updated {id}")


@app.post("/api/batch/{kind}")
def batch(kind: str, file: UploadFile, u=Depends(auth), s=Depends(db)):
    need(u.admin)
    check(kind in ("lecturers", "schedule"), "Choose a template")
    teaching = kind == "lecturers"
    rows = spreadsheet(
        file,
        ["name", "email", "password"]
        if teaching
        else ["teacher", "group", "subject", "day", "start", "end"],
        100,
    )
    with lock:
        config = settings(s)
        total = 0
        try:
            for idx, row in enumerate(rows, 2):
                if teaching:
                    adduser(s, Teacher(**row))
                    s.flush()
                    total += 1
                else:
                    t = s.scalar(
                        select(User).where(User.email == row["teacher"].lower())
                    )
                    check(t, f"Unknown lecturer in row {idx}")
                    row.update(teacher=t.id, id=0)
                    total += plan(s, Slot(**row), config)
                    check(total <= 500, "Maximum 500 sessions per import")
        except (ValueError, IntegrityError):
            raise HTTPException(400, f"Check values or duplicates in row {idx}")
        commit(s, u, f"Imported {total} {kind}")
        return total


@app.post("/api/cancel/{id}")
def cancel(id: int, u=Depends(auth), s=Depends(db)):
    need(u.admin)
    with lock:
        l = lesson(s, u, id)
        check(
            not l.marks and not l.final and latest(s, l) is None,
            "Session already has records",
        )
        msg = f"Cancelled {l.subject} {l.group} {l.day} {l.start}"
        notify(s, l.teacher, msg)
        s.delete(l)
        commit(s, u, msg)


@app.post("/api/schedule")
def schedule(p: Slot, u=Depends(auth), s=Depends(db)):
    need(u.admin)
    with lock:
        total = plan(s, p, settings(s))
        commit(s, u, f"Schedule {p.group} ({total})")
        return total


@app.get("/api/changes/{id}")
def changes(id: int, u=Depends(auth), s=Depends(db)):
    a = s.get(Student, id)
    need(a)
    allowed(s, u, a.group)
    return [
        public(c, "stamp", "fields", "actor")
        for c in s.scalars(
            select(Change).where(Change.student == id).order_by(Change.id.desc())
        )
    ]


class Entry(BaseModel):
    college_id: str = ""
    id: int = 0
    group: str
    name: str
    roll: str
    department: str = ""
    years: str = ""
    semesters: str = ""
    mobile: str = ""
    email: str = ""
    status: str = "Active"


def store(s, u, p):
    g = p.group.upper().strip()
    allowed(s, u, g)
    a = s.get(Student, p.id) if p.id else Student(group=g)
    need(a and a.group == g)
    import re

    code = p.college_id.strip() or (
        p.roll.strip() if re.fullmatch("[a-zA-Z0-9]{10}", p.roll.strip()) else ""
    )
    check(
        not code or re.fullmatch("[a-zA-Z0-9]{10}", code),
        "College ID must be exactly 10 letters or digits",
    )
    if p.id and code.upper() != (a.college_id or ""):
        s.query(Review).filter_by(student=a.id).delete()
        check(
            not s.get(Submission, a.id),
            "Reset self-registration before changing the college ID",
        )
    changed = [
        k
        for k, v in p.model_dump(exclude={"id", "group", "college_id"}).items()
        if v != getattr(a, k, (a.info or {}).get(k))
    ]
    if (a.college_id or "") != code.upper():
        changed.append("college_id")
    a.college_id = code.upper() or None
    a.info = p.model_dump(exclude={"id", "group", "roll", "name", "college_id"})
    a.name = p.name.strip()
    a.roll = p.roll.upper().strip()
    check(g and a.name and a.roll, "Class, name and roll are required")
    a.actor = u.id
    s.add(a)
    if p.id and changed:
        s.add(Change(student=p.id, actor=u.id, stamp=int(time.time()), fields=changed))


@app.post("/api/student")
def edit(p: Entry, u=Depends(auth), s=Depends(db)):
    store(s, u, p)
    commit(s, u, "Student saved " + p.roll)


@app.post("/api/import")
def bulk(group: str, file: UploadFile, u=Depends(auth), s=Depends(db)):
    allowed(s, u, group)
    try:
        import zipfile

        if file.size and file.size > 4000000:
            raise ValueError()
        with zipfile.ZipFile(file.file) as z:
            if sum(f.file_size for f in z.infolist()) > 20000000:
                raise ValueError()
        book = openpyxl.load_workbook(file.file, read_only=True, data_only=True)
        rows = book.active.iter_rows(max_col=3, values_only=True)
        if [str(x or "").lower().strip().replace(" ", "_") for x in next(rows)] not in (
            ["roll", "name", ""],
            ["roll", "name", "college_id"],
        ):
            raise ValueError()
        for i, (roll, name, code) in enumerate(rows):
            if i >= 2000 or not roll or not name:
                raise ValueError()
            store(
                s,
                u,
                Entry(
                    group=group,
                    name=str(name),
                    roll=str(roll),
                    college_id=str(code if code is not None else ""),
                ),
            )
    except Exception:
        raise HTTPException(
            400,
            "Use an XLSX with roll, name and optional college_id columns, up to 2000 filled rows",
        )
    commit(s, u, "Imported " + group)


def analyze(file, enroll=False, pose=False):
    raw = file.file.read(16000001)
    check(len(raw) <= 16000000, "Maximum file size is 16 MB")
    try:
        return vision.scan(raw, enroll, True) if pose else vision.scan(raw, enroll)
    except Exception:
        raise HTTPException(
            400,
            "Cannot process image. Check models and use JPEG, WebP or PNG up to 25 MP.",
        )


@app.post("/api/face/{id}")
def enroll(
    id: int, consent: bool, file: list[UploadFile], u=Depends(auth), s=Depends(db)
):
    a = s.get(Student, id)
    need(a and consent)
    allowed(s, u, a.group)
    check(
        1 <= len(file) <= 6 and sum(f.size or 0 for f in file) <= 32000000,
        "Choose 1–6 portraits totaling up to 32 MB",
    )
    check(
        not s.get(Submission, id) or s.get(Submission, id).state != "Pending",
        "Review the pending student registration first",
    )
    vectors = []
    for photo in file:
        faces = analyze(photo, True)
        check(
            len(faces) == 1 and faces[0][1] is not None,
            "Each photo needs one clear, well-lit face",
        )
        v = faces[0][1]
        check(
            all(float(v @ old) >= 0.48 for old in vectors),
            "Portraits disagree. Verify identity and retry.",
        )
        vectors.append(v)
    v = np.mean(vectors, axis=0)
    v /= np.linalg.norm(v)
    with lock:
        unique_template(s, id, np.stack(vectors))
        s.query(Review).filter_by(student=id).delete()
        a.face = cipher.encrypt(
            np.stack([v] + vectors if len(vectors) > 1 else vectors)
            .astype(np.float32)
            .tobytes()
        ).decode()
        a.expires = int(time.time()) + settings(s).retention * 86400
        commit(
            s, u, f"Consent confirmed and profile enrolled {id} ({len(file)} photos)"
        )


@app.delete("/api/face/{id}")
def withdraw(id: int, u=Depends(auth), s=Depends(db)):
    a = s.get(Student, id)
    need(a)
    allowed(s, u, a.group)
    s.query(Review).filter_by(student=id).delete()
    s.query(Submission).filter_by(student=id).delete()
    a.face = a.expires = None
    commit(s, u, f"Profile deleted {id}")


challenges = {}


@app.post("/api/challenge/{id}")
def challenge(id: int, u=Depends(auth), s=Depends(db)):
    l = lesson(s, u, id)
    writable(l, latest(s, l))
    ticket = secrets.token_urlsafe(18)
    direction = secrets.choice([-1, 1])
    with lock:
        challenges[u.id] = (ticket, id, direction, time.monotonic())
    return dict(ticket=ticket, direction=direction)


@app.post("/api/motion/{id}")
def motion(
    id: int, ticket: str, file: list[UploadFile], u=Depends(auth), s=Depends(db)
):
    l = lesson(s, u, id)
    writable(l, latest(s, l))
    with lock:
        item = challenges.pop(u.id, None)
    check(
        item and item[:2] == (ticket, id) and time.monotonic() - item[3] < 15,
        "Start a fresh head turn",
    )
    direction = item[2]
    check(len(file) == 2, "Capture two frames")
    first, second = [analyze(f, True, True) for f in file]
    check(len(first) == len(second) == 1, "Show one face throughout")
    _, v, x = first[0]
    _, w, y = second[0]
    check(
        v is not None and w is not None and float(v @ w) >= 0.48,
        "Use the same clear face in both frames",
    )
    check(
        abs(x) < 0.16 and direction * (y - x) > 0.14,
        "Turn not detected. Try again or review manually.",
    )
    return scan(id, file[0], u, s)


def record(s, l, u, action, before, after):
    changes = {
        k: [before.get(k), after.get(k)]
        for k in set(before) | set(after)
        if before.get(k) != after.get(k)
    }
    if changes:
        s.add(
            RollEvent(
                lesson=l.id,
                actor=u.id,
                stamp=int(time.time()),
                action=action,
                changes=changes,
                version=l.version,
            )
        )


@app.get("/api/history/{id}")
def history(id: int, u=Depends(auth), s=Depends(db)):
    lesson(s, u, id)
    return [
        public(e, "actor", "stamp", "action", "changes", "version")
        for e in s.scalars(
            select(RollEvent)
            .where(RollEvent.lesson == id)
            .order_by(RollEvent.id.desc())
            .limit(100)
        )
    ]


class Reset(BaseModel):
    version: int
    action: str
    student: int = 0


@app.post("/api/reset/{id}")
def reset(id: int, p: Reset, u=Depends(auth), s=Depends(db)):
    l = lesson(s, u, id)
    r = latest(s, l)
    writable(l, r)
    need(u.admin or settings(s).lecturerReset)
    check(p.version == l.version, "Refresh the roster first")
    before = working(l, r)
    marks = dict(before)
    if p.action == "undo":
        event = s.scalar(
            select(RollEvent)
            .where(RollEvent.lesson == id)
            .order_by(RollEvent.id.desc())
            .limit(1)
        )
        check(
            event and event.action == "Scan" and event.version == l.version,
            "Only the last unchanged scan can be undone",
        )
        for k, (old, new) in event.changes.items():
            if old is None:
                marks.pop(k, None)
            else:
                marks[k] = old
    else:
        check(p.action in ("one", "all"), "Invalid reset")
        for k, m in before.items():
            if p.action == "all" or k == str(p.student):
                if l.final:
                    marks[k] = {
                        **m,
                        "score": None,
                        "manual": False,
                        "status": "Unverified",
                    }
                else:
                    marks.pop(k, None)
    check(before != marks, "No marks to reset")
    save_marks(l, r, marks)
    l.version = p.version + 1
    record(s, l, u, p.action, before, marks)
    commit(s, u, f"Session {id} · {p.action} · student {p.student}")


@app.post("/api/card/{id}")
def card_attendance(id: int, file: UploadFile, u=Depends(auth), s=Depends(db)):
    from backend.barcode import read_card
    l = lesson(s, u, id)
    check(isopen(l), "Attendance is closed.")
    code = read_card(file)
    if not code:
        return {"state": "unreadable"}
    with lock:
        s.rollback()
        l = lesson(s, u, id)
        check(isopen(l), "Attendance is closed.")
        matches = [st for st in roster(s, l) if (st.college_id or st.roll) == code
                   and (st.info or {}).get("status") != "Inactive"]
        check(len(matches) == 1, "No unique active student with this ID in this class.")
        student = matches[0]
        k = str(student.id)
        r = latest(s, l)
        before = working(l, r)
        old = before.get(k, {})
        result = dict(name=student.name, roll=student.roll)
        if old.get("status") == "Present":
            return dict(result, state="Already present")
        check(not old.get("manual"), "Manual decision kept. Review this student in the roll.")
        marks = dict(before)
        marks[k] = dict(status="Present", manual=False, score=None, method="ID barcode")
        save_marks(l, r, marks)
        l.version += 1
        record(s, l, u, "ID barcode", before, marks)
        commit(s, u, f"Card check-in {id} student {k}")
        return dict(result, state="Present")


@app.post("/api/scan/{id}")
def scan(
    id: int, file: UploadFile, u=Depends(auth), s=Depends(db), complete: bool = False
):
    file.file.seek(0)
    l = lesson(s, u, id)
    r = latest(s, l)
    writable(l, r)
    faces = analyze(file)
    profiles = {
        a.id: np.frombuffer(cipher.decrypt(a.face.encode()), np.float32)
        for a in roster(s, l)
        if a.face
        and a.expires > time.time()
        and (
            str(a.id) in l.marks
            if l.final
            else (a.info or {}).get("status") != "Inactive"
        )
    }
    marks = working(l, r)
    before = dict(marks)
    version = l.version
    boxes = []
    seen = set()
    for box, v, *warnings in faces:
        sid, score, label = vision.match(v, profiles)
        if warnings:
            label = warnings[0]
        if sid and sid in seen:
            sid, label = None, "Duplicate · verify"
        if sid:
            seen.add(sid)
        if sid:
            k = str(sid)
            prev = marks.get(k, {})
            if prev.get("status") == "Present":
                label = "Already marked"
            elif prev.get("manual"):
                label = "Manual decision kept"
            else:
                marks[k] = dict(status="Present", score=score, manual=False)
        boxes.append(dict(box=box, sid=sid, label=label, score=score))
    if complete and not l.final:
        for student in roster(s, l):
            k = str(student.id)
            if (student.info or {}).get("status") == "Inactive":
                continue
            if marks.get(k, {}).get("status", "Unverified") == "Unverified":
                marks[k] = dict(
                    status="Absent", manual=False, score=None, unmatched=True
                )
    if marks != before:
        save_marks(l, r, marks)
        l.version = version + 1
        record(s, l, u, "Scan", before, marks)
    if any(b["label"].startswith("Duplicate") for b in boxes):
        for admin in s.scalars(select(User).where(User.admin.is_(True))):
            notify(
                s,
                admin.id,
                f"Repeated identity suggestion · check {l.subject} {l.day} {l.group}",
            )
    commit(s, u, f"Scanned session {id}")
    return boxes


class Review(BaseModel):
    statuses: dict[str, str]
    version: int
    finalize: bool = False


@app.post("/api/review/{id}")
def review(id: int, p: Review, u=Depends(auth), s=Depends(db)):
    l = lesson(s, u, id)
    r = latest(s, l)
    writable(l, r)
    check(p.version == l.version, "Session changed. Refresh and retry.")
    marks = working(l, r)
    for a in roster(s, l):
        k = str(a.id)
        if l.final and k not in l.marks:
            continue
        if not l.final and (a.info or {}).get("status") == "Inactive":
            marks.pop(k, None)
            continue
        status = p.statuses.get(k, "Unverified")
        check(status in ["Unverified", "Present", "Absent"], "Invalid status")
        check(not p.finalize or status != "Unverified", "Review all students first")
        prev = marks.get(k, {})
        if prev.get("status") != status:
            marks[k] = dict(
                status=status, manual=status != "Unverified", score=prev.get("score")
            )
        if l.final:
            marks[k].update(
                **{
                    key: value
                    for key, value in l.marks[k].items()
                    if key in ("name", "roll", "department", "group")
                }
            )
        elif p.finalize:
            marks[k].update(
                name=a.name,
                roll=a.roll,
                group=a.group,
                department=(a.info or {}).get("department")
                or (l.info or {}).get("department", ""),
            )
    check(marks, "Add students first")
    before = working(l, r)
    if not u.admin and not settings(s).lecturerReset:
        need(
            all(
                m.get("status") == "Unverified"
                or marks.get(k, {}).get("status") == m.get("status")
                for k, m in before.items()
            ),
            "Only an administrator can change existing decisions",
        )
    save_marks(l, r, marks, p.finalize)
    l.version = p.version + 1
    record(s, l, u, "Finalize" if p.finalize else "Review", before, marks)
    commit(s, u, f"Review {id} final={l.final}")


@app.get("/api/report/{id}/{kind}")
def report(id: int, kind: str, u=Depends(auth), s=Depends(db)):
    l = lesson(s, u, id)
    check(l.final, "Finalize first")
    rows = [["Date", "Class", "Subject", "Roll", "Name", "Status", "Cosine", "Method"]]
    for m in l.marks.values():
        rows.append(
            [
                l.day,
                m.get("group", l.group),
                l.subject,
                m["roll"],
                m["name"],
                m["status"],
                str(m.get("score") or "-"),
                m.get("method")
                or (
                    "Manual"
                    if m["manual"]
                    else "No match"
                    if m.get("unmatched")
                    else "Reviewed AI"
                ),
            ]
        )
    buf = io.BytesIO()
    if kind == "xlsx":
        book = openpyxl.Workbook()
        for row in rows:
            book.active.append(
                ["'" + x if x.startswith(("=", "+", "-", "@")) else x for x in row]
            )
        book.save(buf)
    else:
        c = Canvas(buf, pagesize=(842, 595))
        for i, row in enumerate(rows):
            if i % 30 == 0:
                if i:
                    c.showPage()
                c.setFont("Helvetica-Bold", 15)
                c.drawString(
                    26,
                    560,
                    f"AttendVision   /   {l.start} - {l.end} IST   /   Session {id}",
                )
                c.setFont("Helvetica", 9)
            for j, (x, item) in enumerate(
                zip([26, 91, 205, 355, 445, 615, 679, 735], row)
            ):
                c.drawString(
                    x, 530 - 17 * (i % 30), item[: [11, 19, 26, 15, 28, 12, 9, 16][j]]
                )
        c.save()
    return Response(buf.getvalue(), media_type="application/octet-stream")


class Password(BaseModel):
    current: str = ""
    password: str = Field(min_length=8, max_length=128)


@app.post("/api/password/{id}")
def password(id: int, p: Password, u=Depends(auth), s=Depends(db)):
    target = s.get(User, id)
    need(target and (id == u.id or (u.admin and not target.admin)))
    if id == u.id:
        try:
            ph.verify(u.password, p.current)
        except Exception:
            raise HTTPException(400, "Check your current password")
    target.password = ph.hash(p.password)
    commit(s, u, f"Password changed for account {id}")


@app.get("/api/events")
def events(u=Depends(auth), s=Depends(db)):
    need(u.admin)
    return [
        public(e, "actor", "event", "stamp")
        for e in s.scalars(select(Audit).order_by(Audit.id.desc()).limit(100))
    ]


from backend.storage import storage_info, create_backup, restore_copy


@app.get("/api/storage")
def storage(u=Depends(auth)):
    need(u.admin)
    return storage_info(engine, data)


@app.post("/api/backup")
def backup(u=Depends(auth), s=Depends(db)):
    need(u.admin)
    with lock:
        name = create_backup(engine, data)
        commit(s, u, "Backup " + name)
        return name


@app.post("/api/restore/{name}")
def restore(name: str, u=Depends(auth), s=Depends(db)):
    need(u.admin)
    with lock:
        folder = restore_copy(engine, data, name, key)
        commit(s, u, "Restored isolated copy " + folder)
        return folder


from fastapi import Form
import base64, re
from PIL import Image, ImageOps


from backend.models import ApprovalPolicy, Review
from backend.approval_mail import deliver, public_url, mail_ready, brevo
from fastapi import BackgroundTasks, File
import hashlib


def hybrid(s, group):
    policy = s.get(ApprovalPolicy, group)
    return policy.hybrid if policy else True


def send_check(sid, ticket, raw):
    with Session(engine) as s:
        review = s.get(Review, sid)
        a = s.get(Student, sid)
        if not review or review.ticket != ticket or not a or not a.face:
            return
        address = (a.info or {}).get("email", "").strip()
        s.rollback()
        try:
            status = deliver(address, raw)
        except Exception:
            status = "Email status unknown. Check provider logs before resending."
        s.query(Review).filter_by(student=sid, ticket=ticket).update({"mail": status})
        s.commit()


def issue_check(s, a, review, tasks):
    check(a.face and a.expires > time.time() and (a.info or {}).get("status") != "Inactive",
          "Active enrollment required")
    raw = secrets.token_urlsafe(32)
    review.ticket = hashlib.sha256(raw.encode()).hexdigest()
    review.expires = min(a.expires, int(time.time()) + 86400)
    review.mail = "Queued"
    tasks.add_task(send_check, a.id, review.ticket, raw)
    return raw


@app.post("/api/verify-registration")
def verify_registration(request: Request, token: str = Form(...), file: UploadFile = File(...), s=Depends(db)):
    throttle("verify:" + request.client.host)
    digest = hashlib.sha256(token.encode()).hexdigest()
    review = s.scalar(select(Review).where(Review.ticket == digest))
    check(review and review.expires > time.time(), "Test link expired or replaced. Ask your lecturer for a new one.")
    a = s.get(Student, review.student)
    check(a and a.face and a.expires > time.time() and (a.info or {}).get("status") != "Inactive",
          "Registration unavailable")
    faces = analyze(file, True)
    check(len(faces)==1 and faces[0][1] is not None, "Use one clear, well-lit selfie.")
    v = faces[0][1]
    reference = np.frombuffer(cipher.decrypt(a.face.encode()), np.float32).reshape(-1, v.size)
    return {"match": bool(v @ reference[0] >= .55)}


@app.post("/api/reference/{id}")
def reference_photo(id: int, file: UploadFile, consent: bool = Form(...), u=Depends(auth), s=Depends(db)):
    a = s.get(Student, id)
    need(a and consent)
    allowed(s, u, a.group)
    check(a.college_id and not a.face and not s.get(Submission,id), "Set a college ID and reset any existing registration first.")
    faces = analyze(file, True)
    check(len(faces)==1 and faces[0][1] is not None, "Upload one clear official portrait.")
    review = Review(student=id, reference=cipher.encrypt(np.asarray(faces[0][1],np.float32).tobytes()).decode(),
                    until=int(time.time()) + min(7,settings(s).retention)*86400)
    s.merge(review)
    commit(s,u,f"Official portrait and consent verified {id}")


def assess_registration(s, a, review, vectors):
    if not hybrid(s,a.group):
        return "Manual review"
    if not review.reference or review.until <= time.time():
        return "No current official portrait"
    ref = np.frombuffer(cipher.decrypt(review.reference.encode()),np.float32)
    if ref.size != vectors.shape[1] or np.min(vectors @ ref) < .60:
        return "Official portrait match uncertain"
    return "Automatic approval"


class LinkAction(BaseModel):
    group: str
    action: str
    hours: int = Field(default=24, ge=1, le=168)


def active_invite(s, token):
    link = s.scalar(select(Invite).where(Invite.token == token))
    check(
        link and link.enabled and link.expires > time.time(),
        "Registration link is disabled or expired. Ask your lecturer for a new link.",
    )
    owner = s.get(User, link.owner)
    need(owner and owner.active)
    allowed(s, owner, link.group)
    return link


@app.post("/api/links")
def manage_links(p: LinkAction, u=Depends(auth), s=Depends(db)):
    allowed(s, u, p.group)
    with lock:
        link = s.get(Invite, p.group)
        if p.action in ("manual","hybrid"):
            s.merge(ApprovalPolicy(group=p.group, hybrid=p.action=="hybrid"))
        elif p.action == "create":
            link = link or Invite(group=p.group)
            link.owner = u.id
            link.token = secrets.token_urlsafe(32)
            link.expires = int(time.time()) + p.hours * 3600
            link.enabled = True
            s.add(link)
        elif p.action in ("disable", "enable"):
            check(link and link.expires > time.time(), "Create a fresh link")
            link.enabled = p.action == "enable"
        else:
            check(p.action == "view", "Invalid link action")
        if p.action != "view":
            commit(s, u, f"Registration link {p.action} · {p.group}")
        entries = []
        for sub in s.scalars(
            select(Submission)
            .join(Student, Student.id == Submission.student)
            .where(Student.group == p.group)
        ):
            entries.append(
                dict(
                    student=sub.student,
                    state=sub.state,
                    stamp=sub.stamp,
                    preview=base64.b64encode(
                        cipher.decrypt(sub.preview.encode())
                    ).decode()
                    if sub.preview
                    else None,
                )
            )
        return dict(
            link=public(link, "token", "expires", "enabled") if link else None,
            public_url=public_url(), mail_ready=mail_ready(), brevo_connected=brevo.configured(),
            entries=entries, hybrid=hybrid(s,p.group),
            reviews={r.student: dict(reason=r.reason, mail=r.mail,
                         trusted=bool(r.reference and r.until>time.time()))
                     for r in s.scalars(select(Review).join(Student, Student.id==Review.student).where(Student.group==p.group))},
        )


class Lookup(BaseModel):
    token: str = Field(max_length=64)
    college_id: str = ""


def candidate(s, token, code):
    link = active_invite(s, token)
    check(re.fullmatch("[A-Za-z0-9]{10}", code), "Enter exactly 10 letters or digits")
    a = s.scalar(
        select(Student).where(
            Student.group == link.group, Student.college_id == code.upper()
        )
    )
    check(
        a
        and (a.info or {}).get("status") != "Inactive"
        and not a.face
        and not s.get(Submission, a.id),
        "Registration unavailable. Check your ID or ask your lecturer to review or reset it.",
    )
    return a


@app.post("/api/join/check")
def lookup(p: Lookup, request: Request, s=Depends(db)):
    throttle("join:" + request.client.host)
    link = active_invite(s, p.token)
    if p.college_id:
        candidate(s, p.token, p.college_id)
    return dict(group=link.group, days=settings(s).retention)


def unique_template(s, sid, vectors):
    others = list(
        s.scalars(
            select(Student.face).where(
                Student.id != sid,
                Student.expires > time.time(),
                Student.face.isnot(None),
            )
        )
    )
    others += list(
        s.scalars(
            select(Submission.template).where(
                Submission.student != sid, Submission.state == "Pending"
            )
        )
    )
    for blob in others:
        ref = np.frombuffer(cipher.decrypt(blob.encode()), np.float32).reshape(
            -1, vectors.shape[1]
        )
        check(
            float(np.max(vectors @ ref.T)) < 0.55,
            "Possible duplicate face. Contact your lecturer.",
        )


def pose_hint(step, row, x, y):
    if row is None:
        return "No face detected. Look toward the camera and make a smaller movement."
    if row[1] is None:
        return {
            "Partial view": "Move back slightly so your forehead and chin fit inside the circle.",
            "Too distant": "Move closer to the camera.",
            "Blurred": "Hold still for a moment so the camera can focus.",
            "Check lighting": "Face a light source and avoid bright light behind you.",
        }.get(row[4] if len(row)>4 else None, "Center your face and hold still.")
    dx, dy = row[2] - x, row[3] - y
    if step >= 3 and abs(dx) >= .16:
        return "Turn back to face the camera."
    # The front-camera preview is mirrored. The actual image is not.
    passed = (
        abs(row[2]) < .16 and .25 < row[3] < .85,
        dx > .10 and abs(dy) < .22,
        dx < -.10 and abs(dy) < .22,
        # Browser checks expressions over time. Validate frontal stills here.
        abs(dy) < .18,
        abs(dy) < .18,
    )
    return "" if passed[step] else (
        "Face the camera at eye level.", "Turn your head slightly left.",
        "Turn your head slightly right.", "Look straight ahead after blinking.",
        "Face forward and smile.",
    )[step]


@app.post("/api/join/pose")
def guide(request: Request, file: UploadFile, token: str = Form(...),
          college_id: str = Form(...), consent: bool = Form(...),
          step: int = Form(..., ge=0, le=4), x: float = Form(0), y: float = Form(0),
          s=Depends(db)):
    need(consent, "Consent is required")
    candidate(s, token, college_id)
    throttle("guide:" + request.client.host + ":" + college_id.upper())
    check(0 < file.size <= 1200000, "Use a smaller camera image.")
    faces = analyze(file, True, True)
    if len(faces) > 1:
        return dict(hint="More than one face detected. Keep only your face in the circle.")
    row = faces[0] if faces else None
    hint = pose_hint(step, row, x, y)
    if hint:
        return dict(hint=hint)
    return dict(hint="", x=row[2], y=row[3])


@app.post("/api/join/submit")
def submit_registration(
    tasks: BackgroundTasks,
    request: Request,
    file: list[UploadFile],
    token: str = Form(...),
    college_id: str = Form(...),
    consent: bool = Form(...),
    s=Depends(db),
):
    throttle("photo:" + request.client.host)
    need(consent, "Consent is required")
    check(
        len(file) == 5 and sum(f.size or 0 for f in file) <= 6000000,
        "Capture all five guided views",
    )
    candidate(s, token, college_id)
    poses = []
    for f in file:
        faces = analyze(f, True, True)
        check(
            len(faces) == 1 and faces[0][1] is not None,
            "Keep one clear face in each frame. Retake the photos.",
        )
        poses.append(faces[0])
    for step, row in enumerate(poses):
        hint = pose_hint(step, row, poses[0][2], poses[0][3])
        check(not hint, hint)
    vectors = np.stack([row[1] for row in poses]).astype(np.float32)
    check(
        float(np.min(vectors @ vectors.T)) >= 0.48,
        "Use the same face and turn slightly. Retake all five views.",
    )
    file[0].file.seek(0)
    out = io.BytesIO()
    with Image.open(file[0].file) as img:
        thumb = ImageOps.exif_transpose(img).convert("RGB")
        thumb.thumbnail((320, 320))
        thumb.save(out, "JPEG", quality=85)
    s.rollback()
    with lock:
        a = candidate(s, token, college_id)
        review = s.get(Review,a.id) or Review(student=a.id)
        review.reason = assess_registration(s,a,review,vectors)
        try:
            unique_template(s,a.id,vectors)
        except HTTPException as exc:
            if not hybrid(s,a.group) or "duplicate" not in exc.detail:
                raise
            review.reason = "Possible duplicate. Resolve before approval."
        auto = review.reason == "Automatic approval"
        review.reference = review.until = None
        review.ticket = review.mail = review.expires = None
        s.add(review)
        v = vectors.mean(axis=0)
        bundle = np.vstack([v / np.linalg.norm(v), vectors])
        template = cipher.encrypt(bundle.tobytes()).decode()
        state = "Approved" if auto else "Pending"
        stamp = int(time.time())
        s.add(Submission(student=a.id,college_id=a.college_id,state=state,stamp=stamp,
            preview=None if auto else cipher.encrypt(out.getvalue()).decode(),
            template=None if auto else template))
        if auto:
            a.face = template
            a.expires = stamp + settings(s).retention * 86400
            issue_check(s,a,review,tasks)
        notify(s,s.get(Invite,a.group).owner, review.reason + " · " + a.group)
        s.add(
            Audit(
                actor=None,
                event=f"Consent and self-registration submitted {a.id} · {review.reason}",
                stamp=int(time.time()),
            )
        )
        s.commit()
    return {"state": state}


@app.post("/api/registration/{id}/{action}")
def registration_decision(id: int, action: str, tasks: BackgroundTasks, u=Depends(auth), s=Depends(db)):
    with lock:
        a = s.get(Student, id)
        need(a)
        allowed(s, u, a.group)
        sub = s.get(Submission, id)
        review = s.get(Review,id)
        if action == "resend":
            check(sub and sub.state=="Approved","Approval required")
            review = review or Review(student=id)
            s.add(review)
            raw = issue_check(s,a,review,tasks)
            commit(s,u,f"Reissued private registration test {id}")
            return {"token":raw}
        if action == "reset":
            if review:
                s.delete(review)
            check(sub or a.face or review, "No registration to reset")
            if sub:
                s.delete(sub)
            a.face = a.expires = None
        else:
            check(
                sub and sub.state == "Pending" and action in ("approve", "reject"),
                "Registration already reviewed",
            )
            if action == "approve":
                check(
                    not a.face
                    and sub.college_id == a.college_id
                    and (a.info or {}).get("status") != "Inactive"
                    and time.time() - sub.stamp < 604800,
                    "Student details changed or request expired",
                )
                unique_template(
                    s,
                    id,
                    np.frombuffer(
                        cipher.decrypt(sub.template.encode()), np.float32
                    ).reshape(-1, 128),
                )
                a.face = sub.template
                a.expires = sub.stamp + settings(s).retention * 86400
                check(
                    a.expires > time.time(),
                    "Registration expired. Reset and try again.",
                )
                review = review or Review(student=id)
                s.add(review)
                issue_check(s,a,review,tasks)
            if review:
                review.reason = "Lecturer " + ("approved" if action=="approve" else "rejected")
            sub.state = "Approved" if action == "approve" else "Rejected"
            sub.preview = sub.template = None
        commit(s, u, f"Student registration {action} {id}")


import sys
from backend.proximity import install

install(sys.modules[__name__])

if (root / "web/dist").exists():
    app.mount("/", StaticFiles(directory=root / "web/dist", html=True))
