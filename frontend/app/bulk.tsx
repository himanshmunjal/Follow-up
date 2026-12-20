"use client";
import { useState } from "react";
import { api } from "./shared";

type Row = {
  name: string;
  email: string;
  link: string;
  status: string;
  date?: string;
  time?: string;
};
type Result = { rows: Row[]; created: number; file: string };

function download(file: string) {
  const bytes = Uint8Array.from(atob(file), (c) => c.charCodeAt(0));
  const url = URL.createObjectURL(
    new Blob([bytes], {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = "interview-links.xlsx";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

// How many interviews fit in one day, or 0 if the hours are not usable.
function perDay(opens: string, closes: string, minutes: number, gap: number) {
  const at = (v: string) => Number(v.slice(0, 2)) * 60 + Number(v.slice(3, 5));
  const free = at(closes) - at(opens);
  return free >= minutes ? Math.floor((free + gap) / (minutes + gap)) : 0;
}

export function Bulk({
  role,
  minutes,
  days,
  onDone,
}: {
  role: string;
  minutes: number;
  days: number;
  onDone: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [result, setResult] = useState<Result>();
  const [count, setCount] = useState(""),
    [timed, setTimed] = useState(false),
    [opens, setOpens] = useState("09:00"),
    [closes, setCloses] = useState("17:00"),
    [gap, setGap] = useState("0");
  const daily = perDay(opens, closes, minutes, Number(gap) || 0);
  async function create(form: FormData) {
    setBusy(true);
    setError("");
    try {
      form.set("role", role);
      const first = form.get("first");
      if (first)
        form.set(
          "zone",
          String(-new Date(first + "T" + opens).getTimezoneOffset()),
        );
      const made: Result = await api("invite/bulk", form);
      setResult(made);
      download(made.file);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return;
    } finally {
      setBusy(false);
    }
    // The workspace also refreshes on a timer, so a failure here is harmless.
    await onDone().catch(() => {});
  }
  return (
    <article>
      <h2>Invite many students</h2>
      <p>
        Upload an Excel or CSV file with a Name column and an Email column. You
        get the same list back with a private link for each student. No emails
        are sent.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          create(new FormData(e.currentTarget));
        }}
      >
        <label>
          How many interview links do you need?
          <input
            name="count"
            type="number"
            min={1}
            max={500}
            step={1}
            required
            placeholder="100"
            value={count}
            onChange={(e) => setCount(e.target.value)}
          />
        </label>
        <label>
          Student list
          <input name="file" type="file" accept=".xlsx,.csv" required />
        </label>
        <p>
          <input
            id="replace"
            name="replace"
            type="checkbox"
            value="true"
            style={{ width: "auto" }}
          />{" "}
          <label htmlFor="replace" style={{ display: "inline" }}>
            Replace unopened links for students already invited. Their earlier
            links stop working.
          </label>
        </p>
        <p>
          <input
            id="timed"
            type="checkbox"
            checked={timed}
            onChange={(e) => setTimed(e.target.checked)}
            style={{ width: "auto" }}
          />{" "}
          <label htmlFor="timed" style={{ display: "inline" }}>
            Give each student a {minutes}-minute time slot in the Excel file
          </label>
        </p>
        {timed && (
          <>
            <label>
              First interview date
              <input name="first" type="date" required />
            </label>
            <label>
              Start each day at
              <input
                name="opens"
                type="time"
                required
                value={opens}
                onChange={(e) => setOpens(e.target.value)}
              />
            </label>
            <label>
              Finish each day by
              <input
                name="closes"
                type="time"
                required
                value={closes}
                onChange={(e) => setCloses(e.target.value)}
              />
            </label>
            <label>
              Break between interviews (minutes)
              <input
                name="gap"
                type="number"
                min={0}
                max={120}
                step={1}
                required
                value={gap}
                onChange={(e) => setGap(e.target.value)}
              />
            </label>
            <p>
              {daily
                ? `${daily} ${daily === 1 ? "interview fits" : "interviews fit"} in a day` +
                  (Number(count) > 0
                    ? `, so ${count} ${Number(count) === 1 ? "student needs" : "students need"} ${Math.ceil(Number(count) / daily)} day(s).`
                    : ".")
                : "The daily hours are too short for one interview."}{" "}
              A break of about 5 minutes leaves room for late starts. Times are a
              guide for students: the link itself also opens at other times.
            </p>
          </>
        )}
        <button disabled={busy}>
          {busy ? "Creating links…" : "Create links"}
        </button>
      </form>
      {error && <aside role="alert">{error}</aside>}
      {result && (
        <>
          <aside role="status">
            {result.created} of {result.rows.length} links created. Save the
            Excel file now: links cannot be shown again after you leave this
            page.{" "}
            {result.rows.some((r) => r.time)
              ? "Each link works until a day after its time slot, or for " +
                days +
                (days === 1 ? " day" : " days") +
                " if that is longer."
              : "Each must be opened within " +
                days +
                (days === 1 ? " day." : " days.")}
            <p>
              <button onClick={() => download(result.file)}>
                Download Excel file
              </button>
            </p>
          </aside>
          <div className="compare">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Interview link</th>
                  {result.rows.some((r) => r.time) && <th>Time slot</th>}
                </tr>
              </thead>
              <tbody>
                {result.rows.map((r) => (
                  <tr key={r.email}>
                    <td>{r.name}</td>
                    <td>{r.email}</td>
                    <td>{r.link || r.status}</td>
                    {result.rows.some((x) => x.time) && (
                      <td>{r.time ? r.date + ", " + r.time : "–"}</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </article>
  );
}
