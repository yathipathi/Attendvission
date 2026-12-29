import React, { useState, useEffect } from "react";
import { summarize } from "./Insights";
const labels = {
  college: "College name",
  departments: "Departments",
  branches: "Branches",
  academicYears: "Academic years",
  years: "Years of study",
  semesters: "Semesters",
  sections: "Class labels / sections",
  subjects: "Subjects",
  rooms: "Classrooms",
  labs: "Laboratories",
  working: "Working days · Mon,Tue,…",
  holidays: "Holidays · YYYY-MM-DD",
  breaks: "Breaks · 12:30-13:30",
  calendar: "Calendar events",
  retention: "New face profiles · days",
};
const split = (x) =>
  (x || "")
    .split(/[,\n]/)
    .map((s) => s.trim())
    .filter(Boolean);
export function Catalog({ data }) {
  return Object.keys(labels).map((k) => (
    <datalist id={"options-" + k} key={k}>
      {split(
        data.campus[k] + (k === "rooms" ? "," + data.campus.labs : ""),
      ).map((v, i) => (
        <option key={i} value={v} />
      ))}
    </datalist>
  ));
}
export function Campus({ data, submit }) {
  return (
    <form onSubmit={submit("campus")}>
      <h3>Academic calendar & directories</h3>
      <p>
        Separate entries with commas. Use the same section label on rosters and
        schedules. Working days, holidays and breaks apply to new or edited
        schedules. Existing dates stay unchanged.
      </p>
      <div className="fields">
        {Object.entries(labels).map(([k, label]) => (
          <label key={k}>
            {label}
            <input
              name={k}
              type={k === "retention" ? "number" : "text"}
              min="1"
              max="365"
              defaultValue={data.campus[k]}
            />
          </label>
        ))}
      </div>
      <label>
        Attendance corrections
        <select
          name="lecturerReset"
          defaultValue={String(data.campus.lecturerReset)}
        >
          <option value="true">Assigned lecturer and admin</option>
          <option value="false">Admin only after a mark is set</option>
        </select>
      </label>
      <button>Save academic settings</button>
    </form>
  );
}
function Fields({ fields, info = {} }) {
  return Object.entries(fields).map(([name, label]) => (
    <label key={name}>
      {label}
      <input
        name={name}
        defaultValue={info?.[name] || ""}
        list={
          "options-" +
          ({ department: "departments", room: "rooms", branch: "branches" }[
            name
          ] || name)
        }
        type={
          {
            opens: "time",
            closes: "time",
            joined: "date",
            until: "date",
            email: "email",
          }[name] || "text"
        }
      />
    </label>
  ));
}
export function ExtraSlot({ edit, teachers }) {
  const info = edit?.info || {};
  return (
    <>
      <Fields
        info={info}
        fields={{
          department: "Department",
          branch: "Branch",
          academicYears: "Academic year",
          years: "Year of study",
          semesters: "Semester",
          room: "Classroom / lab",
          period: "Period",
          combined: "Additional sections · comma separated",
          opens: "Attendance opens",
          closes: "Attendance closes",
        }}
      />
      <label>
        Grace minutes
        <input
          type="number"
          min="0"
          max="120"
          name="grace"
          defaultValue={info.grace || 0}
        />
      </label>
      <label>
        Substitute lecturer
        <select name="substitute" defaultValue={info.substitute || 0}>
          <option value="0">No substitute</option>
          {teachers
            .filter((t) => t.active)
            .map((t) => (
              <option value={t.id} key={t.id}>
                {t.name}
              </option>
            ))}
        </select>
      </label>
      {!edit && (
        <>
          <label>
            Repeat
            <select name="repeat">
              <option value="weekly">Weekly</option>
              <option value="daily">Daily</option>
              <option value="semester">Semester · weekly</option>
              <option value="custom">Selected dates</option>
            </select>
          </label>
          <Fields
            fields={{
              until: "Repeat until · overrides count",
              dates: "Extra dates · YYYY-MM-DD, …",
            }}
          />
        </>
      )}
    </>
  );
}
export function StudentFields({ edit }) {
  return (
    <>
      <Fields
        info={edit?.info}
        fields={{
          department: "Department",
          years: "Year",
          semesters: "Semester",
          mobile: "Mobile",
          email: "Email",
        }}
      />
      <label>
        Status
        <select name="status" defaultValue={edit?.info?.status || "Active"}>
          <option>Active</option>
          <option>Inactive</option>
        </select>
      </label>
    </>
  );
}
export function StaffFields({ t }) {
  const [photo, P] = useState(t?.info?.photo || "");
  async function read(file) {
    if (!file) return;
    try {
      const img = await createImageBitmap(file);
      const c = document.createElement("canvas");
      c.width = c.height = 160;
      const side = Math.min(img.width, img.height);
      c.getContext("2d").drawImage(
        img,
        (img.width - side) / 2,
        (img.height - side) / 2,
        side,
        side,
        0,
        0,
        160,
        160,
      );
      P(c.toDataURL("image/jpeg", 0.84));
      img.close();
    } catch {
      alert("Choose a supported portrait");
    }
  }
  return (
    <>
      <Fields
        info={t?.info}
        fields={{
          employee: "Employee ID",
          mobile: "Mobile number",
          department: "Department",
          designation: "Designation",
          joined: "Joining date",
        }}
      />
      <input type="hidden" value={photo} name="photo" />
      {photo && <img width="60" alt="Profile" src={photo} />}
      <label className="btn">
        Profile photo
        <input
          type="file"
          accept="image/*"
          onChange={(e) => read(e.target.files[0])}
        />
      </label>
      {photo && (
        <button type="button" onClick={() => P("")}>
          Remove photo
        </button>
      )}
    </>
  );
}
export function StaffEdit({ t, submit }) {
  return (
    <details>
      <summary>Edit profile</summary>
      <form onSubmit={submit("lecturer/" + t.id)}>
        <div className="fields">
          <Fields info={t} fields={{ name: "Full name", email: "Email" }} />
          <StaffFields t={t} />
          <button>Update profile</button>
        </div>
      </form>
    </details>
  );
}
export function Batch({ kind, run, upload }) {
  return (
    <section>
      <details>
        <summary>Import {kind} from Excel</summary>
        <p>
          <a className="btn" href={`/examples/${kind}.xlsx`} download>
            Download demo Excel
          </a>
        </p>
        <p>{kind === "schedule"
          ? "Replace the example date and use an existing lecturer’s email."
          : "Replace the example row and use a unique, private password for each lecturer."}</p>
        <p>Use text cells and these exact column headers</p>
        <code>
          {kind === "schedule"
            ? "teacher, group, subject, day, start, end"
            : "name, email, password"}
        </code>
        <p>
          {kind === "schedule"
            ? "Use lecturer email, YYYY-MM-DD and HH:MM. Optional columns include room, department, weeks, opens, closes and grace."
            : "Use temporary passwords of 8–128 characters. Optional columns include employee, mobile, department, designation and joined. Keep the workbook private."}
        </p>
        <label className="btn">
          Choose XLSX
          <input
            type="file"
            accept=".xlsx"
            onChange={(e) => {
              const f = e.target.files[0];
              e.target.value = "";
              if (f) run(() => upload("batch/" + kind, f), "Import completed");
            }}
          />
        </label>
      </details>
    </section>
  );
}
export function Changes({ id, api }) {
  const [rows, set] = useState([]);
  useEffect(() => {
    api("changes/" + id)
      .then(set)
      .catch(() => set(null));
  }, [id]);
  return (
    <section>
      <h3>Profile changes</h3>
      {!rows
        ? "Could not load history"
        : rows.length
          ? rows.map((x, i) => (
              <p key={i}>
                {new Date(x.stamp * 1000).toLocaleString()} · User {x.actor} ·{" "}
                {x.fields.join(", ")}
              </p>
            ))
          : "No field changes recorded"}
    </section>
  );
}
export function csv(name, lines) {
  const a = document.createElement("a");
  const quote = (v) =>
    '"' +
    String(v ?? "")
      .replace(/^([\s]*[=+@-])/, "'$1")
      .replaceAll('"', '""') +
    '"';
  a.href = URL.createObjectURL(
    new Blob(
      ["\ufeff" + lines.map((row) => row.map(quote).join(",")).join("\r\n")],
      { type: "text/csv" },
    ),
  );
  a.download = name + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}
export function Alerts({ data, compact = false }) {
  const { clock, today, students, lessons, requests, notices } = data;
  const mins = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3));
  const alerts = [];
  const pending = requests.filter((r) => r.state === "Pending").length;
  if (pending) alerts.push(pending + " pending reopening requests");
  for (const l of lessons.filter((l) => !l.published)) {
    const label = l.day + " · " + l.subject + " · " + l.sections.join(", ");
    const deadline = l.info.deadline || l.end;
    if (l.day === today) {
      const diff = mins(l.start) - mins(clock);
      if (diff > 0 && diff <= 60)
        alerts.push(label + " starts in " + diff + " min");
      if (
        l.opened &&
        mins(deadline) >= mins(clock) &&
        mins(deadline) - mins(clock) <= 10
      )
        alerts.push(label + " · submit before " + deadline);
    }
    if (!l.opened && l.day + deadline <= today + clock)
      alerts.push("Submission overdue · " + label);
  }
  const missing = students.filter(
    (s) => !s.registered && s.info.status !== "Inactive",
  ).length;
  if (missing)
    alerts.push(
      missing + " students without face profiles · use manual review",
    );
  const low = summarize(lessons).low.length;
  if (low) alerts.push(low + " students below the attendance target");
  const all = [
    ...alerts,
    ...notices.map(
      (x) => new Date(x.stamp * 1000).toLocaleString() + " · " + x.message,
    ),
  ];
  return (
    <section>
      <h3>Notifications · {all.length}</h3>
      {!all.length && "Up to date"}
      {all.slice(0, compact ? 3 : undefined).map((x, i) => (
        <p key={i}>{x}</p>
      ))}
      {!compact && data.campus.calendar && (
        <p>Calendar · {data.campus.calendar}</p>
      )}
    </section>
  );
}
