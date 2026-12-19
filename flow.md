> **Historical build log.** Current behaviour is in the [README](README.md) and [decisions](decision.md). Timings, retention and test counts below describe earlier versions.

# Follow-up
## Build history
1. Read Follow-up.pdf and checked backend-screen.json, review-cases.json and the assignment. No existing application code.
2. Checked the local runtime. Docker could not open its socket and PyPI DNS failed. Added a local rehearsal plan to step 1 so credential-free checks can proceed independently of voice.
3. Created the decision log and local environment. API keys stay blank until configured.
4. Built llm.py and policy.py first. They define structured classifications, independent ratings, quote checking and the timing rules before any transport is attached.
5. Built core.py with persistence, clock, pending-answer recovery, job leases, cleanup and quote foreign keys. Added api.py for recruiter authentication, snapshots, single-use links, consent, room grants, controls, reports and aggregate timings. Validated the seed through the publication schema.
6. Added and ran four local test groups. They covered invitation replacement, replay, consent and decline, private reports, stale answer retries, the eight supplied routing examples, disputes, reviewer history, deletion, clock and quote edge cases. All passed on SQLite.
7. Built the shared scorecard and three synthetic cases, followed by the workspace, candidate consent and controls, and architecture page. Added the LiveKit agent and evaluation process, then PostgreSQL migration, Docker builds and proxy configuration. Live speech and container startup await a connected environment.
8. Ran the initial migration on isolated SQLite, checked Compose configuration and compiled the TSX components with local esbuild. A partial TypeScript check used a temporary LiveKit declaration because the SDK is missing. Added preview.py and the preview bundle. Startup reached FastAPI, but the sandbox blocked port 3000 with EPERM. Switched verification to in-process requests.
9. Revisited steps 5–7 after reviewing the last-turn race. Immediate evaluation prevented a candidate from flagging the final answer. Added a closing state and extended the workflow test to flag turn 8 before submission. Configured the Next build root so imports can reach both JSON files.
10. Added synthetic provider checks and expanded to eight passing local test groups. Simulated termination after checkpoint, rejected the stale generation and retried exactly once. Tested malformed rubrics, unsupported gaps and evaluator retry. Provider requests need keys.
11. Added client audio timing estimates and a stricter consent-mode check after reviewing how a rehearsal could be reopened after changing MODE. No audio samples are stored by this measurement code.
12. Rebuilt the text preview, rendered the five React entry points in Node and checked the illustrative Level 2 result. FastAPI TestClient returned 200 for all five HTML paths, the JS and CSS assets and metrics. These checks do not exercise browser permissions, hydration or WebRTC.
13. Reviewed the maintenance loop from step 5. An in-flight analysis could be retried on the next sweep. Delayed text recovery for six seconds. Formatted the code, replaced wildcard imports, pinned the local media image and validated Compose configuration again. All eight test groups still pass.
14. Reorganized the project by responsibility. Moved the API, workers and migrations into backend, renamed web to frontend, and separated shared fixtures, deployment configuration, tooling, reference documents and runtime files. The root keeps the environment, Compose configuration and running logs. The previous commands used top-level Python files, so use the module commands below from now on.
15. Updated package imports, test mocks, Docker builds, Caddy mount, Alembic paths, React fixture imports and Typst references. Verified the database checksum before and after the move. Rebuilt the preview, checked eight in-process HTTP paths, ran all eight tests, migrated a temporary SQLite database to revision 001, validated both Compose profiles and compiled a nine-page PDF in a temporary directory.

16. Checked the local environment for the first Cloud voice run. The browser had a SIP address, the live Groq URL was truncated and the mode and processor disclosure still described rehearsal. Corrected those four settings without changing credentials. Verified all three backend services receive the intended values and all eight local tests pass. The Docker daemon was unreachable and outbound DNS failed in the development sandbox. Authentication and audio remain unverified.

17. First user-run Groq smoke check reached the API container and providers. Live routing passed 5/10 with a 1048.5 ms median and 1603 ms maximum. Cases 1, 4 and 6 selected the wrong gap, case 9 timed out and case 10 returned an unspecified ValueError. Evaluation passed 4/5 with a 1131 ms median and 1365 ms maximum. Case 1 received level 1 instead of 2. The script exits with status 1 for any failure, which triggers the generic Docker troubleshooting suggestion.
18. Revised the first-pass prompts and request schema to evidence-2. Added role labels to history, limited the live schema to approved gap codes, removed probe guidance from the evaluator, reused HTTP connections and added per-case timings and sanitized error categories. The smoke test checks the actual policy action for the eight rubric fixtures. Kept the expected labels and 1.5-second live HTTP timeout. All 11 offline tests passed. Docker socket permission and DNS blocked a live rerun here. Rebuild before testing again and confirm the first line shows evidence-2. Use fresh examples for a separate check because the original cases informed the prompt revision.

19. Replaced the assumption that every recruiter starts with Backend Engineer. Added authenticated resume extraction and Gnani draft generation, followed by candidate-bound approval. Gnani requires LLM scope in addition to speech access.
20. Revisited the original policy and completion logic. The old hardcoded third-question cutoff would skip additions or overrun a shorter list. Updated the API validator, spoken intro, probe reserve, completion and assessment lease. All 11 existing tests still pass.
21. Built the three-stage editor and updated consent, progress, architecture and invitation views. The initial ES2020 type check rejected replaceAll, so question IDs now use a compatible regular expression. Checked extraction with a PDF and DOCX, then tested a synthetic provider response, unauthorized access, malformed drafts, missing LLM scope, personalized link isolation, scoring and cleanup for one, four and six questions. All 13 local tests passed. The environment blocked Docker socket access and could not resolve the Gnani host. Added a separate synthetic draft command to verify the deployed key.

22. Cleared the six SQLite tables and verified zero rows. Docker denied access to its socket, so the PostgreSQL reset command could not reach the running database. Added a manual, project-scoped reset script. No pending automatic deletion.
23. The six-minute clock, one-probe limit and exactly-three draft no longer met the duration requirement. Added a duration field, batched question generation, optional third probes, per-question used-gap tracking and time-aware routing. The spoken introduction, candidate countdown, transcript offsets and evaluation lease follow the approved plan. Existing snapshots retain their original limits.
24. Tested 5, 10, 17, 20 and 60 generated topics using simulated responses, including a shorter final batch. Tested the three-probe sequence, deduplication, invalid durations and the 80 percent cutoff. All 15 local tests passed. Live provider and Docker checks are still pending.

## Start here

Run commands from the project root containing compose.yaml. The existing .env is private. The workspace already has random RECRUITER_PASSWORD and POSTGRES_PASSWORD values. On a clean checkout copy .env.example to .env and set both to different random hex strings. Keep ORIGIN exactly equal to the browser origin without a trailing slash. Restart processes after changes. Never paste .env into logs.

See the [folder map](README.md#project-layout) and [original specification](docs/Follow-up.pdf). To regenerate the PDF, run `typst compile --root . docs/Follow-up.typ docs/Follow-up.pdf`. The root flag lets Typst read the shared JSON files.

### One-time database reset

Only when you intend to delete all interview records, run the following from the project root. This clears the six application tables in the Compose PostgreSQL database and prints their row counts. Keep this separate from ordinary startup. Do not run during an interview.

```sh
docker compose up -d --wait db
sh scripts/reset-database.sh
```

### Current workspace · LiveKit Cloud and Groq

The local .env is configured for voice. Start Docker Desktop and wait for its engine. From the project root run the following commands in order. The draft check sends one synthetic Product Designer profile to Gnani without creating an invitation. The separate model smoke check sends 15 synthetic requests to Groq. Both use quota. Review failures before trying real interviews.

```sh
docker info
docker compose --profile voice config -q
docker compose --profile voice up -d --build
docker compose --profile voice ps
docker compose --profile voice exec api python -m scripts.check_draft
docker compose --profile voice exec api python -m scripts.checks
docker compose --profile voice logs --tail=60 agent api evaluator
```

Open http://localhost:3000 and follow the walkthrough below. Use a fresh invitation in a private window and a microphone. Verify retention terms before involving volunteers. Stop with `docker compose --profile voice down`. Use `docker compose --profile voice up -d` after changing .env to recreate affected services.

### Optional text rehearsal

Keep MODE=text and the provider fields empty. Python 3.11 and the local runtime/preview bundle are available in this workspace.

```sh
python3 -B -m scripts.preview
```

Open [localhost](http://localhost:3000). Use localhost consistently for cookies and origin checks. This runs one FastAPI process with runtime/interview.db, periodic recovery and evaluation. Stop with Ctrl+C. Port 3000 must be free. The preview bundle is ignored by Git. Rebuild it after UI changes using Node 22 and npm from the repository root.

```sh
python3 -m pip install -r backend/requirements.txt
npm --prefix frontend install
npm --prefix frontend install --no-save esbuild
PATH="$PWD/frontend/node_modules/.bin:$PATH" sh scripts/build-preview.sh
python3 -B -m scripts.preview
```

### Full local stack

Start Docker Desktop. Choose one startup path at a time. The default Compose path uses Next.js, FastAPI, PostgreSQL 16 and an independent evaluator. Alembic applies the schema when the API starts. The records volume is independent of runtime/interview.db.

```sh
docker compose up --build
```

To stop, use Ctrl+C then `docker compose down`. Keep the database volume to preserve state. If the database password changes after initialization, update the database account to match. Changing .env alone will not rotate an initialized PostgreSQL account.

### Walk through the application

1. Visit /example to inspect Complete answer, Useful probe and Disputed capture. Each is synthetic. Select a quote to jump to the source. No sign-in or provider call is needed. /architecture explains the two paths and shows aggregate timings.
2. At / sign in with RECRUITER_PASSWORD from .env. Select **+ New interview**, enter any job title and select 3–120 whole minutes (default 15), then upload a text PDF, DOCX or TXT (up to 2 MB) or paste experience. Only the first 15 PDF pages are extracted. Review the text, remove personal information and keep 30–18,000 characters. **Generate questions** sends the role, duration and experience to Gnani. The model chooses a total between the duration divided by three and the duration divided by two, both rounded up. For example, 10 minutes gets 4–5 core questions, 30 gets 10–15, and 60 gets 20–30. Each batch generates up to five and consumes provider quota. If a later batch fails, resume generation or edit the completed questions. Run `docker compose --profile voice exec api python -m scripts.check_draft --minutes 30` for a synthetic longer draft. Use **Write manually** for an offline draft. Drafts are held in browser memory and will be lost on refresh.
3. Review the suggested questions, compare with the resume and edit the wording. Expand scoring criteria and follow-ups to change the three anchors and the two or three follow-up conditions. Add or remove the third follow-up. Add, delete or move core questions up to one per minute, capped at 60. Changing duration lets you keep or regenerate the existing questions. Check that each one is grounded in actual experience or framed as a hypothetical. **Review interview** previews the whole set. Enter an optional reference or let the app generate one. **Approve & create link** saves the snapshot and creates a one-hour invitation. Copy the displayed URL. Replace link invalidates an unused link for the same reference. Start a new interview for each new candidate. **Edit as new interview** leaves the previous snapshot and any existing link intact.
4. Open the invitation and click Open invitation. The server exchanges the token for an HttpOnly cookie and the browser moves to /room. Review disclosure. Decline ends this invitation. To test consent afterwards, create another invite. Accept to enable the voice microphone check or proceed to text.
5. Start the interview. Check the role and question count. Answer the approved questions in order. The live classifier can select a different approved follow-up on each answer if a gap remains. Each is used at most once per topic. The offline text router only recognizes selected seed phrases, so use a configured model to test personalized probes. Try “repeat”, “unclear”, “off topic”, a question ending in a question mark, or the Stop button.
6. Refresh after an answer. Resume in the original browser at /room and click Resume audio for voice. The saved prompt and committed transcript return. Re-speak anything never committed. Flag incorrect turns during the session or within the final 15-second check. Finish now skips the wait. Stop disconnects the microphone and retains committed evidence for follow-up.
7. Return to the recruiter list. It refreshes every five seconds. Processing means completion and a job were committed together. Without evaluation credentials expect Needs review with unscored items. Open the report, inspect transcript flags and quotes, then choose an outcome and enter a note. Needs review leaves the case open. Advance and Reject close it. Reviewer history stays separate from the draft ratings.
8. The maintenance loop removes sessions, tokens, turns, evidence, jobs and decisions 24 hours after invitation creation while running. Personalized rubrics are removed once their sessions expire. Older reusable templates remain. Keep personal information out of rubrics. Provider retention must be checked independently.

### Configure and test real providers

In .env set CONTACT to the alternative interview contact and PROCESSORS to an accurate disclosure naming the speech, media and text providers and verified retention terms. Only use volunteers. Set GNANI_API_KEY with speech and LLM permissions. GNANI_DRAFT_MODEL defaults to evon-v3.5. A 403 during generation indicates that the key may need LLM access. No automatic cross-provider resume fallback is used. Set LIVE_ENDPOINT and EVAL_ENDPOINT to full OpenAI-compatible chat completion URLs including the completion path. Set LIVE_MODEL, EVAL_MODEL, LIVE_API_KEY and EVAL_API_KEY. Each model must accept JSON object output. The endpoints may share credentials. Rehearsal also sends text to configured models, so leave these fields empty for a fully offline rehearsal.

Run synthetic checks before using real data. They consume provider credits. The first command runs 10 classifications and five independent ratings. The second repeats those and adds three passes over 12 labeled answers.

```sh
python3 -B -m scripts.checks
python3 -B -m scripts.checks --calibrate
```

With Compose use `docker compose run --rm api python -m scripts.checks --calibrate` instead. Review each failure and compare median live analysis with 500 ms. Accept no unsupported ratings. These checks bypass retries to expose first-pass errors. Changing credentials will not automatically score earlier completed reports. Use a fresh invite.

Set MODE=voice. For local media keep the supplied devkey / secret and the separate internal and browser WebSocket addresses. Start the voice and local-media profiles together.

```sh
docker compose --profile voice --profile local-media up --build
```

For LiveKit Cloud use the same secure project wss URL in LIVEKIT_URL and BROWSER_LIVEKIT_URL. Replace LIVEKIT_API_KEY and LIVEKIT_API_SECRET. Start with only `docker compose --profile voice up --build`. Use Cloud if Docker networking prevents local WebRTC connectivity. The agent needs outbound internet for Gnani. Check service status with `docker compose ps` and logs locally with `docker compose logs --tail=80 agent evaluator api`. Do not share raw logs containing private room details.

### Runtime sequence and failure checks

- Next.js calls /api on the same origin. FastAPI holds the single recruiter identity, invitation and consent boundaries. The agent checks the session and consent before subscribing. Agent playback uses only stored prompts.
- The first question starts the clock. A six-second heartbeat grace precedes a shared 90-second disconnect allowance. Mute does not pause. Capture ends 20 seconds before the approved duration to allow closing. No optional probes after 80 percent or without 35 seconds plus reserves for remaining questions and closing.
- Each committed utterance gets a sequence number. Analysis runs outside the transaction. An old generation or repeated sequence cannot overwrite the next prompt. The worker saves a prompt before speech. Interrupted delivery is uncertain. Invalid live classification advances and records a missed analysis.
- A leased job sends numbered clear candidate turns for each competency and its frozen criteria to the evaluator. A bad quote gets one retry. Review disputed or unsupported evidence by hand. Transient provider failures retry up to three job attempts. The lease lasts 30 seconds plus 22 seconds per approved question, with a 150-second minimum.
- Run `python3 -B -m unittest discover -s tests -v` in the root. Tests create a separate temporary SQLite database and disable model keys. To test a live restart, restart the agent service mid-answer, reconnect and compare the transcript and clock. Stop and restart the evaluator after completion to test backlog recovery. Verify no duplicate decisions or turns.
- Validate a real browser on a second network, decline, link replay, audio interrupt, silence, repeat, network loss and deletion. Measure 30 or more real turns. Check median below 1.5 s, p95 below 2.5 s, interruption below 350 ms and report below 30 s. Browser estimates need independent playback checks. Measure false cutoffs, provider cost and resource usage separately. Run five-minute mock loads at 1 and 10 sessions before claiming capacity. Time a volunteer publishing, inviting and reviewing.

### Public deployment and remaining work

Use a VM with Docker, durable volumes, a DNS name and ports 80 and 443. Configure Cloud media, MODE=voice, DOMAIN as the bare hostname and ORIGIN as its https URL. Replace all development credentials, verify disclosure and review access controls, rate limiting and logging before exposure. Start `docker compose --profile voice --profile public up -d --build`. Caddy proxies /api directly and other requests to Next.js. Test from a private browser. This setup has one VM failure domain.

The Docker daemon and package downloads were unavailable here. Port binding was denied. Next production build, actual PostgreSQL contention, agent dispatch after failure, browser microphone behavior, Gnani and model calls, latency, capacity, volunteer checks and deployment are unverified. No hosting, repository publication, video or assignment submission has been performed. For a walkthrough show setup, consent, a real probe and interruption, refresh, verified evidence, a human decision and /architecture.

## Documentation and diagrams
25. Inventoried the API, dependencies and runtime paths. Created three PNG diagrams for service connections, turn routing and evidence verification. Fixed a connector that crossed the dispute label. Added explanatory sections, full-size image links and timing refresh on /architecture. Mounted the same public diagram directory in the standalone preview because it bypasses Next.js.
26. Expanded README.md with runtime choices, features, configuration, provider boundaries, the full application API, operational guidance and four Mermaid diagrams. Verified the 17 documented routes, two JSON examples, relative links and all three 2400 × 1620 PNGs. Confirmed the standalone preview serves the assets and React server rendering includes the images. All four Mermaid blocks passed a syntax-only parse in Node. Chrome and the headless shell exited during launch, so live desktop and mobile layout remain unverified. The frontend bundle and a partial TypeScript check with a temporary LiveKit declaration passed. Added two documentation regression tests, bringing the local total to 17 passing tests.

To refresh diagrams, run `node scripts/render-diagrams.mjs` with librsvg installed. Edit the Mermaid blocks separately if the flow changes. Run `python3 -B -m unittest discover -s tests -v`. For the Compose voice stack, rebuild the page with `docker compose --profile voice up -d --build --no-deps web` while the API is running. Open /architecture and inspect the full-size links and metrics.
