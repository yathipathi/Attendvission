import CardAttendance from "./CardAttendance";
import { HybridStudent } from "./Hybrid";
import { LecturerNear, StudentNear } from "./Nearby";
import { Verify, Join, Registration } from "./Registration";
import { Log, Devices, Charts, Calendar } from "./Tools";
import {
  Catalog,
  Campus,
  ExtraSlot,
  StudentFields,
  StaffFields,
  StaffEdit,
  Batch,
  Changes,
  Alerts,
  csv,
} from "./Academics";
import { Reports } from "./Reports";
import Capture from "./Capture";
import { Insights, Account } from "./Insights";
document.documentElement.classList.toggle(
  "dark",
  localStorage.theme === "dark",
);
import React, { useState as state, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  History,
  ScanFace,
  LayoutGrid,
  CalendarDays,
  Users,
  GraduationCap,
  ClipboardCheck,
  LogOut,
  Camera,
  Upload,
  ChevronRight,
  RefreshCw,
  FileDown,
  ScanLine,
} from "lucide-react";
import "./style.css";
if ("serviceWorker" in navigator)
  navigator.serviceWorker.register("/sw.js").catch(() => {});
if (sessionStorage.avRelease !== "3") {
  sessionStorage.removeItem("pending");
  sessionStorage.removeItem("token");
  sessionStorage.avRelease = "3";
}
let token = sessionStorage.token || "";
function logout(expired = false) {
  if (
    expired !== true &&
    sessionStorage.pending &&
    sessionStorage.pending !== "null" &&
    !confirm("Discard unsynced attendance and sign out?")
  )
    return;
  const draft = sessionStorage.pending;
  sessionStorage.clear();
  if (expired === true && draft) sessionStorage.pending = draft;
  location.reload();
}
async function api(path, body, method) {
  let form = body instanceof FormData;
  let r = await fetch("/api/" + path, {
    method: method || (body ? "POST" : "GET"),
    headers: {
      Authorization: "Bearer " + token,
      ...(form ? {} : { "Content-Type": "application/json" }),
    },
    body: form ? body : JSON.stringify(body),
  });
  if (!r.ok) {
    if (r.status === 401 && token) logout(true);
    let d = await r.json().catch(() => ({}));
    throw Error(
      typeof d.detail === "string"
        ? d.detail
        : "Check the fields and try again.",
    );
  }
  if (path.startsWith("report/")) {
    let a = document.createElement("a");
    a.href = URL.createObjectURL(await r.blob());
    a.download = "Attendance-" + path.split("/").slice(1).join(".");
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 3000);
    return;
  }
  return r.json();
}
function upload(path, file) {
  let fd = new FormData();
  for (const f of Array.isArray(file) ? file : [file]) fd.append("file", f);
  return api(path, fd);
}
const Brand = () => (
  <strong className="brand">
    <ScanFace size={30} /> AttendVision
  </strong>
);
function Field({ name, label, type = "text", val, ...props }) {
  return (
    <label>
      {label}
      <input name={name} type={type} defaultValue={val} required {...props} />
    </label>
  );
}
function Live({ action, children }) {
  const video = React.useRef(null),
    [visible, V] = state(false),
    [front, flip] = state(false);
  useEffect(() => {
    if (!visible) return;
    let active = true,
      stream;
    navigator.mediaDevices
      .getUserMedia({
        video: {
          facingMode: { ideal: front ? "user" : "environment" },
          width: { ideal: 3840 },
          height: { ideal: 2160 },
        },
      })
      .then((s) => {
        if (!active) {
          s.getTracks().forEach((t) => t.stop());
          return;
        }
        stream = s;
        video.current.srcObject = s;
      })
      .catch(() => {
        V(false);
        alert("Camera unavailable. Allow camera permission or use upload.");
      });
    return () => {
      active = false;
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [visible, front]);
  function snap() {
    let v = video.current,
      c = document.createElement("canvas");
    if (!v.videoWidth) return;
    c.width = v.videoWidth;
    c.height = v.videoHeight;
    c.getContext("2d").drawImage(v, 0, 0);
    c.toBlob(
      (blob) => {
        V(false);
        if (blob)
          action([new File([blob], "capture.jpg", { type: "image/jpeg" })]);
      },
      "image/jpeg",
      0.95,
    );
  }
  return (
    <>
      <button onClick={() => V(true)}>
        <Camera />
        {children}
      </button>
      {visible && (
        <div className="overlay">
          <section>
            <video autoPlay playsInline muted ref={video} />
            <div className="actions">
              <button onClick={() => flip(!front)}>Switch camera</button>
              <button onClick={snap}>Use photo</button>
              <button onClick={() => V(false)}>Cancel</button>
            </div>
          </section>
        </div>
      )}
    </>
  );
}
function Pick({
  children,
  action,
  accept = "image/jpeg,image/png,image/webp",
  multi = false,
  cam = false,
}) {
  if (cam && navigator.mediaDevices?.getUserMedia)
    return <Live action={action}>{children}</Live>;
  return (
    <label className="btn">
      {cam ? <Camera /> : <Upload />}
      {children}
      <input
        type="file"
        accept={accept}
        capture={cam ? "environment" : undefined}
        multiple={multi}
        onChange={(e) => {
          let f = [...e.target.files];
          e.target.value = "";
          if (f.length) action(f);
        }}
      />
    </label>
  );
}
function PhotoPreview({ files, accept, cancel }) {
  const [index, I] = state(0),
    [src, S] = state(""),
    [warning, W] = state("");
  const idx = Math.min(index, files.length - 1);
  useEffect(() => {
    const url = URL.createObjectURL(files[idx]);
    S(url);
    W("");
    return () => URL.revokeObjectURL(url);
  }, [files, idx]);
  function quality(e) {
    const img = e.target,
      c = document.createElement("canvas");
    c.width = 120;
    c.height = 90;
    const ctx = c.getContext("2d");
    ctx.drawImage(img, 0, 0, 120, 90);
    const pixels = ctx.getImageData(0, 0, 120, 90).data;
    let sum = 0;
    for (let i = 0; i < pixels.length; i += 4)
      sum += pixels[i] * 0.299 + pixels[i + 1] * 0.587 + pixels[i + 2] * 0.114;
    const avg = sum / 10800;
    W(
      avg < 55
        ? "Low light. Try a brighter view."
        : avg > 220
          ? "Bright image. Check for glare."
          : img.naturalWidth < 1000
            ? "Low resolution. Move closer for the back rows."
            : "Check that the back rows are visible.",
    );
  }
  return (
    <section>
      <h3>
        Preview · {idx + 1} / {files.length}
      </h3>
      <img
        alt="Classroom preview"
        style={{ maxWidth: "100%", maxHeight: 340 }}
        src={src || undefined}
        onLoad={quality}
      />
      <p>{warning}</p>
      <div className="actions">
        {files.length > 1 && (
          <button onClick={() => I((idx + 1) % files.length)}>
            Next photo
          </button>
        )}
        <button onClick={accept}>Process all photos</button>
        <button className="plain" onClick={cancel}>
          Discard
        </button>
      </div>
    </section>
  );
}
function App() {
  const [first, setFirst] = state(false), [creating, setCreating] = state(false);
  useEffect(() => {
    if (!token) api("first-admin").then(r => setFirst(r.available)).catch(() => {});
  }, []);
  const [data, D] = state(),
    [page, P] = state("Overview"),
    [id, I] = state(0),
    [group, G] = state(""),
    [edit, E] = state(null),
    [busy, B] = state(false),
    [msg, M] = state(""),
    [photo, F] = state(null),
    [boxes, X] = state([]),
    [search, Q] = state(""),
    [preview, Preview] = state([]),
    [progress, Step] = state(""),
    [missing, Missing] = state(false),
    [scanning, Scanning] = state(false),
    [seen, Seen] = state(0),
    [queue, Queue] = state(() => JSON.parse(sessionStorage.pending || "null"));
  function pending(q) {
    Queue(q);
    sessionStorage.pending = JSON.stringify(q);
  }
  async function sync() {
    if (!queue || busy || !data || queue.uid !== data.me.id) return;
    B(true);
    try {
      await api("review/" + queue.id, queue.body);
      pending(null);
      await refresh();
      M("Offline changes saved");
    } catch (e) {
      M("Changes remain pending. " + e.message);
    } finally {
      B(false);
    }
  }
  useEffect(() => {
    window.addEventListener("online", sync);
    return () => window.removeEventListener("online", sync);
  }, [queue, busy, data]);
  useEffect(() => {
    if (!data) return;
    let last = Date.now();
    const touch = () => {
      last = Date.now();
    };
    const events = ["pointerdown", "keydown", "touchstart", "wheel"];
    events.forEach((k) => window.addEventListener(k, touch));
    const timer = setInterval(() => {
      if (Date.now() - last >= 1800000 && !scanning) logout(true);
    }, 10000);
    return () => {
      clearInterval(timer);
      events.forEach((k) => window.removeEventListener(k, touch));
    };
  }, [data?.me.id, !!queue, scanning]);

  async function refresh() {
    const result = await api("home");
    if (queue && queue.uid !== result.me.id) {
      sessionStorage.removeItem("token");
      token = "";
      throw Error(
        "A pending draft belongs to another account. Sign in with the original account.",
      );
    }
    D(result);
  }
  async function run(fn, done = "") {
    if (busy) return;
    B(true);
    M("");
    try {
      await fn();
      await refresh();
      M(done);
    } catch (e) {
      M(e.message);
      if (token) await refresh().catch(() => {});
    } finally {
      B(false);
      Step("");
    }
  }
  useEffect(() => {
    if (token) run(async () => {});
  }, []);
  useEffect(
    () => () => {
      if (photo) URL.revokeObjectURL(photo);
    },
    [photo],
  );
  useEffect(() => {
    if (!data || busy || page === "Attendance" || queue) return;
    let cancelled = false;
    const timer = setInterval(async () => {
      if (document.hidden) return;
      try {
        const next = await api("home");
        if (!cancelled) {
          if (JSON.stringify(next.requests) !== JSON.stringify(data.requests))
            M("Attendance requests updated. Open Requests to review.");
          D(next);
        }
      } catch (e) {
        if (!cancelled) M(e.message);
      }
    }, 30000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [data, busy, page]);
  function go(p, i = 0) {
    if (queue && (p !== "Attendance" || i !== queue.id))
      return M("Sync or discard the offline draft before leaving.");
    Missing(false);
    if (p === "Notifications") {
      let t = Date.now() / 1000;
      Seen(t);
      localStorage["seen" + data.me.id] = t;
    }
    P(p);
    I(i);
    E(null);
    Q("");
    M("");
    F(null);
    X([]);
    Preview([]);
    Step("");
    window.scrollTo(0, 0);
  }
  function submit(path, extra = {}) {
    return (e) => {
      e.preventDefault();
      let form = e.currentTarget;
      let body = { ...Object.fromEntries(new FormData(form)), ...extra };
      run(
        async () => {
          let a = await api(path, body);
          if (path === "login" || path === "first-admin") {
            token = a.token;
            sessionStorage.token = token;
          }
          if (path !== "campus" && !path.startsWith("lecturer/")) form.reset();
          E(null);
        },
        path === "login" ? "" : "Saved successfully",
      );
    };
  }
  let notice = (busy || msg) && (
    <div role="status" onClick={() => M("")}>
      {busy ? progress || "Working…" : msg}
    </div>
  );
  if (!data)
    return (
      <div className="login">
        <div className="pitch">
          <Brand />
          <div>
            <small>CLASSROOM ATTENDANCE</small>
            <h1>
              AttendVision
              <br />
              Attendance
            </h1>
            <p>
              Schedule lessons, review photo matches and keep an accurate roll.
            </p>
          </div>
          <em>Local face matching • Lecturer verification</em>
        </div>
        <form key={String(creating)} onSubmit={submit(creating ? "first-admin" : "login")}>
          <h2>{creating ? "Create administrator" : "Staff sign-in"}</h2>
          <p>{creating ? "Set your administrator email and a password of at least 8 characters." : "Use your administrator or lecturer account."}</p>
          <Field label="Email address" name="email" type="email" />
          <Field label="Password" name="password" type="password" minLength={creating ? 8 : undefined} maxLength={128} autoComplete={creating ? "new-password" : "current-password"} />
          <button disabled={busy}>
            {creating ? "Create account" : "Sign in"} <ChevronRight />
          </button>
          {first && <button type="button" className="plain" disabled={busy} onClick={() => { M(""); setCreating(!creating); }}>
            {creating ? "Back to sign-in" : "Set up first administrator"}
          </button>}
          {notice}
        </form>
      </div>
    );
  let { me, teachers, students, lessons, today } = data;
  let groups = [
    ...new Set([
      ...lessons.flatMap((l) => l.sections),
      ...students.map((a) => a.group),
      ...(me.admin
        ? data.campus.sections
            .toUpperCase()
            .split(/[,\n]/)
            .map((k) => k.trim())
            .filter(Boolean)
        : []),
    ]),
  ];
  let g = groups.includes(group) ? group : groups[0];
  let rows = students.filter((a) => a.group === g);
  let current = lessons.find((a) => a.id === id);
  let todayList = lessons.filter((a) => a.day === today),
    finals = lessons.filter((a) => a.published);
  let nav = [
    ["Overview", LayoutGrid],
    ["Schedule", CalendarDays],
    ...(me.admin
      ? [
          ["Lecturers", GraduationCap],
          ["Academics", CalendarDays],
        ]
      : []),
    ["Students", Users],
    ["Registration links", Users],
    ["Requests", History],
    ["Reports", ClipboardCheck],
    ["Notifications", History],
    ["Account", Users],
  ];
  function list(ls) {
    return (
      <section>
        {!ls.length && (
          <p>
            No sessions here yet.{" "}
            {me.admin
              ? "Create a class in Schedule."
              : "Check with your administrator."}
          </p>
        )}
        {ls.map((a) => (
          <div className="line" key={a.id}>
            <div>
              <b>
                {a.start} – {a.end}
              </b>
              <em>{a.day}</em>
            </div>
            <div>
              <b>{a.subject}</b>
              <em>
                {a.sections.join(" + ")} {a.info.room} ·{" "}
                {teachers.find((t) => t.id === a.teacher)?.name}
              </em>
            </div>
            <em>
              {a.info.opens || a.start} – {a.info.deadline || a.end} IST{" "}
              {a.opened &&
              a.info.closes &&
              data.clock >= a.info.closes &&
              data.clock < a.info.deadline
                ? "· Grace period"
                : ""}
            </em>
            <span className={a.opened || a.final ? "green" : "tag"}>
              {a.final ? "Finalized" : a.opened ? "Open now" : "Locked"}
            </span>
            {me.admin &&
              !a.requested &&
              !a.final &&
              !Object.keys(a.marks).length && (
                <button
                  className="plain"
                  onClick={() => {
                    go("Schedule");
                    E(a);
                  }}
                >
                  Edit
                </button>
              )}
            {me.admin &&
              !a.published &&
              !a.requested &&
              !Object.keys(a.marks).length && (
                <button
                  className="plain"
                  onClick={() =>
                    confirm("Cancel this session?") &&
                    run(() => api("cancel/" + a.id, {}), "Class cancelled")
                  }
                >
                  Cancel class
                </button>
              )}
            <button onClick={() => go("Attendance", a.id)}>
              {a.opened ? "Take attendance" : "View"} <ChevronRight />
            </button>
          </div>
        ))}
      </section>
    );
  }
  function stats(items) {
    return (
      <div className="stats">
        {items.map(([k, v]) => (
          <section key={k}>
            <em>{k}</em>
            <strong>{v}</strong>
          </section>
        ))}
      </div>
    );
  }
  function enrollment(a) {
    return (files) => {
      if (
        confirm(
          "Identity checked and permission recorded for " +
            a.name +
            "? This replaces the profile for " +
            data.campus.retention +
            " days.",
        )
      )
        run(
          () => upload("face/" + a.id + "?consent=true", files),
          "Profile stored",
        );
    };
  }
  function requestPanel(l) {
    let r = data.requests.find((x) => x.lesson_id === l.id);
    return (
      <>
        {r && (
          <section>
            <b>Reopening · {r.state}</b>
            {r.state === "Approved" && (
              <p>
                Submit by {stamp(r.deadline)}.{" "}
                {l.published
                  ? "The published roll stays unchanged until you finalize this correction."
                  : ""}
              </p>
            )}
            {r.note && <p>Admin note · {r.note}</p>}
            {r.state === "Pending" && (
              <p>Waiting for the administrator to review this request.</p>
            )}
            {l.published && l.opened && (
              <button
                onClick={() => run(() => api("report/" + l.id + "/xlsx"))}
              >
                Download published roll
              </button>
            )}
          </section>
        )}
        {l.can_request && (
          <form onSubmit={submit("reopen/" + l.id)}>
            <h3>Request more time</h3>
            <div className="fields">
              <Field
                label="Reason for reopening"
                name="reason"
                minLength="5"
                maxLength="400"
                placeholder="Explain what needs to change"
              />
              <button disabled={busy}>Request reopening</button>
            </div>
          </form>
        )}
      </>
    );
  }
  function stamp(t) {
    return (
      new Date(t * 1000).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        dateStyle: "medium",
        timeStyle: "short",
      }) + " IST"
    );
  }
  function requestsPage() {
    return (
      <>
        <h3>
          {data.requests.filter((r) => r.state === "Pending").length} pending
          requests
        </h3>
        {!data.requests.length && (
          <p>
            {me.admin
              ? "No lecturer requests yet."
              : "Open a missed or finalized session in Schedule to request more time."}
          </p>
        )}
        {data.requests.map((r) => {
          let l = lessons.find((t) => t.id === r.lesson_id);
          return (
            <section key={r.id}>
              <div className="actions">
                <span className={r.state === "Approved" ? "green" : "tag"}>
                  {r.state}
                </span>
                <b>
                  {l.group} · {l.subject}
                </b>
                <button
                  className="plain"
                  onClick={() => go("Attendance", l.id)}
                >
                  View session
                </button>
              </div>
              <p>
                {l.day} · {l.start} – {l.end} IST ·{" "}
                {teachers.find((t) => t.id === r.requester)?.name}
              </p>
              <div style={{ overflowWrap: "anywhere" }}>{r.reason}</div>
              <em>Requested {stamp(r.created)}</em>
              {r.note && <p>Admin note · {r.note}</p>}
              {r.state === "Approved" && <p>Open until {stamp(r.deadline)}</p>}
              {me.admin && r.state === "Pending" && (
                <form
                  className="fields"
                  onSubmit={(e) => {
                    e.preventDefault();
                    let body = Object.fromEntries(
                      new FormData(e.currentTarget),
                    );
                    let approve = e.nativeEvent.submitter?.value === "approve";
                    if (!approve && !body.note.trim()) {
                      M("Explain the rejection in the admin note.");
                      return;
                    }
                    run(
                      () => api("decision/" + r.id, { ...body, approve }),
                      approve ? "Session reopened" : "Request rejected",
                    );
                  }}
                >
                  <Field
                    name="minutes"
                    label="Minutes from approval"
                    type="number"
                    min="5"
                    max="60"
                    val="15"
                  />
                  <Field
                    name="note"
                    label="Admin note"
                    required={false}
                    maxLength="400"
                  />
                  <button disabled={busy} value="approve">
                    Approve
                  </button>
                  <button disabled={busy} className="plain" value="reject">
                    Reject
                  </button>
                </form>
              )}
            </section>
          );
        })}
      </>
    );
  }
  function attendance(l) {
    let members = l.published
      ? Object.entries(l.marks).map(([id, m]) => ({ ...m, id }))
      : students.filter(
          (a) => l.sections.includes(a.group) && a.info.status !== "Inactive",
        );
    let statuses = Object.fromEntries(
      members.map((a) => [a.id, l.marks[a.id]?.status || "Unverified"]),
    );
    if (queue?.id === l.id) statuses = queue.body.statuses;
    const canReset = me.admin || data.campus.lecturerReset;
    function reset(action, student = 0) {
      if (
        !confirm(
          action === "all"
            ? "Clear all marks in this draft?"
            : action === "one"
              ? "Reset this student to Unverified?"
              : "Undo the last scan?",
        )
      )
        return;
      run(async () => {
        await api("reset/" + id, { version: l.version, action, student });
        F(null);
        X([]);
      }, "Draft updated");
    }
    let n = (k) => Object.values(statuses).filter((s) => s === k).length;
    function review(changes, finalize = false) {
      const body = {
        statuses: { ...statuses, ...changes },
        version: queue?.body.version ?? l.version,
        finalize,
      };
      if (!finalize && (queue || !navigator.onLine)) {
        pending({ uid: me.id, id: l.id, body });
        return;
      }
      run(
        async () => {
          try {
            await api("review/" + l.id, body);
          } catch (e) {
            if (!finalize && e instanceof TypeError)
              pending({ uid: me.id, id: l.id, body });
            throw e;
          }
        },
        finalize ? "Attendance finalized" : "",
      );
    }
    function scan(files) {
      if (queue || scanning)
        return M("Stop the scanner and sync any pending marks first.");
      if (
        !confirm(
          "Confirm permission for everyone pictured. Use manual review if anyone has opted out.",
        )
      )
        return;
      run(async () => {
        Preview([]);
        for (const [i, f] of files.entries()) {
          Step("Processing photo " + (i + 1) + " of " + files.length);
          let b = await upload(
            "scan/" + id + (i === files.length - 1 ? "?complete=true" : ""),
            f,
          );
          F(URL.createObjectURL(f));
          X(b);
        }
      }, "Photos merged. Check each absence before finalizing.");
    }
    return (
      <>
        <h2>
          {l.subject} · {l.sections.join(" + ")}
        </h2>
        <p>
          {l.day} · {l.start} – {l.end} IST
        </p>
        {stats([
          ["Roster", members.length],
          [l.final ? "Present" : "Draft present", n("Present")],
          ["Absent", n("Absent")],
          ["Unverified", n("Unverified")],
          [
            "Present %",
            members.length
              ? Math.round((100 * n("Present")) / members.length) + "%"
              : "—",
          ],
        ])}
        {requestPanel(l)}
        {l.opened && !l.final && !queue && !scanning && <CardAttendance key={l.id} id={l.id} upload={upload} refresh={refresh} disabled={busy} />}
        {l.opened ? (
          <section>
            <h3>Classroom photos</h3>
            <p>
              Add a full class, group or individual photo. Additional matches
              merge into this roll. Verify each suggestion against actual
              presence. After photo uploads, students without a match are marked
              Absent in the draft. Check missed faces and students without
              profiles.
            </p>
            <div className="actions">
              {!queue && (
                <LecturerNear
                  id={id}
                  api={api}
                  refresh={refresh}
                  members={members}
                />
              )}
              <Pick cam action={Preview}>
                Capture photo
              </Pick>
              <Pick multi action={Preview}>
                Upload photos
              </Pick>
              <button
                className="plain"
                onClick={() => {
                  G(l.group);
                  go("Students");
                }}
              >
                Manage students
              </button>
            </div>
            {preview.length > 0 && (
              <PhotoPreview
                files={preview}
                accept={() => scan(preview)}
                cancel={() => Preview([])}
              />
            )}
            {!queue && (
              <Capture
                members={members}
                statuses={statuses}
                onActive={Scanning}
                id={id}
                api={api}
                onResult={async (blob, boxes) => {
                  F(URL.createObjectURL(blob));
                  X(boxes);
                  await refresh();
                }}
              />
            )}
            {photo && (
              <>
                <p>
                  Latest photo · {boxes.length} detections ·{" "}
                  {boxes
                    .filter((b) => !b.sid)
                    .map((b) => b.label)
                    .join(", ")}{" "}
                  · orange boxes need review
                </p>
                <div className="photo">
                  <img src={photo} />
                  {boxes.map(({ box: [x, y, w, h], sid, label, score }, i) => (
                    <i
                      key={i}
                      style={{
                        left: x * 100 + "%",
                        top: y * 100 + "%",
                        width: w * 100 + "%",
                        height: h * 100 + "%",
                        borderColor: sid ? "#45fca3" : "orange",
                      }}
                    >
                      {sid
                        ? members.find((a) => Number(a.id) === sid)?.roll +
                          " · " +
                          label
                        : label}{" "}
                      {score?.toFixed(2)}
                    </i>
                  ))}
                </div>
              </>
            )}
          </section>
        ) : l.final ? (
          <div className="actions">
            {["xlsx", "pdf"].map((k) => (
              <button
                key={k}
                onClick={() => run(() => api("report/" + id + "/" + k))}
              >
                <FileDown />
                {k.toUpperCase()}
              </button>
            ))}
          </div>
        ) : (
          <p>This session is locked. Refresh to check its status.</p>
        )}
        <section>
          <h3>{l.final ? "Final roll" : "Review attendance"}</h3>
          <p>Cosine similarity is a match score, not a probability.</p>
          <Log l={l} members={members} api={api} />
          <div className="actions">
            <button className="plain" onClick={() => Missing(!missing)}>
              {missing
                ? "Show everyone"
                : "Missing only (" + (n("Unverified") + n("Absent")) + ")"}
            </button>
            {l.opened && canReset && !queue && (
              <>
                <button
                  disabled={busy || scanning}
                  onClick={() => reset("undo")}
                >
                  Undo last scan
                </button>
                <button
                  disabled={busy || scanning}
                  onClick={() => reset("all")}
                >
                  Reset all
                </button>
              </>
            )}
          </div>
          {members
            .filter((a) => !missing || statuses[a.id] !== "Present")
            .map((a, i) => (
              <div className="line" key={a.id}>
                <div>
                  {i + 1}. {a.roll}
                </div>
                <div>
                  <b>{a.name}</b>
                  <em>
                    {l.marks[a.id]?.method ||
                      (l.marks[a.id]?.unmatched
                        ? l.final
                          ? "No photo match"
                          : "No photo match · verify absence"
                        : l.marks[a.id]?.manual
                          ? "Manual"
                          : l.marks[a.id]?.score
                            ? "AI · " + l.marks[a.id].score
                            : "No match")}
                  </em>
                </div>
                {l.opened &&
                  canReset &&
                  !queue &&
                  statuses[a.id] !== "Unverified" && (
                    <button
                      disabled={busy || scanning}
                      className="plain"
                      onClick={() => reset("one", Number(a.id))}
                    >
                      Reset {a.roll}
                    </button>
                  )}
                <select
                  aria-label={a.roll}
                  disabled={
                    !l.opened ||
                    busy ||
                    scanning ||
                    (!canReset && statuses[a.id] !== "Unverified")
                  }
                  value={statuses[a.id]}
                  onChange={(e) => review({ [a.id]: e.target.value })}
                >
                  {["Unverified", "Present", "Absent"].map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
              </div>
            ))}
          {l.opened && (
            <button
              disabled={
                busy ||
                scanning ||
                !!queue ||
                !members.length ||
                !!n("Unverified")
              }
              onClick={() =>
                confirm(
                  "I checked all " +
                    n("Absent") +
                    " absences, including anyone missed by the camera. Finalize attendance?",
                ) && review({}, true)
              }
            >
              Finalize attendance
            </button>
          )}
        </section>
      </>
    );
  }
  return (
    <div className="shell">
      <Catalog data={data} />
      <aside>
        <Brand />
        <nav>
          {nav.map(([k, Icon]) => (
            <button
              key={k}
              className={page === k ? "active" : ""}
              onClick={() => go(k)}
            >
              <Icon />
              {k}
              {k === "Notifications" && (
                <span aria-hidden="true">
                  {data.notices.filter(
                    (x) =>
                      x.stamp >
                      Math.max(seen, Number(localStorage["seen" + me.id] || 0)),
                  ).length || ""}
                </span>
              )}
              {k === "Requests" &&
              data.requests.some((r) => r.state === "Pending")
                ? " (" +
                  data.requests.filter((r) => r.state === "Pending").length +
                  ")"
                : ""}
            </button>
          ))}
        </nav>
        <div className="account">
          <b>{me.name}</b>
          <em>{me.admin ? "Administrator" : "Lecturer"}</em>
          <button onClick={logout}>
            <LogOut /> Sign out
          </button>
        </div>
      </aside>
      <main>
        <header>
          <button
            className="plain menuToggle"
            onClick={() =>
              document.querySelector(".shell").classList.toggle("collapsed")
            }
          >
            Menu
          </button>
          <h2>{page}</h2>
          <button
            className="plain"
            onClick={() => {
              localStorage.theme = document.documentElement.classList.toggle(
                "dark",
              )
                ? "dark"
                : "light";
            }}
          >
            Light / dark
          </button>
          <button className="plain" onClick={() => run(async () => {})}>
            <RefreshCw /> {today} IST
          </button>
        </header>
        {notice}
        {queue && (
          <section>
            Manual draft waiting for connection. Keep this tab open.{" "}
            <button disabled={busy} onClick={sync}>
              Sync now
            </button>
            <button
              className="plain"
              onClick={() =>
                confirm("Discard pending changes?") && pending(null)
              }
            >
              Discard draft
            </button>
          </section>
        )}
        {page === "Account" && <Devices admin={me.admin} api={api} />}
        {page === "Registration links" && (
          <Registration
            api={api}
            data={data}
            groups={groups}
            refresh={refresh}
          />
        )}
        {page === "Account" && (
          <Account api={api} run={run} me={me} logout={logout} />
        )}
        {page === "Reports" && (
          <>
            <Reports data={data} />
            <Insights data={data} />
          </>
        )}
        {page === "Academics" && me.admin && (
          <Campus data={data} submit={submit} />
        )}
        {page === "Notifications" && <Alerts data={data} />}
        {page === "History" && (
          <>
            <button onClick={() => go("Students")}>Back to students</button>
            <Insights data={data} student={id} />
            <Changes id={id} api={api} />
          </>
        )}
        {page === "Overview" && (
          <>
            <div className="hero">
              <div>
                <small>{data.campus.college || "CLASSROOM WORKSPACE"}</small>
                <h2>Welcome, {me.name}</h2>
                <p>
                  {todayList.filter((a) => a.opened).length} classes open for
                  attendance right now.
                </p>
                <button onClick={() => go("Schedule")}>
                  View schedule <ChevronRight />
                </button>
              </div>
              <ScanLine size={135} />
            </div>
            {stats([
              ["Students", students.length],
              ["Classes today", todayList.length],
              ["Finalized today", todayList.filter((a) => a.final).length],
              ["Face profiles", students.filter((a) => a.registered).length],
            ])}
            {stats([
              ["Subjects", new Set(lessons.map((l) => l.subject)).size],
              ["Sessions", lessons.length],
              ["Submitted", finals.length],
              [
                "Pending",
                lessons.filter((l) => !l.published && l.day <= today).length,
              ],
              ...(me.admin
                ? [
                    ["Lecturers", teachers.length - 1],
                    [
                      "Departments",
                      data.campus.departments
                        .split(/[,\n]/)
                        .filter((x) => x.trim()).length,
                    ],
                  ]
                : []),
            ])}
            {me.admin && <Charts data={data} />}
            <Alerts data={data} compact />
            {me.admin && (
              <section>
                <details>
                  <summary>Recent activity</summary>
                  {data.activity.map((a, i) => (
                    <p key={i}>
                      {new Date(a.stamp * 1000).toLocaleString()} · {a.event}
                    </p>
                  ))}
                </details>
              </section>
            )}
            <Insights compact data={data} />
            <h3>Today’s classes</h3>
            {list(todayList)}
          </>
        )}
        {page === "Lecturers" && (
          <>
            <Batch kind="lecturers" run={run} upload={upload} />
            <form onSubmit={submit("teachers")}>
              <h3>Add lecturer</h3>
              <div className="fields">
                <Field label="Full name" name="name" />
                <Field label="Email" name="email" type="email" />
                <Field
                  label="Password · 8+ characters"
                  type="password"
                  minLength="8"
                  name="password"
                />
                <StaffFields key={teachers.length} />
                <button>Create account</button>
              </div>
            </form>
            <section>
              {teachers
                .filter((t) => t.id !== me.id)
                .map((t) => (
                  <div key={t.id} className="line">
                    <div>
                      {t.name}
                      <em>
                        {t.email} · {t.info?.department}
                      </em>
                      <StaffEdit t={t} submit={submit} />
                    </div>
                    <button
                      className="plain"
                      onClick={() => {
                        const p = document.getElementById("reset-" + t.id);
                        if (p.value.length < 8)
                          return M("Use at least 8 characters");
                        const password = p.value;
                        p.value = "";
                        run(
                          () => api("password/" + t.id, { password }),
                          "Password reset",
                        );
                      }}
                    >
                      Reset password
                    </button>
                    <input
                      id={"reset-" + t.id}
                      type="password"
                      autoComplete="new-password"
                      placeholder="New password (8+)"
                    />
                    <button
                      onClick={() => run(() => api("toggle/" + t.id, {}))}
                    >
                      {t.active ? "Deactivate" : "Activate"}
                    </button>
                  </div>
                ))}
            </section>
          </>
        )}
        {page === "Schedule" && (
          <>
            {me.admin && <Batch kind="schedule" run={run} upload={upload} />}
            {me.admin && (
              <form
                key={edit?.id || 0}
                onSubmit={submit("schedule", { id: edit?.id || 0 })}
              >
                <h3>{edit ? "Adjust class" : "Schedule a class"}</h3>
                <div className="fields">
                  <label>
                    Lecturer
                    <select
                      required
                      name="teacher"
                      defaultValue={edit?.info?.original || edit?.teacher || ""}
                    >
                      <option value="">Choose lecturer</option>
                      {teachers
                        .filter((t) => t.active && t.id !== me.id)
                        .map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.name}
                          </option>
                        ))}
                    </select>
                  </label>
                  <Field
                    name="group"
                    label="Class · branch / year / section"
                    list="groups"
                    placeholder="CSE 4 A"
                    val={edit?.group}
                  />
                  <datalist id="groups">
                    {groups.map((k) => (
                      <option key={k}>{k}</option>
                    ))}
                  </datalist>
                  <Field
                    list="options-subjects"
                    name="subject"
                    label="Subject"
                    val={edit?.subject}
                  />
                  <Field
                    name="day"
                    type="date"
                    label="Date"
                    val={edit?.day || today}
                  />
                  <Field
                    name="start"
                    type="time"
                    label="Start · IST"
                    val={edit?.start}
                  />
                  <Field
                    name="end"
                    type="time"
                    label="End · IST"
                    val={edit?.end}
                  />
                  {!edit && (
                    <Field
                      name="weeks"
                      type="number"
                      label="Repeat count including first"
                      min="1"
                      max="26"
                      val="1"
                    />
                  )}
                  <ExtraSlot
                    edit={edit}
                    teachers={teachers.filter((t) => t.id !== me.id)}
                  />
                  <button>Save schedule</button>
                  {edit && (
                    <button type="button" onClick={() => E(null)}>
                      Cancel
                    </button>
                  )}
                </div>
              </form>
            )}
            <Calendar lessons={lessons} today={today} list={list} />
          </>
        )}
        {page === "Students" &&
          (g ? (
            <>
              <label>
                Assigned class
                <select
                  value={g}
                  onChange={(e) => {
                    G(e.target.value);
                    E(null);
                  }}
                >
                  {groups.map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
              </label>
              <form
                key={edit?.id || 0}
                onSubmit={submit("student", { id: edit?.id || 0, group: g })}
              >
                <h3>{edit ? "Edit student" : "Add student"}</h3>
                <div className="fields">
                  <Field
                    name="roll"
                    label="Roll number / College ID"
                    val={edit?.roll}
                    pattern="[A-Za-z0-9]{10}"
                    maxLength={10}
                    placeholder="10 letters or digits"
                    title="Enter exactly 10 letters or digits"
                  />
                  <Field name="name" label="Full name" val={edit?.name} />
                  <StudentFields edit={edit} />
                  <button>Save student</button>
                  {edit && (
                    <button type="button" onClick={() => E(null)}>
                      Cancel
                    </button>
                  )}
                </div>
              </form>
              <section>
                <div className="actions">
                  <Pick
                    accept=".xlsx"
                    action={(files) =>
                      run(
                        () =>
                          upload(
                            "import?group=" + encodeURIComponent(g),
                            files[0],
                          ),
                        "Imported",
                      )
                    }
                  >
                    Import Excel
                  </Pick>
                  <a className="btn" href="/examples/students.xlsx" download>
                    Download demo Excel
                  </a>
                  <Pick
                    multi
                    action={(files) => {
                      if (
                        confirm(
                          "Check all filenames against roll numbers. Confirm consent for all replacements?",
                        )
                      )
                        run(async () => {
                          for (let f of files) {
                            let a = rows.find(
                              (x) =>
                                x.roll ===
                                f.name.replace(/\.[^.]+$/, "").toUpperCase(),
                            );
                            if (!a)
                              throw Error(
                                "Stopped at " + f.name + " — unknown roll",
                              );
                            await upload("face/" + a.id + "?consent=true", f);
                          }
                        }, "Enrolled");
                    }}
                  >
                    Bulk portraits
                  </Pick>
                </div>
                <p>
                  Use Excel columns roll and name. Store 10-character roll numbers as
                  text. Name each portrait after its roll number, e.g.
                  23CSE00001.jpg.
                </p>
                <input
                  placeholder="Search roll or name"
                  value={search}
                  onChange={(e) => Q(e.target.value)}
                />
                <button
                  onClick={() =>
                    csv(g, [
                      ["roll", "name", "class", "department", "status"],
                      ...rows.map((a) => [
                        a.roll,
                        a.name,
                        g,
                        a.info.department,
                        a.info.status || "Active",
                      ]),
                    ])
                  }
                >
                  Download roster
                </button>
                <p>
                  For multi-angle enrollment, select up to six clear portraits
                  together. Include front, left, right, slightly up, slightly
                  down and glasses if used.
                </p>
                {rows
                  .filter((a) =>
                    (a.roll + " " + a.name)
                      .toLowerCase()
                      .includes(search.toLowerCase()),
                  )
                  .map((a) => (
                    <div className="line profileCard" key={a.id}>
                      <div>
                        <em>
                          {a.info.department} {a.group} · {a.info.semesters}
                        </em>
                        <b>{a.name}</b>
                        <em>
                          {a.roll} · {a.info.status || "Active"} ·{" "}
                          {a.registered ? "Enrolled" : "No profile"}
                        </em>
                      </div>
                      <button
                        className="plain"
                        onClick={() => {
                          E(a);
                          window.scrollTo(0, 0);
                        }}
                      >
                        Edit
                      </button>
                      <button
                        className="plain"
                        onClick={() => go("History", a.id)}
                      >
                        History
                      </button>
                      <Pick cam action={enrollment(a)}>
                        Capture
                      </Pick>
                      <Pick multi action={enrollment(a)}>
                        {a.registered ? "Replace" : "Enroll"} (1-6 photos)
                      </Pick>
                      {a.registered && (
                        <button
                          className="plain"
                          onClick={() =>
                            confirm("Delete this face profile?") &&
                            run(() => api("face/" + a.id, null, "DELETE"))
                          }
                        >
                          Remove face
                        </button>
                      )}
                    </div>
                  ))}
              </section>
            </>
          ) : (
            <p>Schedule a class first to create a roster.</p>
          ))}
        {page === "Requests" && requestsPage()}
        {page === "Reports" && (
          <>
            <input
              placeholder="Filter by date, subject or class"
              value={search}
              onChange={(e) => Q(e.target.value)}
            />
            {list(
              finals.filter((a) =>
                (a.day + " " + a.group + " " + a.subject)
                  .toLowerCase()
                  .includes(search.toLowerCase()),
              ),
            )}
          </>
        )}
        {page === "Attendance" && current && attendance(current)}
      </main>
    </div>
  );
}
window.addEventListener("hashchange", () => location.reload());
createRoot(document.getElementById("root")).render(
  location.hash.startsWith("#attend=") ? (
    <HybridStudent api={api} token={location.hash.slice(8)} />
  ) : location.hash === "#nearby" ? (
    <StudentNear api={api} />
  ) : location.hash.startsWith("#verify=") ? (
    <Verify api={api} />
  ) : location.hash.startsWith("#join=") ? (
    <Join api={api} />
  ) : (
    <App />
  ),
);
