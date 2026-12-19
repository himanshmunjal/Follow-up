"""LiveKit dispatch worker. It speaks approved prompts and never improvises."""

import asyncio
import os
import tempfile
import time

from fastapi import HTTPException
from livekit import agents
from livekit.plugins import gnani, silero
from sqlalchemy.exc import SQLAlchemyError

from backend import llm
from backend.core import (
    AGENT_NAME,
    begin,
    change,
    complete,
    conclude,
    extend,
    prepare,
    read,
    resolve,
    sample,
    save,
    submit,
    tick,
    tx,
    voice,
)
from backend.policy import CLOSING_SECONDS, echo, quick, unfinished, waiting

STEP = 0.1  # Local loop interval. Most steps touch no database.
PEEK = 1.0  # How quickly a button press in the browser is noticed.
BEAT = 2.0  # How often the clock and any uncommitted speech are saved.
VAD_SILENCE = 0.55  # The detector reports the end of speech this late.
INTERRUPT = 0.3  # Speech this long stops the interviewer.
QUIET = 1.4  # Silence that ends an answer. All limits count from the last sound.
QUIET_COMPLETE = 1.0  # The same, when analysis finds nothing missing.
QUIET_COMMAND = 1.0  # Silence after a complete request such as "skip".
GRACE = 0.25  # Wait this long after a transcript for another fragment.
QUIET_UNFINISHED = 2.9  # Silence allowed after a few words, "and" or a comma.
OVERLAP = (
    2.0  # Speech starting this soon after a new prompt belongs to the last answer.
)
SILENCE = 12.0  # Silence after a prompt before checking in.
SILENCE_THINKING = 25.0  # The same, after "let me think" or an earlier check-in.
MAX_REPLAYS = 2
CATCH_UP = 2.0  # A stopping worker waits this long for the last transcript.
TAIL = 0.5  # A loudspeaker can be heard this long after a prompt ends.
# Gnani plans can allow one speech request at a time. Try again soon after a refusal.
# The timeout covers the whole reply, and a long introduction streams for over 8 s.
SPEECH_RETRY = agents.APIConnectOptions(max_retry=12, retry_interval=0.4, timeout=30)
OUTAGE = 60.0  # Tolerate a database restart for this long.


def prewarm(proc):
    proc.userdata["vad"] = silero.VAD.load(min_silence_duration=VAD_SILENCE)


def leaving():
    """The worker is stopping, for example during a deploy."""
    path = os.getenv("HANDOVER_FILE")
    return bool(path) and os.path.exists(path)


class Server(agents.AgentServer):
    async def drain(self, *args, **kwargs):
        # Each interview is a separate process that is not told about a drain, and
        # would otherwise hold its room for 20 silent seconds.
        if path := os.getenv("HANDOVER_FILE"):
            open(path, "w").close()
        await super().drain(*args, **kwargs)


# Hand over quickly on redeploy. The replacement worker resumes from the database.
# Small hosts run out of memory with the default of one idle process per core.
idle = os.getenv("IDLE_PROCESSES")
server = Server(
    setup_fnc=prewarm,
    drain_timeout=5,
    **({"num_idle_processes": int(idle)} if idle else {}),
)


def checkpoint(sid, generation=None, online=False, draft=None, samples=None):
    with tx() as db:
        s, r = read(db, sid)
        if (
            not voice
            or not s.get("voice")
            or not s.get("consent")
            or s["status"] not in ("Joining", "Active")
        ):
            return None
        if generation is None:
            s["generation"] = s.get("generation", 0) + 1
        elif generation != s["generation"]:
            return None
        if online and s["status"] == "Joining":
            gen = s["generation"]
            begin(db, s, r)
            s["generation"] = gen
        if draft is not None:
            s["draft"] = draft
        for kind, values in (samples or {}).items():
            sample(s, kind, values)
        if s["status"] == "Active":
            tick(db, s, online)
        else:
            save(db, s)
        return s if s["status"] in ("Joining", "Active") else None


def peek(sid, generation):
    """Read the session without a lock or a write."""
    with tx() as db:
        s, _ = read(db, sid, lock=False)
        live = s["status"] in ("Joining", "Active") and s["generation"] == generation
        return s if live else None


def delivered(sid, gen, n, quality):
    with tx() as db:
        s, _ = read(db, sid)
        if s["generation"] == gen and s["seq"] == n:
            change(db, sid, n, quality=quality)
            s["delivery"] = quality
            save(db, s)


def farewell(sid, gen):
    """Closing words for a session that this worker has just finished."""
    with tx() as db:
        s, _ = read(db, sid, lock=False)
    if s.get("generation") != gen:
        return None
    if s["status"] == "Closing":
        return (
            "That was the last question. Thank you for your time. You can check your "
            "transcript on screen now. A person will review your answers."
        )
    return {
        "Time limit": "We're out of time, so I'll stop there. Thank you for your "
        "answers. A person will review them.",
        "Stopped": "Okay, I've ended the interview. Thank you for your time.",
    }.get(s.get("end"))


def speech_to_text():
    # Short segments let analysis start during the pause. The answer still ends on
    # the limits above, so a brief pause does not cut the candidate off.
    options = dict(language="en-IN", sample_rate=16000, min_silence_ms=300)
    if os.getenv("GNANI_STT_MODEL"):
        options["model"] = os.getenv("GNANI_STT_MODEL")
    terms = [t.strip() for t in os.getenv("GNANI_KEYTERMS", "").split(",") if t.strip()]
    if terms:  # Supported by prisma-v3.0 only.
        options["keyterms"] = terms
    return gnani.STT(**options)


def text_to_speech():
    model = os.getenv("GNANI_TTS_MODEL") or "timbre-v2.5"
    # SSE reuses one connection. The default opens a new one for every sentence.
    options = dict(model=model, sample_rate=16000, synthesize_method="sse")
    if os.getenv("GNANI_TTS_VOICE"):  # Voices belong to a model.
        options["voice"] = os.getenv("GNANI_TTS_VOICE")
    return gnani.TTS(**options)


class Conversation:
    """One worker's turn-taking state for one session."""

    def __init__(self, sid, gen, session, room, s, tts=None):
        self.tts = tts
        self.sid, self.gen, self.session, self.room, self.s = sid, gen, session, room, s
        self.parts = []  # Final fragments that are not committed yet.
        self.draft = s.get("draft") or ""  # Speech saved before a disconnect.
        self.speaking = False
        self.away = False  # The candidate left and has not spoken since.
        self.onset = None  # When the current utterance began.
        self.last = self.synced = self.beaten = time.monotonic()
        self.heard = 0.0  # When the latest final transcript arrived.
        self.prompted = None  # When the current prompt finished playing.
        self.first = None  # When a new question or follow-up was first spoken.
        self.replay = False  # The prompt was cut off and may need repeating.
        self.unsaved = None  # Turn whose commit failed, kept for a retry.
        self.handle = None
        self.eager = False  # Skip the next pause between steps.
        self.unheard = False  # Speech could not be produced for this prompt.
        self.words = ""  # What the interviewer said last.
        self.over = None  # Interviewer wording that this speech overlapped.
        self.echoes = 0  # How often the interviewer heard its own voice.
        self.announced = -1
        self.foreseen = None  # Answer text whose analysis has already started.
        self.replays = 0
        self.samples = {}
        session.on("user_state_changed")(self.on_state)
        session.on("user_input_transcribed")(self.on_transcript)

    def on_state(self, event):
        now = time.monotonic()
        self.speaking = event.new_state == "speaking"
        # Forget an earlier noise that never produced words.
        stale = not self.parts and now - self.last > 2
        if self.speaking:
            self.away = False
            tail = self.prompted and now - self.prompted < TAIL
            self.over = self.words if self.handle or tail else None
        if self.speaking and (self.onset is None or stale):
            self.onset = now
        # Speech ended before the detector could be sure of it.
        self.last = now if self.speaking else now - VAD_SILENCE

    def on_transcript(self, event):
        now = time.monotonic()
        if event.is_final:
            self.heard = now
        if event.is_final and not self.speaking:
            self.samples.setdefault("stt", []).append(round((now - self.last) * 1000))
        if event.is_final and self.over and echo(event.transcript, self.over):
            self.echoes += 1
            self.last = now
            if not self.parts:
                self.onset = None
            return
        if event.is_final and self.away:
            # Words cut off by the disconnect. Keep them and invite the rest.
            self.draft = " ".join([self.draft, event.transcript.strip()]).strip()
            self.announced = -1
            return
        if event.is_final and event.transcript.strip():
            self.parts.append(event.transcript.strip())
        if self.onset is None:
            self.onset = now
        # Count silence from the end of speech, not from a late transcript.
        if self.speaking or not event.is_final:
            self.last = now

    # Helpers

    def settled(self):
        """The candidate has finished speaking, allowing for an unfinished clause."""
        limit = QUIET
        if self.parts:
            text = " ".join(self.parts)
            used = self.s["used"]
            if quick(text, used[-1] if used else None):
                limit = QUIET_COMMAND
            elif unfinished(text) or len(text.split()) < 6:
                limit = QUIET_UNFINISHED
            elif complete(self.sid, self.s["seq"], self.text()):
                limit = QUIET_COMPLETE
        now = time.monotonic()
        return (
            not self.speaking and now - self.last > limit and now - self.heard > GRACE
        )

    def resumed(self):
        return self.speaking or bool(self.parts)

    def text(self):
        return " ".join([self.draft] * bool(self.draft) + self.parts)

    def clear(self):
        self.parts.clear()
        self.draft = ""
        self.onset = None

    def say(self, words, **options):
        if self.tts:
            options["audio"] = self.audio(words)
        self.unheard = False
        self.handle, self.words = self.session.say(words, **options), words
        self.prompted = None

    async def audio(self, words):
        """Stream speech for one prompt. A failure leaves the prompt to be repeated."""
        began, first = time.monotonic(), True
        try:
            async with self.tts.synthesize(words, conn_options=SPEECH_RETRY) as stream:
                async for event in stream:
                    if first:
                        ms = round((time.monotonic() - began) * 1000)
                        self.samples.setdefault("tts", []).append(ms)
                        first = False
                    yield event.frame
        except agents.APIError as exc:
            print("speech", type(exc).__name__, flush=True)
            self.unheard = True

    def hush(self):
        if self.handle:
            self.session.interrupt(force=True)
            self.handle = None
        self.prompted = self.prompted or time.monotonic()

    async def catch_up(self):
        """Wait briefly for words that were spoken but not yet transcribed."""
        began = time.monotonic()
        while time.monotonic() - began < CATCH_UP and (
            self.speaking or (self.onset is not None and self.heard < self.last)
        ):
            await asyncio.sleep(0.05)

    async def call(self, fn, *args, **kwargs):
        result = await asyncio.to_thread(fn, self.sid, *args, **kwargs)
        self.synced = 0  # Reload before acting on the session again.
        return result

    async def sync(self, online):
        now = time.monotonic()
        joining = online and self.s["status"] == "Joining"
        if now - self.beaten >= BEAT or joining:
            samples, self.samples = self.samples, {}
            s = await asyncio.to_thread(
                checkpoint, self.sid, self.gen, online, self.text(), samples
            )
            self.beaten = self.synced = now
        elif now - self.synced >= PEEK:
            s = await asyncio.to_thread(peek, self.sid, self.gen)
            self.synced = now
        else:
            return True
        if s and self.unsaved:
            seq, text = self.unsaved
            self.unsaved = None
            if s["seq"] == seq and not s["pending"]:
                self.draft = text
        self.s = s or self.s
        return s is not None

    def left(self):
        """Active seconds left, projected from the last saved clock."""
        return self.s["left"] - max(0, time.time() - self.s["tick"])

    async def commit(self, text, **options):
        """Submit a turn. Speech during analysis rejoins the same answer."""
        options.setdefault("ready", lambda: not self.resumed())
        self.clear()
        self.hush()
        seq = self.s["seq"]
        try:
            await self.call(submit, seq, text, self.gen, **options)
        except SQLAlchemyError:
            if not options.get("repeat") and options.get("kind") != "silence":
                self.unsaved = seq, text
            raise
        self.eager = True  # The reply is ready to be spoken.

    # Main loop

    async def step(self):
        """Advance once. Returns False when this worker is done."""
        online = "candidate" in self.room.remote_participants
        if not await self.sync(online):
            return False
        s = self.s
        if s["status"] != "Active":
            return True
        left = self.left()
        if online and left <= CLOSING_SECONDS and (not s["pending"] or left <= 6):
            # Let the candidate finish the sentence within the closing reserve.
            if not self.resumed() or self.settled() or left <= 6:
                self.hush()
                await self.call(conclude, self.gen, self.text(), not self.speaking)
                self.clear()
            return True
        if not online:
            # Keep what was said. The prompt is repeated when the candidate returns.
            self.draft = self.text()
            self.parts.clear()
            self.speaking, self.onset, self.handle = False, None, None
            self.away = True
            self.announced, self.replays = -1, 0
            self.last = time.monotonic()
            return True
        if s["pending"]:
            if self.parts and self.settled():
                count = len(self.parts)
                if await self.call(extend, self.gen, " ".join(self.parts)):
                    del self.parts[:count]
                    self.onset = None
                else:  # A command is pending. Finish it, then submit this speech.
                    await self.call(resolve, self.gen)
            elif not self.resumed():
                await self.call(resolve, self.gen, lambda: not self.resumed())
            return True
        await self.play(s)
        await self.listen(s)
        return True

    async def play(self, s):
        seq = s["seq"]
        if self.announced != seq:
            asyncio.get_running_loop().run_in_executor(None, llm.warm)
        if self.handle and self.handle.done():
            cut = self.handle.interrupted or self.unheard
            self.handle = None
            self.prompted = time.monotonic()
            await self.call(
                delivered, self.gen, self.announced, "uncertain" if cut else "played"
            )
            # A cough or "okay" over the question should not hide the rest of it.
            self.replay = cut
        if self.announced != seq:
            fresh = self.announced != -1
            self.hush()
            self.announced, self.replay = seq, False
            # With repeated echo, finish each prompt instead of cutting it off.
            open_floor = self.echoes < 2
            if fresh or not self.draft:
                self.say(s["prompt"], allow_interruptions=open_floor)
            else:
                self.say(
                    "Welcome back. Please carry on with your answer. The question was. "
                    + s["ask"],
                    allow_interruptions=open_floor,
                )
            if fresh:
                self.replays = 0
                self.first = time.monotonic()

    async def listen(self, s):
        now = time.monotonic()
        if s.get("repeat") == s["seq"]:
            return await self.commit("Repeat", repeat=True, ready=None)
        text = " ".join(self.parts)
        last_action = s["used"][-1] if s["used"] else None
        kind = quick(text, last_action) if text else "filler"
        if text and not kind and self.foreseen != self.text():
            # Read the answer during the pause, so the reply is ready sooner.
            self.foreseen = self.text()
            await asyncio.to_thread(prepare, self.sid, self.gen, self.foreseen)
        if text and kind != "filler" and self.settled():
            onset = self.onset or now
            # Only a new question can talk over the end of the previous answer.
            early = (
                self.first
                and onset < self.first + OVERLAP
                and last_action in (None, "PROBE")
            )
            if early and kind is None and await self.call(extend, self.gen, text):
                self.clear()
                self.hush()
                self.announced = -1  # Ask the new question again in full.
                return
            if self.draft and kind == "repeat":
                # Keep the saved half of the answer and ask again.
                self.parts.clear()
                self.onset = None
                self.hush()
                return self.say("Let me repeat that. " + s["ask"])
            delay = max(0, round(onset - (self.prompted or onset), 1))
            # Speech saved before a disconnect must not hide a spoken command.
            command = {"kind": kind} if self.draft and kind else {}
            return await self.commit(self.text(), delay=delay, **command)
        if self.handle or self.speaking or not self.prompted:
            return
        if self.replay and self.settled():
            self.replay = False
            if self.replays < MAX_REPLAYS and not waiting(text):
                self.replays += 1
                self.parts.clear()
                self.onset = None
                self.say(s["prompt"], allow_interruptions=not self.echoes)
            return
        checked = last_action in ("CHECKIN", "NUDGE")
        limit = SILENCE_THINKING if text or checked else SILENCE
        if now - max(self.last, self.prompted) > limit:
            if self.draft:
                return await self.commit(self.text())
            await self.commit(text or "No response", kind="silence")


@server.rtc_session(agent_name=AGENT_NAME)
async def entry(ctx: agents.JobContext):
    sid = ctx.room.name
    s = await asyncio.to_thread(checkpoint, sid)
    if not s:
        ctx.shutdown("No active interview")
        return
    gen = s["generation"]
    await ctx.connect(auto_subscribe=agents.AutoSubscribe.AUDIO_ONLY)
    session = agents.AgentSession(
        vad=ctx.proc.userdata["vad"],
        stt=speech_to_text(),
        turn_detection="vad",
        allow_interruptions=True,
        min_interruption_duration=INTERRUPT,
        user_away_timeout=None,
    )
    talk = Conversation(sid, gen, session, ctx.room, s, text_to_speech())
    await session.start(
        room=ctx.room,
        agent=agents.Agent(instructions="Speak supplied prompts only."),
        record=False,
        room_options=agents.room_io.RoomOptions(close_on_disconnect=False),
    )
    failing = None
    try:
        while ctx.room.isconnected():
            if leaving():
                # Keep unfinished speech. The next worker invites the rest of it.
                await talk.catch_up()
                await asyncio.to_thread(checkpoint, sid, gen, False, talk.text())
                return
            try:
                if not await talk.step():
                    break
                failing = None
            except HTTPException as exc:
                if exc.status_code == 404:
                    return  # The recruiter deleted this candidate's data.
                # Otherwise the session changed elsewhere. The next step reloads it.
            except SQLAlchemyError as exc:
                failing = failing or time.monotonic()
                print("voice database", type(exc).__name__, flush=True)
                if time.monotonic() - failing > OUTAGE:
                    raise
                await asyncio.sleep(1)
            await asyncio.sleep(0 if talk.eager else STEP)
            talk.eager = False
        words = await asyncio.to_thread(farewell, sid, gen)
        if words and "candidate" in ctx.room.remote_participants:
            talk.hush()
            talk.say(words, allow_interruptions=False)
            try:
                await asyncio.wait_for(talk.handle.wait_for_playout(), 15)
            except asyncio.TimeoutError:
                pass
    finally:
        await session.aclose()
        ctx.shutdown("Interview finished")


if __name__ == "__main__":
    # A new path for every run, inherited by the interview processes.
    os.environ["HANDOVER_FILE"] = os.path.join(tempfile.mkdtemp(), "leaving")
    agents.cli.run_app(server)
