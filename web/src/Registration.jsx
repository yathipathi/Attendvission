import React, { useState, useEffect, useRef } from "react";
import QRCode from "qrcode";

function PoseHelp({ step }) {
  const [show, setShow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setShow(true), 10000);
    return () => clearTimeout(timer);
  }, []);
  if (!show) return null;
  const [x, y, instruction] = [
    [0, 0, "Hold the camera at eye level. Center your nose in the circle and look directly at the lens."],
    [-9, 0, "Keep your shoulders still. Slowly turn your nose toward your left shoulder. Keep both eyes visible."],
    [9, 0, "Keep your shoulders still. Slowly turn your nose toward your right shoulder. Keep both eyes visible."],
    [0, 0, "Face forward. Open both eyes, slowly close them and open them again. Repeat once."],
    [0, 0, "Look straight at the lens. Raise both corners of your mouth and hold a smile."],
  ][step];
  return (
    <div className="poseHelp" role="status">
      <svg viewBox="0 0 80 90" width="72" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round">
        <ellipse cx="40" cy="44" rx="30" ry="38"/>
        <g style={{"--moveX": x+"px", "--moveY": y+"px"}}>
          <path className={step===3?"blinkDemo":""} strokeWidth="6" d="M27 35v3M53 35v3"/>
          <path d="M40 41l-3 8h6"/>
          <path className={step===4?"smileDemo":""} d="M29 56q11 13 22 0"/>
        </g>
      </svg>
      <div><strong>Try this movement</strong><br/>{instruction}{step<3 && " Hold still for two seconds."}</div>
    </div>
  );
}

export function Join({ api }) {
  const token = location.hash.slice(6),
    v = useRef(),
    stream = useRef(), detector = useRef(),
    frames = useRef([]);
  const [info, I] = useState(),
    [id, D] = useState(""),
    [step, S] = useState(-1),
    [msg, M] = useState(""),
    [busy, B] = useState(false),
    [ok, C] = useState(false);
  function stop() {
    stream.current?.getTracks().forEach((t) => t.stop());
    detector.current?.close(); detector.current=null;
    frames.current = [];
  }
  useEffect(() => {
    api("join/check", { token })
      .then(I)
      .catch((e) => M(e.message));
    return stop;
  }, []);
  async function begin(e) {
    e.preventDefault();
    B(true);
    M("");
    try {
      await api("join/check", { token, college_id: id });
      if (!window.isSecureContext || !navigator.mediaDevices)
        throw Error("Use HTTPS and a browser with camera access.");
      stream.current = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: "user", width: { ideal: 960 } },
      });
      v.current.srcObject = stream.current;
      await v.current.play();
      S(0);
    } catch (e) {
      stop();
      M(e.message);
    } finally {
      B(false);
    }
  }
  const baseline = useRef({});
  useEffect(() => {
    if (step < 0 || step >= 5) return;
    let cancelled = false, timer;
    let phase="start", blinks=0, smiles=0, closedAt=0;
    async function assess() {
      try {
        if(step>=3 && !detector.current){
          M("Preparing expression detection…");
          const {loadExpressions}=await import("./expressions");
          if(cancelled)return;
          const model=await loadExpressions();
          if(cancelled){model.close();return;}
          detector.current=model;
        }
        const video=v.current, c=document.createElement("canvas");
        const w=video.videoWidth, h=video.videoHeight, side=Math.min(w,h);
        if(!side){timer=setTimeout(assess,400);return;}
        c.width=c.height=Math.min(960,side);
        const ctx=c.getContext("2d");
        ctx.fillStyle="#808080";
        ctx.fillRect(0,0,c.width,c.height);
        ctx.beginPath();
        ctx.arc(c.width/2,c.height/2,c.width/2,0,2*Math.PI);
        ctx.clip();
        ctx.drawImage(video,(w-side)/2,(h-side)/2,side,side,0,0,c.width,c.height);
        if(step>=3){
          const faces=detector.current.detect(c).faceBlendshapes;
          const retry=()=>{timer=setTimeout(assess,55);};
          if(faces.length!==1){
            phase="start"; smiles=0;
            M("Center one face in the circle in good light.");
            return retry();
          }
          const scores=Object.fromEntries(faces[0].categories.map(t=>[t.categoryName,t.score]));
          if(step===3 && blinks<2){
            const {eyeBlinkLeft:l,eyeBlinkRight:r}=scores;
            const now=performance.now();
            if(phase==="open" && Math.min(l,r)>.48){
              phase="closed"; closedAt=now;
            }else if(Math.max(l,r)<.3){
              if(phase==="closed" && now-closedAt<2000)blinks++;
              phase="open";
            }
            M(blinks+" of 2 blinks detected");
            if(blinks<2)return retry();
          }
          if(step===4){
            smiles=(scores.mouthSmileLeft+scores.mouthSmileRight)/2>.38 ? smiles+1 : 0;
            if(smiles<3){M("Smile and hold it briefly.");return retry();}
          }
        }
        const blob=await new Promise(r=>c.toBlob(r,"image/jpeg",.9));
        if(cancelled)return;
        if(!blob)throw Error("Camera not ready. Start over.");
        const form=new FormData();
        form.append("file",blob,"view.jpg");
        for(const [k,value] of Object.entries({token,college_id:id,consent:ok,step,...baseline.current}))
          form.append(k,value);
        const result=await api("join/pose",form);
        if(cancelled)return;
        if(result.hint){
          M(result.hint);
          timer=setTimeout(assess,2050);
          return;
        }
        if(!step)baseline.current={x:result.x,y:result.y};
        frames.current.push(blob);
        if(step===4){detector.current.close();detector.current=null;stream.current.getTracks().forEach(t=>t.stop());}
        M("");
        S(step+1);
      }catch(err){
        if(cancelled)return;
        if(err.message.includes("Too many sign-ins") || err instanceof TypeError){
          M("Pausing briefly. Keep the camera open to retry this view.");
          timer=setTimeout(assess,6000);
        }else{stop();S(-1);M(err.message);}
      }
    }
    timer=setTimeout(assess,step>=3?100:1500);
    return ()=>{cancelled=true;clearTimeout(timer);};
  },[step]);
  async function capture() {
    B(true);
    try {
      const form = new FormData();
      for (const f of frames.current) form.append("file", f, "capture.jpg");
      form.append("token", token);
      form.append("college_id", id);
      form.append("consent", String(ok));
      stop();
      const result=await api("join/submit", form);
      if(result.state==="Approved") M("Registration approved. Check your email for a private test link or ask your lecturer.");
      S(6);
    } catch (e) {
      stop();
      S(-1);
      M(e.message);
    } finally {
      B(false);
    }
  }
  return (
    <main className="join">
      <section>
        <h2>AttendVision</h2>
        <h3>Face registration · {info?.group}</h3>
        {msg && <p role="status">{msg}</p>}
        {step === 6 ? (
          <>
            {!msg && <h3>Submitted for lecturer approval</h3>}
            <p>
              You can close this page. Ask your lecturer if you need a reset.
            </p>
          </>
        ) : (
          <>
            {info && step < 0 && (
              <form onSubmit={begin}>
                <label>
                  Roll number / College ID
                  <input
                    required
                    value={id}
                    maxLength={10}
                    pattern="[A-Za-z0-9]{10}"
                    placeholder="10 letters or digits"
                    onChange={(e) => D(e.target.value.trim().toUpperCase())}
                  />
                </label>
                <p>
                  Use the ID on your class roster. Keep your phone at eye level in good light. After consent, camera frames are sent to the server for guidance. Five views are captured automatically.
                </p>
                <p>
                  Your lecturer may enable automated comparison with your official portrait. Uncertain cases go to your lecturer for review. The app encrypts
                  it and removes it after review or after seven days. Face
                  templates are retained for up to {info.days} days from
                  submission. Ask your lecturer to withdraw or use manual
                  attendance.
                </p>
                <label>
                  <input
                    required
                    type="checkbox"
                    checked={ok}
                    onChange={(e) => C(e.target.checked)}
                  />{" "}
                  I consent to face registration for attendance.
                </label>
                <button disabled={busy || !ok}>Start camera</button>
              </form>
            )}
            <div className="poseGuide" hidden={step < 0 || step >= 5}>
              <small>View {step+1} of 5</small>
              <h3 aria-live="polite">{["Look straight ahead","Turn left","Turn right","Blink twice","Smile"][step]}</h3>
              <div className="poseRing" style={{"--done": (step*72)+"deg"}}>
                <video playsInline muted ref={v} />
                <b aria-hidden="true">{["◎","←","→","👀","☺"][step]}</b>
              </div>
              {step >= 0 && step < 5 && <PoseHelp key={step} step={step} />}
              <p>{step === 3 ? "Face forward and blink slowly twice." : step === 4 ? "Face forward and hold a smile." : "Keep your face inside the circle. Hold until the arrow changes."}</p>
            </div>
            {step >= 0 && (
              <>
                {step===5 && <h3>All five views captured</h3>}
                <div className="actions">
                  {step===5 && <button disabled={busy} onClick={capture}>
                    Submit for approval
                  </button>}
                  <button
                    disabled={busy}
                    className="plain"
                    onClick={() => {
                      stop();
                      S(-1);
                    }}
                  >
                    Start over
                  </button>
                </div>
              </>
            )}
          </>
        )}
      </section>
    </main>
  );
}

export function Registration({ api, data, groups, refresh }) {
  const [testLink, setTestLink] = useState("");
  const [g, G] = useState(groups[0]),
    [hours, H] = useState(24),
    [result, R] = useState(),
    [qr, Q] = useState(""),
    [msg, M] = useState(""),
    [busy, B] = useState(false);
  const rows = data.students.filter(
    (a) => a.group === g && a.info.status !== "Inactive",
  );
  const link = result?.link,
    url = link ? location.origin + "/#join=" + link.token : "";
  const active = link?.enabled && link.expires > Date.now() / 1000;
  const local = ["localhost", "127.0.0.1"].includes(location.hostname);
  async function load(action = "view", id, photo) {
    if (!g) return;
    setTestLink("");
    B(true);
    M("");
    try {
      if (id) {
        if(photo){
          const form=new FormData();
          form.append("file",photo);
          form.append("consent","true");
          await api("reference/"+id,form);
        } else {
          const reply=await api("registration/" + id + "/" + action, {});
          if(reply?.token)setTestLink((result.public_url||location.origin)+"/#verify="+reply.token);
        }
        await refresh();
      }
      const next = await api("links", {
        group: g,
        hours,
        action: id ? "view" : action,
      });
      R(next);
    } catch (e) {
      M(e.message);
    } finally {
      B(false);
    }
  }
  useEffect(() => {
    R(null);
    load();
  }, [g]);
  useEffect(() => {
    Q("");
    if (url) QRCode.toDataURL(url, { width: 195 }).then(Q);
  }, [url]);
  if (!groups.length)
    return <section>Add a class and student roster first.</section>;
  const entries = result?.entries || [];
  return (
    <>
      <section>
        <h3>Student registration</h3>
        <p>
          Add students first. Their 10-character roll number is their college ID. Check identities before approving. An ID alone
          does not prove identity.
        </p>
        <div className="fields">
          <label>
            Class
            <select
              value={g}
              disabled={busy}
              onChange={(e) => G(e.target.value)}
            >
              {groups.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <label>
            Link lifetime
            <select value={hours} onChange={(e) => H(Number(e.target.value))}>
              {[1, 6, 12, 24, 48, 72, 168].map((n) => (
                <option key={n} value={n}>
                  {n} hours
                </option>
              ))}
            </select>
          </label>
          <button
            disabled={busy}
            onClick={() => {
              if (!link || confirm("Replace the old class link?"))
                load("create");
            }}
          >
            {link ? "Replace link" : "Generate link"}
          </button>
        </div>
        {link && (
          <>
            <p>
              {active
                ? "Active"
                : link.expires < Date.now() / 1000
                  ? "Expired"
                  : "Disabled"}{" "}
              · Expires {new Date(link.expires * 1000).toLocaleString()}
            </p>
            {active && (
              <>
                {local && (
                  <p role="status">
                    This link works only on this PC. Open AttendVision through
                    campus HTTPS to share a phone link and QR code.
                  </p>
                )}
                <input
                  aria-label="Registration URL"
                  readOnly
                  value={url}
                  onFocus={(e) => e.target.select()}
                />
                <div className="actions">
                  <button
                    onClick={async () => {
                      try {
                        await navigator.clipboard.writeText(url);
                        M("Link copied");
                      } catch {
                        M("Select and copy the link above.");
                      }
                    }}
                  >
                    Copy link
                  </button>
                  <a href={url} target="_blank" rel="noopener noreferrer">
                    Open student page
                  </a>
                  {!local && (
                    <>
                      <a
                        href={
                          "https://wa.me/?text=" +
                          encodeURIComponent(
                            "Register for " + g + " attendance " + url,
                          )
                        }
                        target="_blank"
                        rel="noreferrer"
                      >
                        Share via WhatsApp
                      </a>
                      {qr && <img alt="Class link QR" src={qr} />}
                    </>
                  )}
                </div>
              </>
            )}
            {link.expires > Date.now() / 1000 && (
              <button
                disabled={busy}
                className="plain"
                onClick={() => load(active ? "disable" : "enable")}
              >
                {active ? "Disable link" : "Enable link"}
              </button>
            )}
          </>
        )}
      </section>
      <section>
        <h3>Registration progress</h3>
        <label>Approval for {g}
          <select disabled={busy || !result} value={result?.hybrid?"hybrid":"manual"} onChange={e=>load(e.target.value)}>
            <option value="manual">Manual lecturer review</option>
            <option value="hybrid">Hybrid · automatic with lecturer review</option>
          </select>
        </label>
        {result?.hybrid && <p>Upload a verified college portrait before registration. Only confident matches across all five views qualify. Other submissions need review. Portrait templates expire after seven days or on submission.</p>}
        <p>Approval sends a private 24-hour selfie check to the roster email. Refresh to see delivery status. A new link replaces the previous one.</p>
        {result?.brevo_connected && <p>Brevo configured · API first, SMTP fallback. Delivery events are checked every minute. Sent means Brevo accepted the message. Delivered means the receiving server accepted it.</p>}
        {result && !result.mail_ready && <p role="status">{result.brevo_connected ? "Add a public HTTPS address to send mobile test links." : "Configure Brevo or SMTP and a public HTTPS address. Local links work on this computer only."}</p>}
        {testLink && <div><input aria-label="Private test link" readOnly value={testLink} onFocus={e=>e.target.select()}/><button onClick={()=>navigator.clipboard.writeText(testLink).then(()=>M("Copied")).catch(()=>M("Select and copy the link above."))}>Copy private link</button></div>}
        <p>
          {rows.length} students · {rows.filter((a) => a.registered).length}{" "}
          enrolled · {entries.filter((e) => e.state === "Pending").length}{" "}
          pending · {rows.filter((a) => !a.college_id).length} missing ID
        </p>
        <button disabled={busy} onClick={() => load()}>
          Refresh submissions
        </button>
        {msg && <p role="status">{msg}</p>}
        {rows.map((a) => {
          const review=result?.reviews?.[a.id];
          const e = entries.find((x) => x.student === a.id);
          return (
            <div key={a.id} className="line">
              <div>
                <b>
                  {a.roll} · {a.name}
                </b>
                <em>
                  {!a.college_id && "Roll number needs review · "}
                  {a.registered
                    ? "Enrolled"
                    : e?.state === "Approved"
                      ? "Expired · reset required"
                      : e?.state || "Not registered"}
                </em>
              </div>
              {e && <div>{review?.reason}<br/>{review?.mail}</div>}
              {result?.hybrid && !e && !a.registered && <label>
                {review?.trusted?"Official portrait verified · replace":"Upload official portrait"}
                <input disabled={busy} type="file" accept="image/*" onChange={event=>{
                  const photo=event.target.files[0];
                  event.target.value="";
                  if(photo && confirm("Confirm student consent and verify this official college photo belongs to "+a.roll+"."))load("reference",a.id,photo);
                }}/>
              </label>}
              {e?.state==="Approved" && a.registered && <button disabled={busy} onClick={()=>{
                if(!/Unconfirmed|unknown|Queued/i.test(review?.mail||"") || confirm("Delivery is uncertain. Check Brevo logs first. Replace the existing link and send another message?"))load("resend",a.id);
              }}>New test link &amp; resend</button>}
              {e?.preview && (
                <img
                  width="140"
                  alt="Review portrait"
                  src={"data:image/jpeg;base64," + e.preview}
                />
              )}
              {e?.state === "Pending" && (
                <>
                  <button
                    disabled={busy}
                    onClick={() =>
                      confirm(
                        "Verified this student's face and college ID in person?",
                      ) && load("approve", a.id)
                    }
                  >
                    Approve
                  </button>
                  <button
                    disabled={busy}
                    className="plain"
                    onClick={() =>
                      confirm("Reject and delete this submission?") &&
                      load("reject", a.id)
                    }
                  >
                    Reject
                  </button>
                </>
              )}
              {(e || a.registered || review?.trusted) && (
                <button
                  disabled={busy}
                  className="plain"
                  onClick={() =>
                    confirm(
                      "Remove the face profile for " +
                        a.name +
                        " and permit a new submission?",
                    ) && load("reset", a.id)
                  }
                >
                  Reset registration
                </button>
              )}
            </div>
          );
        })}
      </section>
    </>
  );
}

export function Verify({api}){
  const [msg,setMsg]=useState("");
  const [busy,setBusy]=useState(false);
  async function test(event){
    event.preventDefault();
    const form=new FormData(event.currentTarget);
    form.set("token",location.hash.slice(8));
    setBusy(true);
    try{
      const result=await api("verify-registration",form);
      setMsg(result.match?"Face matched. Your registration works.":"No match. Try again in better light or contact your lecturer.");
    }catch(error){setMsg(error.message);}
    finally{setBusy(false);}
  }
  return <main className="join"><section><h2>Test your registration</h2>
    <p>Take a clear selfie. The server compares it with your registration without saving the selfie or marking attendance.</p>
    <form onSubmit={test}><label>Selfie<input required type="file" name="file" accept="image/*" capture="user"/></label>
    <button disabled={busy}>{busy?"Checking…":"Check my face"}</button></form>
    <p role="status">{msg}</p></section></main>;
}
