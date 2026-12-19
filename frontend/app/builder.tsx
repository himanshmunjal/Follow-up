"use client";
import { useState } from "react";
import { api } from "./shared";

type Probe = { gap: string; when: string; ask: string };
type Question = {
  id: string;
  criterion: string;
  ask: string;
  anchors: Record<string, string>;
  probes: Probe[];
};
type Draft = {
  role: string;
  duration_minutes?: number;
  duration_seconds?: number;
  questions: Question[];
};
type Props = {
  initial?: Draft;
  reference?: string;
  onCancel: () => void;
  onApproved: (id: string, url: string) => void;
  onSaved: (id: string) => void;
};

function blank(): Question {
  const id = crypto.randomUUID().replace(/-/g, "");
  return {
    id,
    criterion: "",
    ask: "",
    anchors: {
      "2": "Explains a sound approach, a trade-off and how to verify the result.",
      "1": "Gives a plausible approach but leaves the reasoning or verification unclear.",
      "0": "Explicitly proposes a solution that contradicts a key requirement.",
    },
    probes: [
      {
        gap: "tradeoff_" + id,
        when: "Proposes an approach without considering a trade-off.",
        ask: "What trade-off would you consider before choosing that approach?",
      },
      {
        gap: "verify_" + id,
        when: "Describes a solution without explaining how to check it.",
        ask: "How would you verify that it worked?",
      },
    ],
  };
}

export function Builder({
  initial,
  reference,
  onCancel,
  onApproved,
  onSaved,
}: Props) {
  const [role, setRole] = useState(initial?.role ?? "");
  const [minutes, setMinutes] = useState(
    String(
      initial?.duration_minutes ??
        (initial?.duration_seconds ? initial.duration_seconds / 60 : 15),
    ),
  );
  const duration = Number(minutes);
  const validDuration =
    Number.isInteger(duration) && duration >= 3 && duration <= 120;
  const low = Math.ceil(duration / 3),
    high = Math.ceil(duration / 2);
  const maxCount = Math.min(60, duration);
  const [partial, savePartial] = useState<{
    items: Question[];
    total: number;
  } | null>(null);
  const [resume, setResume] = useState("");
  const [job, setJob] = useState("");
  const [ref, setRef] = useState(reference ?? "");
  const [questions, setQuestions] = useState<Question[]>(() =>
    structuredClone(initial?.questions ?? []),
  );
  const [step, setStep] = useState(initial ? 1 : 0);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  async function run(label: string, fn: () => Promise<void>) {
    setBusy(label);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Please retry.");
    } finally {
      setBusy("");
    }
  }
  async function generate() {
    let items = partial?.items ?? [];
    let total = partial?.total;
    do {
      setBusy(
        total
          ? "Drafting questions · " + items.length + " of " + total + " ready…"
          : "Planning the interview with Gnani…",
      );
      const result: Draft & { total: number } = await api("draft/batch", {
        role,
        resume,
        job_description: job,
        duration_minutes: duration,
        total,
        previous: items.map((q) => q.ask),
      });
      items = [...items, ...result.questions];
      total = result.total;
      savePartial({ items, total });
    } while (items.length < total);
    setQuestions(items);
    savePartial(null);
    go(1);
  }
  function upload(label: string, change: (text: string) => void) {
    return (
      <input
        type="file"
        accept=".txt,.docx,.pdf"
        aria-label={label}
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (!f) return;
          savePartial(null);
          change("");
          if (f.size > 2 * 1024 * 1024)
            return setError("Use a file under 2 MB.");
          run("Reading file…", async () => {
            const body = new FormData();
            body.append("file", f);
            change((await api("resume", body)).text);
          });
        }}
      />
    );
  }
  function go(n: number) {
    setStep(n);
    setError("");
    window.scrollTo(0, 0);
  }
  function update(i: number, q: Question) {
    setQuestions(questions.map((v, k) => (k === i ? q : v)));
  }
  function move(i: number, to: number) {
    const arr = [...questions];
    arr.splice(to, 0, ...arr.splice(i, 1));
    setQuestions(arr);
  }
  function field(label: string, value: string, change: (v: string) => void) {
    return step === 2 ? (
      <div>
        <small>{label}</small>
        <p>{value}</p>
      </div>
    ) : (
      <label>
        {label}
        <textarea
          required
          maxLength={2000}
          value={value}
          onChange={(e) => change(e.target.value)}
        />
      </label>
    );
  }
  function validate() {
    if (!validDuration || questions.length > maxCount)
      return "Use a longer duration or remove questions before review.";
    if (
      questions.some(
        (q) =>
          new Set(q.probes.map((p) => p.ask.trim().toLowerCase())).size !==
          q.probes.length,
      )
    )
      return "Use distinct follow-ups for each question.";
    if (!questions.length) return "Add a question before review.";
    if (
      new Set(questions.map((q) => q.ask.trim().toLowerCase())).size !==
      questions.length
    )
      return "Each question must be distinct.";
    for (const [index, q] of questions.entries()) {
      if (
        [
          q.ask,
          q.criterion,
          ...Object.values(q.anchors),
          ...q.probes.flatMap((p) => [p.ask, p.when]),
        ].some((v) => !v.trim())
      )
        return (
          "Complete question " +
          (index + 1) +
          ", including its scoring and follow-ups."
        );
    }
    return "";
  }
  return (
    <form
      className="builder"
      onSubmit={(e) => {
        e.preventDefault();
        if (busy) return;
        if (!step) {
          if (!validDuration) return setError("Choose 3–120 whole minutes.");
          if (
            resume.trim().length < 30 ||
            resume.length > 18000 ||
            role.trim().length < 2
          )
            return setError(
              "Enter a role and 30–18,000 characters of relevant experience.",
            );
          if (job.length > 18000)
            return setError(
              "Shorten the job description to 18,000 characters.",
            );
          run("Drafting questions with Gnani…", generate);
        } else if (step === 1) {
          const issue = validate();
          if (issue) return setError(issue);
          go(2);
        } else {
          run("Creating invitation…", async () => {
            const result = await api("approve", {
              role,
              duration_minutes: duration,
              ref: ref.trim() || "Candidate-" + crypto.randomUUID().slice(0, 8),
              questions,
            });
            onApproved(result.id, result.url);
          });
        }
      }}
    >
      <div className="row">
        <small>
          Step {step + 1} of 3 ·{" "}
          {validDuration ? duration + " minutes" : "Choose duration"}
        </small>
        <button
          type="button"
          className="soft"
          disabled={!!busy}
          onClick={onCancel}
        >
          Cancel
        </button>
      </div>
      <h1>{["New interview", "Edit questions", "Review & approve"][step]}</h1>
      <fieldset disabled={!!busy}>
        {!step ? (
          <article>
            <label>
              Role
              <input
                autoFocus
                required
                minLength={2}
                maxLength={150}
                value={role}
                onChange={(e) => {
                  setRole(e.target.value);
                  savePartial(null);
                }}
                placeholder="e.g. Product Designer"
              />
            </label>
            <label>
              Interview duration (minutes)
              <input
                type="number"
                min="3"
                max="120"
                step="1"
                required
                value={minutes}
                onChange={(e) => {
                  setMinutes(e.target.value);
                  savePartial(null);
                }}
              />
            </label>
            <div className="row">
              {[6, 10, 15, 20, 30, 45, 60].map((n) => (
                <button
                  type="button"
                  key={n}
                  className={duration === n ? "" : "soft"}
                  onClick={() => {
                    setMinutes(String(n));
                    savePartial(null);
                  }}
                >
                  {n} min
                </button>
              ))}
            </div>
            <p>
              {validDuration
                ? "Gnani will plan " +
                  (low === high ? low : low + "–" + high) +
                  " core questions with 2–3 optional follow-ups each."
                : "Choose a whole number from 3 to 120."}
            </p>
            <label>
              Job description (recommended)
              {upload("Upload job description", setJob)}
              <textarea
                rows={7}
                value={job}
                onChange={(e) => {
                  setJob(e.target.value);
                  savePartial(null);
                }}
                placeholder="Paste the responsibilities and required skills. Questions will test these first."
              />
            </label>
            <small>{job.length.toLocaleString()} / 18,000 characters</small>
            <label>
              Candidate resume
              {upload("Upload resume", setResume)}
            </label>
            <p>
              PDF (first 15 pages), DOCX or TXT · 2 MB maximum. You can also
              paste experience below.
            </p>
            <label>
              Experience to send to Gnani
              <textarea
                rows={9}
                value={resume}
                onChange={(e) => {
                  setResume(e.target.value);
                  savePartial(null);
                }}
                placeholder="Paste the candidate’s projects, skills and responsibilities here."
              />
            </label>
            <small>{resume.length.toLocaleString()} / 18,000 characters</small>
            <p>
              Remove names, contact details and sensitive information. Generate
              sends both texts, the role and duration to Gnani in batches of up
              to five questions. The app stores only the approved interview and
              candidate reference.
            </p>
          </article>
        ) : (
          <>
            <article>
              <div className="row">
                <strong>{role}</strong>
                <span className="tag">
                  {questions.length} core questions ·{" "}
                  {questions.reduce((sum, q) => sum + q.probes.length, 0)}{" "}
                  follow-ups
                </span>
              </div>
              {step === 1 ? (
                <p>
                  Check the questions against the job description and resume.
                  Edit the wording, scoring and follow-ups. The interviewer asks
                  a follow-up only for a relevant gap when time permits. You can
                  approve up to {maxCount} core questions for {duration}{" "}
                  minutes.
                </p>
              ) : (
                <>
                  <p>
                    Approval locks these questions and creates a private
                    invitation for one candidate. To compare several candidates
                    on the same questions, save a role template instead and
                    remove anything specific to one resume.
                  </p>
                  <label>
                    Candidate reference (optional)
                    <input
                      maxLength={120}
                      placeholder="Leave blank to generate a reference"
                      value={ref}
                      onChange={(e) => setRef(e.target.value)}
                    />
                  </label>
                </>
              )}
              {job && (
                <details>
                  <summary>Compare with job description</summary>
                  <p className="resume">{job}</p>
                </details>
              )}
              {resume && (
                <details>
                  <summary>Compare with resume</summary>
                  <p className="resume">{resume}</p>
                </details>
              )}
            </article>
            {questions.map((q, i) => (
              <article key={q.id}>
                <div className="row">
                  <strong>Question {i + 1}</strong>
                  {step === 1 && (
                    <>
                      <button
                        type="button"
                        className="soft"
                        disabled={!i}
                        onClick={() => move(i, i - 1)}
                      >
                        Move up
                      </button>
                      <button
                        type="button"
                        className="soft"
                        disabled={i === questions.length - 1}
                        onClick={() => move(i, i + 1)}
                      >
                        Move down
                      </button>
                      <button
                        type="button"
                        className="danger"
                        onClick={() =>
                          setQuestions(questions.filter((_, j) => j !== i))
                        }
                      >
                        Delete
                      </button>
                    </>
                  )}
                </div>
                {step === 1 ? (
                  <label>
                    Skill
                    <input
                      required
                      value={q.criterion}
                      onChange={(e) =>
                        update(i, { ...q, criterion: e.target.value })
                      }
                    />
                  </label>
                ) : (
                  <small>{q.criterion}</small>
                )}
                {field("Core question", q.ask, (ask) =>
                  update(i, { ...q, ask }),
                )}
                <details key={step} open={step === 2}>
                  <summary>
                    Scoring criteria and {q.probes.length} follow-ups
                  </summary>
                  {[2, 1, 0].map((n) => (
                    <div key={n}>
                      {field("Level " + n, q.anchors[n], (v) =>
                        update(i, { ...q, anchors: { ...q.anchors, [n]: v } }),
                      )}
                    </div>
                  ))}
                  <div className="grid">
                    {q.probes.map((p, j) => (
                      <section key={p.gap}>
                        <strong>Follow-up {j + 1}</strong>
                        {step === 1 && q.probes.length === 3 && (
                          <button
                            type="button"
                            className="soft"
                            onClick={() =>
                              update(i, {
                                ...q,
                                probes: q.probes.filter((_, n) => n !== j),
                              })
                            }
                          >
                            Remove
                          </button>
                        )}
                        {(["when", "ask"] as const).map((k) => (
                          <div key={k}>
                            {field(
                              k === "when" ? "When to probe" : "Follow-up",
                              p[k],
                              (v) =>
                                update(i, {
                                  ...q,
                                  probes: q.probes.map((x, n) =>
                                    j === n ? { ...x, [k]: v } : x,
                                  ),
                                }),
                            )}
                          </div>
                        ))}
                      </section>
                    ))}
                  </div>
                  {step === 1 && q.probes.length === 2 && (
                    <button
                      type="button"
                      className="soft"
                      onClick={() =>
                        update(i, {
                          ...q,
                          probes: [
                            ...q.probes,
                            {
                              gap:
                                "probe_" +
                                crypto.randomUUID().replace(/-/g, ""),
                              when: "",
                              ask: "",
                            },
                          ],
                        })
                      }
                    >
                      + Add third follow-up
                    </button>
                  )}
                </details>
              </article>
            ))}
          </>
        )}
        {error && <aside role="alert">{error}</aside>}
        {!step && partial && !busy && (
          <aside>
            {partial.items.length} of {partial.total} questions ready. Retry to
            continue from this batch.{" "}
            <button
              type="button"
              className="soft"
              onClick={() => {
                setQuestions(partial.items);
                savePartial(null);
                go(1);
              }}
            >
              Edit completed questions
            </button>
          </aside>
        )}
        {busy && <p role="status">{busy}</p>}
        <div className={step ? "row builder-actions" : "row"}>
          <button
            type="submit"
            disabled={!!busy || (step === 1 && !questions.length)}
          >
            {
              [
                partial
                  ? "Resume generation"
                  : questions.length
                    ? "Regenerate questions"
                    : "Generate questions",
                "Review interview",
                "Approve & create link",
              ][step]
            }
          </button>
          {step === 0 && (
            <button
              type="button"
              className="soft"
              disabled={role.trim().length < 2 || !validDuration}
              onClick={() => {
                if (!questions.length) setQuestions([blank()]);
                savePartial(null);
                go(1);
              }}
            >
              {questions.length ? "Keep existing questions" : "Write manually"}
            </button>
          )}
          {step === 1 && (
            <button
              type="button"
              className="soft"
              disabled={questions.length >= maxCount}
              onClick={() => {
                setQuestions([...questions, blank()]);
                requestAnimationFrame(() =>
                  window.scrollTo(0, document.body.scrollHeight),
                );
              }}
            >
              + Add question
            </button>
          )}
          {step === 2 && (
            <button
              type="button"
              className="soft"
              title="Invite many candidates to the same questions so their results are comparable."
              onClick={() =>
                run("Saving role template…", async () => {
                  onSaved(
                    await api("roles", {
                      role,
                      duration_minutes: duration,
                      questions,
                    }),
                  );
                })
              }
            >
              Save as role template
            </button>
          )}
          {step > 0 && (
            <button type="button" className="soft" onClick={() => go(step - 1)}>
              {step === 2
                ? "Back to editing"
                : "Change role, duration or resume"}
            </button>
          )}
        </div>
      </fieldset>
    </form>
  );
}
