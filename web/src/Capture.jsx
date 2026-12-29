import React, { useEffect, useRef, useState } from "react";

export default function Capture({
  id,
  api,
  onResult,
  members,
  statuses,
  onActive,
}) {
  const player = useRef(),
    active = useRef(null);
  const [hint, H] = useState(""),
    [mode, M] = useState("");
  const panel = useRef(),
    audio = useRef(),
    facing = useRef("environment"),
    tone = useRef(true);
  const [tracks, T] = useState([]),
    [wide, W] = useState(false);
  function stop() {
    const job = active.current;
    if (!job) return;
    active.current = null;
    onActive(false);
    T([]);
    W(false);
    if (document.fullscreenElement === panel.current)
      document.exitFullscreen().catch(() => {});
    audio.current?.close().catch(() => {});
    audio.current = null;
    clearTimeout(job.timer);
    job.stream?.getTracks().forEach((t) => t.stop());
    if (job.url) URL.revokeObjectURL(job.url);
    const v = player.current;
    if (v) {
      v.pause();
      v.srcObject = null;
      v.removeAttribute("src");
      v.load();
    }
    M("");
  }
  useEffect(() => stop, [id]);
  async function start(kind, file) {
    if (
      active.current ||
      !confirm(
        "Permission confirmed for everyone visible? Frames will update the draft. Review every match.",
      )
    )
      return;
    const job = (active.current = {}),
      v = player.current;
    M(kind);
    onActive(true);
    if (window.AudioContext) audio.current = new AudioContext();
    job.present = new Set(
      Object.keys(statuses).filter((k) => statuses[k] === "Present"),
    );
    job.count = 0;
    H("Opening video…");
    function fail(e) {
      if (active.current === job) {
        stop();
        H(e.message);
      }
    }
    function wait(fn, ms) {
      job.timer = setTimeout(() => {
        if (active.current === job) fn().catch(fail);
      }, ms);
    }
    try {
      if (file) {
        job.url = URL.createObjectURL(file);
        v.src = job.url;
      } else {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: facing.current },
            width: { ideal: 1920 },
          },
          audio: false,
        });
        if (active.current !== job) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        job.stream = stream;
        v.srcObject = stream;
      }
      await v.play();
      if (active.current !== job) return;
      H(
        kind === "motion"
          ? "Look straight ahead"
          : "Sampling one frame every two seconds",
      );
      const canvas = document.createElement("canvas");
      async function sample() {
        if (v.ended) {
          stop();
          H("Video finished. Review the roster.");
          return;
        }
        const scale = Math.min(1, 1920 / v.videoWidth);
        canvas.width = v.videoWidth * scale;
        canvas.height = v.videoHeight * scale;
        canvas.getContext("2d").drawImage(v, 0, 0, canvas.width, canvas.height);
        const blob = await new Promise((resolve) =>
          canvas.toBlob(resolve, "image/jpeg", 0.92),
        );
        if (active.current !== job) return;
        if (!blob) throw Error("Cannot capture frame");
        const motion = kind === "motion";
        if (motion && !job.first) {
          job.first = blob;
          Object.assign(job, await api("challenge/" + id, {}));
          if (active.current !== job) return;
          H(
            "Turn your nose toward the " +
              (job.direction === 1 ? "right" : "left") +
              " edge of the preview and hold",
          );
          wait(sample, 2600);
          return;
        }
        const fd = new FormData();
        if (job.first) fd.append("file", job.first, "front.jpg");
        fd.append("file", blob, "frame.jpg");
        const boxes = await api(
          motion ? "motion/" + id + "?ticket=" + job.ticket : "scan/" + id,
          fd,
        );
        if (active.current !== job) return;
        T((previous) =>
          boxes.map((b) => {
            const last = b.sid && previous.find((old) => old.sid === b.sid);
            return { ...b, frames: (last?.frames || 0) + 1 };
          }),
        );
        for (const b of boxes)
          if (b.sid && b.label === "Suggested") {
            job.present.add(String(b.sid));
            if (tone.current && audio.current) {
              const ctx = audio.current,
                o = ctx.createOscillator(),
                g = ctx.createGain();
              o.frequency.value = 740;
              g.gain.value = 0.06;
              o.connect(g);
              g.connect(ctx.destination);
              o.start();
              o.stop(ctx.currentTime + 0.14);
            }
          }
        if (
          boxes.some((b) => b.label === "Suggested") ||
          job.count++ % 5 === 0 ||
          kind !== "live"
        )
          await onResult(job.first || blob, boxes);
        if (active.current !== job) return;
        if (
          members.length &&
          members.every((a) => job.present.has(String(a.id)))
        ) {
          stop();
          H("All students marked present. Scanning paused for review.");
          return;
        }
        H(
          (motion ? "Turn observed. " : "") +
            boxes.length +
            " faces · " +
            boxes.filter((b) => b.sid).length +
            " matches · " +
            job.present.size +
            "/" +
            members.length +
            " present · " +
            boxes.map((b) => b.label).join(", ") +
            (boxes.length ? "" : " · Move closer or improve lighting"),
        );
        if (motion || v.ended) {
          stop();
          if (!motion) H("Video finished. Review the roster.");
        } else wait(sample, kind === "live" ? 350 : 1000);
      }
      wait(sample, kind === "motion" ? 2000 : 0);
    } catch (e) {
      fail(e);
    }
  }
  return (
    <div ref={panel} className={"capture " + (wide ? "wide" : "")}>
      <label>
        <input
          style={{ width: "auto", display: "inline" }}
          defaultChecked
          type="checkbox"
          onChange={(e) => (tone.current = e.target.checked)}
        />{" "}
        Sound on new matches
      </label>
      {mode && (
        <div className="actions">
          <button
            onClick={async () => {
              if (document.fullscreenElement) await document.exitFullscreen();
              else
                await panel.current.requestFullscreen?.().catch(() => W(true));
            }}
          >
            Full screen
          </button>
          <button onClick={() => W(!wide)}>
            {wide ? "Normal view" : "Landscape"}
          </button>
          {mode === "live" && (
            <button
              onClick={() => {
                stop();
                facing.current =
                  facing.current === "user" ? "environment" : "user";
                start("live");
              }}
            >
              Switch camera
            </button>
          )}
        </div>
      )}
      <div className="actions">
        {mode ? (
          <button
            onClick={() => {
              stop();
              H("Stopped. Review saved suggestions.");
            }}
          >
            Stop scanning
          </button>
        ) : (
          <>
            <button onClick={() => start("live")}>Live scan</button>
            <button onClick={() => start("motion")}>Guided head turn</button>
            <label className="btn">
              Scan video
              <input
                type="file"
                accept="video/*"
                onChange={(e) => {
                  const f = e.target.files[0];
                  e.target.value = "";
                  if (f) start("video", f);
                }}
              />
            </label>
          </>
        )}
      </div>
      <p>Head movement is a visual cue only. Verify presence in person.</p>
      <strong role="status">{hint}</strong>
      <div className="tracking">
        <video
          ref={player}
          hidden={!mode}
          muted
          playsInline
          style={{ width: "100%" }}
        />
        {tracks.map(({ box: [x, y, w, h], sid, label }, i) => {
          const a = members.find((m) => Number(m.id) === sid);
          return (
            <span
              key={sid || "u" + i}
              style={{
                left: x * 100 + "%",
                top: y * 100 + "%",
                width: w * 100 + "%",
                height: h * 100 + "%",
                borderColor: sid ? "#42ff97" : "orange",
              }}
            >
              {a && a.name + " " + a.roll + " · "}
              {label}
            </span>
          );
        })}
      </div>
    </div>
  );
}
