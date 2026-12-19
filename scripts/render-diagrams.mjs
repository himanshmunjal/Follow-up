// Run from the repository root with Node and librsvg's rsvg-convert.
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";

const out = "frontend/public/diagrams";
mkdirSync(out, { recursive: true });
const ink = "#113d36",
  muted = "#41665e",
  line = "#71938b",
  paper = "#f5f8f4";
const colors = {
  app: ["#ffffff", "#aac9bd", "#176451"],
  external: ["#e9effd", "#b1c5e6", "#355f9a"],
  voice: ["#e0f4ea", "#99ceba", "#11624f"],
  review: ["#fff3d9", "#e7c684", "#865219"],
  dark: [ink, ink, "#c6f298"],
};
let shapes;
function rect(x, y, w, h, fill, stroke = fill, r = 16) {
  shapes.push(
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}" stroke="${stroke}" stroke-width="1.6"/>`,
  );
}
function text(
  x,
  y,
  label,
  size = 20,
  color = ink,
  weight = 400,
  align = "start",
  spacing = 0,
) {
  shapes.push(
    `<text x="${x}" y="${y}" font-size="${size}" font-weight="${weight}" fill="${color}" text-anchor="${align}" letter-spacing="${spacing}">${label.replaceAll("&", "&amp;").replaceAll("<", "&lt;")}</text>`,
  );
}
function start(n, title) {
  shapes = [
    `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="810" viewBox="0 0 1200 810" font-family="Arial, Liberation Sans, sans-serif">
 <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 Z" fill="${line}"/></marker></defs>`,
  ];
  rect(0, 0, 1200, 810, paper, paper, 0);
  text(
    44,
    42,
    "Follow-up    /    ARCHITECTURE",
    16,
    muted,
    700,
    "start",
    1.7,
  );
  text(44, 90, title, 38, ink, 700);
  text(1156, 77, n + "   /   03", 21, muted, 700, "end");
}
function end(name, footer) {
  text(44, 783, footer, 19, muted);
  const svg = shapes.join("\n") + "</svg>";
  execFileSync(
    "rsvg-convert",
    ["--width", "2400", "--output", out + "/" + name + ".png"],
    { input: svg },
  );
}
function node(x, y, style, tag, title, a, b) {
  const [bg, stroke, accent] = colors[style];
  rect(x, y, 300, 142, bg, stroke);
  text(x + 20, y + 29, tag, 15, accent, 700, "start", 1.2);
  text(x + 20, y + 63, title, 26, style === "dark" ? "white" : ink, 700);
  [a, b].forEach((v, i) =>
    text(x + 20, y + 96 + 26 * i, v, 19, style === "dark" ? "#d1e7de" : muted),
  );
}
function arrow(d, both = false) {
  shapes.push(
    `<path d="${d}" stroke="${line}" fill="none" stroke-width="2.6" stroke-linejoin="round" marker-end="url(#arrow)" ${both ? 'marker-start="url(#arrow)"' : ""}/>`,
  );
}
function label(x, y, s) {
  text(x, y, s, 17, muted, 700, "middle");
}
function across(x, y, s, both = true) {
  arrow(`M${x + 5} ${y} h96`, both);
  label(x + 53, y - 14, s);
}
function down(x, y, s, both = true) {
  arrow(`M${x} ${y + 5} v80`, both);
  text(x + 15, y + 50, s, 17, muted, 700);
}

start("01", "How the services connect");
node(
  44,
  128,
  "app",
  "NEXT.JS  /  REACT",
  "Browser",
  "Recruiter workspace and",
  "candidate interview room",
);
node(
  450,
  128,
  "app",
  "PYTHON  /  FASTAPI",
  "Application API",
  "Sign-in, consent, invitations,",
  "room tokens and reports",
);
node(
  856,
  128,
  "external",
  "GNANI  /  EVON",
  "Question drafting",
  "Job description, resume and",
  "duration become a draft",
);
node(
  44,
  360,
  "voice",
  "WEBRTC",
  "LiveKit room",
  "Routes candidate speech",
  "and interviewer audio",
);
node(
  450,
  360,
  "dark",
  "SHARED STORAGE",
  "PostgreSQL 16",
  "Approved questions, turns,",
  "jobs, quotes and reviews",
);
node(
  856,
  360,
  "app",
  "PYTHON WORKER",
  "Evaluator",
  "Claims a job and checks",
  "quotes against the transcript",
);
node(
  44,
  592,
  "voice",
  "LIVEKIT AGENTS",
  "Voice agent",
  "Detects speech and selects",
  "approved prompts in Python",
);
node(
  450,
  592,
  "external",
  "SPEECH  /  LIVE TEXT",
  "Gnani and live LLM",
  "Speech and replies by Gnani.",
  "A second LLM picks follow-ups.",
);
node(
  856,
  592,
  "external",
  "EVALUATION MODEL",
  "Scoring LLM",
  "Returns draft levels, reasons",
  "and proposed quotations",
);
across(344, 201, "HTTP");
across(750, 201, "Draft");
down(160, 270, "Audio");
down(554, 270, "SQL");
down(160, 502, "Audio");
across(750, 432, "Jobs");
across(344, 662, "Turns");
down(966, 502, "Evidence");
arrow("M450 461 H397 V552 H280 V587", true);
text(410, 536, "Checkpoints", 17, muted, 700);
end(
  "system",
  "Green carries live audio. Blue marks model services. Only the recruiter records a hiring decision.",
);

start("02", "How one answer changes the next prompt");
const pairs = [
  [
    "01",
    "Capture the answer",
    "Wait for final text and a quiet interval.",
    "Stop or time limit",
    "End capture and queue the review.",
    "Exit",
  ],
  [
    "02",
    "Commit the turn",
    "Save the text and pending analysis.",
    "Worker restarts",
    "Resume from the committed turn.",
    "Retry",
  ],
  [
    "03",
    "Understand the answer",
    "Find the intent, gap and a short reply.",
    "Cannot answer, or a repeat request",
    "Skip to the next question, or ask again.",
    "Handle",
  ],
  [
    "04",
    "Check time and unused probes",
    "Reserve time for remaining topics.",
    "A gap fits the budget",
    "Ask the first matching unused follow-up.",
    "Probe",
  ],
  [
    "05",
    "Advance to the next topic",
    "Announce it, then ask it as approved.",
    "No topics left",
    "Allow a final 15-second transcript check.",
    "Close",
  ],
];
pairs.forEach(([n, title, sub, other, detail, via], i) => {
  const y = 127 + i * 128;
  const [bg, border, accent] = colors[i === 3 ? "voice" : "app"];
  rect(44, y, 512, 102, bg, border);
  text(63, y + 42, n, 18, accent, 700);
  text(110, y + 42, title, 24, ink, 700);
  text(110, y + 75, sub, 19, muted);
  if (i !== 4) arrow(`M82 ${y + 103} v23`);
  arrow(`M560 ${y + 56} h107`);
  label(614, y + 41, via);
  rect(
    672,
    y,
    484,
    102,
    ...colors[i === 3 ? "voice" : i === 0 || i === 4 ? "review" : "app"].slice(
      0,
      2,
    ),
  );
  text(695, y + 42, other, 24, ink, 700);
  text(695, y + 75, detail, 19, muted);
});
end(
  "turn",
  "Each new answer starts the loop again. Optional follow-ups stop after 80% of the approved time.",
);

start("03", "How a draft rating earns its evidence");
node(
  44,
  128,
  "app",
  "01  /  INPUT",
  "Approved rubric",
  "Use one question and its",
  "three scoring anchors.",
);
node(
  450,
  128,
  "app",
  "02  /  ELIGIBILITY",
  "Candidate turns",
  "Select clear answers for",
  "that question and session.",
);
node(
  856,
  128,
  "external",
  "03  /  PROPOSAL",
  "Scoring model",
  "Suggest a level, reasoning",
  "and numbered quotes.",
);
across(344, 201, "Topic", false);
across(750, 201, "Text", false);
down(951, 270, "Verify", false);
node(
  856,
  360,
  "app",
  "04  /  VALIDATION",
  "Exact match",
  "Find one unique token span",
  "in the cited candidate turn.",
);
node(
  450,
  360,
  "dark",
  "05  /  EVIDENCE",
  "Source offsets",
  "Store the original wording",
  "and character positions.",
);
node(
  44,
  360,
  "voice",
  "06  /  REPORT",
  "Recruiter review",
  "Open the quote in context",
  "and inspect any disputes.",
);
arrow("M851 431 H755");
label(803, 417, "Valid");
arrow("M445 431 H349");
label(397, 417, "Show");
down(951, 502, "No valid span", false);
down(154, 502, "Decision", false);
node(
  44,
  592,
  "voice",
  "HUMAN OUTCOME",
  "Review history",
  "Save the decision, reviewer,",
  "time and note separately.",
);
node(
  450,
  592,
  "review",
  "UNSCORED",
  "Needs review",
  "Flag the missing evidence",
  "for human follow-up.",
);
node(
  856,
  592,
  "review",
  "INVALID QUOTE",
  "Retry once",
  "Withhold the score if the",
  "second check also fails.",
);
arrow("M851 663 H755");
label(803, 649, "Invalid");
arrow("M450 633 H397 V550 H267 V507");
text(410, 574, "Flag in report", 17, muted, 700);
arrow("M600 275 V312 H397 V368 H349");
text(388, 301, "Disputed or incomplete", 17, muted, 700);
end(
  "evidence",
  "Disputed answers bypass scoring. A match confirms transcript wording. A human checks the meaning.",
);
