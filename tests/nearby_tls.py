import tempfile, os, threading, time, ssl, urllib.request, zipfile, uvicorn
from pathlib import Path

with tempfile.TemporaryDirectory() as d:
    os.environ["AV_HOME"] = d
    for k in ("DATABASE_URL", "AV_KEY_FILE", "AV_BACKUPS"):
        os.environ.pop(k, None)
    import app

    with zipfile.ZipFile("android/AttendVision-Nearby.apk") as apk:
        ca = apk.read("res/raw/pilot_ca.pem")
        assert ca == Path("android/res/raw/pilot_ca.pem").read_bytes()
    server = uvicorn.Server(
        uvicorn.Config(
            app.app,
            host="127.0.0.1",
            port=0,
            ssl_certfile="private/nearby-tls.pem",
            ssl_keyfile="private/nearby-tls.key",
            log_level="error",
        )
    )
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    try:
        for _ in range(80):
            if server.started:
                break
            time.sleep(0.1)
        port = server.servers[0].sockets[0].getsockname()[1]
        with urllib.request.urlopen(
            f"https://127.0.0.1:{port}/",
            context=ssl.create_default_context(cadata=ca.decode()),
        ) as r:
            assert r.status == 200
            print("PASS HTTPS with CA extracted from signed APK")
    finally:
        server.should_exit = True
        t.join(5)
        app.engine.dispose()
