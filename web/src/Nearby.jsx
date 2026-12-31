import React, { useState, useEffect, useRef } from "react";
import { getFix, LiveRoom, EnterLink } from "./Hybrid";
const modes = {
  hybrid: "Smart Hybrid · link + selfie",
  face: "Bluetooth + selfie",
  tap: "Tap to check in",
  auto: "Automatic",
};
export function LecturerNear({ id, api, refresh, members }) {
  const [open, O] = useState(false),
    [mode, M] = useState("hybrid"),
    [policy, P] = useState("smart"),
    [starting, B] = useState(false),
    [seconds, S] = useState(300),
    [threshold, T] = useState(-70),
    [status, D] = useState({ phones: [] }),
    [msg, E] = useState("");
  const last = useRef(""),
    timer = useRef(false),
    busy = useRef(false);
  async function poll() {
    if (busy.current) return;
    busy.current = true;
    try {
      const d = await api("near/" + id + "/status");
      if (!timer.current) return;
      D(d);
      if (d.active) {
        M(d.mode);
        if (d.hybrid) P(d.hybrid.policy);
      }
      const ended = !d.active && !!last.current;
      if (d.beacon && d.beacon !== last.current) {
        last.current = d.beacon;
        window.Nearby?.radio(d.beacon);
      }
      if (!d.active && last.current) {
        window.Nearby?.stop();
        last.current = "";
        E("Session ended. Review the roster.");
      }
      if (d.active || ended) await refresh();
    } catch (e) {
      E(e.message);
    } finally {
      busy.current = false;
    }
  }
  useEffect(() => {
    if (!open) return;
    timer.current = true;
    window.bleEvent = (value) => {
      if (value === "Resume Bluetooth") {
        last.current = "";
        poll();
      } else E(value);
    };
    poll();
    const t = setInterval(poll, 2000);
    return () => {
      clearInterval(t);
      timer.current = false;
      window.Nearby?.stop();
      last.current = "";
      delete window.bleEvent;
    };
  }, [open, id]);
  async function action(path, body) {
    B(true);
    E("");
    let origin;
    if (path === "start" && mode === "hybrid") {
      E("Getting your location…");
      try {
        origin = await getFix();
        E(
          origin.accuracy > 20
            ? "Low GPS accuracy. Check the in-person review queue."
            : "",
        );
      } catch {
        E(
          "Allow precise location, then retry. You can also choose a Bluetooth method.",
        );
        B(false);
        return;
      }
    }
    try {
      await api(
        "near/" + id + "/" + path,
        path === "start"
          ? {
              mode,
              seconds: mode === "hybrid" ? 300 : seconds,
              threshold,
              origin,
              policy,
            }
          : body || {},
      );
      await poll();
      await refresh();
    } catch (e) {
      E(e.message);
    } finally {
      B(false);
    }
  }
  return (
    <>
      <button onClick={() => O(true)}>Proximity attendance</button>
      {open && (
        <div className="near">
          <h3>Proximity attendance</h3>
          {mode === "hybrid" && (
            <>
              <p>
                20 m from your starting position · 5 minutes · no OTP. Stay in
                place. Your location is kept in memory for this session. The
                Android app can broadcast a fallback signal.
              </p>
              <label>
                New phone approval
                <select
                  disabled={status.active || starting}
                  value={policy}
                  onChange={(e) => P(e.target.value)}
                >
                  <option value="smart">Smart</option>
                  <option value="automatic">Automatic</option>
                  <option value="manual">Manual</option>
                </select>
              </label>
              <p>
                {policy === "smart"
                  ? "Review replacements and uncertain locations in person. Trusted phones can use Bluetooth fallback."
                  : policy === "automatic"
                    ? "A verified new device replaces the previous one. Bluetooth can substitute for uncertain GPS."
                    : "Review every new device in person."}{" "}
                A different browser counts as a new device.
              </p>
            </>
          )}
          {!window.Nearby && mode !== "hybrid" && (
            <p>
              Open Lecturer dashboard in AttendVision Nearby for Android to
              broadcast. You can monitor and approve phones here.
            </p>
          )}
          <div className="fields">
            <label>
              Method
              <select
                disabled={status.active || starting}
                value={mode}
                onChange={(e) => M(e.target.value)}
              >
                {Object.entries(modes).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Duration
              <select
                disabled={status.active || mode === "hybrid"}
                value={mode === "hybrid" ? 300 : seconds}
                onChange={(e) => S(+e.target.value)}
              >
                {[30, 60, 120, 300].map((n) => (
                  <option key={n} value={n}>
                    {n === 300 ? "5 minutes" : n + " seconds"}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Minimum Bluetooth signal
              <select
                disabled={status.active}
                value={threshold}
                onChange={(e) => T(+e.target.value)}
              >
                {[-60, -70, -80, -85, -90].map((n, i) => (
                  <option key={n} value={n}>
                    {
                      ["Near", "Medium", "Far", "Large classroom", "Extended"][
                        i
                      ]
                    }{" "}
                    · {n} dBm
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p>
            {mode === "face" &&
              "Use a college ID and a matching selfie. No phone approval or OTP required. "}
            {mode === "auto" &&
              "Approved phones check in without a tap or selfie while the student keeps listening. "}
            {threshold < -80 && (
              <strong>
                Weaker signals from adjacent rooms may qualify. Check the back
                row and hallway before taking attendance.{" "}
              </strong>
            )}
            Keep this screen open. Bluetooth crosses walls. After at least one
            new check-in, stopping or timing out marks remaining unverified
            students absent for review. Pending hybrid requests remain
            unverified.
          </p>
          {status.active ? (
            <>
              <strong>
                {modes[status.mode]} · {status.seconds}s left · {status.hits}{" "}
                new check-ins
              </strong>
              {status.hybrid && (
                <LiveRoom
                  room={status.hybrid}
                  seconds={status.seconds}
                  busy={starting}
                  action={action}
                />
              )}
              <button
                disabled={starting}
                onClick={() => {
                  if (
                    !status.hybrid?.counts.pending ||
                    confirm(
                      "Stop now? Pending requests will need manual attendance.",
                    )
                  )
                    action("stop");
                }}
              >
                Stop and review
              </button>
            </>
          ) : (
            <div className="actions">
              <button
                disabled={starting || (!window.Nearby && mode !== "hybrid")}
                onClick={() => action("start")}
              >
                Start attendance
              </button>
              <button className="plain" onClick={() => O(false)}>
                Close
              </button>
            </div>
          )}
          {msg && <p role="status">{msg}</p>}
          <h3>Trusted phones</h3>
          <p>
            Compare the device code on the student's screen and check their
            college ID before approving.
          </p>
          {status.phones.map((x) => {
            const a = members.find((m) => Number(m.id) === x.id);
            return (
              a && (
                <div key={x.id} className="line">
                  {a.name} · {a.roll} · {x.tag}
                  {!x.approved && (
                    <button
                      onClick={() =>
                        confirm("Verified this student and device code?") &&
                        action("device/" + x.id + "/approve?tag=" + x.tag)
                      }
                    >
                      Approve phone
                    </button>
                  )}
                  <button
                    className="plain"
                    onClick={() =>
                      confirm("Remove device binding?") &&
                      action("device/" + x.id + "/remove?tag=" + x.tag)
                    }
                  >
                    Remove phone
                  </button>
                </div>
              )
            );
          })}
        </div>
      )}
    </>
  );
}

export function StudentNear({ api }) {
  const [active, A] = useState(false),
    [code, C] = useState(""),
    [info, I] = useState({}),
    [msg, E] = useState(""),
    [camera, V] = useState(false);
  const video = useRef(),
    busy = useRef(false),
    waitingForInput = useRef(false),
    selfieId = useRef(""),
    listening = useRef(false),
    last = useRef(0);
  function stop() {
    waitingForInput.current = false;
    selfieId.current = "";
    listening.current = false;
    window.Nearby?.stop();
    video.current?.srcObject?.getTracks().forEach((t) => t.stop());
    A(false);
    V(false);
    I({});
  }
  function evidence(code = "") {
    const raw = window.Nearby.evidence(code);
    if (!raw) throw Error("Wait for a fresh Bluetooth signal.");
    return JSON.parse(raw);
  }
  async function submit(blob) {
    const form = new FormData();
    form.append(
      "evidence",
      JSON.stringify(evidence(blob ? selfieId.current : "")),
    );
    if (blob) form.append("file", blob, "selfie.jpg");
    const result = await api("checkin", form);
    stop();
    E(result.state);
  }
  async function probe(pair = false) {
    if (
      (!pair && waitingForInput.current) ||
      selfieId.current ||
      !listening.current ||
      busy.current ||
      (!pair && Date.now() - last.current < 3200)
    )
      return;
    busy.current = true;
    last.current = Date.now();
    try {
      const d = await api("nearby", evidence(pair ? code : ""));
      if (!listening.current) return;
      waitingForInput.current = d.state === "pair";
      if (d.mode === "face" && d.state === "ready") selfieId.current = code;
      I(d);
      E("");
      if (d.state === "ready" && d.mode === "auto") await submit();
    } catch (e) {
      E(e.message);
    } finally {
      busy.current = false;
    }
  }
  useEffect(() => {
    window.bleEvent = (v) => {
      if (v === "signal") probe();
      else if (v === "Resume Bluetooth" && listening.current)
        window.Nearby.radio("listen");
      else E(v);
    };
    return () => {
      delete window.bleEvent;
      stop();
    };
  }, []);
  async function mark() {
    try {
      if (info.mode === "tap") return await submit();
      if (!camera) {
        if (
          !confirm(
            "Consent to a live selfie comparison for this class? You may ask for manual attendance.",
          )
        )
          return;
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "user" },
          audio: false,
        });
        if (!listening.current) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        video.current.srcObject = stream;
        await video.current.play();
        V(true);
        return;
      }
      const v = video.current,
        c = document.createElement("canvas");
      c.width = v.videoWidth;
      c.height = v.videoHeight;
      c.getContext("2d").drawImage(v, 0, 0);
      await submit(await new Promise((r) => c.toBlob(r, "image/jpeg", 0.9)));
    } catch (e) {
      E(e.message);
    }
  }
  return (
    <main className="join">
      <section>
        <h2>Student check-in</h2>
        {!active && <EnterLink />}
        <p>
          Start listening only while in class. In automatic mode your approved
          phone will check in while this screen is open. Stop listening to opt
          out.
        </p>
        {!window.Nearby ? (
          <p>Use the AttendVision Nearby Android app.</p>
        ) : !active ? (
          <button
            onClick={() => {
              listening.current = true;
              A(true);
              E("Listening for the lecturer…");
              window.Nearby.radio("listen");
            }}
          >
            Start listening
          </button>
        ) : (
          <button
            className="plain"
            onClick={() => {
              stop();
              E("Stopped");
            }}
          >
            Stop listening
          </button>
        )}
        {info.state === "pair" && (
          <>
            <label>
              Roll number / College ID
              <input
                maxLength={10}
                value={code}
                onChange={(e) => C(e.target.value.trim().toUpperCase())}
              />
            </label>
            <button
              disabled={!/^[A-Z0-9]{10}$/.test(code)}
              onClick={() => probe(true)}
            >
              {info.mode === "face"
                ? "Continue to selfie"
                : "Request phone approval"}
            </button>
          </>
        )}
        {info.tag && (
          <p>
            {info.subject} · {modes[info.mode]} · Device {info.tag}
          </p>
        )}
        {info.state === "pending" && (
          <strong>Show your device code and ID to your lecturer.</strong>
        )}
        <video playsInline muted ref={video} hidden={!camera} />
        {info.state === "ready" && info.mode !== "auto" && (
          <button onClick={mark}>
            {camera
              ? "Capture and check in"
              : info.mode === "face"
                ? "Verify with selfie"
                : "Mark my attendance"}
          </button>
        )}
        {msg && <p role="status">{msg}</p>}
      </section>
    </main>
  );
}
