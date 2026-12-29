import tkinter as tk
from tkinter import ttk
from app import Session, engine, User, select, ph, commit

root = tk.Tk()
root.title("AttendVision | Administrator recovery")
root.attributes("-topmost", True)
box = ttk.Frame(root, padding=24)
box.pack(fill="both", expand=True)
with Session(engine) as db:
    admin = db.scalar(select(User).where(User.admin.is_(True)))
    uid, email = admin.id, admin.email
ttk.Label(box,text="Reset your password",font=("Segoe UI",16,"bold")).pack(anchor="w")
ttk.Label(box,text=email).pack(anchor="w",pady=(4,16))
entries = []
for label in ("New password (8 to 128 characters)", "Confirm new password"):
    ttk.Label(box,text=label).pack(anchor="w")
    entry = ttk.Entry(box,show="*",width=38,font=("Segoe UI",12))
    entry.pack(fill="x",pady=(3,12))
    entries.append(entry)
show = tk.BooleanVar()
def toggle():
    for entry in entries:
        entry.configure(show="" if show.get() else "*")
ttk.Checkbutton(box,text="Show passwords",variable=show,command=toggle).pack(anchor="w")
status = ttk.Label(box,text="",foreground="#a22622",wraplength=350)
status.pack(anchor="w",pady=10)
def save(event=None):
    password = entries[0].get()
    if not 8 <= len(password) <= 128:
        return status.configure(text="Use 8 to 128 characters.")
    if password != entries[1].get():
        return status.configure(text="The two passwords do not match.")
    try:
        with Session(engine) as db:
            user = db.get(User,uid)
            if not user or not user.admin or user.email != email:
                return status.configure(text="Account changed. Close this window and retry.")
            user.password = ph.hash(password)
            commit(db,user,"Local administrator password recovery")
    except Exception:
        return status.configure(text="Could not save. Please try again.")
    for entry in entries:
        entry.delete(0,"end")
        entry.configure(state="disabled")
    root.unbind("<Return>")
    status.configure(text="Password saved. Sign in with your new password.",foreground="#086744")
    button.configure(text="Close",command=root.destroy)
button = ttk.Button(box,text="Save new password",command=save)
button.pack(fill="x")
root.bind("<Return>",save)
root.update_idletasks()
root.geometry("+%d+%d"%((root.winfo_screenwidth()-root.winfo_width())//2,(root.winfo_screenheight()-root.winfo_height())//2))
root.after(250,entries[0].focus_force)
root.mainloop()
