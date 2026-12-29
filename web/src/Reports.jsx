import React, { useState } from "react";
import { csv } from "./Academics";
export function Reports({ data }) {
  const [kind, K] = useState("Departments"),
    [page, P] = useState(0),
    [filter, F] = useState("");
  const lessons = data.lessons,
    staff = (id) => data.teachers.find((t) => t.id === id)?.name || id;
  const all = lessons.flatMap((l) =>
    Object.entries(l.publishedMarks).map(([studentId, m]) => ({
      studentId,
      ...m,
      lesson: l,
      department: m.department || l.info.department || "Unassigned",
    })),
  );
  const headers = {
    Departments: ["Department", "Present", "Records", "Attendance"],
    "Lecturer submissions": ["Lecturer", "Scheduled", "Submitted", "Overdue"],
    "Manual decisions": [
      "Day",
      "Subject",
      "Roll",
      "Name",
      "Decision",
      "Prior score",
    ],
    "AI review": [
      "Day",
      "Subject",
      "Final records",
      "AI retained",
      "Manual",
      "Scored overrides",
    ],
    Shortage: ["Roll", "Name", "Present", "Sessions", "Attendance"],
    "Attendance sheet": ["Day", "Class", "Subject", "Roll", "Name", "Status"],
  };
  let rows = [];
  if (kind === "Departments")
    rows = [...new Set(all.map((m) => m.department))].map((d) => {
      const marks = all.filter((m) => m.department === d),
        n = marks.filter((m) => m.status === "Present").length;
      return [d, n, marks.length, ((100 * n) / marks.length).toFixed(1) + "%"];
    });
  if (kind === "Lecturer submissions")
    rows = data.teachers
      .filter((t) => !data.me.admin || t.id !== data.me.id)
      .map((t) => {
        const list = lessons.filter((l) => l.teacher === t.id);
        return [
          staff(t.id),
          list.length,
          list.filter((l) => l.published).length,
          list.filter(
            (l) =>
              !l.published &&
              !l.opened &&
              l.day + (l.info.deadline || l.end) <= data.today + data.clock,
          ).length,
        ];
      });
  if (kind === "Manual decisions")
    rows = all
      .filter((m) => m.manual)
      .map((m) => [
        m.lesson.day,
        m.lesson.subject,
        m.roll,
        m.name,
        m.status,
        m.score ?? "—",
      ]);
  if (kind === "AI review")
    rows = lessons
      .filter((l) => l.published)
      .map((l) => {
        const list = Object.values(l.publishedMarks),
          manual = list.filter((m) => m.manual);
        return [
          l.day,
          l.subject,
          list.length,
          list.filter((m) => !m.manual && m.score != null).length,
          manual.length,
          manual.filter((m) => m.score != null).length,
        ];
      });
  if (kind === "Shortage") {
    const groups = new Map();
    for (const m of all) {
      const row = groups.get(m.studentId) || [m.roll, m.name, 0, 0];
      row[2] += Number(m.status === "Present");
      row[3]++;
      groups.set(m.studentId, row);
    }
    rows = [...groups.values()]
      .filter((r) => r[2] / r[3] < 0.75)
      .map((r) => [...r, ((100 * r[2]) / r[3]).toFixed(1) + "%"]);
  }
  if (kind === "Attendance sheet")
    rows = all.map((m) => [
      m.lesson.day,
      m.group || m.lesson.group,
      m.lesson.subject,
      m.roll,
      m.name,
      m.status,
    ]);
  rows = rows.filter((r) =>
    r.join(" ").toLowerCase().includes(filter.toLowerCase()),
  );
  const index = Math.min(page, Math.max(0, Math.ceil(rows.length / 25) - 1));
  return (
    <section className="reportSheet">
      <h3>{kind}</h3>
      <div className="actions">
        <select
          aria-label="Report type"
          value={kind}
          onChange={(e) => {
            K(e.target.value);
            P(0);
            F("");
          }}
        >
          {Object.keys(headers).map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        <input
          placeholder="Filter report"
          value={filter}
          onChange={(e) => {
            F(e.target.value);
            P(0);
          }}
        />
        <button onClick={() => csv(kind, [headers[kind], ...rows])}>
          Download CSV
        </button>
        <button onClick={() => window.print()}>Print / PDF</button>
      </div>
      {kind === "AI review" && (
        <p>
          Counts reflect lecturer decisions. Recognition accuracy requires
          independent ground truth.
        </p>
      )}
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {headers[kind].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr
                key={i}
                className={Math.floor(i / 25) === index ? "" : "offpage"}
              >
                {r.map((v, j) => (
                  <td key={j}>{v}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="actions">
        <button disabled={!index} onClick={() => P(index - 1)}>
          Previous
        </button>
        {rows.length} records · Page {index + 1}
        <button
          disabled={rows.length <= 25 * (index + 1)}
          onClick={() => P(index + 1)}
        >
          Next
        </button>
      </div>
    </section>
  );
}
