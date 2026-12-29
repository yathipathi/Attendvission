import React, { useEffect, useState } from "react";
import QRCode from "qrcode";

export function Log({ l, api, members }) {
  const [rows, R] = useState([]),
    [open, O] = useState(false);
  useEffect(() => {
    if (open)
      api("history/" + l.id)
        .then(R)
        .catch(() => R(null));
  }, [l.id, l.version, open]);
  return (
    <details onToggle={(e) => O(e.currentTarget.open)}>
      <summary>Recognition and correction history</summary>
      {!rows
        ? "Unable to load history"
        : !rows.length
          ? "No recorded changes yet"
          : rows.map((r, i) => (
              <div key={i}>
                <b>
                  {new Date(r.stamp * 1000).toLocaleString()} · {r.action} ·
                  User {r.actor}
                </b>
                {Object.entries(r.changes).map(([k, [old, m]]) => (
                  <p key={k}>
                    {members.find((a) => String(a.id) === k)?.name || k} ·{" "}
                    {old?.status || "Unverified"} → {m?.status || "Unverified"}{" "}
                    {m?.score != null ? " · " + m.score : ""}
                  </p>
                ))}
              </div>
            ))}
    </details>
  );
}

export function Devices({ admin, api }) {
  const [qr, Q] = useState(""),
    [db, D] = useState(),
    [msg, M] = useState(""),
    [busy, B] = useState(false);
  const local = ["localhost", "127.0.0.1"].includes(location.hostname);
  async function action(path) {
    if (busy) return;
    B(true);
    try {
      if (path) {
        const name = await api(path, {});
        M(
          path === "backup"
            ? "Created " + name
            : "Verified recovery copy in the server data folder: " +
                name +
                ". Live records unchanged.",
        );
      }
      D(await api("storage"));
    } catch (e) {
      M(e.message);
    } finally {
      B(false);
    }
  }
  useEffect(() => {
    if (!local) QRCode.toDataURL(location.origin).then(Q);
    if (admin) action();
  }, []);
  return (
    <>
      <section>
        <h3>Phone & installation</h3>
        {local ? (
          <p>
            This server is local to this PC. Use a trusted HTTPS address on the
            college network to display the phone QR code.
          </p>
        ) : (
          <>
            <img src={qr || undefined} alt="Scan to open AttendVision" />
            <p>{location.origin}</p>
          </>
        )}
        <p>
          Use Install app or Add to Home Screen in the browser menu. An open
          roster can queue manual changes during a connection loss. Keep this
          tab open until synced.
        </p>
      </section>
      {admin && (
        <section>
          <h3>Storage & recovery</h3>
          {msg && <p role="status">{msg}</p>}
          {db?.external ? (
            <p>Use the PostgreSQL server backup tools.</p>
          ) : (
            db && (
              <>
                <p>
                  {(db.size / 1048576).toFixed(2)} MB database ·{" "}
                  {(db.free / 1073741824).toFixed(1)} GB free
                </p>
                <button disabled={busy} onClick={() => action("backup")}>
                  Back up now
                </button>
                <p>
                  Restore creates a verified copy in a separate folder. The
                  running database stays active.
                </p>
                {db.backups.map((n) => (
                  <div key={n} className="line">
                    <span style={{ overflowWrap: "anywhere" }}>{n}</span>
                    <button
                      disabled={busy}
                      onClick={() =>
                        confirm("Restore a separate recovery copy?") &&
                        action("restore/" + encodeURIComponent(n))
                      }
                    >
                      Restore copy
                    </button>
                  </div>
                ))}
              </>
            )
          )}
        </section>
      )}
    </>
  );
}

export function Calendar({ lessons, today, list }) {
  const [day, S] = useState(today),
    [selected, Choose] = useState(false);
  const month = day.slice(0, 7),
    first = new Date(month + "-01T00:00:00Z");
  const count = new Date(
    Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0),
  ).getUTCDate();
  return (
    <section>
      <h3>Class calendar</h3>
      <input
        aria-label="Calendar date"
        type="date"
        value={day}
        onChange={(e) => {
          S(e.target.value || today);
          Choose(true);
        }}
      />
      <div className="month">
        {["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"].map((x) => (
          <b key={x}>{x}</b>
        ))}
        {Array.from({ length: count }, (_, i) => {
          const d = month + "-" + String(i + 1).padStart(2, "0"),
            n = lessons.filter((l) => l.day === d).length;
          return (
            <button
              key={d}
              className={d === day ? "" : "plain"}
              style={{ gridColumnStart: i ? undefined : first.getUTCDay() + 1 }}
              onClick={() => {
                S(d);
                Choose(true);
              }}
            >
              {i + 1}
              {n ? " •" : ""}
            </button>
          );
        })}
      </div>
      {selected && (
        <button onClick={() => Choose(false)}>Show all dates</button>
      )}
      {list(selected ? lessons.filter((l) => l.day === day) : lessons)}
    </section>
  );
}
export function Charts({ data }) {
  const departments = new Map();
  for (const l of data.lessons)
    for (const m of Object.values(l.publishedMarks)) {
      const name = m.department || l.info.department || "Unassigned",
        v = departments.get(name) || [0, 0];
      v[0] += Number(m.status === "Present");
      v[1]++;
      departments.set(name, v);
    }
  return (
    <section>
      <h3>Department attendance</h3>
      {!departments.size && <p>Finalize a session to see results.</p>}
      {[...departments].map(([name, [p, n]]) => (
        <details key={name}>
          <summary className="trend">
            {name}
            <progress value={p} max={n} />
            {Math.round((p * 100) / n)}%
          </summary>
          {p} present of {n} records
        </details>
      ))}
      <h3>Lecturer submissions</h3>
      {data.teachers
        .filter((t) => t.id !== data.me.id)
        .map((t) => {
          const ls = data.lessons.filter(
            (l) => l.teacher === t.id && l.day <= data.today,
          );
          return (
            <p key={t.id}>
              {t.name} · {ls.filter((l) => l.published).length}/{ls.length}{" "}
              submitted through today
            </p>
          );
        })}
    </section>
  );
}
