"""Private test URLs only. No login, enrollment, reports or attendance endpoints."""
import time
import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse
from pathlib import Path

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
root = Path(__file__).resolve().parent / "web" / "dist"

@app.middleware("http")
async def privacy(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response

@app.get("/")
def page():
    return HTMLResponse("""<!doctype html><html lang="en"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>AttendVision | Registration check</title>
    <style>body{background:#edf5f4;font:18px/1.6 system-ui;color:#143639;margin:5vw}main{max-width:30rem;margin:auto;background:white;border-radius:20px;padding:24px}button{background:#06675f;color:white;border:none;padding:14px;border-radius:12px;font:inherit}input{max-width:100%;margin-bottom:18px}</style>
    <main><b>AttendVision</b><h2>Test your registration</h2>
    <p id="info">Open your personal link from your approval email or lecturer.</p>
    <form hidden><input type="file" accept="image/jpeg,image/png,image/webp" capture="user" name="file" required><button>Check my face</button></form><p role="status" id="result"></p></main>
    <script>
    const form=document.querySelector('form'), result=document.querySelector('#result');
    const token=location.hash.slice(8);
    if(/^#verify=[a-zA-Z0-9_-]{43}$/.test(location.hash)){
      form.hidden=false;
      document.querySelector('#info').textContent="Take a clear selfie. It will be sent through Cloudflare to the AttendVision server for comparison. The app does not save this photo or mark attendance.";
    }
    form.onsubmit=async event=>{
      event.preventDefault();
      const body=new FormData(form);
      body.set('token',token);
      const button=form.querySelector('button');
      button.disabled=true;
      result.textContent='Checking…';
      try{
        const response=await fetch('/api/verify-registration',{method:'POST',body});
        const data=await response.json();
        result.textContent=response.ok?(data.match?'Your face matched. Registration works.':'No match. Try better lighting or ask your lecturer.'):data.detail;
      }catch{result.textContent='Check your connection or request a new link.'}
      finally{button.disabled=false;}
    };
    </script></html>""")

@app.post("/api/verify-registration")
async def verify(request: Request):
    kind=request.headers.get("content-type","")
    if not kind.startswith("multipart/form-data;") or not request.headers.get("content-length","").isdigit() or int(request.headers["content-length"])>16010000:
        return Response('{"detail":"Use a photo under 16 MB."}',413,media_type="application/json")
    async with httpx.AsyncClient(trust_env=False,timeout=25) as client:
        r=await client.post("http://127.0.0.1:8000/api/verify-registration",content=await request.body(),headers={"content-type":kind})
    if r.status_code==200:
        return {"match":r.json().get("match") is True}
    return Response('{"detail":"Check your photo and private link or contact your lecturer."}',400,media_type="application/json")
