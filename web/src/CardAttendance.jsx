import React, { useEffect, useRef, useState } from "react";

export default function CardAttendance({id, upload, refresh, disabled}) {
  const video = useRef(null), job = useRef(null);
  const [active, setActive] = useState(false);
  const [live, setLive] = useState(false);
  const [message, setMessage] = useState("");
  const zoom = useRef(1), audio = useRef(null);
  function confirmScan() {
    try { navigator.vibrate?.(120); } catch {}
    try {
      const ctx = audio.current;
      if (!ctx) return;
      const tone = ctx.createOscillator(), volume = ctx.createGain();
      tone.frequency.value = 880;
      volume.gain.value = 0.08;
      tone.connect(volume).connect(ctx.destination);
      tone.start();
      tone.stop(ctx.currentTime + 0.14);
    } catch {}
  }
  function stop() {
    const current = job.current;
    job.current = null;
    clearTimeout(current?.timer);
    current?.stream?.getTracks().forEach(t => t.stop());
    if (video.current) { video.current.srcObject = null; video.current.style.transform = ""; }
    setActive(false);
  }
  useEffect(() => {
    const hide = () => { if (document.hidden) stop(); };
    document.addEventListener("visibilitychange", hide);
    return () => { document.removeEventListener("visibilitychange", hide); stop(); audio.current?.close(); audio.current = null; };
  }, []);
  async function start(file) {
    if (job.current || disabled) return;
    try {
      audio.current ??= new AudioContext();
      audio.current.resume().catch(() => {});
    } catch {}
    const task = {};
    zoom.current = 1;
    job.current = task;
    setLive(!file);
    setActive(true);
    setMessage(file ? "Reading card..." : "Hold one barcode steady in the frame.");
    try {
      if (!file) {
        if (!navigator.mediaDevices) throw Error("Camera requires HTTPS or localhost.");
        const stream = await navigator.mediaDevices.getUserMedia({
          video: {facingMode: {ideal:"environment"}, width:{ideal:1920}, height:{ideal:1080}}, audio:false
        });
        if (job.current !== task) return stream.getTracks().forEach(t => t.stop());
        task.stream = stream;
        const track = stream.getVideoTracks()[0];
        if (track.getCapabilities?.().focusMode?.includes("continuous")) {
          track.applyConstraints({advanced:[{focusMode:"continuous"}]}).catch(() => {});
        }
        video.current.srcObject = stream;
        await video.current.play();
      }
      const frame = document.createElement("canvas");
      async function scan() {
        if (job.current !== task) return;
        try {
          let image = file;
          if (!image) {
            const v = video.current;
            const w = v.videoWidth, h = v.videoHeight;
            if (!w || !h) { task.timer = setTimeout(scan, 250); return; }
            frame.width = Math.round(w / zoom.current);
            frame.height = Math.round(h / zoom.current);
            frame.getContext("2d").drawImage(v, (w-frame.width)/2, (h-frame.height)/2,
              frame.width, frame.height, 0, 0, frame.width, frame.height);
            image = await new Promise(resolve => frame.toBlob(resolve,"image/jpeg",0.93));
          }
          if (job.current !== task) return;
          if (!image) throw Error("Could not capture the barcode.");
          const r = await upload("card/" + id, image);
          if (r.state !== "unreadable") {
            if (job.current === task) {
              if (r.state === "Present") confirmScan();
              setMessage(r.name + " · " + r.roll + " · " + r.state);
              stop();
            }
            await refresh();
            return;
          }
          if (job.current !== task) return;
          setMessage("Barcode unreadable. Keep both ends visible, avoid glare and wait for focus.");
          if (file) stop();
          else task.timer = setTimeout(scan, 850);
        } catch (err) {
          if (job.current === task) { stop(); setMessage(err.message); }
        }
      }
      if (file) await scan();
      else task.timer = setTimeout(scan, 500);
    } catch (err) {
      if (job.current === task) { stop(); setMessage(err.message); }
    }
  }
  return <section>
    <h3>ID card attendance</h3>
    <p>Check the cardholder in person. One matching barcode (Code 128, Code 39, Code 93 or ITF) marks the student present immediately. Camera frames go to your attendance server for reading and are not saved.</p>
    <div hidden={!active || !live} style={{position:"relative",overflow:"hidden",width:"fit-content",maxWidth:"100%"}}>
      <video ref={video} muted playsInline style={{display:"block",maxWidth:"100%",maxHeight:"45vh"}} />
      <div aria-hidden="true" style={{position:"absolute",inset:"7%",border:"3px solid #46ffbc",borderRadius:12,boxShadow:"0 0 0 100vmax #0005",pointerEvents:"none"}} />
    </div>
    {active && live && <label>Digital zoom - Centre the entire barcode horizontally or vertically
      <input type="range" min="1" max="3" step="0.1" defaultValue="1" onChange={e => {
        zoom.current = Number(e.target.value);
        video.current.style.transform = "scale(" + zoom.current + ")";
      }} />
    </label>}
    <div className="actions">
      {active ? <button type="button" onClick={stop}>Stop scanning</button> : <>
        <button type="button" disabled={disabled} onClick={() => start(null)}>Scan ID card</button>
        <label className="btn">Upload card photo
          <input type="file" disabled={disabled} accept="image/*" onChange={e=>{
            const f=e.target.files[0]; e.target.value=""; if(f) start(f);
          }}/>
        </label>
      </>}
    </div>
    <strong role="status">{message}</strong>
  </section>;
}
