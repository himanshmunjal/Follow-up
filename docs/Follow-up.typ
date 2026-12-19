#set document(title: "Follow-up | AI Voice Interviewer — Final build plan", author: "Follow-up")
#let ink = rgb("#142c43")
#let sea = rgb("#006a63")
#let pale = rgb("#e5f4ef")
#let fog = rgb("#f0f4f7")
#let grey = rgb("#526577")
#let rule = rgb("#d4e0e5")
#let small(body) = text(size: 8.5pt, weight: "bold", tracking: 0.75pt, body)
#set page(paper: "a4", margin: (x: 42pt, top: 60pt, bottom: 51pt),
 header: [#text(fill: sea)[#small[Follow-up]] #h(1fr) #text(fill: grey)[#small[AI VOICE INTERVIEWER   /   BUILD PLAN]] #v(4pt) #line(length:100%,stroke:0.7pt+rule)],
 footer: [#line(length:100%,stroke:0.7pt+rule) #v(4pt) #text(size:9pt,fill:grey)[Final scope    /    18–20 December 2026   ·   IST] #h(1fr) #context text(size:9pt,fill:sea,weight:"bold")[#counter(page).display("01")   /   09]])
#set text(font:"Avenir Next",size:10.5pt, fill:ink,lang:"en")
#set par(leading: 0.52em, spacing: 8pt)
#let title(k,t,s) = [
#text(fill:sea)[#small[#k]]
#v(3pt)
#text(weight:"bold",size:24pt,tracking:-0.45pt)[#t]
#v(3pt)
#text(size:12pt,fill:grey)[#s]
#v(7pt)]
#let sub(t) = block(above:13pt,below:5pt)[#text(size:14pt,weight:"bold")[#t]]
#let note(k,b) = block(width:100%,inset:12pt,radius:5pt,fill:pale,above:11pt,below:9pt)[#text(fill:sea,weight:"bold")[#k] #v(3pt) #b]
#let tab(cols,..items) = {
set text(size:10pt)
set par(leading:0.43em)
table(columns:cols,stroke:none,inset:(x:8pt,y:6.5pt),fill:(x,y)=>if y==0 {ink} else if calc.odd(y) {fog} else {white},..items.pos().enumerate().map(pair=>if pair.first() < cols.len() {text(weight:"bold",fill:white,pair.last())} else {pair.last()}))
}
#let flow(a,b,c) = grid(columns:(1fr,23pt,1fr,23pt,1fr),align:center+horizon,..(a,[→],b,[→],c).enumerate().map(p=>if calc.even(p.first()){block(width:100%,radius:4pt,fill:sea,inset:9pt)[#text(weight:"bold",fill:white,size:10pt)[#p.last()]]}else{text(fill:sea,size:16pt,p.last())}))
#let src(url,t)=link(url)[#text(fill:sea)[#underline[#t]]]
#title[01   /   PRODUCT DECISION][Follow-up][An auditable first-round technical interview that gives hiring managers the evidence behind each assessment.]
#block(width:100%,fill:ink,inset:17pt,radius:6pt)[
#text(fill:white,size:16pt,weight:"bold")[One link for the candidate. One review for the recruiter.]
#v(6pt)
#text(fill:white,size:11pt)[A recruiter approves a rubric once. The voice agent asks comparable questions, probes gaps and captures the answers. The recruiter checks the evidence and makes the hiring decision.]]
#sub[What we will ship by December 20]
#tab((29%,71%),
[Scope],[Release commitment],
[*Recruiter*],[One workspace for role setup, invitations, status, evidence review and decisions. A single authenticated recruiter account.],
[*Candidate*],[A six-minute English voice interview with three competencies, two approved probes per topic, at most one asked, AI disclosure, consent, interruption and resume.],
[*Assessment*],[An independent evaluation against approved anchors. Every rating links to verified candidate text. Uncertain evidence goes to review.],
[*Engineering*],[Local startup, public HTTPS demo, durable turn history, latency and recovery measurements, plus a diagrammed /architecture page.])
#sub[The interview moment that matters]
A candidate proposes checking for an existing order before inserting a retry. The code selects an approved probe about simultaneous requests. The candidate then explains how a database constraint prevents the race. The report shows both answers and the reason for the follow-up.
#note[Release standard][A recruiter can find the supporting words and record a decision within one minute of opening the report. A browser refresh preserves every committed answer. Test both outcomes with a real volunteer.]
#text(size:9.5pt,fill:grey)[This plan supersedes the earlier proposals. It assumes one developer, 18 core hours plus a four-hour buffer, and access to Gnani’s APIs. It defines planned work. Provider access, timing and capacity still require tests.]
#pagebreak()
#title[02   /   RECRUITER EXPERIENCE][Make repeated hiring tasks quick][Keep the daily workflow in one workspace. Put configuration behind editable defaults and open the report directly from the candidate list.]
#flow[Create or reuse][Invite and track][Review and decide]
#sub[01    Set up a role once]
Start with the Backend Engineer example. Edit the role and three competency cards. Each contains a core question, three rating anchors and two approved probes indexed by gap. Preview the wording. Validate missing anchors and duplicate gap codes before publishing.
#sub[02    Publish and invite]
Copy the approved rubric into the interview row as a JSONB snapshot. Reuse this interview for subsequent candidates. To change criteria, publish another interview. Existing reports always read their original snapshot.

Enter a candidate reference and choose *Create and copy link*. Show the expiring link once. Creating a replacement for the same candidate and interview atomically invalidates any prior unused link. Keep the reference out of assessment prompts.
#sub[03    One list, one next action]
Read the badge and action from a single session status. No separate filter screens or version manager.
#tab((31%,69%),
[Status],[Action],
[*Invited*],[Create a fresh link if the original was lost or expired.],
[*Active or processing*],[Show progress, including recovery or pending evaluation.],
[*Ready or needs review*],[Open the scorecard at the first disputed or missing item.],
[*Decided*],[Show the saved decision, reviewer, time and note.])
#sub[04    Decide in context]
Show coverage first, such as “2 of 3 assessed · 1 disputed”. Open any quote in context. Save *Advance*, *Reject* or *Needs review* with a note. Leave the outcome unselected. Keep the AI assessment separate. A review request stays open until a human decides.
#note[Informal usability check][Time one volunteer publishing the seeded role, creating a second invite and checking a rating. Aim for two minutes, 20 seconds and one minute respectively. Record friction. One run is a usability check, not a benchmark.]
#pagebreak()
#title[03   /   CANDIDATE EXPERIENCE][A conversation with clear limits][The candidate knows who is listening, how long the interview takes and what happens when speech or connectivity fails.]
#sub[Before the microphone opens]
At /i/‹token› show AI identity, purpose, processors, saved data, retention, reviewer access and an alternative contact. Offer decline. After affirmative consent, commit the disclosure version and time. Only then enable the mic test and issue room credentials. The worker independently checks consent before subscribing to audio.
#sub[Six minutes of active interview time]
Open with “I’m an AI interviewer. I’ll ask three technical questions. You can interrupt or ask me to repeat one.” Start the active clock with the first question. Display the prompt, remaining time, speaking state, repeat, mute, stop and transcript issue controls.
#tab((32%,68%),
[Condition, in priority order],[Action enforced by Python],
[*Stop or time limit*],[Stop capture immediately on withdrawal. At 340 active seconds start closing. End by 360. Mark cut-off answers incomplete.],
[*Poor capture or repeat*],[Repeat once without using a technical probe. If still unclear, flag for review. Silence alone earns no rating.],
[*Candidate question*],[Use approved recruiter facts only. Otherwise defer to the recruiter and return to the outstanding question.],
[*Off topic*],[Redirect once. If still off topic, advance and record the evidence gap.],
[*Specific gap*],[Select the first matching gap in rubric order. Ask only if the probe allowance is unused and at least 35 seconds remain after reserving 60 seconds per uncovered topic and 20 for closing.],
[*Adequate or late*],[Advance. After 80% of active time, skip all optional probes. Prioritize remaining questions and flag any unreached topic.])
#sub[Turn handling]
The model returns coverage, intent and gap codes. Reject unknown codes. Use approved wording. Allow natural pauses. On genuine speech, interrupt playback, cancel stale output and listen. Log uncertain delivery instead of assuming the whole prompt was heard.
#note[Timing rule][Pause on confirmed disconnection for up to 90 seconds total across the interview. Persist the allowance. After it expires, close as interrupted and offer human review. Muting and refreshing cannot reset the budget.]
#pagebreak()
#title[04   /   IMPLEMENTATION][One voice framework, one database][Use LiveKit Agents for WebRTC, interruptions and worker dispatch. Keep policy and recovery in Python and PostgreSQL.]
#flow[Next.js browser][LiveKit room][Python voice agent]
#v(3pt)
#align(center)[#text(size:9pt,fill:grey)[WebRTC audio flows both ways. The agent connects to Gnani STT and TTS.]]
#flow[Next.js workspace][FastAPI][PostgreSQL]
#v(3pt)
#align(center)[#text(size:9pt,fill:grey)[The agent commits turns to PostgreSQL. A separate worker evaluates completed sessions.]]
#sub[Why this combination]
The documented Gnani plugins remove the need to build a browser PCM player, custom jitter handling and cancellation protocol. LiveKit adds a media service and room tokens. Its Python agent framework already meets the assignment. A second framework and checkpoint store would duplicate the small interview controller.
#tab((27%,73%),
[Component],[Implementation],
[*Web*],[Next.js, React and TypeScript. One recruiter workspace, candidate room, protected operations view and public architecture page.],
[*API*],[Python 3.11, async FastAPI, SQLAlchemy, Alembic and Pydantic. Own interview snapshots, consent, invites, room tokens and reviews.],
[*Voice*],[LiveKit Agents with Silero VAD, streaming Gnani STT in en-IN and Gnani TTS. Test Pranav with Timbre v2.0 first. Disable free-form auto-replies.],
[*Text model*],[One server-side file, llm.py, exposes analyze and evaluate. Configure model, endpoint and key separately for each. Start with Gnani text if access and schema support are confirmed.],
[*Persistence*],[PostgreSQL 16. Store rubric snapshots as JSONB. Relational keys bind quotes to turns. Commit completion and its evaluation job together.])
#sub[First hour   /   Test before depending on a model]
Keep secrets outside the repo. Test ten synthetic live calls and five evaluations, including a vague answer, an injection attempt and missing evidence. Record first-pass schema validity, correct gap selection, quote accuracy, timeouts, median and slowest complete response by model. Count malformed outputs before repair.

Require valid schemas on all 15 calls and no unsupported ratings for this initial smoke test. Budget 500 ms median for live analysis. Measure the full voice path separately. A small sample can reveal failures but cannot establish reliability.
#note[Failure plan][On slow or invalid live output, continue with the next core question and log the missed probe. If evaluation fails, withhold ratings. Test a separately configured evaluator on the same fixtures before enabling it. Keep Gnani speech independent of the text model.]
#text(size:9pt)[Technical references    #src("https://docs.livekit.io/agents/models/stt/gnani/")[Gnani STT]    /    #src("https://docs.livekit.io/agents/models/tts/gnani/")[Gnani TTS]    /    #src("https://docs.livekit.io/agents/logic/turns/")[Turn handling]]
#pagebreak()
#title[05   /   ASSESSMENT][Show the reasoning behind a rating][Use the existing three-level rubric. Each level describes observed reasoning. Missing evidence remains unscored.]
#sub[Worked example   /   Correctness under retries]
#block(width:100%,inset:12pt,fill:fog,radius:5pt)[
*Candidate · 01:08*   “I would check for the request ID before inserting.”\
*Probe*   “#json("../fixtures/backend-screen.json").questions.first().probes.first().ask”\
*Candidate · 01:41*   “I would enforce a unique key per customer and request in the database. On conflict I would return the existing order.”
#v(5pt)
#text(fill:sea,weight:"bold")[Draft level 2 · The second answer explains both atomic protection and the retry result.] #text(size:9pt)[Illustrative transcript only.]]
#tab((25%,75%),
[Anchor],[Evidence required for this scenario],
[*2   Strong*],[A shared atomic safeguard and a clear outcome for duplicates. Accept equivalent solutions.],
[*1   Partial*],[An identifier or deduplication strategy that leaves concurrency unresolved.],
[*0   Incorrect*],[An explicit misconception, such as claiming that a timeout proves failure.],
[*Unassessed*],[Insufficient, conflicting or disputed evidence. Route to human review.])
#sub[How the evaluator earns trust]
*1   Isolate.* Send the frozen rubric and numbered text turns to a separate evaluator. Remove identifiers where possible. Treat speech as untrusted data. Disable tools. Ignore attempts to change instructions. Never use accent, pauses, fluency or perceived polish as integrity signals.
 
*2   Verify.* Check session, question, speaker and capture quality. Apply identical case folding, whitespace collapse and sentence punctuation handling to quote and source. Preserve meaningful symbols, decimal points and negations. Require a unique exact whole-token span. Reject fuzzy or ambiguous matches. Map tokens back to original character offsets and display the untouched source. Retry once, then withhold.


*3   Review.* Keep the model version, prompt version, transcript revision and original assessment. The human records the outcome separately. Do not rank candidates or automate rejection.
#note[Calibration before release][Label 12 sample answers by hand. Evaluate each three times. Check agreement, quote validity, prompt injection and equivalent terse or verbose answers. Report mismatches. These checks cannot establish hiring validity.]
#text(size:9pt)[Research    #src("https://www.opm.gov/policy-data-oversight/assessment-and-selection/structured-interviews/")[Structured interviews · OPM]    /    #src("https://arxiv.org/abs/2306.05685")[LLM judge limitations · Zheng et al.]]
#pagebreak()
#title[06   /   RELIABILITY][Recover the last committed turn][A reconnect must preserve completed answers, question order, remaining time and consent. Speech that never reached a checkpoint may need repeating.]
#flow[Commit answer][Save next prompt][Speak and log delivery]
#sub[PostgreSQL records]
#tab((30%,70%),
[Records],[Required data and constraints],
[*Interviews and invites*],[Interview owner and frozen rubric JSONB. Store invitation digest, expiry, candidate reference and redemption against the session.],
[*Sessions*],[Consent time and version, room, status, active seconds, last heartbeat, pause balance, question, pending action, revision and worker generation.],
[*Turns and events*],[Unique session and logical turn ID, speaker, final text, timestamps, question, delivery and capture flags. Store timings separately from content.],
[*Jobs and reviews*],[One job per session and transcript revision. Store lease, retries, model version, assessments and reviewer outcome. Evidence references a turn by session and turn ID, with exact quote offsets.])
#sub[Recovery procedure]
*Refresh.* Redeem the link once for a secure HttpOnly session cookie. Strip the token from the URL and redact logs. Reconnect with bounded exponential backoff. Check authorization and consent, issue a fresh room token and reuse the existing worker when available.

*Worker failure.* Save the answer and pending analysis together. Persist the chosen prompt before playback. On restart, acquire a new worker generation under a row lock and reject stale writes. Retry pending analysis or repeat the outstanding question if delivery is uncertain. Drain workers on planned redeploys.

*Completion.* Close the session and enqueue evaluation in one transaction. Claim work with PostgreSQL FOR UPDATE SKIP LOCKED and a lease. Retry expired jobs without duplicating results. Show pending or review required during failures.
#note[Privacy defaults for the demo][Restrict reports to the recruiter and use volunteer data. Disable LiveKit session uploads with record set to false. Confirm provider retention separately before disclosure. Purge identifiable app data after 24 hours and test deletion. State on /architecture and at consent that no audio is saved for replay. A dispute cannot be settled by listening back. Withhold the affected score and offer human follow-up.]
#text(size:9pt)[Technical references    #src("https://docs.livekit.io/agents/server/lifecycle/")[Worker lifecycle]    /    #src("https://docs.livekit.io/reference/agents/session-recording-options/")[Recording controls]]
#pagebreak()
#title[07   /   OPERATIONS][Measure before claiming capacity][The recruiter workspace shows session health. The public /architecture page shows anonymized measurements, system diagrams and a separate scale proposal.]
#sub[Release checks and targets]
#tab((33%,67%),
[Measure],[How to test],
[*Response time*],[Across at least 30 real turns, measure client speech end to first rendered reply on the same clock. Target median below 1.5 s and p95 below 2.5 s.],
[*Interruption*],[Target audible stop within 350 ms of genuine speech. Count false cut-offs from short acknowledgements, coughs and background noise.],
[*Recovery*],[Refresh, drop the connection and terminate a worker mid-turn. Require zero missing or duplicate committed answers. Verify the clock and prompt.],
[*Safety and evidence*],[Decline consent, replay a link and test unauthorized report access. Block all three. Accept harmless case changes. Reject altered numbers, dropped negation and repeated ambiguous spans.],
[*Report latency*],[Target a visible report within 30 s of completion. Simulate evaluator failure and confirm queued recovery.])
#sub[Find the cause of delays]
Record endpointing delay, STT finalization, model response, first TTS byte and playback where available. Track repeat requests, reconnects, abandoned interviews, provider errors and cost per completion. Show counts beside percentiles. Keep transcripts and candidate IDs out of metric labels.
#sub[Capacity experiment]
Start with 1 and 10 concurrent mock sessions for five minutes each. Add 25 and 50 only if time permits. Record hardware, CPU, memory, errors, job backlog and p95 latency. Report the highest stable tested load and which services were mocked. Run a separate small real-audio test within provider quotas.
#note[Path to 10,000 simultaneous interviews][At six minutes each, steady occupancy implies about 28 starts and completions per second. Six answers each imply about 167 turn commits per second. Scale regional media nodes, warm agent pools and stateless APIs separately. Add admission limits, pooled DB connections, isolated evaluation workers and Redis for distributed self-hosted LiveKit. Verify provider quotas and burst capacity first.]
#text(size:9pt)[Technical references    #src("https://docs.livekit.io/testing/observability/data/")[Agent metrics]    /    #src("https://docs.livekit.io/transport/self-hosting/distributed/")[Distributed media]]
#pagebreak()
#title[08   /   REVIEW WALKTHROUGH][Why did the interviewer ask that?][Give recruiters a short path from a rating to the exact evidence that supports it. Use the same report component for a public, synthetic example.]
#let seed = json("../fixtures/backend-screen.json")
#let tests = json("../fixtures/review-cases.json")
#let q = seed.questions.find(x => x.id == tests.question_id)
#let example = tests.cases.at(1)
#assert(seed.version == tests.version and tests.synthetic)
#block(width:100%,inset:13pt,fill:fog,radius:5pt)[
#text(fill:sea)[#small[SYNTHETIC EXAMPLE    /    CORRECTNESS UNDER RETRIES]]
#v(5pt)
*Question*   #q.ask

*First answer*   “#example.first”

*Why the agent probed*   #example.reason The policy allowed a follow-up because 300 seconds remained and the probe was unused.

*Follow-up*   #q.probes.find(p => p.gap == example.gap).ask

*New evidence*   “#example.follow_up”

#text(fill:sea,weight:"bold")[Level 2   /   #q.anchors.at("2")]]
#sub[Three checks for the same question]
#tab((29%,20%,51%),
[Case],[First action],[Expected result],
..tests.cases.map(c => ([*#c.name*], [#c.action], [#if c.expected_level == none [Withhold rating. Open disputed turn 2 for review.] else [Level #c.expected_level from candidate turn #c.evidence_turns.first(). #if c.action == "PROBE" [The follow-up resolves the race.] else [#c.reason]]])).flatten())
#sub[How to build it once]
Record the selected action, gap code, remaining time and prompt ID with each turn. Render the reason from the code and approved rubric. Keep interviewer prompts separate from candidate evidence. A disputed supporting quote blocks the affected rating even when its text matches exactly.
#note[Public demo boundary][Bundle only the three examples from review-cases.json. Label them synthetic and read-only. The public page needs no microphone, model call or access to real interviews. Test that private session IDs cannot be substituted in the public view.]
#text(size:9pt,fill:grey)[These are expected outcomes for testing. Demonstrate the actual voice interview separately in the video.]
#pagebreak()
#title[09   /   DELIVERY][Execution plan through December 20][One developer · 18 hours of core work · 4 hours of optional buffer · IST. The cutoff is unconfirmed. Check the assignment portal immediately. Aim to submit on Saturday.]
#tab((22%,78%),
[Day],[Allocation and exit test],
[*Fri 18 · 6 h*],[1 h for model tests and endpoint checks. 2 h for Compose, Gnani speech, browser interruption and public HTTPS. 3 h for consent, schema, invitation, checkpoints and the policy loop. Confirm an external browser can join.],
[*Sat 19 · 12 h*],[3 h for live turns, interruption and resume. 3 h for recruiter flow, scoring and evidence. 2 h for deployment, diagrams, measured timings and synthetic report. Freeze features after 8 h. Use 2 h Saturday night for recovery drills, calibration and volunteer checks. Reserve the final 2 h for a real demo recording, README, URL checks and submission.],
[*Sun 20 · ≤4 h*],[Buffer only if the portal remains open. Fix and redeploy defects, verify a clean start, improve the video or finish submission if necessary. No new features or required tests.])
#sub[One Compose stack, two media settings]
*Local.* Run `docker compose up --build` for Next.js, FastAPI, PostgreSQL, the voice agent, evaluator and local LiveKit. Use localhost for mic testing. Hosted Gnani services still need internet access.

*Public.* On one VM, route a public hostname to Caddy. Open ports 80 and 443 and persist Caddy data. Proxy /api to FastAPI and other paths to Next.js. Keep PostgreSQL private on a durable volume. Point browser and agent to LiveKit Cloud and disable the local media service. Check HTTPS and microphone access from a second network.
#sub[Scope and failure boundaries]
The VM is a single point of failure. Demonstrate worker recovery with storage intact. If Gnani speech is blocked after three hours, record the SDK error and replace only the affected leg. Cut extra load runs and visual polish first. Keep consent, voice, recovery, evidence and human review.
#note[Four-minute walkthrough][Setup and consent (45 s), real probe and interruption (90 s), restart and resume (30 s), evidence and decision (50 s), metrics and diagrams (25 s). Check GitHub, live URL, /architecture and video in a private browser before submitting.]
#text(size:9pt)[Deployment references    #src("https://caddyserver.com/docs/automatic-https")[Caddy HTTPS]    /    #src("https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia")[Browser microphone access]]
