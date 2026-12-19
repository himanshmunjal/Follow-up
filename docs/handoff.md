# Handoff: Follow-up (AI voice interviewer)

Written 19 December 2026. Read this first, then `docs/project.txt` (the brief), `README.md` (full reference) and `decision.md` (61 numbered decisions with reasons).

## 1. Goal

Hiring take-home for a Full-Stack + AI Engineer role. Build a platform that runs structured first-round voice interviews and produces evaluations a hiring manager can trust. The project plan's target date is **20 December 2026**.

| Deliverable | State |
| --- | --- |
| Working app | Runs locally in Docker |
| `/architecture` page with diagrams | Done |
| GitHub repo URL | **Not started.** The folder is not a git repository |
| Live URL | **Not started.** A Caddy `public` profile exists but has never been tested |
| Demo video, 3–5 minutes, including a real interview | **Not started** |

The brief stresses natural conversation, recovery from refreshes and redeploys, evaluations backed by what was said, resistance to gaming, and pragmatic scope. It asks for Gnani speech models and allows any LLM.

## 2. Where things stand

- The Docker stack is running and contains the latest code, including the fixes from section 5.
- All 94 tests passed on SQLite and PostgreSQL 16: 15 app, 2 documentation, 49 regression, 28 voice.
- **The latest fixes have not been through a full spoken interview.** The user was asked to create a new interview and answer in their own voice. That result is the next thing to find out.

## 3. How it works

| Part | Location |
| --- | --- |
| API, sign-in, invitations, consent, reports | `backend/api.py` |
| Tables, session state, turns, evaluation jobs | `backend/core.py` |
| Turn rules, spoken commands, wording checks | `backend/policy.py` |
| Live analysis, scoring, quote verification | `backend/llm.py` |
| Question drafting from role, job description, resume, duration | `backend/drafting.py` |
| LiveKit voice worker and turn-taking | `backend/workers/voice.py` |
| Recruiter workspace, builder, comparison, candidate room | `frontend/app/` |

Stack: Next.js 16, React 19, FastAPI, PostgreSQL 16, LiveKit Agents with LiveKit Cloud, Gnani speech to text, Gnani text to speech (`timbre-v2.5`), Docker Compose.

### One spoken turn

1. Silence ends an answer, counted from the last sound: 1.4 s normally, 1.0 s after a complete command or complete answer, 2.9 s after fewer than six words or an unfinished clause.
2. Analysis starts during that pause (`core.prepare`) and is reused if the text does not change.
3. `policy.quick` handles whole-utterance commands without a model: repeat, skip, stop, "I can't answer this", requests for time.
4. Otherwise Gnani Evon returns intent, a short acknowledgement and a reworded follow-up. Groq chooses the follow-up in parallel and takes over if Gnani fails.
5. `core.checked` and `policy.safe_reply` / `safe_followup` check the model's labels and wording. Python's `route` decides what happens next.
6. The turn is saved before the next prompt is spoken. A worker generation number rejects stale writers.

### Rules to keep

- Core questions are spoken exactly as approved. This keeps candidates comparable.
- The model may never give hints, judge, or answer. Acknowledgements reuse only the candidate's words and begin "I heard that you…".
- Ending the interview needs clear wording and a spoken confirmation.
- The evaluator needs a quote that exists in the transcript. A person makes the hiring decision. There is no ranking or total score.
- Comparison works only for candidates invited from the same **role template**. A resume-specific interview returns 409.

## 4. Models and limits (measured here)

| Use | Model | Notes |
| --- | --- | --- |
| Conversation | Gnani `evon-v3.5` | Must send `reasoning_effort: "none"`. About 0.45 s, against 3–14 s with thinking. Small reasoning budgets gave no usable answer. Limit: 5 requests per second, burst 10 |
| Follow-up choice, backup | Groq `openai/gpt-oss-20b` | Right on 10 of 14 comparable cases, Evon on 6. Free plan: 10 requests a minute and **100 a day** |
| Scoring | Groq `openai/gpt-oss-120b` | Separate worker |
| Drafting | Gnani `evon-v3.5` with thinking | 22–36 s for a six-minute interview |

When Groq's limit is reached, logs show `second opinion HTTPStatusError` and Evon chooses the follow-up. Interviews still work. Avoid heavy testing just before recording the demo.

`GNANI_LIVE_MODEL` is not set in `.env`, so it uses the default `evon-v3.5`. `off` uses only the `LIVE_*` model.

## 5. Recent problems and fixes

| Problem | Fix |
| --- | --- |
| Interviewer never joined | Gnani retired `timbre-v2.0`. Now `timbre-v2.5` |
| No transition between questions | Announces "Let's start with question 1", "Let's move to question 2" |
| "I can't answer this" led to "end the interview?" | Skips to the next question |
| Job description missing | Added to the builder, API and drafting prompt |
| Words cut off by a reload were taken as a finished answer | Kept as a draft, followed by "Welcome back. Please carry on" |
| "Please repeat" after a reload was added to the answer | Repeats the question and keeps the half answer |
| User cut off at "can you please" | Longer silence limits |
| "Give me five minutes" treated as unclear, then skipped | Recognized as a request for time. Unclear audio gets two repeats and two check-ins |
| "You would left join…" sounded like the interviewer answering | "I heard that you would…", at most 12 words |
| Gnani copied placeholder scoring such as "strong reasoning" | Rejected and retried once |

### What real runs have shown

- One interview and then two more ran end to end in the user's Chrome, using a computer voice in place of the microphone. All three completed with reports.
- Comparison was shown with made-up Candidate A (2, 2, 2) and Candidate B (0, 0, 1). Their template is **Data Analyst · Template**. Its scoring was written by hand.
- Interruption worked. The app measured 220 ms to stop.
- The goodbye played.
- The user thought the interviewer was answering its own questions. It was the test's computer voice, which had replaced their microphone. **Tell the user clearly before taking over the microphone, or let them speak.**
- The user's own microphone has worked in their earlier interview and in one short phrase during the tests.

## 6. Known gaps, most important first

1. **Reply delay is about 2.5–3.2 s** in `scripts/live_check.py` against a 1.5 s target, down from 3.4 s. The thinking pause is 1.4 s of it. The next step is to generate speech before the pause ends. Do not shorten the silence limits without care, because the user was being cut off.
2. A full interview with a real voice on laptop speakers, including echo, on the latest code.
3. Agent restart was tested live with a simulated candidate: 10–12 s of silence and no lost words. It has not been tested with a person in a browser.
4. The `public` Caddy profile and any hosted deployment.
5. Follow-ups sometimes assume something the candidate did not say, such as "the dashboard's key takeaways".
6. Drafted scoring varies in quality. The recruiter should review it before approval.
7. Creating a comparable template needs text in the experience field even when only the job description matters. Making the resume optional when there is a job description was considered but not built.

## 7. Commands

Run from the project root.

```sh
# Start or update everything
docker compose --profile voice up -d --build
docker compose --profile voice logs --tail=20 agent   # wait for "registered worker"

# Investigate
docker compose --profile voice logs --tail=80 agent api evaluator

# Tests (the voice tests also need 'livekit-agents[gnani,silero]~=1.9')
python3 -m venv .venv && source .venv/bin/activate
python3 -m pip install -r backend/requirements.txt 'livekit-agents[gnani,silero]~=1.9'
python3 -B -m unittest discover -s tests -v

# Diagrams (needs rsvg-convert)
node scripts/render-diagrams.mjs
```

The app is at `http://localhost:3000`. Old interviews keep the questions they were created with, so create a new one after changing drafting.

To see what an interview heard, read the `turns` table. It holds each line with its speaker, quality, action and timing:

```sh
docker exec gnani-db-1 psql -U postgres -d interviews -At -F ' | ' -c \
  "select s.ref, t.data->>'id', t.data->>'speaker', t.data->>'quality', t.data->>'action', t.data->>'text'
   from turns t join sessions s on s.id = t.sid order by s.created desc, t.id limit 40"
```

`scripts/reset-database.sh` deletes all interviews. Do not run it without asking.

## 8. Working notes

- `.env` holds real keys. Never print it. Its `PROCESSORS` text is shown to candidates, so update it whenever a provider's role changes.
- If a hosted copy shares the laptop's LiveKit project, give it a different `AGENT_NAME`, or each can receive the other's interviews.
- `tests/test_documentation.py` fails if the README API table and the routes differ. Update both.
- The page's security policy blocks `eval`. The frontend image builds in Docker, and there is no local `node_modules`.
- Decisions made with the user: no camera, record tab switches and reloads instead of ending the interview, allow any audio device, use Gnani's LLM for the conversation, draft from role, job description, projects and duration.
- The user wants plain-language updates and works from the Docker stack. They sign in as the recruiter themselves.
- The user has not asked for a commit or push. `.gitignore` already excludes `.env`, `runtime/` and `__pycache__/`. Check the staged files before the first commit anyway.

## 9. Suggested next steps

1. Ask how the user's own spoken interview went, and read its turns if something went wrong.
2. Reduce the reply delay and measure it again.
3. Test an agent restart during a live interview.
4. Create the GitHub repository, with the user's approval.
5. Deploy, then test one interview on the live URL.
6. Record the demo: create the interview from a job description, show a real interview with a follow-up, a skip and a refresh, then the report, comparison and `/architecture`.
