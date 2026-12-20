import asyncio
import base64
import hashlib
import hmac
import json
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import date, time as daytime, timedelta
from typing import Literal

from fastapi import Depends, FastAPI, Request, Response, UploadFile, HTTPException
from fastapi import Form as FormField
from fastapi.responses import StreamingResponse
from backend import bulk, drafting, mail
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.core import (
    AGENT_NAME,
    DAY,
    INVITE_DAYS,
    RETENTION_DAYS,
    begin,
    change,
    delete,
    digest,
    drop_unused,
    erase,
    engine,
    env,
    evaluate_one,
    finish,
    func,
    history,
    insert,
    issued,
    jobs,
    local,
    meta,
    purge,
    read,
    reevaluate,
    require,
    reviews,
    roles,
    sample,
    save,
    secrets,
    seed,
    select,
    sessions,
    submit,
    sweep,
    tick,
    time,
    turns,
    tx,
    uid,
    update,
    voice,
)
from backend.summary import integrity, overview, quality, spread


async def maintain():
    cleaned = float("-inf")
    while True:
        try:
            await asyncio.to_thread(sweep)
            if time.monotonic() - cleaned > 60:
                await asyncio.to_thread(purge)
                cleaned = time.monotonic()
            if local:
                await asyncio.to_thread(evaluate_one)
        except Exception as exc:
            print("maintenance", type(exc).__name__)
        await asyncio.sleep(2)


@asynccontextmanager
async def lifespan(app):
    if local:
        meta.create_all(engine)
    task = asyncio.create_task(maintain())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
origin = env("ORIGIN", "http://localhost:3000")
secure = origin.startswith("https:")
password = env("RECRUITER_PASSWORD", "")


def cookie(res, name, value, age=86400):
    res.set_cookie(
        name,
        value,
        max_age=age,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/api",
    )


MAX_BODY = 3 * 1024 * 1024


@app.middleware("http")
async def headers(req: Request, next_handler):
    # FastAPI parses bodies before it checks the cookie, so limit them here.
    if "transfer-encoding" in req.headers:
        return Response(status_code=411)
    size = req.headers.get("content-length", "0")
    if not size.isdecimal() or int(size) > MAX_BODY:
        return Response(status_code=413)
    if req.method != "GET" and req.headers.get("origin", origin) != origin:
        return Response(status_code=403)
    res = await next_handler(req)
    res.headers["Cache-Control"] = "no-store"
    res.headers["Referrer-Policy"] = "no-referrer"
    return res


# A slow derivation, so a leaked cookie does not allow fast password guessing.
signing_key = hashlib.scrypt(
    password.encode(), salt=b"follow-up-staff", n=2**14, r=8, p=1
)


def sign(at):
    return hmac.digest(signing_key, at.encode(), "sha256").hex()


def recruiter(req: Request):
    at, _, mac = req.cookies.get("staff", "").partition(".")
    require(
        password
        and at.isdecimal()
        and len(at) <= 12
        and int(at) > time.time()
        and secrets.compare_digest(mac, sign(at)),
        401,
    )


class Login(BaseModel):
    password: str


FAILURES = 8
WINDOW = 300
failures = defaultdict(deque)


def client(req: Request):
    """The address seen by the nearest proxy. Earlier entries can be forged."""
    forwarded = req.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return forwarded or (req.client.host if req.client else "unknown")


def recent_failures(who):
    now = time.monotonic()
    for key in [k for k, v in failures.items() if not v or v[-1] < now - WINDOW]:
        failures.pop(key, None)
    attempts = failures[who]
    while attempts and attempts[0] < now - WINDOW:
        attempts.popleft()
    return attempts


@app.post("/api/login")
async def login(body: Login, req: Request, res: Response):
    # Runs on the event loop, so attempts from one process cannot race.
    attempts = recent_failures(client(req))
    if len(attempts) >= FAILURES:
        raise HTTPException(429, "Too many attempts. Try again in five minutes.")
    ok = password and secrets.compare_digest(body.password.encode(), password.encode())
    if not ok:
        attempts.append(time.monotonic())
    require(ok, 401)
    attempts.clear()
    at = str(int(time.time() + 28800))
    cookie(res, "staff", at + "." + sign(at), 28800)


@app.post("/api/logout")
def logout(res: Response):
    cookie(res, "staff", "", 0)


class Form(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True, str_min_length=1, str_max_length=2000, extra="forbid"
    )


class Probe(Form):
    gap: str = Field(pattern=r"^[a-z0-9_]+$")
    when: str
    ask: str


class Question(Form):
    id: str
    criterion: str
    ask: str
    anchors: dict[str, str]
    probes: list[Probe] = Field(min_length=2, max_length=3)


class Role(Form):
    role: str
    duration_minutes: drafting.Minutes = 6
    questions: list[Question] = Field(min_length=1, max_length=60)

    @model_validator(mode="after")
    def check(self):
        if (
            len(self.questions) > self.duration_minutes
            or any(
                len({p.ask.casefold() for p in q.probes}) != len(q.probes)
                for q in self.questions
            )
            or len({q.id for q in self.questions}) != len(self.questions)
            or len({q.ask.casefold() for q in self.questions}) != len(self.questions)
            or any(set(q.anchors) != {"0", "1", "2"} for q in self.questions)
            or len({p.gap for q in self.questions for p in q.probes})
            != sum(len(q.probes) for q in self.questions)
        ):
            raise ValueError("Check anchors, question IDs and gap codes")
        return self

    def snapshot(self):
        return {
            **seed,
            **self.model_dump(exclude={"ref", "email"}),
            "duration_seconds": self.duration_minutes * 60,
            "max_probes_per_question": 3,
            "rules": [r for r in seed["rules"] if "technical probe" not in r]
            + [
                "Use each applicable approved follow-up at most once while time permits."
            ],
        }


staff = [Depends(recruiter)]


@app.post("/api/resume", dependencies=staff)
def resume(file: UploadFile):
    return drafting.extract(file)


@app.post("/api/draft", dependencies=staff)
def draft(body: drafting.DraftRequest):
    return drafting.generate(body)


DRAFT_WAIT = 20


@app.post("/api/draft/batch", dependencies=staff)
async def draft_batch(body: drafting.BatchRequest):
    task = asyncio.create_task(asyncio.to_thread(drafting.generate_batch, body))
    await asyncio.wait({task}, timeout=DRAFT_WAIT)
    if task.done():
        return task.result()

    async def stream():
        # Heroku drops a request that sends nothing for 30 seconds. JSON allows
        # leading spaces, so send them until the draft is ready.
        while not task.done():
            yield b" "
            await asyncio.wait({task}, timeout=10)
        try:
            result = task.result()
        except HTTPException as exc:
            result = {"error": exc.detail, "status": exc.status_code}
        except Exception as exc:
            print("draft", type(exc).__name__, flush=True)
            result = {"error": "Drafting failed. Try again.", "status": 500}
        yield json.dumps(result).encode()

    return StreamingResponse(stream(), media_type="application/json")


@app.post("/api/roles", dependencies=staff)
def publish(body: Role):
    rid = uid()
    with tx() as db:
        db.execute(
            insert(roles).values(id=rid, owner="recruiter", rubric=body.snapshot())
        )
    return rid


class Contact(Form):
    # The only address that can open the invitation.
    email: str | None = Field(default=None, max_length=254)

    @field_validator("email")
    @classmethod
    def valid(cls, value):
        if value is not None and not bulk.EMAIL.fullmatch(value):
            raise ValueError("Check the email address")
        return value


class Invite(Contact):
    ref: str
    role: str


def valid_from(slot=None):
    """Issue time for a link. A booked link lasts until a day after its slot."""
    now = time.time()
    return max(now, slot + DAY - INVITE_DAYS * DAY) if slot else now


# Leaves a week to review the last interviews before records are deleted.
BOOK_DAYS = max(INVITE_DAYS, RETENTION_DAYS - 7)


def create_link(db, rid, ref, email=None):
    token, sid = uid(), uid()
    db.execute(
        insert(sessions).values(
            id=sid,
            role=rid,
            ref=ref,
            invite=digest(token),
            created=time.time(),
            state=dict(id=sid, status="Invited", email=email),
        )
    )
    return origin + "/i/" + token


class Approval(Contact, Role):
    ref: str = Field(max_length=120)


@app.post("/api/approve", dependencies=staff)
def approve(body: Approval):
    rid = "personal-" + uid()
    rubric = {**body.snapshot(), "personalized": True}
    with tx() as db:
        db.execute(insert(roles).values(id=rid, owner="recruiter", rubric=rubric))
        url = create_link(db, rid, body.ref, body.email)
    return {"id": rid, "url": url}


@app.post("/api/invite", dependencies=staff)
def invite(body: Invite):
    with tx() as db:
        rubric = db.scalar(
            select(roles.c.rubric).where(roles.c.id == body.role).with_for_update()
        )
        require(rubric, 404)
        unused = (
            (sessions.c.role == body.role)
            & (sessions.c.ref == body.ref)
            & sessions.c.invite.is_not(None)
            # A reissued link can belong to an interview in progress.
            & (sessions.c.state["status"].as_string() == "Invited")
        )
        # Replacing a link must not silently drop its identity check.
        before = db.scalar(select(sessions.c.state).where(unused)) or {}
        changed = db.execute(delete(sessions).where(unused))
        if rubric.get("personalized") and changed.rowcount != 1:
            raise HTTPException(
                409,
                "This interview belongs to one candidate. Create a new interview for another candidate.",
            )
        return create_link(
            db, body.role, body.ref, body.email or before.get("email")
        )


@app.post("/api/invite/bulk", dependencies=staff)
def invite_bulk(
    file: UploadFile,
    role: str = FormField(),
    count: int = FormField(ge=1, le=bulk.MAX_ROWS),
    replace: bool = FormField(False),
    first: date | None = FormField(None),
    opens: daytime = FormField(daytime(9)),
    closes: daytime = FormField(daytime(17)),
    gap: int = FormField(0, ge=0, le=120),
    zone: int = FormField(0, ge=-720, le=840),
):
    """Create one link per student in an uploaded list, or none at all.

    With a first date, each new link also gets its own time in the sheet.
    """
    people = bulk.students(file, count)
    rows, fresh, stale = [], [], []
    with tx() as db:
        rubric = db.scalar(
            select(roles.c.rubric).where(roles.c.id == role).with_for_update()
        )
        require(rubric, 404)
        if rubric.get("personalized"):
            raise HTTPException(
                409,
                "This interview belongs to one candidate. Create an interview for many candidates first.",
            )
        known = {}
        for sid, ref, unopened, status in db.execute(
            select(
                sessions.c.id,
                sessions.c.ref,
                sessions.c.invite.is_not(None),
                sessions.c.state["status"].as_string(),
            ).where(sessions.c.role == role)
        ):
            if email := bulk.address(ref):
                known.setdefault(email, []).append(
                    (sid, unopened and status == "Invited")
                )
        for name, email in people:
            old = known.get(email.casefold(), [])
            row = dict(name=name, email=email, link="", status="New link")
            rows.append(row)
            if any(not unused for _, unused in old):
                row["status"] = "Already opened, no new link"
                continue
            if old and not replace:
                row["status"] = "Already invited, earlier link still works"
                continue
            stale += [sid for sid, _ in old]
            token, sid = uid(), uid()
            row["link"] = origin + "/i/" + token
            fresh.append(
                dict(
                    id=sid,
                    role=role,
                    ref=bulk.reference(name, email),
                    invite=digest(token),
                    created=time.time(),
                    state=dict(id=sid, status="Invited", email=email, name=name),
                )
            )
        if first:
            times = bulk.slots(
                len(fresh),
                rubric["duration_seconds"] // 60,
                first,
                opens,
                closes,
                gap,
                zone,
                time.time() + BOOK_DAYS * DAY,
            )
            for row, new, slot in zip((r for r in rows if r["link"]), fresh, times):
                ends = slot.pop("ends")
                new["state"].update(slot=ends, invited=valid_from(ends))
                row.update(slot)
        if stale:
            db.execute(delete(sessions).where(sessions.c.id.in_(stale)))
        if fresh:
            db.execute(insert(sessions), fresh)
    return dict(
        rows=rows,
        created=len(fresh),
        # Links are stored only as hashes, so this is the one chance to save them.
        file=base64.b64encode(bulk.workbook(rows, zone if first else None)).decode(),
    )


class Reissue(Form):
    sid: str


@app.post("/api/reissue", dependencies=staff)
def reissue(body: Reissue):
    """Replace the link for an unfinished session and sign out the old browser."""
    token = uid()
    with tx() as db:
        s, _ = read(db, body.sid)
        require(s["status"] in ("Invited", "Consented", "Joining", "Active"))
        s["invited"] = valid_from(s.get("slot"))
        s.pop("gate", None)
        save(db, s)
        db.execute(
            update(sessions)
            .where(sessions.c.id == body.sid)
            .values(invite=digest(token), cookie=None)
        )
    return origin + "/i/" + token


class Identity(Form):
    token: str
    name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=254)


class Redeem(Identity):
    code: str | None = Field(default=None, max_length=12)
    confirm: bool = False


TRIES, LOCK = 5, 900  # Wrong emails or codes before a 15-minute pause.
CODES, CODE_LIFE, CODE_WAIT = 5, 600, 60


def invited(db, token):
    """Lock an unopened invitation. Returns its state and registered email."""
    row = db.execute(
        select(sessions)
        .where(
            sessions.c.invite == digest(token),
            issued() > time.time() - INVITE_DAYS * DAY,
        )
        .with_for_update()
    ).first()
    require(row, 410)
    # Links made before emails were stored separately keep them in the reference.
    return row.state, row.state.get("email") or bulk.address(row.ref)


def locked(gate):
    recent = [at for at in gate.get("wrong", []) if at > time.time() - LOCK]
    gate["wrong"] = recent
    return len(recent) >= TRIES


def mismatch(s, email, body):
    """Count and describe a failed check. The caller saves the count, then raises."""
    gate = s.setdefault("gate", {})
    if locked(gate):
        return 429, "Too many attempts. Try again in 15 minutes."
    if not body.name or not body.email:
        return 422, "Enter your full name and email address."
    if body.email.casefold() != email.casefold():
        gate["wrong"].append(time.time())
        return (
            403,
            "This email does not match the invitation. Use the address you were "
            "invited with, or contact the recruiter.",
        )


@app.post("/api/identify")
def identify(body: Identity):
    """Check who opened the link. Emails a code when mail is configured."""
    code = None
    with tx() as db:
        s, email = invited(db, body.token)
        if not email:
            return dict(code=False)
        problem, now = mismatch(s, email, body), time.time()
        gate = s["gate"]
        if not problem and mail.enabled():
            if now < gate.get("sent", 0) + CODE_WAIT:
                problem = 429, "Wait a minute before asking for another code."
            elif gate.get("codes", 0) >= CODES:
                problem = 429, "Too many codes sent. Ask the recruiter for a new link."
            else:
                code = f"{secrets.randbelow(10**6):06}"
                gate.update(
                    code=digest(body.token + code),
                    sent=now,
                    codes=gate.get("codes", 0) + 1,
                )
        save(db, s)
    if problem:
        raise HTTPException(*problem)
    if code:
        try:
            mail.send(
                email,
                "Your interview code",
                f"Your code is {code}. It works for 10 minutes.\n\n"
                "Enter it on the interview page to start. Do not share it. If you did "
                "not open an interview invitation, ignore this email.\n",
            )
        except Exception as exc:
            print("mail", type(exc).__name__, flush=True)
            with tx() as db:
                s, _ = invited(db, body.token)
                s["gate"].update(sent=0, code=None, codes=s["gate"]["codes"] - 1)
                save(db, s)
            raise HTTPException(
                502, "Could not send the code. Try again or contact the recruiter."
            ) from None
    return dict(code=bool(code))


@app.post("/api/redeem")
def redeem(body: Redeem, res: Response):
    new, now = uid(), time.time()
    with tx() as db:
        s, email = invited(db, body.token)
        problem, check = None, "none"
        if email:
            problem, check = mismatch(s, email, body), "email"
            gate = s["gate"]
            if not problem and not body.confirm:
                problem = 422, "Confirm that you are the invited candidate."
            if not problem and mail.enabled():
                check = "code"
                if not gate.get("code") or now > gate["sent"] + CODE_LIFE:
                    problem = 403, "This code has expired. Ask for a new one."
                elif not secrets.compare_digest(
                    gate["code"], digest(body.token + (body.code or ""))
                ):
                    gate["wrong"].append(now)
                    problem = 403, "That code is not correct. Check the latest email."
        if not problem:
            s.pop("gate", None)
            s["identity"] = dict(
                name=body.name, email=body.email, check=check, at=now
            )
        save(db, s)
        if not problem:
            db.execute(
                update(sessions)
                .where(sessions.c.id == s["id"])
                .values(invite=None, cookie=digest(new))
            )
    if problem:
        raise HTTPException(*problem)
    cookie(res, "candidate", new)


def owned(req: Request):
    """Match the session that belongs to this browser."""
    return (sessions.c.cookie == digest(req.cookies.get("candidate", ""))) & (
        issued() > time.time() - (INVITE_DAYS + 1) * DAY
    )


def candidate(req: Request):
    with tx() as db:
        sid = db.scalar(select(sessions.c.id).where(owned(req)))
        require(sid, 401)
        return sid


@app.get("/api/me")
def me(req: Request):
    # Every open room polls this, so it signs in and loads in one transaction.
    with tx() as db:
        row = db.execute(
            select(sessions.c.id, sessions.c.state, roles.c.rubric)
            .join(roles, roles.c.id == sessions.c.role)
            .where(owned(req))
        ).first()
        require(row, 401)
        sid, s, r = row
        # Question text on screen is optional in voice mode and is logged when shown.
        shown = not s.get("voice") or s.get("captions")
        items = [
            t
            for t in history(db, sid)
            if t["speaker"] == "candidate" and t["quality"] not in ("control", "filler")
        ]
        return dict(
            role=r["role"],
            count=len(r["questions"]),
            duration_minutes=r["duration_seconds"] // 60,
            personalized=r.get("personalized", False),
            voice=voice,
            contact=env("CONTACT"),
            retention_days=s.get("retention_days", RETENTION_DAYS),
            processors=s.get("processors", env("PROCESSORS")),
            prompted=bool(s.get("prompt")),
            prompt=s.get("prompt") if shown else None,
            ask=s.get("ask") if shown else None,
            answers=[{k: t[k] for k in ("id", "text", "quality")} for t in items],
            **{
                k: s.get(k)
                for k in (
                    "status",
                    "consent",
                    "left",
                    "seq",
                    "index",
                    "pending",
                    "end",
                )
            },
        )


MAX_INTERVIEWS = int(env("MAX_INTERVIEWS") or 0)


def admit(db):
    """Refuse a start that the speech and model quotas could not serve well."""
    if not MAX_INTERVIEWS:
        return
    state, now = sessions.c.state, time.time()
    status = state["status"].as_string()
    busy = db.scalar(
        select(func.count()).where(
            # An abandoned interview gives its place back.
            ((status == "Active") & (state["beat"].as_float() > now - 90))
            | ((status == "Joining") & (state["started"].as_float() > now - 120))
        )
    )
    if busy >= MAX_INTERVIEWS:
        raise HTTPException(
            503,
            "All interviewers are busy. Please try again in a few minutes. "
            "Your invitation is still valid.",
        )


class Action(BaseModel):
    action: Literal[
        "consent",
        "decline",
        "start",
        "beat",
        "stop",
        "finish",
        "answer",
        "repeat",
        "dispute",
    ]
    seq: int = 0
    text: str = Field(default="", max_length=6000)

    @field_validator("seq", mode="before")
    @classmethod
    def unset(cls, value):
        """A session has no sequence number before it starts."""
        return 0 if value is None else value


@app.post("/api/action")
def act(body: Action, sid=Depends(candidate)):
    a = body.action
    if a in ("answer", "repeat"):
        require(a == "repeat" or (not voice and body.text.strip()))
        if voice:
            with tx() as db:
                s, _ = read(db, sid)
                require(
                    s["status"] == "Active"
                    and s["seq"] == body.seq
                    and not s["pending"]
                )
                s["repeat"] = body.seq
                save(db, s)
            return
        return submit(
            sid,
            body.seq,
            body.text.strip() if a == "answer" else "Repeat",
            repeat=a == "repeat",
        )
    with tx() as db:
        s, r = read(db, sid)
        if a in ("consent", "decline"):
            require(s["status"] == "Invited")
            if a == "consent":
                s.update(
                    status="Consented",
                    voice=voice,
                    consent=time.time(),
                    disclosure="v2",
                    retention_days=RETENTION_DAYS,
                    processors=env("PROCESSORS"),
                )
            else:
                s.update(status="Declined")
        elif a == "start":
            require(
                s["status"] == "Consented"
                and s.get("consent")
                and s.get("voice") == voice
                and s.get("processors") == env("PROCESSORS")
            )
            admit(db)
            if not voice:
                begin(db, s, r)
            else:
                s.update(status="Joining", started=time.time())
        elif a == "stop" and s["status"] in ("Joining", "Consented"):
            s.update(status="Stopped")
        else:
            require(
                s["status"] == "Active"
                or (s["status"] == "Closing" and a in ("dispute", "finish", "stop"))
            )
            tick(db, s, beat=a == "beat" and not voice)
            if s["status"] not in ("Active", "Closing"):
                return
            if a == "finish":
                require(s["status"] == "Closing")
                finish(db, s, "Completed")
            if a == "stop":
                finish(db, s, "Stopped")
            if a == "dispute":
                require(
                    any(
                        t["id"] == body.seq and t["speaker"] == "candidate"
                        for t in history(db, sid)
                    )
                )
                change(db, sid, body.seq, quality="disputed")
        save(db, s)


def joinable(sid):
    with tx() as db:
        s, _ = read(db, sid, lock=False)
        require(
            voice
            and s.get("voice")
            and s.get("consent")
            and s["status"] in ("Joining", "Active")
        )


@app.post("/api/room")
def room(sid=Depends(candidate)):
    joinable(sid)
    from livekit import api

    jwt = (
        api.AccessToken()
        .with_identity("candidate")
        .with_ttl(timedelta(minutes=2))
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=sid,
                can_publish_data=False,
                can_publish_sources=["microphone"],
            )
        )
        .with_room_config(
            api.RoomConfiguration(agents=[api.RoomAgentDispatch(agent_name=AGENT_NAME)])
        )
    )
    return dict(url=env("BROWSER_LIVEKIT_URL"), token=jwt.to_jwt())


async def dispatch(sid):
    """Request an interviewer if the room has none.

    Duplicate requests are safe. The newest worker claims the session generation
    and any other worker leaves.
    """
    from livekit import api

    async with api.LiveKitAPI() as lk:
        people = await lk.room.list_participants(api.ListParticipantsRequest(room=sid))
        agent = api.ParticipantInfo.Kind.AGENT
        if any(p.kind == agent for p in people.participants):
            return False
        await lk.agent_dispatch.create_dispatch(
            api.CreateAgentDispatchRequest(agent_name=AGENT_NAME, room=sid)
        )
        return True


@app.post("/api/agent")
def agent(sid=Depends(candidate)):
    """Called by the browser when the interviewer has left an active room."""
    joinable(sid)
    with tx() as db:
        s, _ = read(db, sid)
        now = time.time()
        if now - s.get("dispatched", 0) < 4:
            return False
        s["dispatched"] = now
        save(db, s)
    try:
        return asyncio.run(asyncio.wait_for(dispatch(sid), 8))
    except Exception as exc:
        print("dispatch", type(exc).__name__, flush=True)
        raise HTTPException(503, "The interviewer is unavailable. Retrying.") from None


@app.get("/api/workspace", dependencies=staff)
def workspace():
    with tx() as db:
        return dict(
            roles=[
                dict(id=row.id, rubric=row.rubric) for row in db.execute(select(roles))
            ],
            invite_days=INVITE_DAYS,
            sessions=[
                dict(
                    id=row.id,
                    role=row.role,
                    ref=row.ref,
                    status=row.state["status"],
                    left=row.state.get("left"),
                    created=row.created,
                    redeemed=not row.invite,
                )
                for row in db.execute(
                    select(sessions).order_by(sessions.c.created.desc())
                )
            ],
        )


@app.get("/api/report/{sid}", dependencies=staff)
def report(sid: str):
    with tx() as db:
        s, r = read(db, sid, lock=False)
        records = history(db, sid)
        result = db.scalar(select(jobs.c.result).where(jobs.c.sid == sid))
        if result and "items" not in result:
            result = None  # Scoring is still retrying some questions.
        s.pop("gate", None)
        return dict(
            state=s,
            rubric=r,
            turns=records,
            report=result,
            summary=overview(s, r, records, result),
            quality=quality(s, records),
            integrity=integrity(s, records),
            reviews=list(
                db.scalars(
                    select(reviews.c.record)
                    .where(reviews.c.sid == sid)
                    .order_by(reviews.c.at)
                )
            ),
        )


class Review(Form):
    outcome: Literal["Advance", "Reject", "Needs review"]
    note: str


@app.post("/api/report/{sid}", dependencies=staff)
def decide(sid: str, body: Review):
    with tx() as db:
        s, _ = read(db, sid)
        require(s["status"] in ("Ready", "Needs review"))
        now = time.time()
        db.execute(
            insert(reviews).values(
                sid=sid,
                at=now,
                record=dict(**body.model_dump(), reviewer="recruiter", at=now),
            )
        )
        s["status"] = "Needs review" if body.outcome == "Needs review" else "Decided"
        save(db, s)


@app.post("/api/report/{sid}/evaluate", dependencies=staff)
def evaluate_again(sid: str):
    with tx() as db:
        s, _ = read(db, sid)
        require(s["status"] in ("Ready", "Needs review"))
        reevaluate(db, s)


class Selection(Form):
    role: str
    ids: list[str] = Field(min_length=1, max_length=2000)


@app.post("/api/candidates/delete", dependencies=staff)
def delete_candidates(body: Selection):
    """Erase several candidates of one interview. Returns how many."""
    with tx() as db:
        gone = db.execute(
            delete(sessions).where(
                sessions.c.role == body.role, sessions.c.id.in_(body.ids)
            )
        )
        drop_unused(db)
        return gone.rowcount


@app.delete("/api/roles/{rid}", dependencies=staff)
def delete_role(rid: str):
    """Erase an interview, its questions and every candidate in it."""
    with tx() as db:
        # The lock stops a link being created for it at the same time.
        require(
            db.scalar(select(roles.c.id).where(roles.c.id == rid).with_for_update()),
            404,
        )
        db.execute(delete(sessions).where(sessions.c.role == rid))
        db.execute(delete(roles).where(roles.c.id == rid))


@app.delete("/api/report/{sid}", dependencies=staff)
def delete_candidate(sid: str):
    """Erase a candidate's session, transcript, ratings and decisions."""
    erase(sid)


@app.get("/api/compare/{rid}", dependencies=staff)
def compare(rid: str):
    """Results for one role template, oldest first. Candidates are never ranked."""
    with tx() as db:
        rubric = db.scalar(select(roles.c.rubric).where(roles.c.id == rid))
        require(rubric, 404)
        # Candidate-specific questions would not give a like-for-like comparison.
        require(not rubric.get("personalized"))
        finished = ("Ready", "Needs review", "Decided")
        rows = db.execute(
            select(sessions.c.id, sessions.c.ref, sessions.c.state, jobs.c.result)
            .join(jobs, jobs.c.sid == sessions.c.id)
            .where(
                sessions.c.role == rid,
                sessions.c.state["status"].as_string().in_(finished),
            )
            .order_by(sessions.c.created)
        ).all()
        ids = [row.id for row in rows]
        records, decisions = defaultdict(list), {}
        fields = ("speaker", "quality", "question")
        for sid, *values, error in db.execute(
            select(
                turns.c.sid,
                *[turns.c.data[k].as_string() for k in fields],
                turns.c.data["model_error"].as_boolean(),
            ).where(turns.c.sid.in_(ids))
        ):
            records[sid].append(dict(zip(fields, values), model_error=error))
        for sid, record in db.execute(
            select(reviews.c.sid, reviews.c.record)
            .where(reviews.c.sid.in_(ids))
            .order_by(reviews.c.at)
        ):
            decisions[sid] = record["outcome"]
    candidates = []
    for row in rows:
        v = overview(row.state, rubric, records[row.id], row.result)
        if not v:
            continue
        candidates.append(
            dict(
                id=row.id,
                ref=row.ref,
                status=row.state["status"],
                decision=decisions.get(row.id),
                confidence=v["confidence"],
                cautions=v["cautions"],
                items=[
                    dict(
                        level=item["level"],
                        reason=item["reason"],
                        quotes=[q["text"] for q in item["quotes"]],
                    )
                    for item in row.result["items"]
                ],
            )
        )
    return dict(
        role=rubric["role"],
        criteria=[
            dict(criterion=q["criterion"], ask=q["ask"]) for q in rubric["questions"]
        ],
        candidates=candidates,
    )


class Signal(BaseModel):
    kind: Literal["hidden", "captions", "paste", "reload"]
    ms: int = Field(default=0, ge=0, le=7200000)


@app.post("/api/signal")
def signal(body: Signal, sid=Depends(candidate)):
    """Record disclosed page activity for the reviewer. It never affects a rating."""
    with tx() as db:
        s, _ = read(db, sid)
        # A candidate may still be away when the last question ends.
        require(s["status"] in ("Active", "Closing"))
        event = dict(body.model_dump(), question=s["index"], at=time.time())
        sample(s, "signals", [event])
        if body.kind == "captions":
            s["captions"] = True
        save(db, s)


class Timing(BaseModel):
    kind: Literal["reply", "interrupt"]
    ms: int = Field(ge=0, le=30000)


@app.post("/api/timing")
def timing(body: Timing, sid=Depends(candidate)):
    with tx() as db:
        s, _ = read(db, sid)
        require(s.get("voice") and s["status"] == "Active")
        sample(s, body.kind, [body.ms])
        save(db, s)


@app.get("/api/health")
def health():
    with tx() as db:
        db.execute(select(1))


cached = dict(at=float("-inf"), value=None)


@app.get("/api/metrics")
def metrics():
    """Public aggregates. Cached, and read without loading transcript text."""
    if time.monotonic() - cached["at"] < 10:
        return cached["value"]
    state, data = sessions.c.state, turns.c.data
    series = ("reply", "interrupt", "stt", "tts")
    with tx() as db:
        rows = db.execute(
            select(
                state["status"].as_string(),
                state["ready"].as_float(),
                state["finished"].as_float(),
                *[state[k] for k in series],
            )
        ).all()
        analyzed = db.execute(
            select(
                data["model_ms"].as_integer(),
                data["model_error"].as_boolean(),
                data["action"].as_string(),
            ).where(data["model_ms"].as_integer().is_not(None))
        ).all()
    result = dict(
        **{
            k: spread([x for row in rows for x in row[3 + i] or []])
            for i, k in enumerate(series)
        },
        analysis=spread([row[0] for row in analyzed]),
        report=spread(
            [(r[1] - r[2]) * 1000 for r in rows if r[1] and r[2] and r[1] >= r[2]]
        ),
        errors=sum(bool(row[1]) for row in analyzed),
        repeats=sum(row[2] == "REPEAT" for row in analyzed),
        backlog=sum(row[0] == "Processing" for row in rows),
    )
    cached.update(at=time.monotonic(), value=result)
    return result
