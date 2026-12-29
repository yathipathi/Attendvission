from app import Session, engine, User, Teacher, adduser, select
from getpass import getpass

with Session(engine) as s:
    if not s.scalar(select(User.id).where(User.admin == True)):
        email = input("Admin email: ").strip()
        password = getpass("Admin password (8+ characters): ")
        if not 8 <= len(password) <= 128 or "@" not in email:
            raise SystemExit("Invalid email or password. Run setup again.")
        adduser(s, Teacher(name="Administrator", email=email, password=password), True)
        s.commit()
        print("Administrator created.")
