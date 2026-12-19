"use client";
import { useState } from "react";
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}
export async function api(path: string, body?: unknown, method?: string) {
  const r = await fetch(
    "/api/" + path,
    body === undefined
      ? { cache: "no-store", method }
      : {
          method: "POST",
          headers:
            body instanceof FormData
              ? undefined
              : { "Content-Type": "application/json" },
          body: body instanceof FormData ? body : JSON.stringify(body),
        },
  );
  if (!r.ok) {
    const detail = (await r.json().catch(() => null))?.detail;
    if (typeof detail === "string" && r.status !== 401)
      throw new ApiError(detail, r.status);
    throw new ApiError(
      r.status === 401
        ? "Sign in again or check your link."
        : r.status === 422
          ? "Check all fields, unique questions, scoring levels and follow-ups."
          : "Request failed. Check your link or refresh to see the latest state.",
      r.status,
    );
  }
  const data = await r.json();
  // A slow draft has already sent its 200 status, so a failure is in the body.
  if (path === "draft/batch" && data?.error)
    throw new ApiError(data.error, data.status);
  return data;
}

// Merge quote ranges so that every cited passage is marked once.
function highlight(text: string, quotes: any[]) {
  const chars = Array.from(text);
  const marked = new Array(chars.length).fill(false);
  quotes.forEach((e) => marked.fill(true, e.start, e.end));
  const runs: { on: boolean; text: string }[] = [];
  chars.forEach((c, i) => {
    const run = runs[runs.length - 1];
    if (run && run.on === marked[i]) run.text += c;
    else runs.push({ on: marked[i], text: c });
  });
  return runs.map((r, i) =>
    r.on ? <mark key={i}>{r.text}</mark> : <span key={i}>{r.text}</span>,
  );
}

function Overview({ data, open }: { data: any; open: (i: number) => void }) {
  const { summary: v, quality, integrity } = data;
  const groups = [
    ["Strengths", v.strengths],
    ["Partial", v.partial],
    ["Concerns", v.concerns],
    ["Not assessed", v.unassessed],
  ] as const;
  const ms = (x: any) => (x.median == null ? "—" : x.median + " ms");
  return (
    <article>
      <small>Summary</small>
      <h2>
        {v.assessed} of {v.total} questions assessed · {v.confidence} confidence
      </h2>
      <div className="grid">
        {groups
          .filter(([, items]) => items.length)
          .map(([name, items]) => (
            <section key={name}>
              <strong>{name}</strong>
              <ul>
                {items.map((x: any) => (
                  <li key={x.question}>
                    <a href="#assessment" onClick={() => open(x.question)}>
                      {x.criterion}
                    </a>{" "}
                    · {x.reason}
                  </li>
                ))}
              </ul>
            </section>
          ))}
      </div>
      {v.cautions.length > 0 && (
        <aside>
          <strong>Check before deciding</strong>
          <ul>
            {v.cautions.map((c: string) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </aside>
      )}
      <p>
        Confidence describes how complete the evidence is. It is not a hiring
        recommendation.
      </p>
      <details>
        <summary>Candidate activity</summary>
        <p>
          Left the page {integrity.away}{" "}
          {integrity.away === 1 ? "time" : "times"} ({integrity.away_seconds}s
          total) · reloaded {integrity.reloads ?? 0}{" "}
          {integrity.reloads === 1 ? "time" : "times"} · captions{" "}
          {integrity.captions ? "shown" : "not shown"} · {integrity.pastes}{" "}
          pastes · median delay before answering{" "}
          {integrity.delay.median == null ? "—" : integrity.delay.median + "s"}
        </p>
        <ul>
          {integrity.events
            ?.filter((x: any) => ["hidden", "reload"].includes(x.kind))
            .map((x: any, i: number) => (
              <li key={i}>
                Question {x.question + 1} ·{" "}
                {x.kind === "reload"
                  ? "reloaded the page"
                  : "away for " + Math.round(x.ms / 1000) + "s"}
              </li>
            ))}
        </ul>
        <p>
          These have ordinary explanations, such as a notification or an
          accessibility need. Use them as a prompt for a follow-up question, not
          as proof.
        </p>
      </details>
      <details>
        <summary>Conversation quality</summary>
        <p>
          Audible reply {ms(quality.reply)} · transcription {ms(quality.stt)} ·
          analysis {ms(quality.analysis)} · speech start {ms(quality.tts)} ·
          interruption {ms(quality.interrupt)} (medians)
        </p>
        <p>
          {quality.followups} follow-ups · {quality.repeats} repeats ·{" "}
          {quality.checkins} check-ins · {quality.errors} analysis errors
        </p>
      </details>
    </article>
  );
}

export function Report({ data }: { data: any }) {
  const { rubric, turns, report } = data;
  const missing = report.items.findIndex((x: any) => x.level === null);
  const disputed = turns.filter((t: any) => t.quality === "disputed").length;
  const [focus, set] = useState(missing < 0 ? 0 : missing);
  const q = rubric.questions[focus],
    item = report.items[focus];
  return (
    <>
      {data.summary && <Overview data={data} open={set} />}
      <p className="tag" id="assessment">
        {report.items.filter((x: any) => x.level !== null).length} of{" "}
        {report.items.length} assessed · {disputed} disputed
      </p>
      <div className="row">
        {rubric.questions.map((v: any, i: number) => (
          <button
            className={focus === i ? "" : "soft"}
            key={v.id}
            onClick={() => set(i)}
          >
            {v.criterion} · {report.items[i].level ?? "Review"}
          </button>
        ))}
      </div>
      <div className="grid">
        <article>
          <small>Transcript · {focus + 1}</small>
          {turns
            .filter((x: any) => x.question === focus)
            .map((t: any) => {
              const p = q.probes.find((x: any) => x.gap === t.gap);
              const cited = item.quotes.filter((e: any) => e.turn === t.id);
              return (
                <section key={t.id} id={"turn" + t.id}>
                  <small>
                    {t.speaker}{" "}
                    {t.seconds != null ? " · " + t.seconds + "s" : ""}{" "}
                    {t.quality !== "clear" ? t.quality : ""}
                    {t.delay ? " · began after " + t.delay + "s" : ""}
                  </small>
                  <p>{cited.length ? highlight(t.text, cited) : t.text}</p>
                  {p && (
                    <aside>
                      <strong>Why ask again?</strong> {t.reason || p.when} ·{" "}
                      {p.gap} · {t.left}s left · probe available
                    </aside>
                  )}
                  {t.model_error && (
                    <aside>
                      Analysis unavailable. Optional follow-up skipped.
                    </aside>
                  )}
                </section>
              );
            })}
        </article>
        <article>
          <small>Draft assessment</small>
          <h2>
            {item.level === null
              ? "Human review needed"
              : "Level " + item.level}
          </h2>
          <p>{item.reason}</p>
          {item.level !== null && item.left_out?.length > 0 && (
            <aside>
              This rating leaves out a disputed or cut-off answer. Read the
              transcript before relying on it.
            </aside>
          )}
          {item.quotes.map((e: any, i: number) => (
            <a className="quote" key={i} href={"#turn" + e.turn}>
              “{e.text}” ↗
            </a>
          ))}
          <hr />
          <small>Approved anchors</small>
          {[2, 1, 0].map((n) => (
            <p key={n}>
              <strong>{n}</strong> · {q.anchors[n]}
            </p>
          ))}
          <small>
            {report.model || "No model"} · {report.version} · revision{" "}
            {report.revision}
          </small>
        </article>
      </div>
    </>
  );
}
