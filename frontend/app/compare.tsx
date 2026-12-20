"use client";
import { useEffect, useState } from "react";
import { api } from "./shared";

const levels: Record<string, string> = {
  "2": "Strong",
  "1": "Partial",
  "0": "Concern",
};

export function Compare({
  role,
  onBack,
  onOpen,
}: {
  role: string;
  onBack: () => void;
  onOpen: (id: string, ref: string) => void;
}) {
  const [data, set] = useState<any>(),
    [error, fail] = useState("");
  useEffect(() => {
    api("compare/" + role)
      .then(set)
      .catch((e) => fail(String(e)));
  }, [role]);
  return (
    <>
      <button className="soft" onClick={onBack}>
        ← Candidates
      </button>
      <h1>Compare candidates</h1>
      {error && <aside role="alert">{error}</aside>}
      {!data ? (
        !error && <p role="status">Loading…</p>
      ) : !data.candidates.length ? (
        <article>No finished interviews for this role yet.</article>
      ) : (
        <article>
          <small>{data.role} · same approved questions</small>
          <div
            className="compare"
            tabIndex={0}
            role="region"
            aria-label="Candidate comparison, scroll horizontally"
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">Skill</th>
                  {data.candidates.map((c: any) => (
                    <th scope="col" key={c.id}>
                      {c.ref}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.criteria.map((q: any, i: number) => (
                  <tr key={i}>
                    <th scope="row" title={q.ask}>
                      {q.criterion}
                    </th>
                    {data.candidates.map((c: any) => {
                      const item = c.items[i];
                      return (
                        <td key={c.id}>
                          <span className={"level level-" + item.level}>
                            {item.level === null
                              ? "Not assessed"
                              : levels[item.level] + " · " + item.level}
                          </span>
                          <details>
                            <summary>Evidence</summary>
                            <p>{item.reason}</p>
                            {item.quotes.map((t: string, j: number) => (
                              <p className="quote" key={j}>
                                “{t}”
                              </p>
                            ))}
                          </details>
                        </td>
                      );
                    })}
                  </tr>
                ))}
                <tr>
                  <th scope="row">Evidence completeness</th>
                  {data.candidates.map((c: any) => (
                    <td key={c.id}>
                      {c.confidence}
                      {c.cautions.map((x: string) => (
                        <p key={x}>{x}</p>
                      ))}
                    </td>
                  ))}
                </tr>
                <tr>
                  <th scope="row">Your decision</th>
                  {data.candidates.map((c: any) => (
                    <td key={c.id}>
                      {c.decision || "Not decided"}
                      <p>
                        <button
                          className="soft"
                          onClick={() => onOpen(c.id, c.ref)}
                        >
                          Open report
                        </button>
                      </p>
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
          <p>
            Candidates appear in the order they were invited. There is no total
            score or ranking. “Not assessed” means missing evidence, not a weak
            answer.
          </p>
        </article>
      )}
    </>
  );
}

export function Confirm({
  label,
  title,
  detail,
  action,
}: {
  label: string;
  title: string;
  detail: string;
  action: () => Promise<void>;
}) {
  const [asking, ask] = useState(false),
    [busy, setBusy] = useState(false),
    [error, fail] = useState("");
  if (!asking)
    return (
      <button type="button" className="danger" onClick={() => ask(true)}>
        {label}
      </button>
    );
  return (
    <aside role="alertdialog" aria-label="Confirm deletion">
      <strong>{title}</strong>
      <p>{detail}</p>
      {error && <p role="alert">{error}</p>}
      <div className="row">
        <button
          type="button"
          className="danger"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            fail("");
            try {
              await action();
            } catch (e) {
              fail(String(e));
            }
            setBusy(false);
          }}
        >
          Delete permanently
        </button>
        <button
          type="button"
          className="soft"
          disabled={busy}
          onClick={() => ask(false)}
        >
          Keep
        </button>
      </div>
    </aside>
  );
}

export function Erase({
  id,
  candidate,
  onDone,
}: {
  id: string;
  candidate: string;
  onDone: () => Promise<void>;
}) {
  return (
    <Confirm
      label="Delete candidate data"
      title={"Delete everything for " + candidate + "?"}
      detail="This permanently removes the transcript, ratings, activity notes and hiring decisions, and cancels the invitation link. It cannot be undone. An interview in progress will end. Speech and language providers keep their own records under their own policies."
      action={async () => {
        await api("report/" + id, undefined, "DELETE");
        await onDone();
      }}
    />
  );
}
