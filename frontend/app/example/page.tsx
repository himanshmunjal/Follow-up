"use client";
import { navigate, usePath } from "../routing";
import cases from "../../../fixtures/review-cases.json";
import seed from "../../../fixtures/backend-screen.json";
import { Report } from "../shared";
export default function Example() {
  const routes = ["/example/complete", "/example/probe", "/example/disputed"];
  const index = routes.indexOf(usePath());
  const i = index < 0 ? 1 : index;
  const c = cases.cases[i],
    q = seed.questions[0];
  const turns = [
    { speaker: "interviewer", text: q.ask },
    {
      speaker: "candidate",
      text: c.first,
      gap: c.gap,
      left: 300,
      reason: c.reason,
    },
    ...(c.follow_up
      ? [
          { speaker: "interviewer", text: q.probes[0].ask },
          { speaker: "candidate", text: c.follow_up },
        ]
      : []),
  ].map((t, id) => ({
    ...t,
    id,
    question: 0,
    quality: id === 3 && c.disputed_turns ? "disputed" : "clear",
  }));
  const quotes = c.evidence_turns.map((n) => ({
    turn: n * 2 - 1,
    start: 0,
    end: turns[n * 2 - 1].text.length,
    text: turns[n * 2 - 1].text,
  }));
  return (
    <>
      <small>Synthetic · read only</small>
      <h1>What changed the rating?</h1>
      <div className="row">
        {cases.cases.map((v, j) => (
          <button
            key={j}
            className={j === i ? "" : "soft"}
            onClick={() => navigate(routes[j])}
          >
            {v.name}
          </button>
        ))}
      </div>
      <Report
        key={i}
        data={{
          rubric: { questions: [q] },
          turns,
          report: {
            items: [
              {
                level: c.expected_level,
                reason:
                  c.expected_level === null
                    ? "The follow-up was disputed. Contact the candidate."
                    : q.anchors[2],
                quotes,
              },
            ],
            model: "Illustration",
            version: "v2",
            revision: i + 1,
          },
        }}
      />
    </>
  );
}
