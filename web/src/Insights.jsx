import React, { useState } from "react";

export function summarize(lessons) {
  const students = new Map(),
    days = new Map();
  for (const lesson of lessons) {
    for (const [id, m] of Object.entries(lesson.publishedMarks || {})) {
      if (!students.has(id))
        students.set(id, {
          id,
          name: m.name,
          roll: m.roll,
          history: [],
          present: 0,
        });
      const row = students.get(id),
        present = Number(m.status === "Present");
      row.history.push([
        lesson.day,
        lesson.subject,
        m.status,
        lesson.start,
        m.group || lesson.group,
      ]);
      row.present += present;
      const day = days.get(lesson.day) || { present: 0, total: 0 };
      day.present += present;
      day.total++;
      days.set(lesson.day, day);
    }
  }
  const rows = [...students.values()]
    .map((r) => ({ ...r, rate: (100 * r.present) / r.history.length }))
    .sort((a, b) => a.rate - b.rate);
  return {
    rows,
    days: [...days].sort(([a], [b]) => a.localeCompare(b)),
    low: rows.filter((r) => r.rate < 75),
  };
}

function exportReport(rows) {
  const lines = [
    [
      "Roll",
      "Student",
      "Present",
      "Sessions",
      "Attendance %",
      "Date",
      "Subject",
      "Status",
      "Start",
      "Group",
    ],
  ];
  for (const r of rows)
    for (const h of r.history)
      lines.push([
        r.roll,
        r.name,
        r.present,
        r.history.length,
        r.rate.toFixed(2),
        ...h,
      ]);
  const quote = (v) =>
    '"' +
    String(v)
      .replace(/^([\s]*[=+@-])/, "'$1")
      .replaceAll('"', '""') +
    '"';
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(
      ["\ufeff" + lines.map((line) => line.map(quote).join(",")).join("\r\n")],
      { type: "text/csv;charset=utf-8" },
    ),
  );
  a.download = "attendance-history.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

export function Insights({ data, compact = false, student }) {
  const [period, set] = useState("All"),
    [start, S] = useState(data.today.slice(0, 4) + "-01-01"),
    [end, E] = useState(data.today),
    [group, G] = useState(""),
    [subject, U] = useState(""),
    [query, Q] = useState("");
  const week = new Date(data.today);
  week.setUTCDate(week.getUTCDate() - ((week.getUTCDay() + 6) % 7));
  const from = {
    Daily: data.today,
    Weekly: week.toISOString().slice(0, 10),
    Monthly: data.today.slice(0, 7) + "-01",
    Semester: start,
    All: "",
  }[period];
  const finals = data.lessons.filter((l) => l.published);
  const { rows, days, low } = summarize(
    finals
      .filter(
        (l) =>
          (!group || l.sections.includes(group)) &&
          (!subject || l.subject === subject) &&
          l.day >= from &&
          l.day <= (period === "Semester" ? end : data.today),
      )
      .map((l) => ({
        ...l,
        publishedMarks: Object.fromEntries(
          Object.entries(l.publishedMarks).filter(
            ([, m]) => !group || (m.group || l.group) === group,
          ),
        ),
      })),
  );
  const shown = rows.filter((r) =>
    student
      ? r.id === String(student)
      : (r.name + " " + r.roll).toLowerCase().includes(query.toLowerCase()),
  );
  const options = (key) =>
    [
      ...new Set(
        finals.flatMap((l) => (key === "group" ? l.sections : [l[key]])),
      ),
    ]
      .sort()
      .map((x) => <option key={x}>{x}</option>);
  return (
    <section className="insights">
      {!student && (
        <>
          <h3>Attendance trends</h3>
          {days.length > 0 && (
            <p>
              Overall attendance ·{" "}
              {(
                (100 * days.reduce((n, [, d]) => n + d.present, 0)) /
                days.reduce((n, [, d]) => n + d.total, 0)
              ).toFixed(1)}
              %
            </p>
          )}
          {!compact && (
            <div className="fields">
              <label>
                Period
                <select value={period} onChange={(e) => set(e.target.value)}>
                  {["All", "Daily", "Weekly", "Monthly", "Semester"].map(
                    (x) => (
                      <option key={x}>{x}</option>
                    ),
                  )}
                </select>
              </label>
              {period === "Semester" && (
                <>
                  <label>
                    From
                    <input
                      type="date"
                      value={start}
                      onChange={(e) => S(e.target.value)}
                    />
                  </label>
                  <label>
                    To
                    <input
                      type="date"
                      min={start}
                      value={end}
                      onChange={(e) => E(e.target.value)}
                    />
                  </label>
                </>
              )}
              <label>
                Class
                <select value={group} onChange={(e) => G(e.target.value)}>
                  <option value="">All classes</option>
                  {options("group")}
                </select>
              </label>
              <label>
                Subject
                <select value={subject} onChange={(e) => U(e.target.value)}>
                  <option value="">All subjects</option>
                  {options("subject")}
                </select>
              </label>
            </div>
          )}
          <p>
            Published sessions · {rows.length} students ·{" "}
            <strong>{low.length} below 75%</strong>
          </p>
          {days.slice(-7).map(([date, d]) => (
            <details key={date}>
              <summary className="trend">
                {date}
                <progress value={d.present} max={d.total} />
                {Math.round((d.present * 100) / d.total)}%
              </summary>
              <p>
                {d.present} present · {d.total - d.present} absent · {d.total}{" "}
                published entries
              </p>
            </details>
          ))}
          {!compact && (
            <div className="actions">
              <input
                placeholder="Find name or roll"
                value={query}
                onChange={(e) => Q(e.target.value)}
              />
              <button
                disabled={!shown.length}
                onClick={() => exportReport(shown)}
              >
                Export filtered CSV
              </button>
            </div>
          )}
        </>
      )}
      {!(compact ? low : shown).length && (
        <p>
          {compact
            ? "No low attendance alerts."
            : "No published records for this selection."}
        </p>
      )}
      {(compact ? low.slice(0, 5) : shown).map((r) => (
        <details key={r.id} open={student ? true : undefined}>
          <summary>
            {r.name} · {r.roll} · {r.present}/{r.history.length} ·{" "}
            {r.rate.toFixed(1)}% {r.rate < 75 && " · Below target"}
          </summary>
          {r.history.map(([d, s, t, time, g], i) => (
            <p key={i}>
              {d} {time} · {g} · {s} · {t}
            </p>
          ))}
        </details>
      ))}
    </section>
  );
}

export function Account({ api, run, me, logout }) {
  const [events, show] = useState([]);
  return (
    <section>
      <h3>Change password</h3>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const p = Object.fromEntries(new FormData(e.currentTarget));
          run(async () => {
            await api("password/" + me.id, p);
            logout();
          });
        }}
      >
        <div className="fields">
          <label>
            Current password
            <input type="password" name="current" required />
          </label>
          <label>
            New password
            <input type="password" name="password" required minLength={8} />
          </label>
          <button>Save and sign out</button>
        </div>
      </form>
      {me.admin && (
        <>
          <button onClick={() => run(async () => show(await api("events")))}>
            View latest 100 audit events
          </button>
          {events.map((e, i) => (
            <p key={i}>
              {new Date(e.stamp * 1000).toLocaleString()} · User {e.actor} ·{" "}
              {e.event}
            </p>
          ))}
        </>
      )}
    </section>
  );
}
