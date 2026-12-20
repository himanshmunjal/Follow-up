"use client";
import { useState, useEffect, useRef } from "react";
import { backTo, navigate, recruiterRoute, usePath } from "./routing";
import { Builder } from "./builder";
import { Bulk } from "./bulk";
import { Compare, Confirm, Erase } from "./compare";
import { api, ApiError, Report } from "./shared";
function Identity({ state }: { state: any }) {
  const who = state.identity;
  return (
    <article>
      <small>Who took this interview</small>
      {who?.name && (
        <p>
          <strong>{who.name}</strong> · {who.email}
          {state.name &&
            state.name.trim().toLowerCase() !== who.name.trim().toLowerCase() &&
            " · invited as " + state.name}
        </p>
      )}
      <p>
        {who?.check === "code"
          ? "Confirmed with a code sent to the invited email address."
          : who?.check === "email"
            ? "Entered the invited email address. No code was sent, so someone who knew the address could also have entered it."
            : "Identity was not checked, because no email was registered for this link."}
      </p>
    </article>
  );
}

export default function Home() {
  const path = usePath();
  const route = recruiterRoute(path);
  const [ws, W] = useState<any>();
  const [invitation, setInvitation] = useState({ role: "", url: "" }),
    [error, X] = useState(""),
    [report, S] = useState<any>(),
    [metrics, M] = useState<any>();
  const [picked, pick] = useState<string[]>([]);
  const generation = useRef(0);
  const [lastRole, rememberRole] = useState("");
  const previousRole =
    route?.view === "builder" && ws?.roles.some((r: any) => r.id === lastRole)
      ? lastRole
      : undefined;
  const role =
    route?.role ??
    previousRole ??
    ws?.sessions[0]?.role ??
    ws?.roles[0]?.id ??
    "";
  const link = invitation.role === role ? invitation.url : "";
  function L(url: string, id = role) {
    setInvitation({ role: id, url });
  }
  const active = ws?.roles.find((v: any) => v.id === role);
  const list = active ? "/interviews/" + role : "/interviews";
  const session =
    route?.session &&
    ws?.sessions.find((s: any) => s.id === route.session && s.role === role);
  const sid =
    active &&
    session &&
    ["Ready", "Decided", "Needs review"].includes(session.status)
      ? session.id
      : undefined;
  const selected = sid && report?.state?.id === sid ? report : undefined;
  const comparing =
    route?.view === "compare" ||
    (route?.view === "report" &&
      typeof window !== "undefined" &&
      window.history.state?.previous === list + "/compare" &&
      !active?.rubric.personalized);
  function leaveReport(replace = false) {
    if (location.pathname !== path) return;
    const target = list + (comparing ? "/compare" : "");
    if (replace) navigate(target, true);
    else backTo(target);
  }
  async function run(fn: () => Promise<void>) {
    X("");
    try {
      await fn();
    } catch (e) {
      X(String(e));
    }
  }
  async function refresh() {
    const request = ++generation.current;
    const w = await api("workspace");
    if (request !== generation.current) return;
    W(w);
    M(await api("metrics"));
  }
  function signedOut() {
    rememberRole("");
    generation.current++;
    W(null);
    S(undefined);
    L("");
    X("");
  }
  useEffect(() => {
    refresh().catch(signedOut);
    // A full navigation can restore a previous document after signing out.
    function restore(e: PageTransitionEvent) {
      if (e.persisted) location.reload();
    }
    window.addEventListener("pageshow", restore);
    return () => window.removeEventListener("pageshow", restore);
  }, []);
  useEffect(() => {
    if (ws) {
      // A brief outage must not discard a draft or a link that was just created.
      const timer = setInterval(
        () =>
          refresh().catch((e) => {
            if (e instanceof ApiError && e.status === 401) signedOut();
          }),
        5000,
      );
      return () => clearInterval(timer);
    }
  }, [!!ws]);
  useEffect(() => {
    if (ws === undefined) return;
    if (!ws && path === "/") navigate("/login", true);
    if (ws && ["/", "/login", "/interviews"].includes(path))
      navigate(list, true);
  }, [path, !!ws, ws === undefined, list]);
  // A selection belongs to one interview.
  useEffect(() => pick([]), [role]);
  useEffect(() => {
    X("");
    if (route?.view !== "list") L("");
    else if (route.role) rememberRole(route.role);
  }, [path]);
  useEffect(() => {
    let current = true;
    S(undefined);
    if (sid) {
      api("report/" + sid)
        .then((data) => {
          if (current && data.state.id === sid && data.report)
            S({ ...data, ref: session.ref });
          else if (current) X("Report unavailable.");
        })
        .catch((e) => {
          if (current) X(String(e));
        });
    }
    return () => {
      current = false;
    };
  }, [sid]);
  const message = error && <aside role="alert">{error}</aside>;
  if (ws === undefined) return <p>Opening workspace…</p>;
  if (!ws)
    return (
      <div className="hero">
        <div>
          <small>Recruiter workspace</small>
          <h1>Hear the reasoning behind each answer.</h1>
          <p>
            Resume-based questions. Targeted follow-ups. A transcript you can
            check before you decide.
          </p>
          <a href="/example">Explore a sample report ↗</a>
        </div>
        <article>
          <h2>Sign in</h2>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const password = new FormData(e.currentTarget).get("password");
              run(async () => {
                await api("login", { password });
                await refresh();
              });
            }}
          >
            <label>
              Recruiter password
              <input
                type="password"
                autoComplete="current-password"
                name="password"
                required
              />
            </label>
            <button>Open workspace →</button>
            {message}
          </form>
        </article>
      </div>
    );
  if (
    !route ||
    (route.role && !active) ||
    (["bulk", "compare"].includes(route.view) && active?.rubric.personalized) ||
    (route.view === "report" && !session)
  )
    return (
      <article>
        This page is unavailable. <a href="/interviews">Return to interviews</a>
      </article>
    );
  if (route.view === "report" && !selected)
    return (
      <>
        <button className="soft" onClick={() => leaveReport()}>
          ← {comparing ? "Comparison" : "Candidates"}
        </button>
        {message || (
          <p role="status">
            {sid ? "Opening report…" : "Report not available yet."}
          </p>
        )}
      </>
    );
  if (selected)
    return (
      <>
        <button className="soft" onClick={() => leaveReport()}>
          {comparing ? "← Comparison" : "← Candidates"}
        </button>
        <h1>{selected.ref}</h1>
        {message}
        <Identity state={selected.state} />
        <Report key={sid} data={selected} />
        {["Ready", "Needs review"].includes(selected.state.status) && (
          <button
            className="soft"
            onClick={() =>
              run(async () => {
                await api("report/" + selected.state.id + "/evaluate", {});
                leaveReport(true);
                await refresh();
              })
            }
          >
            Re-run evaluation
          </button>
        )}
        {selected.reviews.map((v: any) => (
          <article key={v.at}>
            <strong>{v.outcome}</strong> · {v.reviewer} ·{" "}
            {new Date(v.at * 1000).toLocaleString()}
            <p>{v.note}</p>
          </article>
        ))}
        {selected.state.status !== "Decided" && (
          <article>
            <h2>Human decision</h2>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const body = Object.fromEntries(new FormData(e.currentTarget));
                run(async () => {
                  const path = "report/" + selected.state.id;
                  await api(path, body);
                  S({ ...(await api(path)), ref: selected.ref });
                  await refresh();
                });
              }}
            >
              <select name="outcome" required defaultValue="">
                <option value="" disabled>
                  Choose an outcome
                </option>
                <option>Advance</option>
                <option>Reject</option>
                <option>Needs review</option>
              </select>
              <textarea
                name="note"
                required
                placeholder="Record your reasoning"
              />
              <button>Save decision</button>
            </form>
          </article>
        )}
        <Erase
          key={selected.state.id}
          id={selected.state.id}
          candidate={selected.ref}
          onDone={async () => {
            leaveReport(true);
            await refresh();
          }}
        />
      </>
    );
  function open(id: string) {
    if (ws.sessions.some((s: any) => s.id === id && s.role === role))
      navigate(list + "/reports/" + id);
  }
  if (route.view === "compare")
    return (
      <>
        {message}
        <Compare
          key={role}
          role={role}
          onBack={() => backTo(list)}
          onOpen={open}
        />
      </>
    );
  if (route.view === "bulk")
    return (
      <>
        <button className="soft" onClick={() => backTo(list)}>
          ← Candidates
        </button>
        <Bulk
          key={role}
          role={role}
          minutes={active.rubric.duration_seconds / 60}
          days={ws.invite_days}
          onDone={refresh}
        />
      </>
    );
  if (route.view === "builder") {
    const copy = route.role ? active : undefined;
    const current = ws.sessions.find((s: any) => s.role === role);
    function saved(id: string, url = "") {
      if (location.pathname !== path) return;
      L(url, id);
      run(async () => {
        // It is already saved, so show it even if this refresh fails.
        await refresh().catch(() => {});
        if (location.pathname === path)
          navigate("/interviews/" + id + (url ? "" : "/bulk"), true);
      });
    }
    return (
      <Builder
        key={route.role ?? route.audience ?? "new"}
        initial={copy?.rubric}
        reference={copy?.rubric.personalized ? current?.ref : undefined}
        audience={route.audience}
        step={route.step ?? 0}
        base={copy ? list + "/edit" : "/interviews/new"}
        onCancel={() => backTo(list)}
        onSaved={(id) => saved(id)}
        onApproved={saved}
      />
    );
  }
  const current = ws.sessions.find((s: any) => s.role === role);
  const people = ws.sessions.filter((s: any) => s.role === role);
  // Ignore anyone who was deleted elsewhere since being selected.
  const chosen = people.filter((s: any) => picked.includes(s.id));
  const count = (n: number) => n + (n === 1 ? " candidate" : " candidates");
  const live = (list: any[]) => {
    const n = list.filter((s) =>
      ["Joining", "Active", "Closing"].includes(s.status),
    ).length;
    return n
      ? ` ${n} ${n === 1 ? "interview is" : "interviews are"} in progress and will end.`
      : "";
  };
  async function invite(ref: string, email: string) {
    L("");
    const url = await api("invite", { ref, role, email });
    L(url);
    await navigator.clipboard?.writeText(url).catch(() => {});
    await refresh();
  }
  async function reissue(sid: string) {
    L("");
    const url = await api("reissue", { sid });
    L(url);
    await navigator.clipboard?.writeText(url).catch(() => {});
    await refresh();
  }
  return (
    <>
      <div className="row">
        <small>Recruiter workspace</small>
        <button
          className="soft"
          onClick={() =>
            run(async () => {
              await api("logout", {});
              signedOut();
              location.replace("/login");
            })
          }
        >
          Sign out
        </button>
      </div>
      <h1>Interviews</h1>
      {message}
      <div className="row">
        {active && (
          <select
            value={role}
            onChange={(e) => {
              navigate("/interviews/" + e.target.value);
              L("");
            }}
          >
            {ws.roles.map((x: any, i: number) => (
              <option key={x.id} value={x.id}>
                {x.rubric.role} ·{" "}
                {x.rubric.personalized
                  ? ws.sessions.find((s: any) => s.role === x.id)?.ref
                  : "Many candidates"}{" "}
                · {i + 1}
              </option>
            ))}
          </select>
        )}
        <button
          onClick={() => {
            X("");
            navigate("/interviews/new");
          }}
        >
          + New interview
        </button>
        {active && (
          <button
            className="soft"
            onClick={() => {
              X("");
              navigate(list + "/edit/questions");
            }}
          >
            Edit as new interview
          </button>
        )}
        {active && (
          <Confirm
            key={role}
            label={
              active.rubric.personalized ? "Delete interview" : "Delete template"
            }
            title={`Delete ${active.rubric.role} and ${count(people.length)}?`}
            detail={
              "This permanently removes the questions and, for every candidate in it, the transcript, ratings and hiring decisions. Their invitation links stop working. It cannot be undone." +
              live(people)
            }
            action={async () => {
              await api("roles/" + role, undefined, "DELETE");
              await refresh();
              navigate("/interviews", true);
            }}
          />
        )}
      </div>
      {active ? (
        <>
          {!active.rubric.personalized && (
            <button className="soft" onClick={() => navigate(list + "/bulk")}>
              Invite many students
            </button>
          )}
          <article>
            <h2>
              {active.rubric.personalized
                ? "Approved interview"
                : "Invite a candidate"}
            </h2>
            {active.rubric.personalized ? (
              <>
                <p>
                  {current?.ref} · {active.rubric.questions.length} questions ·
                  {active.rubric.duration_seconds / 60} minutes
                </p>
                <details>
                  <summary>Approved questions</summary>
                  <ol>
                    {active.rubric.questions.map((q: any) => (
                      <li key={q.id}>{q.ask}</li>
                    ))}
                  </ol>
                </details>
                <p>
                  These questions belong to one candidate. To invite many
                  students, choose New interview, then Many candidates.
                </p>
              </>
            ) : (
              <form
                className="row"
                onSubmit={(e) => {
                  e.preventDefault();
                  const form = new FormData(e.currentTarget);
                  run(() =>
                    invite(String(form.get("ref")), String(form.get("email"))),
                  );
                }}
              >
                <input name="ref" required placeholder="Candidate reference" />
                <input
                  name="email"
                  type="email"
                  required
                  maxLength={254}
                  pattern="[^\s@]+@[^\s@]+\.[^\s@]+"
                  title="Enter a full email address"
                  placeholder="Candidate email"
                />
                <button>Create and copy link</button>
              </form>
            )}
            {link && (
              <aside>
                Save this link now · open it within {ws.invite_days}{" "}
                {ws.invite_days === 1 ? "day" : "days"}
                <input
                  readOnly
                  onFocus={(e) => e.target.select()}
                  value={link}
                />
                <button
                  onClick={() =>
                    run(async () => {
                      await navigator.clipboard.writeText(link);
                      X("Link copied.");
                    })
                  }
                >
                  Copy link
                </button>
              </aside>
            )}
          </article>
          <div className="row">
            <h2>Candidate activity</h2>
            {!active.rubric.personalized &&
              ws.sessions.filter(
                (s: any) =>
                  s.role === role &&
                  ["Ready", "Decided", "Needs review"].includes(s.status),
              ).length > 1 && (
                <button
                  onClick={() => {
                    X("");
                    navigate(list + "/compare");
                  }}
                >
                  Compare candidates
                </button>
              )}
          </div>
          {people.length > 1 && (
            <div className="row">
              <label>
                <input
                  type="checkbox"
                  style={{ width: "auto" }}
                  checked={chosen.length === people.length}
                  onChange={(e) =>
                    pick(e.target.checked ? people.map((s: any) => s.id) : [])
                  }
                />{" "}
                Select all {people.length}
              </label>
              {chosen.length > 0 && (
                <Confirm
                  label={"Delete selected (" + chosen.length + ")"}
                  title={`Delete everything for ${count(chosen.length)}?`}
                  detail={
                    "This permanently removes their transcripts, ratings, activity notes and hiring decisions, and cancels their invitation links. The questions are kept. It cannot be undone." +
                    live(chosen)
                  }
                  action={async () => {
                    await api("candidates/delete", {
                      role,
                      ids: chosen.map((s: any) => s.id),
                    });
                    pick([]);
                    await refresh();
                  }}
                />
              )}
            </div>
          )}
          {people.map((s: any) => (
              <article className="row" key={s.id}>
                {people.length > 1 && (
                  <input
                    type="checkbox"
                    aria-label={"Select " + s.ref}
                    style={{ width: "auto", flex: "none" }}
                    checked={picked.includes(s.id)}
                    onChange={(e) =>
                      pick(
                        e.target.checked
                          ? [...picked, s.id]
                          : picked.filter((id) => id !== s.id),
                      )
                    }
                  />
                )}
                <strong>{s.ref}</strong>
                <span className="tag">
                  {s.status}
                  {s.status === "Active"
                    ? " · " + Math.ceil(s.left) + "s left"
                    : ""}
                </span>
                {["Invited", "Consented", "Joining", "Active"].includes(
                  s.status,
                ) && (
                  <button
                    className="soft"
                    title="Cancels the old link and signs out the browser that used it. Saved answers are kept."
                    onClick={() => run(() => reissue(s.id))}
                  >
                    New link
                  </button>
                )}
                {["Ready", "Decided", "Needs review"].includes(s.status) && (
                  <button onClick={() => open(s.id)}>Open report →</button>
                )}
                {!["Ready", "Decided", "Needs review"].includes(s.status) && (
                  <Erase id={s.id} candidate={s.ref} onDone={refresh} />
                )}
              </article>
            ))}
        </>
      ) : (
        <article>
          Choose New interview to prepare questions for one candidate or for
          many. Review the AI draft, then approve it to create private
          invitations.
        </article>
      )}
      {metrics && (
        <p>
          Operations · {metrics.backlog} pending · {metrics.errors} analysis
          errors · {metrics.repeats} repeats ·{" "}
          <a href="/architecture">Timing details ↗</a>
        </p>
      )}
    </>
  );
}
