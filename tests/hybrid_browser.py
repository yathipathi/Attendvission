import os, tempfile, subprocess, threading, time, uvicorn

with tempfile.TemporaryDirectory() as folder:
    os.environ["AV_HOME"] = folder
    for k in ("DATABASE_URL", "AV_KEY_FILE", "AV_BACKUPS"):
        os.environ.pop(k, None)
    import app as a

    if os.getenv("AV_TEST_BUILD"):
        a.app.routes[-1].app.all_directories = [str(a.root / "web" / "dist-check")]

    with a.Session(a.engine) as s:
        a.adduser(
            s,
            a.Teacher(
                name="Demo", email="demo@example.test", password="temporary-demo-123"
            ),
            True,
        )
        s.add(
            a.Student(name="Example", group="Demo", roll="001", college_id="0123456789")
        )
        s.add(
            a.Lesson(
                day=a.now().date().isoformat(),
                start="08:00",
                end="09:00",
                subject="Math",
                teacher=1,
                group="Demo",
                final=True,
                marks={
                    "1": {
                        "status": "Absent",
                        "manual": True,
                        "name": "Example",
                        "roll": "001",
                    }
                },
            )
        )
        s.add(
            a.Lesson(
                day=a.now().date().isoformat(),
                start="00:00",
                end="23:59",
                subject="Science",
                teacher=1,
                group="Demo",
                final=False,
                marks={},
            )
        )
        s.commit()
    with a.Session(a.engine) as s:
        st = s.get(a.Student, 1)
        v = a.np.eye(1,128,dtype="float32")[0]
        st.face = a.cipher.encrypt(v.tobytes()).decode()
        st.expires = int(time.time()) + 3600
        s.commit()
    a.vision.scan = lambda raw, enroll: [([], v)]
    a.isopen = lambda lesson: not lesson.final
    server = uvicorn.Server(
        uvicorn.Config(a.app, host="127.0.0.1", port=0, log_level="error")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for i in range(100):
            if server.started:
                break
            time.sleep(0.1)
        port = server.servers[0].sockets[0].getsockname()[1]
        subprocess.run(["node", "tests/hybrid_browser.cjs", str(port)],check=True,timeout=60)
    finally:
        server.should_exit = True
        thread.join(5)
        a.engine.dispose()
