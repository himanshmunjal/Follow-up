import hashlib
import json
import os
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import RLock

from dotenv import load_dotenv
from fastapi import HTTPException
from sqlalchemy import (
    JSON,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    case,
    create_engine,
    delete,
    event,
    func,
    insert,
    or_,
    select,
    update,
)
from sqlalchemy import (
    Column as C,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from backend import llm
from backend.paths import FIXTURES, ROOT, RUNTIME
from backend.policy import (
    CLOSING_SECONDS,
    RESTATE,
    answered,
    asks_repeat,
    asks_stop,
    bridge,
    declines,
    quick,
    route,
)
from backend.policy import local as local_intent

load_dotenv(ROOT / ".env")

env = os.getenv
seed = json.loads((FIXTURES / "backend-screen.json").read_text())
voice = env("MODE") == "voice"
if not env("DATABASE_URL"):
    RUNTIME.mkdir(exist_ok=True)
url = env("DATABASE_URL", f"sqlite:///{RUNTIME / 'interview.db'}")
# Heroku supplies postgres://, which SQLAlchemy does not accept.
if url.startswith("postgres://"):
    url = url.replace("postgres://", "postgresql+psycopg://", 1)
local = url.startswith("sqlite")
# Each voice job is its own process, so keep per-process pools small there.
engine = create_engine(
    url,
    pool_pre_ping=True,
    **(
        {}
        if local
        else dict(
            pool_size=int(env("DB_POOL_SIZE") or 5),
            max_overflow=int(env("DB_MAX_OVERFLOW") or 5),
        )
    ),
)


def days(name, default):
    """Read a positive number of days. Blank values use the default."""
    value = float(env(name) or default)
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


DAY = 86400
RETENTION_DAYS = days("RETENTION_DAYS", 30)
INVITE_DAYS = min(days("INVITE_DAYS", 7), RETENTION_DAYS)
SAMPLES = 50
# Give each deployment its own name when several share one LiveKit project.
AGENT_NAME = env("AGENT_NAME") or "interviewer"
lock = RLock()
if local:

    @event.listens_for(engine, "connect")
    def enable_fk(db, _):
        db.execute("PRAGMA foreign_keys=ON")


meta = MetaData()
doc = JSON().with_variant(JSONB, "postgresql")
roles = Table(
    "interviews",
    meta,
    C("id", String, primary_key=True),
    C("owner", String),
    C("rubric", doc),
)
sessions = Table(
    "sessions",
    meta,
    C("id", String, primary_key=True),
    C("role", ForeignKey("interviews.id")),
    C("ref", String),
    C("invite", String, unique=True),
    C("cookie", String, unique=True),
    C("created", Float),
    C("state", doc),
)


def child():
    return C("sid", ForeignKey("sessions.id", ondelete="CASCADE"), primary_key=True)


turns = Table(
    "turns", meta, child(), C("id", Integer, primary_key=True), C("data", doc)
)
jobs = Table(
    "jobs",
    meta,
    child(),
    C("revision", Integer, primary_key=True),
    C("lease", Float),
    C("tries", Integer),
    C("result", doc, nullable=True),
)
Index("jobs_lease", jobs.c.lease)
quotes = Table(
    "evidence",
    meta,
    child(),
    C("turn", Integer, primary_key=True),
    C("start", Integer, primary_key=True),
    C("end", Integer),
    ForeignKeyConstraint(
        ["sid", "turn"], ["turns.sid", "turns.id"], ondelete="CASCADE"
    ),
)
reviews = Table(
    "reviews", meta, child(), C("at", Float, primary_key=True), C("record", doc)
)


@contextmanager
def tx():
    if local:
        lock.acquire()
    try:
        with engine.begin() as db:
            yield db
    finally:
        if local:
            lock.release()


def require(ok, code=409):
    if not ok:
        raise HTTPException(
            code, "Unavailable or expired. Refresh and check your access."
        )


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def uid():
    return secrets.token_urlsafe(24)


def read(db, sid, lock=True):
    query = select(sessions).where(sessions.c.id == sid)
    row = db.execute(query.with_for_update() if lock else query).first()
    require(row, 404)
    return row.state, db.scalar(select(roles.c.rubric).where(roles.c.id == row.role))


def save(db, s):
    db.execute(update(sessions).where(sessions.c.id == s["id"]).values(state=s))


def history(db, sid):
    return list(
        db.scalars(select(turns.c.data).where(turns.c.sid == sid).order_by(turns.c.id))
    )


def finish(db, s, why):
    if s["status"] not in ("Active", "Closing"):
        return
    if s.get("pending"):
        change(db, s["id"], s["pending"], quality="incomplete")
    s.update(status="Processing", end=why, finished=time.time(), pending=None)
    db.execute(
        insert(jobs).values(
            sid=s["id"], revision=s["seq"], lease=0, tries=0, result=None
        )
    )
    save(db, s)


def field(name):
    return sessions.c.state[name]


def issued():
    """When the current invitation was issued. Reissued links restart the window."""
    return func.coalesce(field("invited").as_float(), sessions.c.created)


def sample(s, kind, values):
    """Keep a bounded number of numeric samples on the session."""
    kept = s.setdefault(kind, [])
    kept.extend(values[: max(0, SAMPLES - len(kept))])


def tick(db, s, beat=False, now=None):
    now = now or time.time()
    if s["status"] == "Closing" and now >= s["deadline"]:
        finish(db, s, "Completed")
    if s["status"] != "Active":
        return
    dt = max(0, now - s["tick"])
    lost = max(0, now - max(s["tick"], s["beat"] + 6))
    s["pause"] -= lost
    s["left"] -= dt - lost
    s["tick"] = now
    if beat:
        s["beat"] = now
    if s["pause"] <= 0:
        finish(db, s, "Interrupted")
    # The voice worker uses the closing reserve to save speech and say goodbye.
    elif s["left"] <= (0 if s.get("voice") else CLOSING_SECONDS):
        finish(db, s, "Time limit")
    save(db, s)


def prompt(db, s, words):
    s["seq"] += 1
    s.update(prompt=words, delivery="uncertain")
    add(db, s, "interviewer", words, "uncertain")


def add(db, s, speaker, text, quality, **extra):
    data = dict(
        id=s["seq"],
        speaker=speaker,
        text=text,
        quality=quality,
        question=s["index"],
        at=time.time(),
        seconds=round(s.get("duration", 360) - s["left"], 1),
        **extra,
    )
    db.execute(insert(turns).values(sid=s["id"], id=s["seq"], data=data))


def change(db, sid, n, **attrs):
    where = (turns.c.sid == sid) & (turns.c.id == n)
    t = db.scalar(select(turns.c.data).where(where))
    require(t, 404)
    db.execute(update(turns).where(where).values(data={**t, **attrs}))


def begin(db, s, r):
    now = time.time()
    s.update(
        status="Active",
        tick=now,
        beat=now,
        duration=r["duration_seconds"],
        left=r["duration_seconds"],
        asked=[],
        pause=90,
        seq=0,
        index=0,
        used=[],
        generation=0,
        pending=None,
    )
    count = len(r["questions"])
    topic = "question" if count == 1 else "questions"
    s["ask"] = r["questions"][0]["ask"]
    prompt(
        db,
        s,
        f"I’m an AI interviewer. We have {r['duration_seconds'] // 60} minutes for {count} core {topic} and possible follow-ups. You can interrupt me, ask me to repeat, or say skip. "
        + ("Here is the question. " if count == 1 else "Let's start with question 1. ")
        + s["ask"],
    )
    save(db, s)


def submit(sid, seq, text, generation=0, repeat=False, kind=None, ready=None, **extra):
    """Commit a candidate turn, then analyze it. Kind skips the classifier."""
    kind = "repeat" if repeat else kind
    with tx() as db:
        s, r = read(db, sid)
        tick(db, s)
        if s["status"] != "Active":
            return
        require(s["generation"] == generation and s["seq"] == seq and not s["pending"])
        s["seq"] += 1
        quality = "control" if kind in ("repeat", "silence") else "pending"
        add(
            db,
            s,
            "candidate",
            text,
            quality,
            **({"kind": kind} if kind else {}),
            **extra,
        )
        s["pending"] = s["seq"]
        s["draft"] = ""
        s["analysis_started"] = time.time()
        save(db, s)
    resolve(sid, generation, ready)


def extend(sid, generation, text):
    """Add speech that belongs to the latest candidate turn.

    Returns False when there is no such turn, so the caller can submit normally.
    """
    with tx() as db:
        s, _ = read(db, sid)
        if s["status"] != "Active" or s["generation"] != generation:
            return True
        t = next(
            (t for t in reversed(history(db, sid)) if t["speaker"] == "candidate"), None
        )
        if t and t["id"] == s["pending"] and t.get("kind") == "silence":
            # The candidate began to answer as the silence check-in fired.
            change(db, sid, t["id"], text=text, quality="pending", kind=None)
            s["draft"] = ""
            save(db, s)
            return True
        answers = ("clear", "pending", "disputed")
        if not t or t["quality"] not in answers or (s["pending"] or t["id"]) != t["id"]:
            return False
        change(db, sid, t["id"], text=t["text"] + " " + text)
        s["draft"] = ""
        save(db, s)
        return True


def checked(a, text):
    """Confirm labels that could cost the candidate a question or the interview."""
    if a.intent == "stop" and not asks_stop(text):
        a = llm.Analysis(
            intent="pass" if declines(text) else "answer", coverage="none", gaps=[]
        )
    if a.intent == "repeat" and not asks_repeat(text):
        a = llm.Analysis(intent="answer", coverage="none", gaps=[])
    if a.intent == "pass" and len(text.split()) > 6 and not declines(text):
        # Only "end the interview" is clear enough to overrule the model here.
        if len(text.split()) <= 15 and asks_stop(text):
            return llm.Analysis(intent="stop", coverage="none", gaps=[])
        a = llm.Analysis(intent="answer", coverage="partial", gaps=[])
    return a


# Analyses started while the candidate paused, by session and prompt number.
ahead = {}
thinking = ThreadPoolExecutor(4)  # A newer answer must not wait for an older one.


def prepare(sid, generation, text):
    """Start reading an answer before it is certain that it has finished."""
    with tx() as db:
        s, r = read(db, sid, lock=False)
        if s["status"] != "Active" or s["pending"] or s["generation"] != generation:
            return
        records = [t for t in history(db, sid) if t["question"] == s["index"]]
    q = r["questions"][s["index"]]
    args = q, records, dict(text=text), s["used"], s.get("asked", [])
    ahead.clear()  # A voice worker process serves one interview.
    ahead[sid, s["seq"]] = text, thinking.submit(classify, *args)


def complete(sid, seq, text):
    """The early analysis has finished and found nothing missing in this answer."""
    known, work = ahead.get((sid, seq), (None, None))
    if not work or known != text or not work.done() or work.exception():
        return False
    a, failed = work.result()
    return not failed and a.intent == "answer" and a.coverage == "complete"


def prepared(sid, last):
    """The result for exactly this answer, or None if its text has changed."""
    text, work = ahead.pop((sid, last["id"] - 1), (None, None))
    if work and text == last["text"] and not last.get("kind"):
        a, failed = work.result()
        return None if failed else (a, False)


def classify(q, records, last, used, asked):
    """Return an analysis and whether the model failed."""
    kind = last.get("kind") or quick(last["text"], used[-1] if used else None)
    if kind:
        return local_intent(kind), False
    available = [p for p in q["probes"] if p["gap"] not in asked]
    for attempt in range(2):
        try:
            a = llm.analyze(
                {**q, "probes": available},
                [{"speaker": t["speaker"], "text": t["text"]} for t in records],
                last["text"],
                attempt,
            )
            return checked(a, last["text"]), False
        except Exception as exc:
            print("analysis", type(exc).__name__, flush=True)
    # Keep the answer as evidence and advance without an optional follow-up.
    return llm.Analysis(intent="answer", coverage="partial", gaps=[]), True


def resolve(sid, generation, ready=None):
    """Analyze the pending turn. Ready returns False if the candidate resumed."""
    with tx() as db:
        s, r = read(db, sid)
        if not s["pending"] or s["generation"] != generation:
            return
        q = r["questions"][s["index"]]
        records = [t for t in history(db, sid) if t["question"] == s["index"]]
        last = records[-1]
        used, asked = s["used"], s.get("asked", [])
    before = time.monotonic()
    a, error = prepared(sid, last) or classify(q, records[:-1], last, used, asked)
    if ready and not ready():
        return
    with tx() as db:
        s, r = read(db, sid)
        tick(db, s)
        if s["pending"] != last["id"] or generation != s["generation"]:
            return
        current = history(db, sid)[-1]
        if current["text"] != last["text"]:
            return
        action, words, gap = route(
            q,
            s["index"],
            s["left"],
            s["used"],
            a,
            total=len(r["questions"]),
            duration=r["duration_seconds"],
            max_probes=r.get("max_probes_per_question", 1),
            asked=s.get("asked", []),
        )
        # Keep the words as evidence unless the whole turn was a command.
        told = quick(last["text"], used[-1] if used else None)
        mixed = told != a.intent and (
            a.intent in ("pass", "skip", "stop")
            or (a.intent == "repeat" and answered(last["text"], q["ask"]))
        )
        quality = "clear" if a.intent == "answer" or mixed else a.intent
        if current["quality"] in ("disputed", "control"):
            quality = current["quality"]
        change(
            db,
            sid,
            last["id"],
            action=action,
            gap=gap,
            left=int(s["left"]),
            model_error=error,
            model_ms=round((time.monotonic() - before) * 1000),
            coverage=a.coverage,
            quality=quality,
        )
        s["pending"] = None
        s["used"].append(action)
        reply = getattr(a, "reply", "")
        if action == "STOP":
            return finish(db, s, "Stopped" if a.intent == "stop" else "Time limit")
        if action == "NEXT":
            if s["index"] + 1 >= len(r["questions"]):
                s.update(status="Closing", deadline=time.time() + 15)
                save(db, s)
                return
            s["index"] += 1
            s["used"] = []
            s["asked"] = []
            s["ask"] = r["questions"][s["index"]]["ask"]
            count = len(r["questions"])
            words = bridge(a.intent, reply, s["index"] - 1, count) + s["ask"]
        elif action == "PROBE":
            s.setdefault("asked", []).append(gap)
            s["ask"] = getattr(a, "followup", "") or words
            # A reworded follow-up already refers to the answer.
            words = s["ask"] if s["ask"] != words else f"{reply} {words}".strip()
        elif action in RESTATE:
            words += s["ask"]
        prompt(db, s, words)
        save(db, s)


def conclude(sid, generation, text="", complete=True):
    """End capture at the time limit and keep speech that was not yet committed."""
    with tx() as db:
        s, _ = read(db, sid)
        if s["status"] != "Active" or s["generation"] != generation:
            return
        if text and not s["pending"]:
            s["seq"] += 1
            quality = quick(text) or ("clear" if complete else "incomplete")
            add(db, s, "candidate", text, quality)
        elif text:
            t = next(t for t in history(db, sid) if t["id"] == s["pending"])
            change(db, sid, t["id"], text=t["text"] + " " + text)
        s["draft"] = ""
        finish(db, s, "Time limit")


def purge():
    """Delete sessions after the retention period disclosed to the candidate."""
    # Consents recorded before configurable retention promised 24 hours.
    keep = func.coalesce(
        field("retention_days").as_float(),
        case((field("consent").as_float().is_not(None), 1.0), else_=RETENTION_DAYS),
    )
    with tx() as db:
        db.execute(
            delete(sessions).where(sessions.c.created + keep * DAY <= time.time())
        )
        drop_unused(db)


def drop_unused(db):
    """Remove candidate-specific questions once their sessions are gone."""
    db.execute(
        delete(roles).where(
            roles.c.id.like("personal-%"),
            ~select(sessions.c.id).where(sessions.c.role == roles.c.id).exists(),
        )
    )


def erase(sid):
    """Delete one candidate's session. Child records go with it."""
    with tx() as db:
        read(db, sid)
        db.execute(delete(sessions).where(sessions.c.id == sid))
        drop_unused(db)


def sweep():
    """Recover sessions that nobody is advancing. Healthy sessions are skipped."""
    status = field("status").as_string()
    with tx() as db:
        ids = list(
            db.scalars(
                select(sessions.c.id).where(
                    or_(
                        status == "Closing",
                        (status == "Active")
                        & or_(
                            field("beat").as_float() < time.time() - 6,
                            field("pending").as_integer().is_not(None) & (not voice),
                        ),
                    )
                )
            )
        )
    for sid in ids:
        with tx() as db:
            s, _ = read(db, sid)
            tick(db, s)
            pending = (
                s["pending"]
                if not voice and time.time() - s.get("analysis_started", 0) > 6
                else None
            )
        if pending:
            resolve(sid, 0)


# Seconds to wait after each failed scoring attempt. Provider limits last a minute.
RETRY_DELAYS = (3, 10, 30, 60, 60)


def evaluate_one():
    with tx() as db:
        job = db.execute(
            select(jobs)
            .where(jobs.c.lease < time.time())
            .with_for_update(skip_locked=True)
            .limit(1)
        ).first()
        if not job:
            return False
        sid = job.sid
        s, r = read(db, sid)
        db.execute(
            update(jobs)
            .where(jobs.c.sid == sid)
            .values(
                tries=job.tries + 1,
                lease=time.time() + max(150, 30 + len(r["questions"]) * 22),
            )
        )
        records = history(db, sid)
        # Ratings that an earlier attempt of this job already completed.
        done = (job.result or {}).get("partial") or [None] * len(r["questions"])

    def assess(item):
        i, q = item
        if done[i]:
            return done[i]
        answers = [
            t for t in records if t["question"] == i and t["speaker"] == "candidate"
        ]
        try:
            return llm.evaluate(q, answers, r["rules"])
        except Exception as exc:
            print("evaluation", type(exc).__name__, flush=True)
            return None

    workers = min(int(env("EVAL_CONCURRENCY") or 4), len(r["questions"]))
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = list(pool.map(assess, enumerate(r["questions"])))
    if None in results and job.tries < len(RETRY_DELAYS):
        with tx() as db:
            db.execute(
                update(jobs)
                .where(jobs.c.sid == sid, jobs.c.tries == job.tries + 1)
                .values(
                    lease=time.time() + RETRY_DELAYS[job.tries],
                    result=dict(partial=results),
                )
            )
        return True
    results = [
        x or dict(level=None, reason="Evaluator unavailable", quotes=[])
        for x in results
    ]
    with tx() as db:
        s, _ = read(db, sid)
        if (
            s["status"] != "Processing"
            or db.scalar(select(jobs.c.tries).where(jobs.c.sid == sid)) != job.tries + 1
        ):
            return True
        db.execute(delete(quotes).where(quotes.c.sid == sid))
        for result in results:
            for e in result["quotes"]:
                stmt = (sqlite_insert if local else pg_insert)(quotes)
                db.execute(
                    stmt.values(
                        sid=sid, turn=e["turn"], start=e["start"], end=e["end"]
                    ).on_conflict_do_nothing()
                )
        report = dict(
            items=results,
            model=env("EVAL_MODEL"),
            version=llm.VERSION,
            revision=job.revision,
        )
        db.execute(
            update(jobs).where(jobs.c.sid == sid).values(result=report, lease=1e12)
        )
        s.update(
            status="Needs review"
            if any(x["level"] is None or x.get("left_out") for x in results)
            or s["end"] != "Completed"
            else "Ready",
            ready=time.time(),
        )
        save(db, s)
    return True


def reevaluate(db, s):
    """Queue a fresh assessment of the same transcript. Human reviews are kept."""
    changed = db.execute(
        update(jobs)
        .where(jobs.c.sid == s["id"])
        .values(lease=0, tries=0, result=None)
    )
    require(changed.rowcount == 1)
    s["status"] = "Processing"
    s["finished"] = time.time()
    save(db, s)
