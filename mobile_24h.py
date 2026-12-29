import os,re,subprocess,time,socket,threading,uvicorn,httpx
from pathlib import Path
from student_gateway import app
from fastapi import Response
from backend.runtime import data,root
from datetime import datetime,timezone,timedelta

session=data/"mobile-session.txt"
end=0
@app.middleware("http")
async def expiry(request,call_next):
    if time.time()>=end:
        return Response(status_code=410)
    return await call_next(request)

if __name__=="__main__":
    with httpx.Client(trust_env=False) as client:
        assert "/api/verify-registration" in client.get("http://127.0.0.1:8000/openapi.json").json()["paths"]
    sock=socket.socket()
    sock.bind(("127.0.0.1",0))
    port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,access_log=False,proxy_headers=False))
    thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
    thread.start()
    for _ in range(50):
        if server.started:break
        time.sleep(.1)
    assert server.started
    log=data/"mobile-cloud.log"
    with log.open("wb") as out:
        proc=subprocess.Popen([str(root/".venv/cloudflared.exe"),"tunnel","--no-autoupdate","--protocol","http2","--url",f"http://127.0.0.1:{port}"],stdout=out,stderr=out,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            for _ in range(60):
                match=re.search(r"https://[a-z0-9-]+[.]trycloudflare[.]com",log.read_text(errors="replace"))
                if match or proc.poll() is not None:break
                time.sleep(1)
            assert match and proc.poll() is None
            end=int(time.time())+86400
            record=f"{end} {match.group()}"
            session.write_text(record)
            print(record,datetime.fromtimestamp(end,timezone(timedelta(hours=5,minutes=30))),flush=True)
            while proc.poll() is None and thread.is_alive() and time.time()<end:
                time.sleep(min(1,max(0,end-time.time())))
        finally:
            if proc.poll() is None:proc.terminate()
            server.should_exit=True
            if session.exists() and session.read_text()==locals().get("record"):session.write_text("")
