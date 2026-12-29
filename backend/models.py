from sqlalchemy import Column, Integer, String, Boolean, JSON
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class User(Base):
    info = Column(JSON, default=dict)
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    email = Column(String, unique=True)
    password = Column(String)
    admin = Column(Boolean, default=False)
    active = Column(Boolean, default=True)


class Student(Base):
    college_id = Column(String, nullable=True)
    info = Column(JSON, default=dict)
    __tablename__ = "students"
    id = Column(Integer, primary_key=True)
    group = Column(String)
    roll = Column(String, unique=True)
    name = Column(String)
    face = Column(String)
    expires = Column(Integer)
    actor = Column(Integer)


class Lesson(Base):
    info = Column(JSON, default=dict)
    __tablename__ = "lessons"
    id = Column(Integer, primary_key=True)
    group = Column(String)
    subject = Column(String)
    teacher = Column(Integer)
    day = Column(String)
    start = Column(String)
    end = Column(String)
    final = Column(Boolean, default=False)
    marks = Column(JSON, default=dict)
    version = Column(Integer, nullable=False)
    __mapper_args__ = {"version_id_col": version}


class Reopen(Base):
    __tablename__ = "reopen_requests"
    id = Column(Integer, primary_key=True)
    lesson_id = Column(Integer, index=True, nullable=False)
    requester = Column(Integer, nullable=False)
    reason = Column(String)
    created = Column(Integer)
    state = Column(String, default="Pending")
    reviewer = Column(Integer)
    note = Column(String)
    deadline = Column(Integer)
    original = Column(JSON)
    draft = Column(JSON)


class Audit(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True)
    actor = Column(Integer)
    event = Column(String)
    stamp = Column(Integer)


class Campus(Base):
    __tablename__ = "campus"
    id = Column(Integer, primary_key=True)
    settings = Column(JSON)


class Notice(Base):
    __tablename__ = "notices"
    id = Column(Integer, primary_key=True)
    recipient = Column(Integer, index=True)
    message = Column(String)
    stamp = Column(Integer)


class Change(Base):
    __tablename__ = "student_changes"
    id = Column(Integer, primary_key=True)
    student = Column(Integer, index=True)
    actor = Column(Integer)
    stamp = Column(Integer)
    fields = Column(JSON)


def migrate(engine):
    from sqlalchemy import inspect

    with engine.begin() as con:
        if "college_id" not in {
            c["name"] for c in inspect(con).get_columns("students")
        }:
            con.exec_driver_sql("ALTER TABLE students ADD COLUMN college_id VARCHAR")
            import re
            from sqlalchemy import text

            for sid, roll in con.exec_driver_sql(
                "SELECT id,roll FROM students"
            ).fetchall():
                if re.fullmatch("[A-Za-z0-9]{10}", roll or ""):
                    con.execute(
                        text("UPDATE students SET college_id=:code WHERE id=:sid"),
                        dict(code=roll.upper(), sid=sid),
                    )
        con.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS ux_student_college_id ON students(college_id)"
        )
        for table in ("users", "students", "lessons"):
            if "info" not in {c["name"] for c in inspect(con).get_columns(table)}:
                con.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN info JSON")


class RollEvent(Base):
    __tablename__ = "roll_events"
    id = Column(Integer, primary_key=True)
    lesson = Column(Integer, index=True)
    actor = Column(Integer)
    stamp = Column(Integer)
    action = Column(String)
    changes = Column(JSON)
    version = Column(Integer)


class Invite(Base):
    __tablename__ = "registration_links"
    group = Column(String, primary_key=True)
    token = Column(String, unique=True)
    owner = Column(Integer)
    expires = Column(Integer)
    enabled = Column(Boolean)


class Submission(Base):
    __tablename__ = "registrations"
    student = Column(Integer, primary_key=True)
    state = Column(String)
    template = Column(String)
    preview = Column(String)
    stamp = Column(Integer)
    college_id = Column(String)

class PairedPhone(Base):
    __tablename__="paired_phones"
    student=Column(Integer,primary_key=True)
    public_key=Column(String,unique=True)
    approved=Column(Boolean,default=False)
    code=Column(String)

class ApprovalPolicy(Base):
    __tablename__ = "approval_policy"
    group = Column(String, primary_key=True)
    hybrid = Column(Boolean)


class Review(Base):
    __tablename__ = "registration_review"
    student = Column(Integer, primary_key=True)
    reference = Column(String)
    until = Column(Integer)
    reason = Column(String)
    ticket = Column(String)
    expires = Column(Integer)
    mail = Column(String)
