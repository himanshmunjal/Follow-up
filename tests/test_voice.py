"""Run the real voice loop against a fake room, recognizer and speaker."""

import asyncio
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import test_app  # noqa: F401  Sets the isolated environment.
from test_regressions import edit, partial, records, start, state

from backend import core, llm

try:
    from backend.workers import voice as worker
except ImportError:
    worker = None


class Handle:
    def __init__(self, seconds):
        self.end = time.monotonic() + seconds
        self.interrupted = self.fixed = False

    def done(self):
        return self.interrupted or time.monotonic() >= self.end


class Session:
    def __init__(self):
        self.callbacks, self.said, self.handle = {}, [], None

    def on(self, name):
        return lambda fn: self.callbacks.setdefault(name, fn)

    def say(self, words, allow_interruptions=True, audio=None):
        self.audio = audio
        self.said.append(words)
        self.handle = Handle(0.3)
        self.handle.fixed = not allow_interruptions
        return self.handle

    def interrupt(self, force=False):
        if self.handle and not self.handle.done():
            if self.handle.fixed and not force:
                raise RuntimeError("This speech cannot be interrupted")
            self.handle.interrupted = True

    def state(self, value):
        if value == "speaking":
            self.interrupt()
        self.callbacks["user_state_changed"](NS(new_state=value))

    def speak(self, text):
        if self.handle and self.handle.fixed and not self.handle.done():
            return  # LiveKit discards microphone audio during this speech.
        self.state("speaking")
        self.state("listening")
        self.callbacks["user_input_transcribed"](NS(is_final=True, transcript=text))


FAST = dict(
    STEP=0.01,
    PEEK=0.05,
    BEAT=0.1,
    VAD_SILENCE=0,
    QUIET=0.15,
    QUIET_COMPLETE=0.15,
    QUIET_COMMAND=0.15,
    GRACE=0.05,
    QUIET_UNFINISHED=0.4,
    OVERLAP=0.1,
    SILENCE=0.6,
    SILENCE_THINKING=1.0,
)


@unittest.skipUnless(worker, "livekit-agents is not installed")
class Loop(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        for patcher in (
            patch.multiple(worker, voice=True, **FAST),
            patch("backend.core.voice", True),
            patch("backend.llm.analyze", side_effect=lambda *a: self.analyze(*a)),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.delay = 0
        self.sid = start(voice=True)
        self.room = NS(remote_participants={"candidate": 1})
        self.task = None
        await self.connect()

    async def asyncTearDown(self):
        self.task.cancel()

    def analyze(self, *_):
        time.sleep(self.delay)
        return partial()

    async def connect(self):
        s = await asyncio.to_thread(worker.checkpoint, self.sid)
        self.session = Session()
        self.talk = worker.Conversation(
            self.sid, s["generation"], self.session, self.room, s
        )

        async def loop():
            while await self.talk.step():
                await asyncio.sleep(worker.STEP)

        self.task = asyncio.create_task(loop())

    def answers(self):
        return [
            (t["question"], t["text"])
            for t in records(self.sid)
            if t["speaker"] == "candidate"
        ]

    async def until(self, check, seconds=4):
        end = time.monotonic() + seconds
        while not check():
            if self.task.done() and self.task.exception():
                raise self.task.exception()
            self.assertLess(time.monotonic(), end, (self.answers(), self.session.said))
            await asyncio.sleep(0.02)

    async def asked(self):
        await self.until(lambda: self.session.said)
        await asyncio.sleep(0.35)

    async def test_pause_during_analysis(self):
        self.delay = 0.4
        await self.asked()
        self.session.speak("I would use a unique key.")
        await self.until(lambda: state(self.sid)["pending"])
        self.session.speak("And replay the saved order.")
        await self.until(lambda: state(self.sid)["index"] == 1)
        self.assertEqual(
            self.answers(),
            [(0, "I would use a unique key. And replay the saved order.")],
        )

    async def test_speech_over_the_next_question(self):
        await self.asked()
        self.session.speak("I would use a unique key.")
        await self.until(lambda: len(self.session.said) == 2)
        self.session.speak("And replay the saved order.")
        await self.until(lambda: len(self.session.said) == 3)
        self.assertEqual(len(self.answers()), 1)
        self.assertEqual(self.answers()[0][0], 0)
        self.assertIn("replay", self.answers()[0][1])
        self.assertEqual(self.session.said[1], self.session.said[2])

    async def test_late_transcript_does_not_restart_the_wait(self):
        await self.asked()
        with patch.multiple(worker, QUIET=0.6):
            self.session.state("speaking")
            self.session.state("listening")
            ended = time.monotonic()
            await asyncio.sleep(0.5)
            self.session.callbacks["user_input_transcribed"](
                NS(is_final=True, transcript="I would use a unique key.")
            )
            await self.until(self.answers)
            self.assertLess(time.monotonic() - ended, 0.95)
        self.assertGreaterEqual(self.talk.samples.get("stt", [500])[0], 450)

    async def test_silence_counts_from_the_last_sound(self):
        await self.asked()
        with patch.multiple(worker, QUIET=0.6, VAD_SILENCE=0.4):
            self.session.speak("I would use a unique key here.")
            reported = time.monotonic()
            await self.until(self.answers)
            self.assertLess(time.monotonic() - reported, 0.5)

    async def test_complete_answer_gets_a_faster_reply(self):
        await self.asked()
        found = llm.Analysis(intent="answer", coverage="complete", gaps=[])
        with (
            patch.multiple(worker, QUIET=3, QUIET_COMPLETE=0.2),
            patch.object(self, "analyze", return_value=found),
        ):
            self.session.speak("I would use a unique key and replay the order.")
            await self.until(self.answers, 2)

    async def test_failed_speech_is_repeated(self):
        class Broken:
            def synthesize(self, *_, **__):
                raise worker.agents.APIError("refused")

        await self.asked()
        self.talk.tts = Broken()
        frames = [f async for f in self.talk.audio("Hello")]
        self.assertEqual((frames, self.talk.unheard), ([], True))
        self.talk.tts = None
        self.talk.handle = self.session.handle  # The silent prompt has ended.
        await self.until(lambda: len(self.session.said) == 2)
        self.assertEqual(self.session.said[0], self.session.said[1])

    async def test_unfinished_clause_waits(self):
        await self.asked()
        self.session.speak("I would use a unique key and")
        await asyncio.sleep(0.25)
        self.session.speak("replay the order.")
        await self.until(self.answers)
        self.assertEqual(
            self.answers()[0][1], "I would use a unique key and replay the order."
        )

    async def test_filler_replays_an_interrupted_question(self):
        await self.until(lambda: self.session.said)
        await asyncio.sleep(0.15)
        self.session.speak("Okay.")
        await self.until(lambda: len(self.session.said) == 2)
        self.assertEqual(self.session.said[0], self.session.said[1])
        self.assertEqual((self.answers(), state(self.sid)["index"]), ([], 0))

    async def test_loudspeaker_echo_is_not_an_answer(self):
        await self.until(lambda: self.session.said)
        await asyncio.sleep(0.1)
        question = " ".join(self.session.said[0].split()[-8:])
        self.session.speak(question)
        await self.until(lambda: len(self.session.said) == 2)
        self.assertEqual(self.session.said[0], self.session.said[1])
        self.assertTrue(self.session.handle.fixed)
        self.session.speak(question)  # The repeat plays to the end.
        await asyncio.sleep(0.5)
        self.assertEqual((len(self.session.said), self.answers()), (2, []))
        self.session.speak("I would use a unique key.")
        await self.until(self.answers)
        self.assertEqual(self.answers(), [(0, "I would use a unique key.")])

    async def test_candidate_can_still_interrupt(self):
        await self.until(lambda: self.session.said)
        await asyncio.sleep(0.1)
        self.session.speak("I would use a unique key.")
        await self.until(self.answers)
        self.assertEqual(self.answers(), [(0, "I would use a unique key.")])

    async def test_repeating_the_question_aloud_is_kept(self):
        await self.asked()
        self.enterContext(patch.object(worker, "SILENCE", 5))
        await asyncio.sleep(worker.TAIL)
        words = " ".join(self.session.said[0].split()[-8:])
        self.session.speak(words)
        await self.until(self.answers)
        self.assertEqual(self.answers(), [(0, words)])

    async def test_silence_checks_in_then_moves_on(self):
        await self.until(lambda: state(self.sid)["index"] == 1, 8)
        actions = [t.get("action") for t in records(self.sid) if t.get("action")]
        self.assertEqual(actions, ["CHECKIN", "CHECKIN", "NEXT"])

    async def test_answer_that_starts_during_a_check_in(self):
        real = worker.submit

        def interrupted(*args, **options):
            # The candidate starts speaking as the silence timer fires.
            self.session.state("speaking")
            real(*args, **options)

        await self.asked()
        with patch.object(worker, "submit", side_effect=interrupted):
            await self.until(lambda: state(self.sid)["pending"])
        self.session.state("listening")
        self.session.callbacks["user_input_transcribed"](
            NS(is_final=True, transcript="I would use a unique key.")
        )
        await self.until(lambda: state(self.sid)["index"] == 1)
        turn = next(t for t in records(self.sid) if t["speaker"] == "candidate")
        self.assertEqual(
            (turn["text"], turn["quality"], turn["question"]),
            ("I would use a unique key.", "clear", 0),
        )

    async def test_time_limit_saves_the_sentence(self):
        await self.asked()
        self.session.state("speaking")
        self.session.callbacks["user_input_transcribed"](
            NS(is_final=True, transcript="The key safeguard is a constraint.")
        )
        edit(self.sid, left=15)
        await asyncio.sleep(0.3)
        self.assertEqual(state(self.sid)["status"], "Active")
        self.session.state("listening")
        await asyncio.wait_for(self.task, 3)
        self.assertEqual(self.answers(), [(0, "The key safeguard is a constraint.")])
        self.assertEqual(state(self.sid)["end"], "Time limit")
        self.assertIn("out of time", worker.farewell(self.sid, self.talk.gen))

    async def test_last_answer_gets_a_goodbye(self):
        edit(self.sid, index=2)
        await self.asked()
        self.session.speak("I would verify old writers have drained.")
        await asyncio.wait_for(self.task, 3)
        self.assertEqual(state(self.sid)["status"], "Closing")
        self.assertIn("last question", worker.farewell(self.sid, self.talk.gen))
        self.assertIsNone(worker.farewell(self.sid, self.talk.gen - 1))

    async def test_replacement_worker_keeps_unsaved_speech(self):
        await self.asked()
        self.session.state("speaking")
        self.session.callbacks["user_input_transcribed"](
            NS(is_final=True, transcript="First part")
        )
        await self.until(lambda: state(self.sid).get("draft") == "First part")
        self.task.cancel()
        await asyncio.sleep(0.05)
        await self.connect()
        await self.asked()
        self.assertIn("Welcome back", self.session.said[0])
        self.session.speak("second part.")
        await self.until(self.answers)
        self.assertEqual(self.answers(), [(0, "First part second part.")])

    async def test_deploy_saves_speech_and_leaves_at_once(self):
        def act(session):
            session.state("speaking")
            # The worker is told to stop before the transcript has arrived.
            asyncio.get_running_loop().call_later(
                0.35,
                session.callbacks["user_input_transcribed"],
                NS(is_final=True, transcript="First part"),
            )
            asyncio.get_running_loop().call_later(0.3, session.state, "listening")
            leave.start()
            self.addCleanup(leave.stop)

        leave = patch.object(worker, "leaving", return_value=True)
        began = time.monotonic()
        _, played, left = await self.enter(act)
        self.assertLess(time.monotonic() - began, 2)
        self.assertEqual((played, len(left)), ([], 1))
        self.assertEqual(state(self.sid)["draft"], "First part")
        self.assertEqual(self.answers(), [])

    async def test_candidate_drop_keeps_speech(self):
        await self.asked()
        self.session.state("speaking")
        self.session.callbacks["user_input_transcribed"](
            NS(is_final=True, transcript="First part")
        )
        self.room.remote_participants.clear()
        await asyncio.sleep(0.3)
        self.assertEqual(self.answers(), [])
        self.room.remote_participants["candidate"] = 1
        await self.until(lambda: "Welcome back" in self.session.said[-1])

    async def test_words_cut_off_by_a_reload_are_not_a_finished_answer(self):
        await self.asked()
        self.session.state("speaking")
        self.room.remote_participants.clear()
        await asyncio.sleep(0.3)
        self.room.remote_participants["candidate"] = 1
        await asyncio.sleep(0.05)
        # The recognizer finishes the old audio only after the candidate is back.
        self.session.callbacks["user_input_transcribed"](
            NS(is_final=True, transcript="I looked at")
        )
        await self.until(lambda: "Welcome back" in self.session.said[-1])
        self.assertEqual(self.answers(), [])
        await asyncio.sleep(0.35)
        self.session.speak("both groups.")
        await self.until(self.answers)
        self.assertEqual(self.answers(), [(0, "I looked at both groups.")])

    async def test_short_fragment_gets_more_time(self):
        await self.asked()
        self.session.speak("can you please")
        await asyncio.sleep(0.25)
        self.assertEqual(self.answers(), [])
        self.session.speak("tell me what a retry means in this case")
        await self.until(self.answers)
        self.assertTrue(self.answers()[0][1].startswith("can you please tell me"))

    async def test_commands_after_a_saved_half_answer(self):
        edit(self.sid, draft="I would use a unique key")
        self.task.cancel()
        await asyncio.sleep(0.05)
        await self.connect()
        await self.asked()
        self.session.speak("Can you please repeat the question?")
        await self.until(lambda: "Let me repeat that" in self.session.said[-1])
        self.assertEqual(self.answers(), [])
        await asyncio.sleep(0.35)
        self.session.speak("Skip this question.")
        await self.until(lambda: state(self.sid)["index"] == 1)
        turn = [t for t in records(self.sid) if t["speaker"] == "candidate"][-1]
        self.assertIn("unique key", turn["text"])
        self.assertEqual((turn["quality"], turn["action"]), ("clear", "NEXT"))

    async def test_failed_commit_is_retried(self):
        from sqlalchemy.exc import OperationalError

        await self.asked()
        self.task.cancel()
        await asyncio.sleep(0.05)
        failure = OperationalError("x", {}, Exception())
        with patch.object(worker, "submit", side_effect=failure):
            with self.assertRaises(OperationalError):
                await self.talk.commit("A unique key.")
        await asyncio.sleep(0.1)
        await self.talk.step()
        self.assertEqual(self.talk.text(), "A unique key.")

    async def test_database_load(self):
        await self.asked()
        calls = []
        real = core.save
        with patch.multiple(worker, PEEK=1.0, BEAT=2.0, SILENCE=99):
            with patch(
                "backend.core.save", side_effect=lambda *a: calls.append(real(*a))
            ):
                await asyncio.sleep(4)
        self.assertLessEqual(len(calls), 3)

    async def test_entry_leaves_when_the_candidate_is_deleted(self):
        _, played, left = await self.enter(lambda _: core.erase(self.sid))
        self.assertEqual((played, len(left)), ([], 1))

    async def test_entry_says_goodbye_and_leaves(self):
        edit(self.sid, index=2)
        _, played, left = await self.enter(
            lambda session: session.speak("I would verify old writers have drained.")
        )
        self.assertIn("last question", played[0])
        self.assertEqual(len(left), 1)

    async def enter(self, action):
        """Run the worker entry point and act once the first prompt has played."""
        self.task.cancel()
        session, played, left = Session(), [], []
        session.say_original = session.say

        def say(words, **options):
            handle = session.say_original(words, **options)

            async def wait():
                played.append(words)

            handle.wait_for_playout = wait
            return handle

        async def nothing(*_, **__):
            pass

        session.say, session.start, session.aclose = say, nothing, nothing
        self.room.name, self.room.isconnected = self.sid, lambda: True
        ctx = NS(
            room=self.room,
            proc=NS(userdata=dict(vad=None)),
            connect=nothing,
            shutdown=left.append,
        )
        with (
            patch.object(worker.agents, "AgentSession", return_value=session),
            patch.object(worker.gnani, "STT"),
            patch.object(worker.gnani, "TTS"),
        ):
            self.task = asyncio.create_task(worker.entry(ctx))
            await self.until(lambda: session.said)
            await asyncio.sleep(0.35)
            action(session)
            await asyncio.wait_for(self.task, 3)
        return session, played, left


@unittest.skipUnless(worker, "livekit-agents is not installed")
class Dispatch(unittest.TestCase):
    def test_speech_settings_are_accepted(self):
        """Build the real clients. They reject retired models and wrong voices."""
        import os

        with patch.dict(os.environ, GNANI_API_KEY="test"):
            self.assertEqual(worker.text_to_speech().model, "timbre-v2.5")
            worker.speech_to_text()

    def test_room_token_requests_the_agent(self):
        import base64
        import json
        import os

        from backend import api

        sid = start(voice=True)
        keys = dict(LIVEKIT_API_KEY="key", LIVEKIT_API_SECRET="s" * 32)
        with patch("backend.api.voice", True), patch.dict(os.environ, keys):
            body = api.room(sid)["token"].split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        self.assertEqual(
            claims["roomConfig"]["agents"], [{"agentName": core.AGENT_NAME}]
        )
        self.assertFalse(claims["video"]["canPublishData"])

    def test_replacement_only_when_absent(self):
        from livekit import api as livekit

        from backend import api

        agent = livekit.ParticipantInfo(kind=livekit.ParticipantInfo.Kind.AGENT)
        guest = livekit.ParticipantInfo(identity="candidate")
        for people, expected in (([guest], True), ([guest, agent], False)):
            sent = []

            class Service:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, *_):
                    pass

                async def list_participants(self, _):
                    return livekit.ListParticipantsResponse(participants=people)

                async def create_dispatch(self, request):
                    sent.append((request.agent_name, request.room))

                room = agent_dispatch = property(lambda self: self)

            with patch("livekit.api.LiveKitAPI", Service):
                self.assertEqual(asyncio.run(api.dispatch("room-1")), expected)
            self.assertEqual(sent, [(core.AGENT_NAME, "room-1")] * expected)


if __name__ == "__main__":
    unittest.main()
