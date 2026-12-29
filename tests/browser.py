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
    original_scan = a.vision.scan
    turns = iter([(0,.5),(.21,.5),(-.21,.5),(0,.35),(0,.65)]*2)

    def simulate_pose(raw, enroll=False, pose=False):
        if not pose:
            return original_scan(raw, enroll)
        vector = a.np.zeros(128, dtype="float32")
        vector[0] = 1
        return [([0, 0, 1, 1], vector, *next(turns))]

    a.vision.scan = simulate_pose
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
        import cv2, numpy

        video = os.path.join(folder, "sample.webm")
        writer = cv2.VideoWriter(video, cv2.VideoWriter_fourcc(*"VP80"), 10, (400, 300))
        assert writer.isOpened()
        for i in range(20):
            writer.write(numpy.full((300, 400, 3), i * 10, dtype=numpy.uint8))
        writer.release()
        subprocess.run(
            ["node", "tests/browser.cjs", str(port), video], check=True, timeout=100
        )
    finally:
        server.should_exit = True
        thread.join(5)
        a.engine.dispose()
