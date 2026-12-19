"use client";
import { useState } from "react";
import { api } from "./shared";

type Row = { name: string; email: string; link: string; status: string };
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

export function Bulk({
  role,
  days,
  onDone,
}: {
  role: string;
  days: number;
  onDone: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [result, setResult] = useState<Result>();
  async function create(form: FormData) {
    setBusy(true);
    setError("");
    try {
      form.set("role", role);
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
            page. Each must be opened within {days} {days === 1 ? "day" : "days"}
            .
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
                </tr>
              </thead>
              <tbody>
                {result.rows.map((r) => (
                  <tr key={r.email}>
                    <td>{r.name}</td>
                    <td>{r.email}</td>
                    <td>{r.link || r.status}</td>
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
