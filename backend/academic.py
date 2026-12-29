from datetime import date, datetime, timedelta
from pydantic import BaseModel, Field
from sqlalchemy import select
from fastapi import HTTPException
from .models import Campus, Lesson, User, Notice
import time, zipfile, openpyxl


def require(ok, msg):
    if not ok:
        raise HTTPException(400, msg)


class Settings(BaseModel):
    lecturerReset: bool = True
    college: str = ""
    departments: str = ""
    branches: str = ""
    academicYears: str = ""
    years: str = ""
    semesters: str = ""
    sections: str = ""
    subjects: str = ""
    rooms: str = ""
    labs: str = ""
    holidays: str = ""
    breaks: str = ""
    calendar: str = ""
    working: str = "Mon,Tue,Wed,Thu,Fri,Sat,Sun"
    retention: int = Field(default=90, ge=1, le=365)


def items(text):
    return [v.strip() for v in text.replace("\n", ",").split(",") if v.strip()]


def settings(s):
    row = s.get(Campus, 1)
    return Settings(**row.settings) if row else Settings()


def clock(x):
    try:
        require(datetime.strptime(x, "%H:%M").strftime("%H:%M") == x, "Use HH:MM")
    except ValueError:
        raise HTTPException(400, "Use HH:MM")
    return x


days = "Mon Tue Wed Thu Fri Sat Sun".split()


def validate(config):
    require(
        items(config.working) and set(items(config.working)) <= set(days),
        "Use Mon,Tue,Wed,Thu,Fri,Sat,Sun for working days",
    )
    for day in items(config.holidays):
        try:
            require(date.fromisoformat(day).isoformat() == day, "Use YYYY-MM-DD")
        except ValueError:
            raise HTTPException(400, "Use YYYY-MM-DD for holidays")
    for interval in items(config.breaks):
        pair = interval.split("-")
        require(
            len(pair) == 2 and clock(pair[0]) < clock(pair[1]),
            "Use HH:MM-HH:MM for breaks",
        )


def groups(l):
    return [l.group] + (l.info or {}).get("extra", [])


def window(l):
    meta = l.info or {}
    return meta.get("opens") or l.start, meta.get("deadline") or l.end


def notify(s, uid, message):
    s.add(Notice(recipient=uid, message=message, stamp=int(time.time())))


class Slot(BaseModel):
    id: int = 0
    group: str
    subject: str
    day: date
    start: str
    end: str
    teacher: int
    weeks: int = Field(default=1, ge=1, le=26)
    department: str = ""
    branch: str = ""
    academicYears: str = ""
    years: str = ""
    semesters: str = ""
    period: str = ""
    room: str = ""
    combined: str = ""
    opens: str = ""
    closes: str = ""
    grace: int = Field(default=0, ge=0, le=120)
    repeat: str = "weekly"
    until: str = ""
    dates: str = ""
    substitute: int = 0


def plan(s, p, config):
    teacher = p.substitute or p.teacher
    for uid in {teacher, p.teacher}:
        t = s.get(User, uid)
        require(t and t.active and not t.admin, "Choose an active lecturer")
    primary = p.group.strip().upper()
    extra = list(dict.fromkeys(items(p.combined.upper())))
    require(
        primary and primary not in extra and p.subject.strip(),
        "Check section and subject",
    )
    opens = clock(p.opens or p.start)
    closes = clock(p.closes or p.end)
    deadline = (
        datetime.strptime(closes, "%H:%M") + timedelta(minutes=p.grace)
    ).strftime("%H:%M")
    require(
        clock(p.start) <= opens < closes <= deadline <= clock(p.end),
        "Attendance and grace must fit within the class",
    )
    for pair in items(config.breaks):
        a, b = pair.split("-")
        require(p.end <= a or p.start >= b, "Period overlaps a break")
    old = s.get(Lesson, p.id) if p.id else None
    if p.id:
        from .models import Reopen

        require(
            old
            and not old.final
            and not old.marks
            and not s.scalar(select(Reopen.id).where(Reopen.lesson_id == p.id)),
            "Cannot change a session with attendance or requests",
        )
    try:
        until = date.fromisoformat(p.until) if p.until else None
        custom = {date.fromisoformat(d) for d in items(p.dates)}
    except ValueError:
        raise HTTPException(400, "Use YYYY-MM-DD dates")
    require(
        p.repeat in ("daily", "weekly", "semester", "custom"), "Invalid repeat option"
    )
    require(p.repeat != "semester" or until, "Choose semester end")
    step = 1 if p.repeat == "daily" else 7
    count = (until - p.day).days // step + 1 if until else p.weeks
    require(1 <= count <= 366 and len(custom) <= 365, "Choose up to 366 dates")
    dates = (
        {p.day + timedelta(days=i * step) for i in range(count)}
        if p.repeat != "custom"
        else custom | {p.day}
    )
    require(not old or len(dates) == 1, "Edit one session at a time")
    meta = p.model_dump(
        include={
            "department",
            "branch",
            "academicYears",
            "years",
            "semesters",
            "period",
            "room",
            "combined",
            "grace",
            "substitute",
        }
    )
    meta.update(
        extra=extra,
        opens=opens,
        closes=closes,
        deadline=deadline,
        original=p.teacher,
        room=p.room.strip().upper(),
    )
    saved = []
    for day in sorted(dates):
        d = day.isoformat()
        if days[day.weekday()] not in items(config.working) or d in items(
            config.holidays
        ):
            continue
        for other in s.scalars(
            select(Lesson).where(
                Lesson.day == d,
                Lesson.id != p.id,
                Lesson.start < p.end,
                Lesson.end > p.start,
            )
        ):
            require(
                other.teacher != teacher
                and not set(groups(other)).intersection([primary] + extra),
                "Class or lecturer overlap on " + d,
            )
            require(
                not meta["room"] or meta["room"] != (other.info or {}).get("room"),
                "Room occupied on " + d,
            )
        row = old or Lesson()
        if old and old.teacher != teacher:
            notify(
                s, old.teacher, "Assignment changed · " + old.day + " " + old.subject
            )
        row.day, row.start, row.end, row.group, row.subject, row.teacher, row.info = (
            d,
            p.start,
            p.end,
            primary,
            p.subject.strip(),
            teacher,
            meta,
        )
        s.add(row)
        saved.append(d)
    require(saved, "No working dates remain. Check holidays and working days.")
    notify(
        s,
        teacher,
        ("Substitute · " if p.substitute else "Schedule · ")
        + primary
        + " "
        + p.subject
        + " "
        + saved[0]
        + " "
        + p.start
        + f" ({len(saved)} sessions)",
    )
    return len(saved)


def spreadsheet(file, required, limit):
    try:
        require((file.size or 0) <= 4000000, "Maximum 4 MB")
        with zipfile.ZipFile(file.file) as z:
            require(
                sum(f.file_size for f in z.infolist()) <= 20000000,
                "Spreadsheet too large",
            )
        book = openpyxl.load_workbook(file.file, read_only=True, data_only=True)
        rows = book.active.iter_rows(max_col=30, values_only=True)
        headers = [str(x or "").strip() for x in next(rows)]
        require(
            set(required) <= set(headers), "Required columns: " + ", ".join(required)
        )
        result = []
        for i, row in enumerate(rows):
            require(i < limit, f"Maximum {limit} rows")
            record = {
                k: str(v).strip() for k, v in zip(headers, row) if k and v is not None
            }
            if record:
                require(set(required) <= set(record), f"Missing fields in row {i + 2}")
                result.append(record)
        require(result, "Empty workbook")
        return result
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Use an XLSX with dates and times stored as text")
