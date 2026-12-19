"use client";

import { useEffect, useState } from "react";
import measured from "../../../fixtures/load-results.json";
import { api } from "../shared";
import "./architecture.css";

const diagrams = {
  system:
    "The browser uses FastAPI for invitations, consent and reports, and connects directly to LiveKit for audio. The API, voice agent and evaluator share PostgreSQL.",
  turn: "A final answer is committed before classification. Python checks the clock and unused follow-ups before it saves and speaks the next question.",
  evidence:
    "Clear candidate turns go to the scoring model. A unique quote links the assessment to its source. Disputed or unsupported evidence goes to human review.",
};
function Diagram({ name }: { name: keyof typeof diagrams }) {
  const src = "/diagrams/" + name + ".png";
  return (
    <figure>
      <div
        className="diagram-scroll"
        tabIndex={0}
        role="region"
        aria-label="Architecture diagram, scroll horizontally on narrow screens"
      >
        <img
          src={src}
          alt={diagrams[name]}
          width={2400}
          height={1620}
          loading={name === "system" ? "eager" : "lazy"}
        />
      </div>
      <figcaption>
        <span>{diagrams[name]}</span>
        <a href={src} target="_blank" rel="noreferrer">
          Full-size PNG ↗
        </a>
      </figcaption>
    </figure>
  );
}

const measurements = {
  analysis: "Turn analysis",
  stt: "Transcription delay",
  tts: "Speech synthesis start",
  reply: "Audible reply estimate",
  interrupt: "Interruption estimate",
  report: "Evaluation job to report",
};
type Metrics = Record<
  keyof typeof measurements,
  { count: number; median: number | null; p95: number | null }
> & { errors: number; repeats: number; backlog: number };
function Timings() {
  const [m, set] = useState<Metrics | null>();
  const load = () => {
    set(undefined);
    api("metrics")
      .then(set)
      .catch(() => set(null));
  };
  useEffect(() => {
    load();
  }, []);
  return (
    <article id="operations">
      <small>04 · Operations</small>
      <h2>Response times</h2>
      <p>
        These aggregates cover retained sessions, including text rehearsals. The
        browser estimates speech transitions from audio levels. Pauses and noise
        can affect those estimates.
      </p>
      {m ? (
        <>
          <table>
            <thead>
              <tr>
                <th>Measure</th>
                <th>Samples</th>
                <th>Median</th>
                <th>p95</th>
              </tr>
            </thead>
            <tbody>
              {(Object.keys(measurements) as (keyof typeof measurements)[]).map(
                (k) => (
                  <tr key={k}>
                    <th scope="row">{measurements[k]}</th>
                    <td>{m[k].count}</td>
                    {(["median", "p95"] as const).map((stat) => (
                      <td key={stat}>
                        {m[k][stat] === null ? "—" : m[k][stat] + " ms"}
                      </td>
                    ))}
                  </tr>
                ),
              )}
            </tbody>
          </table>
          <p>
            {m.backlog} processing · {m.errors} analysis errors · {m.repeats}{" "}
            repeats
          </p>
          <p>
            p95 is the time at or below which 95% of samples fall. A dash means
            no samples.
          </p>
        </>
      ) : (
        <p role="status">
          {m === null
            ? "Could not load aggregate timings."
            : "Loading measurements…"}
        </p>
      )}
      <button className="soft" onClick={load} disabled={m === undefined}>
        Refresh measurements
      </button>
      <h3>Performance targets</h3>
      <p>
        Aim for a median reply under 1.5 seconds, a p95 under 2.5 seconds,
        interruption within 350 ms and reports within 30 seconds. Confirm
        audible timing with real playback and compare sessions of similar
        lengths.
      </p>
      <h3>Load test</h3>
      <p>
        Measured {measured.date} on one laptop ({measured.machine}) that also
        ran the database and the load generator. Each simulated interview used
        the real session code and API on the live schedule. Figures are the
        median of {measured.repeat} runs. Times are p95.
      </p>
      <div
        className="diagram-scroll"
        tabIndex={0}
        role="region"
        aria-label="Load test results"
      >
        <table>
          <thead>
            <tr>
              <th>Interviews</th>
              <th>Operations/s</th>
              <th>Save clock</th>
              <th>Save and route answer</th>
              <th>Browser refresh</th>
              <th>Errors</th>
              <th>Within {measured.target_p95_ms} ms</th>
            </tr>
          </thead>
          <tbody>
            {measured.results.map((r) => (
              <tr key={r.sessions}>
                <th scope="row">{r.sessions}</th>
                <td>{r.operations_per_second}</td>
                <td>{Math.round(r.heartbeat.p95)} ms</td>
                <td>{Math.round(r.answer.p95)} ms</td>
                <td>{Math.round(r.page.p95)} ms</td>
                <td>{r.errors}</td>
                <td>{r.sustained ? "Yes" : "No"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        The API that browsers poll slows down first, so it is the first part to
        add machines to. This test does not cover audio, speech recognition,
        speech synthesis or language models. Those need their own capacity and
        provider quotas. The speech plan used here allows one request at a time,
        so that quota is reached long before the database. An optional limit
        asks extra candidates to try again instead of failing part way.
      </p>
      <h3>Capacity planning for 10,000 interviews</h3>
      <p>
        At steady occupancy and an average of six minutes, 10,000 concurrent
        sessions imply about 28 starts and completions per second. Heartbeats
        dominate the writes. Each voice worker saves its clock every two
        seconds, or about 5,000 updates per second, plus a similar number of
        unlocked reads. Six answers each add roughly 167 answer commits per
        second.
      </p>
      <p>
        At the measured rate of about 1.5 operations per interview per second,
        10,000 interviews need roughly 15,500 per second, about 20 times the
        largest load sustained above. That scale is untested. The single-host
        deployment has one point of failure. A larger deployment would need
        regional media capacity, warm voice workers, independent evaluator
        pools, a connection pooler such as PgBouncer because every interview
        runs in its own process, and admission controls based on provider
        quotas. Distributed self-hosted LiveKit would also need Redis.
      </p>
    </article>
  );
}

export default function Architecture() {
  return (
    <div className="architecture">
      <small>Follow-up / System design</small>
      <h1>From resume to review</h1>
      <p className="intro">
        A recruiter approves the questions. A voice agent chooses when to ask a
        follow-up. A separate evaluator links each proposed score to the
        candidate’s words.
      </p>
      <nav aria-label="Architecture sections">
        <a href="#system">01 Services</a>
        <a href="#turn">02 Live interview</a>
        <a href="#evidence">03 Evidence</a>
        <a href="#operations">04 Timings</a>
      </nav>
      <article id="system">
        <small>01 · System overview</small>
        <h2>Where the interview runs</h2>
        <Diagram name="system" />
        <div className="explain">
          <div>
            <h3>Before the invitation</h3>
            <p>
              FastAPI extracts text from a PDF, DOCX or TXT file. The recruiter
              reviews the text before sending the job description and resume to
              Gnani with a role and a duration of 3–120 minutes. The job sets
              what to test and the candidate’s projects set how to ask. Gnani
              drafts up to five questions per batch, each with scoring criteria
              and two or three possible follow-ups.
            </p>
          </div>
          <div>
            <h3>What approval saves</h3>
            <p>
              The recruiter edits or writes the questions. Approval saves a
              fixed copy of the questions, duration and criteria alongside a
              single-use invitation. The application database does not retain
              the uploaded resume. Any details included in approved wording
              remain part of the interview.
            </p>
          </div>
        </div>
        <h3>How the candidate joins</h3>
        <p>
          The invitation stays valid for seven days by default. The recruiter
          can issue a new link if the candidate changes device. Redeeming it
          sets a browser cookie and opens the interview room. The candidate can
          decline. After consent and start, the API issues a two-minute room
          token. The voice worker independently checks consent before
          subscribing to audio.
        </p>
      </article>
      <article id="turn">
        <small>02 · Live interview</small>
        <h2>Who decides what to ask next?</h2>
        <p>
          LiveKit carries audio. Silero detects speech and Gnani transcribes it.
          Gnani’s language model reads each answer as soon as the candidate
          pauses, then suggests a short reply. A second model chooses the
          follow-up and takes over if the first fails. Python decides what
          happens next and asks every core question exactly as approved. Replies
          may only reuse the candidate’s own words, so the interviewer cannot
          hint or judge. The candidate can interrupt, mute, request a repeat,
          flag an answer or stop.
        </p>
        <Diagram name="turn" />
        <div className="explain">
          <div>
            <h3>When a follow-up fits</h3>
            <p>
              Each gap can trigger one follow-up. Filler such as “okay” is
              ignored, “I can’t answer this” moves to the next question, a
              repeat never costs a question and silence gets a check-in before
              the agent moves on. The agent reserves 60 seconds for each
              remaining core topic, 35 for the follow-up and 20 for closing.
              Once 80% of active time has elapsed, it skips optional probes.
            </p>
          </div>
          <div>
            <h3>What survives a disconnect</h3>
            <p>
              After six seconds without a heartbeat, the clock uses a shared
              90-second pause allowance. A replacement worker resumes from saved
              turns and from speech saved every two seconds. The browser
              requests that replacement if the interviewer disappears. A
              generation number rejects stale writes.
            </p>
          </div>
        </div>
        <aside>
          <strong>Example</strong> · With two topics left, a probe needs 175
          seconds. At three minutes remaining in a ten-minute interview, the
          agent can ask it. At two minutes remaining, it advances.
        </aside>
      </article>
      <article id="evidence">
        <small>03 · Evidence and review</small>
        <h2>How to check a rating</h2>
        <p>
          Completion saves the session and queues an evaluation job in one
          transaction. The evaluator receives the approved criteria and clear
          candidate answers for one question at a time. It proposes a level from
          0 to 2 or leaves the question unscored.
        </p>
        <Diagram name="evidence" />
        <div className="explain">
          <div>
            <h3>Check the words</h3>
            <p>
              Every scored item needs a unique matching quote from a candidate
              turn. Character offsets let the reviewer jump to the original
              text. A match verifies the wording, while the reviewer checks
              whether it supports the rating.
            </p>
          </div>
          <div>
            <h3>Resolve uncertainty</h3>
            <p>
              Disputed or cut-off words are never scored, and the report says so. The
              app saves no replay audio. The reviewer can request follow-up or
              record Advance or Reject with a note. Reviewer decisions stay
              separate from model output.
            </p>
          </div>
        </div>
        <p>
          While the service is running, it removes sessions and their evidence
          once the retention period disclosed to the candidate ends, 30 days by
          default. Personalized rubrics are removed when no sessions reference
          them. External providers have separate retention policies.
        </p>
        <a href="/example">Inspect three synthetic review cases ↗</a>
      </article>
      <Timings />
    </div>
  );
}
