import React, { useEffect, useRef, useState } from "react";

export default function CardAttendance({id, upload, refresh, disabled}) {
  const video = useRef(null), job = useRef(null);
  const [active, setActive] = useState(false);
  const [message, setMessage] = useState("");
  function stop() {
    const current = job.current;
    job.current = null;
    clearTimeout(current?.timer);
    current?.stream?.getTracks().forEach(t => t.stop());
    if (video.current) video.current.srcObject = null;
    setActive(false);
  }
  useEffect(() => {
    const hide = () => { if (document.hidden) stop(); };
    document.addEventListener("visibilitychange", hide);
    return () => { document.removeEventListener("visibilitychange", hide); stop(); };
  }, []);
  async function start(file) {
    if (job.current || disabled) return;
    const task = {};
    job.current = task;
    setActive(true);
    setMessage(file ? "Reading card..." : "Hold one barcode steady in the frame.");
    try {
      if (!file) {
        if (!navigator.mediaDevices) throw Error("Camera requires HTTPS or localhost.");
        const stream = await navigator.mediaDevices.getUserMedia({
          video: {facingMode: {ideal:"environment"}, width:{ideal:1600}}, audio:false
        });
        if (job.current !== task) return stream.getTracks().forEach(t => t.stop());
        task.stream = stream;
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
            frame.width = v.videoWidth;
            frame.height = v.videoHeight;
            frame.getContext("2d").drawImage(v,0,0);
            image = await new Promise(resolve => frame.toBlob(resolve,"image/jpeg",0.93));
          }
          if (job.current !== task) return;
          if (!image) throw Error("Could not capture the barcode.");
          const r = await upload("card/" + id, image);
          if (r.state !== "unreadable") {
            if (job.current === task) {
              setMessage(r.name + " · " + r.roll + " · " + r.state);
              stop();
            }
            await refresh();
            return;
          }
          if (job.current !== task) return;
          setMessage("No Code 128 barcode found. Move closer and avoid glare.");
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
    <p>Check the cardholder in person. One matching Code 128 barcode marks the student present immediately. Camera frames go to your attendance server for reading and are not saved.</p>
    <video hidden={!active} ref={video} muted playsInline style={{maxWidth:"100%",maxHeight:"45vh"}} />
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
