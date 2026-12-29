import React, { useState, useEffect, useRef } from "react";
import QRCode from "qrcode";

export function Join({ api }) {
  const token = location.hash.slice(6),
    v = useRef(),
    stream = useRef(),
    frames = useRef([]);
  const [info, I] = useState(),
    [id, D] = useState(""),
    [step, S] = useState(-1),
    [msg, M] = useState(""),
    [busy, B] = useState(false),
    [ok, C] = useState(false);
  function stop() {
    stream.current?.getTracks().forEach((t) => t.stop());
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
  async function capture() {
    B(true);
    try {
      const video = v.current,
        c = document.createElement("canvas");
      c.width = video.videoWidth;
      c.height = video.videoHeight;
      c.getContext("2d").drawImage(video, 0, 0);
      const blob = await new Promise((r) => c.toBlob(r, "image/jpeg", 0.92));
      if (!blob) throw Error("Camera not ready");
      frames.current.push(blob);
      if (step < 2) {
        S(step + 1);
        return;
      }
      const form = new FormData();
      for (const f of frames.current) form.append("file", f, "capture.jpg");
      form.append("token", token);
      form.append("college_id", id);
      form.append("consent", String(ok));
      stop();
      await api("join/submit", form);
      S(3);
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
        {step === 3 ? (
          <>
            <h3>Submitted for lecturer approval</h3>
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
                  Use the ID on your class roster. Take three photos in good
                  light, with just your face in view.
                </p>
                <p>
                  Your lecturer can see a preview for approval. The app encrypts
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
            <video hidden={step < 0} playsInline muted ref={v} />
            {step >= 0 && (
              <>
                <h3>
                  {step + 1}/3 ·{" "}
                  {
                    [
                      "Look straight ahead",
                      "Turn slightly toward the left edge of the preview",
                      "Turn slightly toward the right edge of the preview",
                    ][step]
                  }
                </h3>
                <div className="actions">
                  <button disabled={busy} onClick={capture}>
                    {step === 2 ? "Capture and submit" : "Capture"}
                  </button>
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
  async function load(action = "view", id) {
    if (!g) return;
    B(true);
    M("");
    try {
      if (id) {
        await api("registration/" + id + "/" + action, {});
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
              {(e || a.registered) && (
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
