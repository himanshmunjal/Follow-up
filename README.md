# Follow-up

Follow-up runs structured, resume-based interviews. A recruiter chooses a role and a duration, reviews AI-drafted questions, then shares a private invitation. The candidate speaks with an AI interviewer. The recruiter can trace a proposed rating to the candidate’s words before recording a decision.

**Start here** · [Run locally](#run-locally) · [Features](#features) · [Architecture](#architecture) · [Technology stack](#technology-stack) · [Configuration](#configuration) · [API reference](#api-reference) · [Tests and operations](#tests-and-operations)

**Project guides** · [Build history and walkthrough](flow.md) · [Design decisions](decision.md) · [Original brief](docs/Follow-up.pdf) · [Assignment](docs/project.txt)

> The original brief describes a six-minute screen. The current builder accepts **3–120 minutes** and creates a candidate-specific question set. The original Backend Engineer rubric remains available in the synthetic example and regression tests.

## Run locally

Use Docker Desktop or Docker Engine with Compose v2 or newer. Run all commands in the project root beside `compose.yaml`. The containers install Node, Python, the database and PDF tools. The first build needs internet access.

### 1. Prepare the environment

Keep an existing `.env`. On a new checkout, copy the template once, then supply **different random values** for `RECRUITER_PASSWORD` and `POSTGRES_PASSWORD`. Hex works without URL escaping. Run the generator twice, once for each password.

```sh
test -f .env || cp .env.example .env
chmod 600 .env
openssl rand -hex 24
docker info
```

Use `ORIGIN=http://localhost:3000` for local runs. Fill in `CONTACT` and `PROCESSORS` before inviting anyone. Choose **one** of the following configurations.

### 2. Choose a runtime

| Mode | What to configure | Start command |
| --- | --- | --- |
| Text rehearsal | `MODE=text`. For offline use after build, leave provider keys empty, choose **Write manually** and use typed answers. | `docker compose up -d --build` |
| Voice with LiveKit Cloud | `MODE=voice`, Cloud URLs and credentials, Gnani speech and the two text-model configurations. | `docker compose --profile voice up -d --build` |
| Voice with local LiveKit | `MODE=voice`, local LiveKit values from the template and real speech and text providers. Use localhost only. | `docker compose --profile voice --profile local-media up -d --build` |

Voice mode needs a working microphone and localhost or HTTPS. The local media profile still calls hosted AI services. Enabling a Compose profile does not change `MODE`. The API runs Alembic on startup. Web, evaluator and agent wait for the API health check.

### 3. Open the application

| Page | Purpose |
| --- | --- |
| [Recruiter workspace](http://localhost:3000/) | Sign in with `RECRUITER_PASSWORD`, create interviews and review results. |
| [Sample report](http://localhost:3000/example) | Read three synthetic examples without a login, microphone or model call. |
| [Architecture](http://localhost:3000/architecture) | Inspect the diagrams, timing estimates and scaling assumptions. |
| `/i/{token}` | Open the invitation and explicitly redeem it. A link preview alone does not consume it. |
| [Candidate room](http://localhost:3000/room) | Continue in the browser that redeemed the invitation. |

For a first run, try a **Product Designer** role, 10 minutes and this synthetic resume excerpt.

> Designed a mobile onboarding flow, prototyped it in Figma, ran five usability sessions and compared completion rates before and after redesigning the form.

With Gnani LLM access, expect 4–5 core questions. Without it, use manual authoring. Open the invitation in a separate browser profile. Return to the recruiter workspace after finishing. If no evaluator is configured, expect unscored items marked **Needs review**.

## Features

### Recruiter and interviewer

1. **Choose who it is for.** **One candidate** drafts questions from the job description and one resume. **Many candidates** drafts one shared set from the job description and an optional candidate level, without a resume. It opens with an editable question about the candidate's own project.
2. **Prepare a draft.** Enter the job title and duration. Paste or upload the job description, then, for one candidate, their experience. Uploads can be text PDF, DOCX or UTF-8 TXT files up to 2 MiB. Extraction reads the first 15 PDF pages. Paste text for scanned documents. Check the extracted text and remove identifying or sensitive details before generation.
3. **Generate or write.** Gnani receives the role, job description, duration and either 30–18,000 characters of experience or the candidate level. For one candidate it tests the job's main requirements first, asks about the candidate's projects where they fit, and uses scenarios for requirements the resume does not show. Each batch contains up to five topics. Later batches also receive previous core questions to reduce repetition. If a call fails, resume from the completed batches or edit the partial draft. Unapproved work is in browser memory and disappears on refresh.
4. **Review the rubric.** Edit the skill, core question, three scoring anchors and two or three conditional follow-ups. Add, delete or reorder questions. Add or remove a third probe. Compare the draft with the resume. Check for invented claims and remove personal details. Changing duration lets you keep or regenerate the questions.
5. **Approve and invite.** Preview the full set, supply an optional candidate reference or let the browser generate one, then choose **Approve & create link**. Approval saves a frozen rubric and creates an invitation in one transaction. Copy the URL while it is visible. Replacing an unused link invalidates its predecessor. A personalized set is bound to one reference. **Edit as new interview** preserves the earlier snapshot and link.
6. **Interview many candidates.** **Approve & add students** saves the shared questions as a template so results are comparable. **Compare candidates** shows finished interviews side by side by skill, without a total score or ranking.
   **Invite many students.** On an interview for many candidates, enter how many links you need (up to 500) and upload an Excel or CSV list with Name and Email columns. The list comes back as an Excel file with a private link for each student. Save it at once, because links are stored only as hashes. No email is sent. Optionally give each student a time slot of the interview length, such as 9:00 to 9:20 and then 9:20 to 9:40. Slots carry over to the next day. A booked link works until a day after its slot, or for `INVITE_DAYS` if that is longer. Slots can be booked up to a week before records are deleted, which is 23 days ahead by default. They appear only in the Excel file and the link does not enforce them. Uploading the list again skips students who were already invited unless you choose to replace unopened links. Names and emails are stored as the candidate reference, follow the retention period and are not sent to a model.
7. **Monitor and decide.** The workspace polls every five seconds. The report opens with strengths, partial answers, concerns, unassessed questions and how complete the evidence is. It never recommends a decision. Check candidate activity and conversation quality, then inspect missing or disputed assessments, follow quotes to the original turns, and record **Advance**, **Reject** or **Needs review** with a note. A review request stays open. Advance and Reject close the case. The history preserves reviewer and timestamp separately from the model report. **Delete candidate data** erases one candidate, **Delete selected** erases several and **Delete template** erases an interview with all its candidates. Each asks for confirmation.

### Candidate

- Enter a name and the invited email address, confirm being the candidate, and enter the emailed code when mail is configured. A forwarded link does not open for a different address. The report shows how identity was checked. This does not detect a candidate who shares the code or lets someone else speak.
- Redeem the invitation once, within seven days by default. The recruiter can issue a **New link** if the candidate changes device. Saved answers are kept. Review the AI disclosure, duration, processors, retention and alternative contact. Decline ends the invitation. Consent enables the microphone check in voice mode.
- Start, listen, interrupt, mute, request a repeat, say “skip” or stop. Stop by voice asks for confirmation. The room shows the question count, speaking state and remaining time. Captions are hidden until requested. The server sends question text to a voice session only after that request, and notes it for the recruiter. Mute does not pause the interview.
- Use laptop speakers, earphones, a headset or an external microphone. The browser cancels echo. If the interviewer still hears its own question, the worker discards those words, repeats the question once without allowing interruptions, and after a second echo finishes every later prompt before listening.
- Stay on the interview page. Switching tabs or windows for a second or more shows a warning and is listed by question in the report. Browsers cannot block switching, and a second device is not detected.
- Resume in the original browser after a refresh. The report counts reloads. Rejoin audio if prompted. A new room token can be issued while joining or active. Opening another candidate invitation in that profile replaces its candidate cookie.
- Inspect committed answers and flag transcript problems. Normal completion provides a final 15-second review window and **Finish now**. Timeout or withdrawal bypasses that window. There is no audio replay.

### Question count and timing

The builder starts at 15 minutes. The API defaults to six when duration is omitted for compatibility. Gnani chooses an integer between `ceil(minutes / 3)` and `ceil(minutes / 2)`. The interviewer can approve 1 through `min(minutes, 60)` core questions. Follow-ups are conditional and excluded from that count.

| Minutes | AI-drafted core questions | Maximum approved core questions |
| ---: | ---: | ---: |
| 6 | 2–3 | 6 |
| 10 | 4–5 | 10 |
| 15 | 5–8 | 15 |
| 30 | 10–15 | 30 |
| 45 | 15–23 | 45 |
| 60 | 20–30 | 60 |
| 120 | 40–60 | 60 |

## Architecture

### Service map

[![System architecture showing the browser, API, LiveKit, voice agent, PostgreSQL, evaluator and model services](frontend/public/diagrams/system.png)](frontend/public/diagrams/system.png)

The browser uses same-origin HTTP for interview state. In local Compose, Next.js rewrites `/api/*` to FastAPI. In the public profile Caddy sends API requests directly to FastAPI and all other requests to Next.js. After consent, WebRTC carries the audio between the candidate and LiveKit. FastAPI issues room grants. The agent and evaluator use the database directly.

```mermaid
flowchart LR
    R[Recruiter] --> W[Next.js workspace]
    C[Candidate] --> W
    W -->|Same-origin HTTP| A[FastAPI]
    A <-->|Role, job description, resume, duration and draft| G[Gnani LLM]
    A <-->|Snapshots, consent and reports| D[(PostgreSQL)]
    C <-->|WebRTC after consent| L[LiveKit room]
    L <-->|Audio| V[Python voice agent]
    V <-->|STT and TTS| S[Gnani speech]
    V <-->|Intent and short reply| G
    V <-->|Choice of follow-up| M[Backup text model]
    V <-->|Turns and checkpoints| D
    D <-->|Leased jobs and evidence| E[Evaluation worker]
    E <-->|Clear turns and draft ratings| J[Evaluation model]
```

The text rehearsal replaces the audio path with typed submissions to FastAPI. It still uses the same turn controller and review flow. A configured model can receive typed text. With no live key, the offline router recognizes a few seed phrases only. The optional SQLite preview runs maintenance and evaluation in one process.

### Inside one voice turn

[![Turn diagram covering endpointing, checkpoints, classification, time checks and the next approved prompt](frontend/public/diagrams/turn.png)](frontend/public/diagrams/turn.png)

1. The browser requests a short-lived, microphone-only publishing grant. The worker checks consent and claims a generation under a row lock. Silero detects speech. Gnani produces final English transcripts. The agent collects final fragments and waits for quiet, counted from the last sound: 1.4 seconds normally, 1 second after a complete command or an answer that analysis finds complete, and 2.9 seconds after a few words or an unfinished clause.
2. Speech that arrives during analysis, or within 2 seconds of the next question, rejoins the answer it belongs to. Filler such as “okay” is not an answer. If it cut off the question, the question is repeated.
3. Analysis starts as soon as words arrive, during the pause, and is reused if they say nothing more. The controller commits the candidate turn and pending-analysis ID before using the result. Model calls run outside the database transaction. Gnani Evon, with thinking turned off, returns the intent, a short reply and a reworded follow-up. The second model chooses the follow-up in parallel. If it is unavailable or rate limited, Evon's choice is used after a check, run alongside the analysis, that the candidate has not already answered it. Python checks the generation and turn again before saving.
4. Python recognizes whole-utterance commands (repeat, skip, stop, “I can't answer this”) without a model. A repeat request never costs the question. Declining a question moves to the next one. A model can suggest stopping only when the words ask for it, and stopping needs a spoken confirmation. Unclear audio gets two repeats and two check-ins. An empty answer or 12 seconds of silence gets a check-in before the agent moves on. Off-topic input gets one redirect. Live analysis is retried once. A second failure records an error and advances without a probe.
5. For a partial answer, Python chooses the first matching unused probe in approved order. New interviews permit up to three distinct follow-ups per topic. The agent skips probes once 80% of the approved duration has elapsed. It also requires at least **35 seconds for the probe + 60 seconds per uncovered topic + 20 seconds for closing**.
6. Python saves the next prompt before playback. The interviewer acknowledges the answer, says which question comes next, and asks it exactly as approved. An acknowledgement may only use the candidate's own words, so it cannot coach or judge. A reworded follow-up must keep the approved meaning, otherwise the approved wording is used. Gnani synthesizes the result. Interruptions can leave delivery marked uncertain. A new worker can resume pending analysis or replay an outstanding prompt. Uncommitted speech is saved every two seconds. At the time limit the agent lets the candidate finish the sentence within the closing reserve, saves it and says goodbye.

**Example.** A candidate checks for a request ID before inserting an order. That check alone leaves a race. With two topics remaining, the concurrency probe needs at least 175 seconds. At 180 seconds remaining in a ten-minute screen, it fits. At 120 seconds, the controller moves on.

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as FastAPI
    participant D as PostgreSQL
    participant V as LiveKit and voice worker
    participant M as Live text model
    B->>A: Redeem invitation
    A-->>B: HttpOnly candidate cookie
    B->>A: Consent, start, then request room grant
    A->>D: Check consent and session status
    A-->>B: Room URL and two-minute token
    B->>V: Join and publish microphone
    V->>D: Verify consent and claim worker generation
    loop Each final answer
        V->>D: Commit turn and pending analysis
        V->>M: Question, prior turns and unused gaps
        M-->>V: Intent, coverage and gap codes
        V->>D: Check generation and save action
        alt More interview time and topics
            V-->>B: Play approved prompt
        else Interview finished
            V->>D: Commit completion and evaluation job
        end
    end
```

### Recovery and session states

The first question starts the active clock. Six seconds without a heartbeat triggers a shared 90-second disconnection allowance. The allowance persists across reconnects. If the interviewer leaves an active room for eight seconds, the browser calls `/api/agent` to dispatch a replacement. On redeploy the old worker leaves within seconds and the new one resumes from PostgreSQL. Capture ends with 20 seconds reserved. If the allowance runs out, the session is marked interrupted and routed to review.

```mermaid
stateDiagram-v2
    [*] --> Invited
    Invited --> Declined: Decline
    Invited --> Consented: Accept disclosure
    Consented --> Joining: Start voice
    Consented --> Active: Start text
    Consented --> Stopped: Stop before start
    Joining --> Stopped: Stop before first prompt
    Joining --> Active: Worker starts interview
    Active --> Closing: Last topic answered
    Closing --> Processing: Finish or deadline
    Active --> Processing: Stop, timeout or disconnect expiry
    Processing --> Ready: All topics assessed and completed
    Processing --> NeedsReview: Missing score or interrupted
    Ready --> NeedsReview: Request review
    Ready --> Decided: Advance or reject
    NeedsReview --> Decided: Advance or reject
```

### Evaluation and evidence

[![Evidence flow from approved anchors to quote verification, withheld scores and recruiter review](frontend/public/diagrams/evidence.png)](frontend/public/diagrams/evidence.png)

- **Claim.** The evaluator claims work with a lease and PostgreSQL row locking using `SKIP LOCKED`. The lease is the larger of 150 seconds and `30 + 22 × question count`. Expired leases can be reclaimed. A stale attempt cannot overwrite a newer result.
- **Assess.** The evaluator receives one question, its skill, anchors, relevant rules and numbered clear candidate turns. It receives neither the original resume nor the candidate reference. Levels are **0** for an evidenced misconception, **1** for partial reasoning and **2** for strong reasoning. Missing evidence is unscored. A disputed or cut-off turn is never scored. The rest of the answer still is, with a caution for the reviewer. If nothing else was said, the topic stays unscored.
- **Verify.** Each non-null rating requires a reason and at least one quote. The verifier checks turn ID, candidate speaker and capture quality within the question and session. It compares case-folded tokens, tolerates whitespace and selected punctuation, preserves decimal values and checks for detached qualifiers. Exactly one matching span is required. It stores character offsets into the unchanged source.
- **Recover.** Questions are scored in parallel. Invalid structured results or quotes get one retry. Persistent invalid evidence leaves the topic unscored. Provider exceptions requeue only the unscored questions, for up to six attempts over about three minutes, so a one-minute rate limit does not lose a rating. If a rating is missing or the interview did not complete normally, the report needs human review.
- **Decide.** A matching quote establishes the transcript wording. It cannot establish whether the inference is sound. The recruiter opens the source in context and records the outcome. The service does not rank candidates or automatically reject anyone.

### Storage model

```mermaid
erDiagram
    INTERVIEWS ||--o{ SESSIONS : defines
    SESSIONS ||--o{ TURNS : contains
    SESSIONS ||--o{ JOBS : queues
    SESSIONS ||--o{ REVIEWS : records
    SESSIONS ||--o{ EVIDENCE : scopes
    TURNS ||--o{ EVIDENCE : supports
    INTERVIEWS {
        string id PK
        string owner
        jsonb rubric
    }
    SESSIONS {
        string id PK
        string role FK
        string ref
        string invite UK
        string cookie UK
        float created
        jsonb state
    }
    TURNS {
        string sid PK, FK
        int id PK
        jsonb data
    }
    JOBS {
        string sid PK, FK
        int revision PK
        float lease
        int tries
        jsonb result
    }
    EVIDENCE {
        string sid PK, FK
        int turn PK, FK
        int start PK
        int end
    }
    REVIEWS {
        string sid PK, FK
        float at PK
        jsonb record
    }
```

The session JSON stores consent, the active clock, pause allowance, topic, pending turn, used gaps, worker generation and timing samples. Turn identity is unique within a session. Evidence references the composite session and turn key. Jobs preserve the assessment, model ID, prompt version and transcript revision. Reviewer history has its own records. See [table definitions and transactions](backend/core.py) and [Alembic migration](backend/migrations/versions/001.py).

## Technology stack

| Layer | Technology | Responsibility |
| --- | --- | --- |
| Browser | Next.js 16 App Router, React 19, TypeScript 5, CSS, Node.js 22 build image | Recruiter builder, candidate room, scorecard, example and architecture page |
| Browser media | LiveKit Client 2, WebRTC, MediaDevices, Web Audio API | Microphone access, audio playback, reconnection, local timing estimates |
| API | Python 3.11, FastAPI, Uvicorn, Pydantic 2, python-dotenv | HTTP routes, validation, same-origin cookies, model and room configuration |
| Resume ingestion | python-multipart, Poppler `pdftotext`, python-docx, Python ZIP and text readers | PDF, DOCX and TXT extraction, file limits and editable preview |
| Voice | LiveKit API, LiveKit Agents with Gnani and Silero plugins, asyncio | Room JWTs, dispatch, voice activity detection, interruptions and checkpointing |
| Speech | Gnani STT `en-IN`, Gnani TTS `Pranav` / `timbre-v2.5`, 16 kHz | Recognition and playback of approved questions |
| Model calls | HTTPX, Gnani Evon, configurable chat-completions models, Pydantic schemas | Drafting, live conversation and independent evaluation |
| Persistence | PostgreSQL 16, JSONB, SQLAlchemy 2 Core, psycopg 3, Alembic | Relational constraints, transactional checkpoints, evidence, leases and cleanup |
| Local tooling | SQLite, esbuild, Python unittest, FastAPI TestClient | Single-process text preview, simulated provider tests and regression checks |
| Operations | Docker Compose, Caddy 2, optional LiveKit Server v1.9.0 | Service orchestration, health checks, persistent volumes and public HTTPS |
| Documentation | Markdown, Mermaid, SVG drawing script, librsvg, Typst | Diagrams, PNGs and original specification |

Dependency manifests are [frontend/package.json](frontend/package.json), [backend/requirements.txt](backend/requirements.txt) and the [voice image](backend/Dockerfile). The agent extras are installed only in the voice build stage.

## Configuration

Use [`.env.example`](.env.example) as the source for local defaults. Keep real credentials in the ignored root `.env`. The browser receives the project URL and a short-lived room token. Provider keys and the LiveKit signing secret stay on the server.

| Variable | Meaning |
| --- | --- |
| `MODE` | `text` for typed turns or `voice` for the LiveKit worker. Choose the matching Compose profile. |
| `ORIGIN` | Exact browser origin without a trailing slash. Used for invite URLs, origin checks and HTTPS cookie flags. |
| `DOMAIN` | Bare hostname for Caddy’s public profile. |
| `RECRUITER_PASSWORD` | Single recruiter credential and signing secret for the staff cookie. Rotate to invalidate existing staff signatures. |
| `POSTGRES_PASSWORD` | Compose database password, interpolated into the connection URL. Changing it in a file alone does not rotate a previously initialized database. |
| `DATABASE_URL` | Compose provides a PostgreSQL URL to the Python services. Outside Compose the default is `runtime/interview.db` on SQLite. |
| `CONTACT`, `PROCESSORS` | Alternative contact and accurate processing disclosure shown to candidates. Update both before using volunteer data. |
| `GNANI_API_KEY` | Gnani speech credentials. Drafting and live conversation also need LLM permission. |
| `GNANI_DRAFT_MODEL` | Defaults to `evon-v3.5`. A failed draft can be authored manually. |
| `LIVEKIT_URL`, `BROWSER_LIVEKIT_URL` | Use the same project `wss://…livekit.cloud` URL for Cloud. Local Compose uses `ws://livekit:7880` inside Docker and `ws://localhost:7880` in the browser. |
| `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | Credentials for the same project. The template’s development pair is only for local media. |
| `RETENTION_DAYS`, `INVITE_DAYS` | Days to keep sessions (30) and to open an invitation (7). The candidate sees the retention period and keeps the one they consented to. |
| `EVAL_CONCURRENCY` | Parallel scoring calls per report. Defaults to 4. Lower it if the provider rate limits you. |
| `MAX_INTERVIEWS` | Most interviews allowed at once. Blank means no limit. Extra candidates are asked to try again and keep their invitation. Set it to what your speech and model plans support. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` | Mail account that sends candidates a sign-in code. Port 587 uses STARTTLS and 465 uses TLS. Without `SMTP_HOST` only the email address is compared. |
| `AGENT_NAME` | Interviewer name used for dispatch. Defaults to `interviewer`. Set a different value for each deployment that shares a LiveKit project, otherwise one deployment can receive the other's interviews. |
| `GNANI_TTS_MODEL`, `GNANI_TTS_VOICE` | Optional voice model and voice. Defaults to `timbre-v2.5` and its default voice. Voices are specific to a model. |
| `GNANI_STT_MODEL`, `GNANI_KEYTERMS` | Optional speech model and comma-separated key terms. Key terms need `prisma-v3.0`. |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | Connections kept and extra connections allowed per process. Defaults are 5 and 5. Compose sets 1 and 1 for each voice job. |
| `API_PROCESSES` | API processes in Compose. Defaults to 2. Login limits are counted per process. |
| `GNANI_LIVE_MODEL` | Model that runs the conversation, through `GNANI_API_KEY`. Defaults to `evon-v3.5`. Set `off` to use only the `LIVE_*` model. |
| `LIVE_ENDPOINT`, `LIVE_MODEL`, `LIVE_API_KEY` | Second live model. It chooses the follow-up and takes over if Gnani fails. Optional when Gnani is configured. Groq's free plan allowed 100 requests a day for `gpt-oss-20b` when tested. Past a limit, Gnani chooses the follow-up. |
| `EVAL_ENDPOINT`, `EVAL_MODEL`, `EVAL_API_KEY` | Independently configured scoring endpoint, model and bearer key. The two text tasks may share a provider. |
| `API_INTERNAL` | Next.js rewrite destination. The web image uses `http://api:8000`. Local Next development defaults to `http://127.0.0.1:8000`. |

### External APIs

| Integration | What the application sends | What it uses |
| --- | --- | --- |
| [Gnani drafting](backend/drafting.py) · `POST https://api.vachana.ai/v1/chat/completions` | Bearer authentication, system prompt, role, duration, redacted job description and experience, count bounds and previous questions | Validated question objects with anchors and follow-ups. HTTPX timeout setting of 50 seconds per request. |
| [LiveKit](backend/api.py) · room JWT and WebRTC | Server-signed grant for one session, candidate microphone after consent | Browser joins the room. The dispatched agent participates via the LiveKit SDK. |
| [Gnani speech](backend/workers/voice.py) · LiveKit plugins | Live audio to STT, approved wording to TTS | Final transcript fragments and synthesized audio |
| [Live conversation](backend/llm.py) · Gnani `POST /v1/chat/completions` | Question, unused follow-ups, speaker-labeled history and latest utterance | Intent, coverage, gap, short reply and reworded follow-up. HTTPX timeout setting of 1.5 seconds. Python checks the wording before it is spoken. |
| [Second live model](backend/llm.py) · `POST LIVE_ENDPOINT` | The same turn, in parallel | The follow-up to ask. Handles the whole turn if Gnani fails. |
| [Evaluator](backend/llm.py) · `POST EVAL_ENDPOINT` | Per-question criteria, rules and eligible numbered turns | Nullable level, explanation and quotes. HTTPX timeout setting of 10 seconds. |

The Groq configuration supported by this project uses `https://api.groq.com/openai/v1/chat/completions` for both text endpoints, `openai/gpt-oss-20b` for live analysis and `openai/gpt-oss-120b` for evaluation. The adapter requests strict JSON Schema for those Groq models. Other compatible endpoints get JSON-object mode with the schema in the prompt. Model output is validated locally in both cases. The provider checks consume quota.

## API reference

Use the frontend origin, for example `http://localhost:3000`. All paths below are relative to that origin. FastAPI defines the [routes and request models](backend/api.py). The machine-readable schema is available at `/openapi.json` on the **internal API service**. The UI proxy forwards `/api/*` only. Interactive FastAPI docs are disabled.

- Requests use JSON unless marked multipart. Actions with no response payload return JSON `null`. Successful calls normally return HTTP 200.
- Recruiter routes require the signed `staff` cookie, valid for eight hours. Candidate routes require the opaque `candidate` cookie set by redemption and an invitation issued within `INVITE_DAYS` plus one day.
- Both cookies use `HttpOnly`, `SameSite=Lax` and path `/api`. HTTPS origins enable `Secure`. A supplied mismatched Origin on a non-GET request returns 403. API responses use `Cache-Control: no-store`.
- `{sid}` is the session ID from the workspace. The interview ID, candidate reference, invitation token and room token identify different things.

### Authentication and public endpoints

| Method | Path | Request | Result |
| --- | --- | --- | --- |
| POST | `/api/login` | `{"password":"…"}` | Sets the recruiter cookie. Wrong credentials return 401. Eight failures from one address within five minutes return 429. |
| POST | `/api/logout` | Empty body or `{}` | Clears the recruiter cookie in this browser. |
| POST | `/api/identify` | `{token, name, email}` | Compares the email with the invited one and, when SMTP is configured, emails a 6-digit code. Returns `{code}`, true when a code is needed. Five wrong attempts pause the link for 15 minutes. |
| POST | `/api/redeem` | `{token, name, email, confirm, code}` | Repeats the checks, consumes the token, records the identity and sets the candidate cookie. A wrong email or code returns 403 and leaves the link unused. Expired or reused tokens return 410. Links without a registered email need only `token`. |
| GET | `/api/health` | None | Checks the database connection. Used by the container health check. |
| GET | `/api/metrics` | None | Aggregate timings, analysis errors, repeats and processing backlog. No transcript or candidate reference. |

### Recruiter endpoints

| Method | Path | Request | Result |
| --- | --- | --- | --- |
| GET | `/api/workspace` | None | `roles[]` with IDs and rubrics, plus `sessions[]` with ID, role, reference, status, remaining seconds, creation time and redemption flag |
| POST | `/api/resume` | Multipart field `file` containing PDF, DOCX or TXT | `{"text":"…"}` for recruiter inspection. Extraction does not call the LLM. |
| POST | `/api/draft` | Draft input below | Complete `{role, duration_minutes, total, questions}` assembled across batches |
| POST | `/api/draft/batch` | Draft input, optional `previous` and `total` | Up to five questions and the planned total. Used by the browser for progress and retry. After 20 seconds it streams spaces to keep the connection open, and a later failure arrives as `{error, status}` with status 200. |
| POST | `/api/roles` | Approved role object without `ref` | Reusable interview ID as a JSON string. Retained for the template workflow. |
| POST | `/api/approve` | Approved role object with `ref` | Saves the personalized snapshot and invitation together. Returns `{id, url}`. |
| POST | `/api/invite` | `{"role":"interview-id","ref":"candidate-reference"}` | Invitation URL as a JSON string. For personalized interviews only the same unused invitation can be replaced. |
| POST | `/api/invite/bulk` | Multipart `file` (.xlsx or .csv), `role`, `count` and optional `replace`. For time slots add `first` (date), `opens`, `closes`, `gap` (minutes) and `zone` (minutes ahead of UTC) | `{rows, created, file}` with up to 500 links. `file` is the finished Excel sheet in base64. Creates nothing if the list is invalid or `count` differs. Templates only. |
| POST | `/api/reissue` | `{"sid":"session-id"}` | New invitation URL for an unfinished session. Cancels the old link and browser cookie, and keeps saved answers. |
| GET | `/api/report/{sid}` | None | `{state, rubric, turns, report, summary, quality, integrity, reviews}`. The report may be null while processing. |
| POST | `/api/report/{sid}` | `{"outcome":"Needs review","note":"Verify the disputed answer."}` | Saves the reviewer, note and time. Allowed outcomes are `Advance`, `Reject` and `Needs review`. Requires Ready or Needs review. |
| POST | `/api/candidates/delete` | `{"role":"interview-id","ids":["session-id"]}` | Permanently erases the listed candidates of that interview and returns how many. |
| DELETE | `/api/roles/{rid}` | None | Permanently erases an interview, its questions and every candidate in it. |
| DELETE | `/api/report/{sid}` | None | Permanently erases one candidate's session, transcript, ratings and decisions, and cancels the link. Ends an interview in progress. Provider records are separate. |
| GET | `/api/compare/{rid}` | None | Ratings, evidence and decisions for every finished candidate of one role template, in invitation order. Returns 409 for candidate-specific interviews. |
| POST | `/api/report/{sid}/evaluate` | Empty body | Queues a fresh assessment of the same transcript. Human reviews are kept. |

**Draft input.** Role length is 2–150 characters. For one candidate `resume` takes 30–18,000 characters and the optional `job_description` up to 18,000. For many candidates send `group: true`, a `job_description` of at least 30 characters, an optional `level` of up to 300 and no `resume`. The first batch then includes the opening question, so it can hold six. For the first batch omit `total` and `previous`. For later batches send the returned total and all previous core question strings in order.

```json
{
  "role": "Product Designer",
  "duration_minutes": 15,
  "job_description": "Own onboarding for a mobile app. Plan usability research and measure results.",
  "resume": "Designed a mobile onboarding prototype and ran moderated usability tests."
}
```

**Approval input.** The browser generates a reference if the reviewer leaves it blank. Direct API clients must supply one for approval. Question IDs, core question texts and gap codes must be unique within a set. Gap codes use lowercase letters, digits and underscores. Each question needs all three anchors and two or three distinct follow-ups.

```json
{
  "role": "Product Designer",
  "duration_minutes": 6,
  "ref": "volunteer-01",
  "questions": [
    {
      "id": "q1",
      "criterion": "Usability research",
      "ask": "How did you decide whether the onboarding redesign worked?",
      "anchors": {
        "0": "Treats personal preference alone as proof of improvement.",
        "1": "Names a useful metric without a comparison.",
        "2": "Compares relevant user groups and explains a limitation."
      },
      "probes": [
        {"gap": "baseline", "when": "A metric lacks a baseline.", "ask": "What would you compare it with?"},
        {"gap": "bias", "when": "The sample may be biased.", "ask": "Who might be missing from your test?"}
      ]
    }
  ]
}
```

### Candidate endpoints

| Method | Path | Request | Result |
| --- | --- | --- | --- |
| GET | `/api/me` | None | Role, duration, count, mode, disclosure, status, question index, prompt, time left, sequence, pending turn, answer text and capture flags |
| POST | `/api/action` | `{action, seq?, text?}` | Applies a state transition or submits a text turn. Refresh `/api/me` after the action. |
| POST | `/api/room` | Empty body or `{}` | `{url, token}` for a consented voice session in Joining or Active. The join token lasts two minutes. |
| POST | `/api/agent` | Empty body or `{}` | Requests a replacement interviewer for an active room that has none. At most one request per eight seconds. |
| POST | `/api/signal` | `{"kind":"hidden","ms":4000}`, `captions`, `paste` or `reload` | Records disclosed page activity for the reviewer. The evaluator never receives it. |
| POST | `/api/timing` | `{"kind":"reply","ms":840}` or `kind: "interrupt"` | Accepts 0–30,000 ms in active voice sessions, retaining up to 50 samples of each kind per session. |

| Action | When to send it |
| --- | --- |
| `consent`, `decline` | From Invited, after reading the disclosure |
| `start` | After consent. The server checks the saved mode and processor disclosure against current configuration. |
| `beat` | Keep an active text session connected. The voice worker observes room presence instead. |
| `answer` | Text mode only. Send the latest prompt `seq` and nonempty `text` up to 6,000 characters. |
| `repeat` | Send the current prompt `seq` while active and no analysis is pending. |
| `dispute` | Send the **answer ID** as `seq` during Active or Closing to mark that candidate turn disputed. |
| `finish` | Submit early during the final Closing window. |
| `stop` | Stop after consent. Before the first prompt the state becomes Stopped. Active sessions queue their committed evidence for review. |

### Status and error handling

| HTTP | Common cause and recovery |
| --- | --- |
| 401 / 403 | Missing or expired cookie, bad login or origin mismatch. Check the browser profile and `ORIGIN`. |
| 404 / 409 / 410 | Missing record, invalid transition, stale sequence or expired invitation. Refresh session state before resubmitting. Replace an unused expired link or create a fresh interview when necessary. |
| 411 / 413 / 422 | Chunked or oversized body (3 MB limit for any request), unreadable resume or invalid request. Inspect `detail`, correct the data and retry. |
| 502 / 503 | Drafting provider failure, invalid draft or missing key. Check model permission, quota and configuration. Use manual authoring if needed. |

## Tests and operations

### Local regression tests

From the repository root with Python 3.11, create a virtual environment if needed. The tests use a temporary SQLite database and simulated provider responses. They also compare the endpoint tables with the registered FastAPI routes, validate the JSON examples and check that the page and README reference the same PNGs.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r backend/requirements.txt
python3 -B -m unittest discover -s tests -v
```

Install `'livekit-agents[gnani,silero]~=1.9'` as well to run the voice-loop tests. They are skipped without it. Set `TEST_DATABASE_URL` to an empty, disposable PostgreSQL database to run the same suite against PostgreSQL.

### Provider and voice checks

With the voice stack running, use synthetic data first. The draft check calls Gnani once per batch. The Groq smoke suite runs ten live classifications and five first-pass ratings. Calibration repeats that suite and adds three passes over twelve labeled examples.

```sh
docker compose --profile voice ps
docker compose --profile voice exec api python -m scripts.check_draft --minutes 30
docker compose --profile voice exec api python -m scripts.checks
docker compose --profile voice exec api python -m scripts.checks --calibrate
docker compose --profile voice logs --tail=80 api agent evaluator
```

A nonzero smoke-check exit can indicate a model mismatch or timeout even when Compose is healthy. Check the per-case diagnostics. Test real microphone playback, interruptions, refresh, reconnect, worker replacement, transcript disputes and recruiter review separately. Software tests alone do not establish hiring validity.

### Metrics and scaling

The architecture page reads `/api/metrics` on load and on refresh. Each timing series returns `count`, `median` and nearest-rank `p95` in milliseconds. Empty series have null percentiles. The window covers currently retained data, including rehearsals.

| Series | Measurement |
| --- | --- |
| `analysis` | Server time around classification through the start of the follow-up decision, including failed analysis and control turns |
| `reply`, `interrupt` | Candidate browser estimates using microphone and remote audio levels on one clock. Noise and pauses can distort results. |
| `stt`, `tts` | Worker measurements of transcription delay after speech ends and time to first synthesized audio |
| `report` | Session completion to saved evaluation result, including queue time. UI polling can add delay. |
| `errors`, `repeats`, `backlog` | Recorded live analysis failures, repeat actions and sessions in Processing |

Targets include a median audible response under 1.5 seconds, p95 under 2.5 seconds, interruption within 350 ms and a report within 30 seconds. Validate these targets with real audio. Evaluation runs per topic, so compare similar interview lengths.

**Capacity example.** At 10,000 simultaneous six-minute sessions, steady arrivals are about 28 per second. At six answers per session that implies about 167 answer commits per second. Voice heartbeats add about 5,000 updates per second at one per two seconds, plus a similar number of unlocked reads. This load has not been demonstrated. The largest sustained measurement is 500 interviews on one laptop, described below. Regional media, warm workers, independent evaluation capacity, database pooling and quota-aware admission limits would need testing. Redis is a possible dependency for distributed self-hosted LiveKit and is absent from this Compose stack.

### Live voice check

[scripts/live_check.py](scripts/live_check.py) joins a real LiveKit room as a simulated candidate, speaks synthesized answers and times the interviewer's audio. It uses Gnani and model quota and deletes its own session. `--interrupt-at 1` talks over a question. `--restart-at 1` stops half way through an answer and writes a file named by `--signal` when the worker should be restarted.

```sh
docker compose --profile voice run --rm --no-deps agent python -m scripts.live_check
```

Measured on one laptop on 20 December 2026, in small samples with a synthetic voice. Typical replies fell from 3.4 to 2.5–3.2 seconds. One interruption took 216 ms. A worker restart during an answer left 10 to 12 seconds of silence, down from 32, and kept the whole answer. Two simultaneous interviews ran normally.

**Provider limits come first.** The Gnani plan used here refused a second simultaneous speech request. The worker retries for several seconds, but a larger number of interviews needs a higher speech quota. `MAX_INTERVIEWS` protects candidates until then.

### Load test

[scripts/load_test.py](scripts/load_test.py) runs the voice worker's real database calls and polls the real API for many simulated interviews. It stubs model calls and does not cover audio or provider capacity. Latency counts from the scheduled time, so queueing is included. A step passes when the median of three runs keeps every p95 within 250 ms and no run has errors. A single run can still exceed the limit. Results appear on `/architecture` from [fixtures/load-results.json](fixtures/load-results.json).

| Interviews | Operations/s | Save clock p95 | Answer p95 | Browser refresh p95 | Result |
| ---: | ---: | ---: | ---: | ---: | --- |
| 100 | 156 | 6 ms | 112 ms | 7 ms | Sustained |
| 250 | 387 | 6 ms | 18 ms | 7 ms | Sustained |
| 500 | 773 | 56 ms | 151 ms | 155 ms | Sustained |
| 750 | 1162 | 70 ms | 82 ms | 494 ms | Over limit |
| 1000 | 1267 | 190 ms | 283 ms | 3329 ms | Over limit |

The laptop also ran PostgreSQL and the load generators, and the 500 step varied between runs (24, 155 and 554 ms). Use an empty, disposable database. The script refuses one that holds interviews. It needs the voice-worker packages.

```sh
LOAD_DATABASE_URL=postgresql+psycopg://user:password@host/empty_database \
  python3 -m scripts.load_test --output fixtures/load-results.json
```

Each voice interview is a separate process with its own database connection. Compose allows 300 connections, so use a pooler such as PgBouncer before going beyond roughly 250 live interviews on one database.

### Restart, stop and reset

```sh
# Recreate affected containers after configuration or code changes
docker compose --profile voice up -d --build

# Stop services and keep the records volume
docker compose --profile voice down
```

Use the same profiles you started with when stopping local media or the public proxy. **Destructive reset** deletes all interview data from the project PostgreSQL database, including templates and human decisions. It retains schema and migration history. Only run this deliberately with no active interviews.

```sh
docker compose up -d --wait db
sh scripts/reset-database.sh
```

### Optional SQLite preview

For a single-process text rehearsal, use the Python environment above, Node 22 and npm. Set `MODE=text`, leave `DATABASE_URL` unset and keep provider keys empty for offline rehearsal. Install Poppler locally for PDF extraction. The preview serves a compiled React bundle, the PNGs and FastAPI on loopback. Rebuild the preview bundle after UI changes.

```sh
npm --prefix frontend install
npm --prefix frontend install --no-save esbuild
PATH="$PWD/frontend/node_modules/.bin:$PATH" sh scripts/build-preview.sh
python3 -B -m scripts.preview
```

### Public HTTPS profile

Point DNS at the Docker host, allow ports 80 and 443, configure LiveKit Cloud and use a bare `DOMAIN` plus its matching HTTPS `ORIGIN`. Provide unique passwords, accurate processor disclosures and an alternative contact. The public profile uses [Caddy](deploy/Caddyfile) and persists certificate data. It is a single-host deployment.

```sh
docker compose --profile voice --profile public up -d --build
```

Verify HTTPS, microphone access and a complete session from a second network. Check provider permissions and retention separately. Review access control, rate limiting, monitoring and backup handling before processing real hiring data.

## Data handling and limitations

- The app has one recruiter identity. It stores digests of invitation and candidate cookie values. Keep links, cookies, exported logs and credentials private.
- Upload extraction happens in the API. The application database does not store the original file or full resume input. Contact redaction is best effort. Each generation batch for one candidate sends experience to Gnani. Review the text first and use information you are authorized to process.
- The voice worker sets `record=False`. There is no application audio replay. Providers process speech and text under their own data policies. Stopping capture retains already committed material until cleanup.
- While the API runs, maintenance removes sessions and dependent data `RETENTION_DAYS` after invitation creation. Sessions that consented under the earlier 24-hour disclosure keep that limit. It also removes unreferenced personalized snapshots. Reusable templates, external logs and provider records have separate lifecycles.
- The public example uses bundled synthetic data. Public diagrams are static. Only aggregate measurements are fetched by the architecture page.

## Project layout and diagram maintenance

| Path | Contents |
| --- | --- |
| [backend/api.py](backend/api.py) · [backend/core.py](backend/core.py) | HTTP contracts, session lifecycle, database tables and transactions |
| [backend/drafting.py](backend/drafting.py) · [backend/policy.py](backend/policy.py) · [backend/llm.py](backend/llm.py) | Resume processing, question generation, branching, rating and quote checks |
| [backend/workers/](backend/workers/) · [backend/migrations/](backend/migrations/) | Voice dispatch, evaluation loop and schema migrations |
| [frontend/app/](frontend/app/) | Next.js routes, builder, scorecard, audio measurements and styles |
| [frontend/public/diagrams/](frontend/public/diagrams/) | Shared full-resolution PNGs for this file and [the architecture page](frontend/app/architecture/page.tsx) |
| [fixtures/](fixtures/) · [tests/](tests/) | Seed questions, synthetic examples and regression tests |
| [scripts/](scripts/) | Model checks, preview tooling, PostgreSQL reset and diagram generation |
| [compose.yaml](compose.yaml) · [deploy/](deploy/) | Services, profiles, persistent volumes and HTTPS routing |
| [docs/](docs/) · `runtime/` | Original planning material and ignored local working data, respectively |

Mermaid blocks above are editable directly in this file. Open the PNG links for full resolution in viewers without Mermaid support. The PNGs are separate, annotated views generated by [scripts/render-diagrams.mjs](scripts/render-diagrams.mjs). With Node and `rsvg-convert` from librsvg installed, run `node scripts/render-diagrams.mjs` from the root. Check all three images and update the corresponding Mermaid and page explanations if the architecture changes.
