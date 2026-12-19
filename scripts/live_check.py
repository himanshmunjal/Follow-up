"""Measure a real voice interview with a simulated candidate.

Joins a LiveKit room, speaks synthesized answers and times the interviewer's audio.
It uses real LiveKit, Gnani and model quota, and deletes its own session afterwards.

    docker compose --profile voice run --rm --no-deps agent python -m scripts.live_check
"""

import argparse
import asyncio
import hashlib
import json
import os
import statistics
import time
from datetime import timedelta

import numpy as np
from livekit import api, rtc
from livekit.agents import utils

from backend import core
from backend.workers.voice import text_to_speech

RATE = 16000
CLIPS = os.getenv("CLIPS") or "/tmp/live-check-clips"
FRAME = RATE // 50
LOUD = 0.00015  # The same energy threshold as frontend/app/audio.ts.
ANSWERS = [
    "I would make the client send a unique request key, and store it with the order "
    "under a unique constraint so the database rejects a second insert.",
    "When the insert conflicts I would read the saved order and return that same "
    "response to the client.",
    "I would compare traces from slow and healthy requests, and look at which span grew.",
    "I would start with the database spans, because that is where the new query runs.",
    "I would add the column as nullable first, then backfill it in small batches.",
    "I would check that old writers have drained before I enforce the constraint.",
]


class Candidate:
    def __init__(self, sid, agent):
        self.sid, self.agent = sid, agent
        self.queue, self.loud, self.spoke = bytearray(), 0.0, 0.0
        self.waiting, self.replies, self.cuts, self.over = None, [], [], None

    async def join(self):
        token = (
            api.AccessToken()
            .with_identity("candidate")
            .with_ttl(timedelta(minutes=5))
            .with_grants(api.VideoGrants(room_join=True, room=self.sid))
            .with_room_config(
                api.RoomConfiguration(
                    agents=[api.RoomAgentDispatch(agent_name=self.agent)]
                )
            )
        )
        self.room = rtc.Room()
        self.room.on("track_subscribed", self.on_track)
        await self.room.connect(os.environ["LIVEKIT_URL"], token.to_jwt())
        self.source = rtc.AudioSource(RATE, 1, queue_size_ms=60)
        track = rtc.LocalAudioTrack.create_audio_track("mic", self.source)
        await self.room.local_participant.publish_track(
            track, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        )
        self.tasks = [asyncio.create_task(self.microphone())]

    async def leave(self):
        for task in self.tasks:
            task.cancel()
        await self.room.disconnect()

    def on_track(self, track, *_):
        if track.kind == rtc.TrackKind.KIND_AUDIO:
            self.tasks.append(asyncio.create_task(self.listen(track)))

    async def microphone(self):
        while True:
            size = FRAME * 2
            chunk = bytes(self.queue[:size]).ljust(size, b"\0")
            del self.queue[:size]
            samples = np.frombuffer(chunk, np.int16) / 32768
            await self.source.capture_frame(rtc.AudioFrame(chunk, RATE, 1, FRAME))
            if np.mean(samples**2) > LOUD:
                self.spoke = time.monotonic()
                if self.waiting is not None:
                    self.waiting = self.spoke

    async def listen(self, track):
        async for event in rtc.AudioStream(track, sample_rate=RATE, num_channels=1):
            samples = np.frombuffer(event.frame.data, np.int16) / 32768
            now = time.monotonic()
            if np.mean(samples**2) <= LOUD:
                if self.over and now - self.loud > 0.12:
                    self.cuts.append(round((self.loud - self.over) * 1000))
                    self.over = None
                continue
            if now - self.loud > 0.18:
                if self.waiting and now - self.waiting > 0.18:
                    self.replies.append(round((now - self.waiting) * 1000))
                    print("reply", f"{self.waiting:.3f} {now:.3f}", flush=True)
                    self.waiting = None
            self.loud = now

    def state(self):
        with core.tx() as db:
            return core.read(db, self.sid, lock=False)[0]

    async def until(self, check, seconds, what):
        end = time.monotonic() + seconds
        while not check():
            if time.monotonic() > end:
                raise TimeoutError(what)
            await asyncio.sleep(0.05)

    async def prompt_over(self, seconds=45):
        """The interviewer has spoken and then been silent for a moment."""
        began = time.monotonic()
        await self.until(
            lambda: self.loud > began and time.monotonic() - self.loud > 1.0,
            seconds,
            "interviewer audio",
        )

    async def say(self, pcm, expect=True):
        self.queue.extend(pcm)
        await asyncio.sleep(0.1)
        self.waiting = time.monotonic() if expect else None
        await self.until(lambda: not self.queue, 30, "speech")


async def synthesize(tts, text):
    """Reuse saved clips. Some Gnani plans allow one speech request at a time."""
    name = hashlib.sha256(text.encode()).hexdigest()[:12] + ".pcm"
    path = os.path.join(CLIPS, name)
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()
    parts = []
    async with tts.synthesize(text) as stream:
        async for event in stream:
            parts.append(bytes(event.frame.data))
    samples = np.frombuffer(b"".join(parts), np.int16)
    loud = np.flatnonzero(np.abs(samples) > 300)
    pcm = samples[loud[0] : loud[-1] + 1].tobytes()
    os.makedirs(CLIPS, exist_ok=True)
    with open(path, "wb") as f:
        f.write(pcm)
    return pcm


def quiet_point(pcm):
    """The quietest moment near the middle, so that no word is cut in two."""
    samples = np.frombuffer(pcm, np.int16).astype(float)
    frames = samples[: len(samples) // FRAME * FRAME].reshape(-1, FRAME)
    energy = np.convolve((frames**2).mean(axis=1), np.ones(5), "same")
    middle = len(energy) // 2
    near = energy[middle - 25 : middle + 25]
    return (middle - 25 + int(near.argmin())) * FRAME * 2


def create():
    sid, rid = core.uid(), "personal-" + core.uid()
    seed = {**core.seed, "max_probes_per_question": 1, "personalized": True}
    now = time.time()
    with core.tx() as db:
        db.execute(core.insert(core.roles).values(id=rid, owner="check", rubric=seed))
        db.execute(
            core.insert(core.sessions).values(
                id=sid,
                role=rid,
                ref="Automated live check",
                created=now,
                state=dict(
                    id=sid, status="Joining", voice=True, consent=now, retention_days=1
                ),
            )
        )
    return sid


def ask_for_agent(sid, agent):
    async def send():
        async with api.LiveKitAPI() as lk:
            await lk.agent_dispatch.create_dispatch(
                api.CreateAgentDispatchRequest(agent_name=agent, room=sid)
            )

    return send()


async def run(args):
    answers = (ANSWERS * 2)[args.skip : args.skip + args.answers]
    async with utils.http_context.open():
        tts = text_to_speech()
        clips = [await synthesize(tts, a) for a in answers]
        stop = await synthesize(tts, "Sorry, wait, could you repeat the question please?")
    sid = create()
    me = Candidate(sid, args.agent)
    result = dict(agent=args.agent)
    try:
        await me.join()
        await me.prompt_over()
        for n, clip in enumerate(clips):
            if me.state()["status"] != "Active":
                break
            if n == args.restart_at:
                half = quiet_point(clip)
                await me.say(clip[:half], expect=False)
                open(args.signal, "w").close()
                print("RESTART NOW", flush=True)
                gen, began = me.state()["generation"], time.monotonic()
                asked = began
                while me.state()["generation"] == gen:
                    if time.monotonic() - began > 60:
                        raise TimeoutError("replacement interviewer")
                    agents = [
                        p
                        for p in me.room.remote_participants.values()
                        if p.kind == rtc.ParticipantKind.PARTICIPANT_KIND_AGENT
                    ]
                    if agents:
                        asked = time.monotonic()
                    elif time.monotonic() - asked > 4:  # As the browser does.
                        await ask_for_agent(sid, args.agent)
                        asked = time.monotonic()
                    await asyncio.sleep(0.2)
                result["handover_s"] = round(time.monotonic() - began, 1)
                await me.prompt_over()
                clip = clip[half:]
            if n == args.interrupt_at:
                # Talk over the next question once it has been playing for a while.
                await me.say(clip)
                await me.until(lambda: me.waiting is None, 15, "reply")
                await asyncio.sleep(1.5)
                me.queue.extend(stop)
                began = time.monotonic()
                await me.until(lambda: me.spoke > began, 5, "interruption")
                me.over = me.spoke
                await me.prompt_over()
                continue
            await me.say(clip)
            await me.until(lambda: me.waiting is None, 15, "reply")
            await me.prompt_over()
        s = me.state()
        with core.tx() as db:
            turns = core.history(db, sid)
        result.update(
            status=s["status"],
            replies_ms=me.replies,
            median_ms=statistics.median(me.replies) if me.replies else None,
            interrupt_ms=me.cuts,
            stt=s.get("stt"),
            tts=s.get("tts"),
            turns=[
                (t["speaker"][0], t["quality"], t.get("action"), t.get("model_ms"),
                 t["text"]) for t in turns
            ],
        )
        if args.report:
            with core.tx() as db:
                core.finish(db, core.read(db, sid)[0], "Completed")
            await me.until(
                lambda: me.state()["status"] in ("Ready", "Needs review"), 60, "report"
            )
            with core.tx() as db:
                result["report"] = db.scalar(
                    core.select(core.jobs.c.result).where(core.jobs.c.sid == sid)
                )
    finally:
        await me.leave()
        core.erase(sid)
        for key, value in result.items():
            rows = value if key == "turns" else [value]
            for row in rows:
                print(key, json.dumps(row), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", default=core.AGENT_NAME)
    parser.add_argument("--interrupt-at", type=int, default=-1)
    parser.add_argument("--restart-at", type=int, default=-1)
    parser.add_argument("--signal", default="/tmp/restart-now")
    parser.add_argument("--answers", type=int, default=3)
    parser.add_argument("--skip", type=int, default=0, help="first answer to use")
    parser.add_argument("--report", action="store_true")
    asyncio.run(run(parser.parse_args()))
