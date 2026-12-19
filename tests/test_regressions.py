"""One test per defect found in review, at the policy, session and HTTP layers."""

import threading
import time
import unittest
from unittest.mock import patch

import test_app  # Sets the isolated environment before backend imports.
from fastapi.testclient import TestClient

from backend import api, core, llm, policy
from backend.api import app
from backend.core import seed, sessions, tx
from backend.policy import local, quick, route, unfinished
from backend.summary import overview

Q = seed["questions"][0]


def partial(*_):
    return llm.Analysis(intent="answer", coverage="partial", gaps=[])


def start(**extra):
    sid, rid = core.uid(), core.uid()
    with tx() as db:
        db.execute(core.insert(core.roles).values(id=rid, rubric=seed))
        s = dict(id=sid, consent=time.time(), retention_days=30, **extra)
        db.execute(
            core.insert(sessions).values(id=sid, role=rid, created=time.time(), state=s)
        )
        core.begin(db, s, seed)
    return sid


def state(sid):
    with tx() as db:
        return core.read(db, sid)[0]


def edit(sid, **attrs):
    with tx() as db:
        s, _ = core.read(db, sid)
        s.update(attrs)
        core.save(db, s)


def records(sid):
    with tx() as db:
        return core.history(db, sid)


def say(sid, text, **options):
    core.submit(sid, state(sid)["seq"], text, state(sid)["generation"], **options)


def tearDownModule():
    """Leave no queued jobs behind for modules that run later."""
    with tx() as db:
        db.execute(core.delete(sessions))
        db.execute(core.delete(core.roles))


class Commands(unittest.TestCase):
    def test_model_repeat_label_is_checked(self):
        answer = "I would store a request key with each order and replay it on retry"
        self.assertFalse(policy.asks_repeat(answer))
        for text in (
            "Sorry?",
            "I did not quite catch the second half of what you asked",
        ):
            self.assertTrue(policy.asks_repeat(text), text)
        misread = llm.Analysis(intent="repeat", coverage="none", gaps=[])
        with patch("backend.llm.analyze", return_value=misread):
            q = seed["questions"][0]
            a, failed = core.classify(q, [], dict(text=answer), [], [])
        self.assertEqual((a.intent, failed), ("answer", False))

    def test_contradictory_label_keeps_the_follow_up(self):
        q = seed["questions"][0]
        gap = q["probes"][0]["gap"]
        for intent, coverage, expected in (
            ("answer", "complete", ("partial", [gap])),
            ("answer", "none", ("none", [])),
            ("off_topic", "partial", ("partial", [])),
        ):
            reply = llm.Analysis(intent=intent, coverage=coverage, gaps=[gap])
            with (
                patch("backend.llm.call", return_value=reply),
                patch.dict("os.environ", MODE="voice"),
            ):
                a = llm.analyze(q, [], "x")
            self.assertEqual((a.coverage, a.gaps), expected)

    def test_echo(self):
        prompt = "How would you stop a retry from creating a second order?"
        for text in (
            prompt,
            "stop a retry from creating",
            "you stop a retry for creating a second order",
        ):
            self.assertTrue(policy.echo(text, prompt), text)
        for text in (
            "a second order",
            "I would stop it with a unique key and replay the saved order",
            "To stop a retry I would store a request key",
        ):
            self.assertFalse(policy.echo(text, prompt), text)

    def test_whole_utterances(self):
        for text, last, expected in [
            ("Sorry, could you say that again?", None, "repeat"),
            ("Can you please repeat the question?", None, "repeat"),
            ("I didn't catch that.", None, "repeat"),
            ("Please stop the interview", None, "stop"),
            ("I want to end the interview.", None, "stop"),
            ("Skip this question please", None, "skip"),
            ("Let's move on to the next question", None, "skip"),
            ("Okay.", None, "filler"),
            ("Hmm, let me think about that for a moment", None, "filler"),
            ("No.", "NUDGE", "skip"),
            ("Yes, please", "CONFIRM", "stop"),
            ("No, continue", "CONFIRM", "continue"),
        ]:
            self.assertEqual(quick(text, last), expected, text)

    def test_answers_reach_the_classifier(self):
        for text in [
            "I would stop the deployment and roll back.",
            "Stop accepting writes first.",
            "I'd repeat the request with the same key.",
            "Skip the duplicate insert and return the saved order.",
            "No.",
            "Okay, I would add a unique constraint.",
            "Let me think. A unique key per request.",
            "End the transaction before calling the other service.",
        ]:
            self.assertIsNone(quick(text), text)
        self.assertIsNone(quick("I would add a unique key", "CONFIRM"))

    def test_yes_can_answer_a_follow_up(self):
        self.assertIsNone(quick("Yes.", "PROBE"))
        self.assertEqual(quick("Okay.", "PROBE"), "filler")

    def test_unfinished(self):
        self.assertTrue(unfinished("I would use a unique key, and"))
        self.assertTrue(unfinished("First,"))
        self.assertFalse(unfinished("I would return the saved order."))


class Routing(unittest.TestCase):
    def test_repeat_never_advances(self):
        for count in range(6):
            action, words, _ = route(Q, 0, 300, ["REPEAT"] * count, local("repeat"))
            self.assertEqual(action, "REPEAT")
            self.assertEqual("skip" in words, count >= 2)

    def test_silence_and_empty_answers(self):
        self.assertEqual(route(Q, 0, 300, [], local("silence"))[0], "CHECKIN")
        self.assertEqual(route(Q, 0, 300, ["CHECKIN"] * 2, local("silence"))[0], "NEXT")
        self.assertEqual(route(Q, 0, 100, [], local("silence"))[0], "NEXT")
        empty = llm.Analysis(intent="answer", coverage="none", gaps=[])
        self.assertEqual(route(Q, 0, 300, [], empty)[0], "NUDGE")
        self.assertEqual(route(Q, 0, 300, ["NUDGE"], empty)[0], "NEXT")


class Sessions(unittest.TestCase):
    def test_repeat_button_twice(self):
        sid = start()
        for _ in range(4):
            say(sid, "Repeat", repeat=True)
        s = state(sid)
        self.assertEqual(s["index"], 0)
        self.assertIn(Q["ask"], s["prompt"])

    def test_stop_needs_confirmation(self):
        sid = start()
        # The classifier may be wrong about "stop", so it cannot end a session alone.
        stop = llm.Analysis(intent="stop", coverage="none", gaps=[])
        with patch("backend.llm.analyze", return_value=stop):
            say(sid, "I would roll back the release right away")
            self.assertNotIn("CONFIRM", state(sid)["used"])
            say(sid, "Could we finish the interview here for today?")
        self.assertEqual(state(sid)["status"], "Active")
        self.assertEqual(state(sid)["used"][-1], "CONFIRM")
        say(sid, "no")
        s = state(sid)
        self.assertEqual((s["status"], s["index"]), ("Active", 0))
        self.assertIn(Q["ask"], s["prompt"])
        say(sid, "stop")
        say(sid, "yes")
        self.assertEqual(
            (state(sid)["status"], state(sid)["end"]), ("Processing", "Stopped")
        )

    def test_model_failure(self):
        sid = start()
        with patch("backend.llm.analyze", side_effect=TimeoutError) as fn:
            say(sid, "Sorry, could you say that again?")
            fn.assert_not_called()
            self.assertEqual(state(sid)["index"], 0)
            say(sid, "I would use a unique key.")
            self.assertEqual(fn.call_count, 2)
        answer = records(sid)[3]
        self.assertTrue(answer["model_error"])
        self.assertEqual((answer["quality"], state(sid)["index"]), ("clear", 1))
        sid = start()
        with patch("backend.llm.analyze", side_effect=[TimeoutError, partial()]):
            say(sid, "I would use a unique key.")
        self.assertFalse(records(sid)[1]["model_error"])

    def test_speech_during_analysis_rejoins_the_answer(self):
        sid = start()
        with patch("backend.llm.analyze", side_effect=partial):
            say(sid, "A unique key", ready=lambda: False)
            self.assertEqual((state(sid)["index"], state(sid)["pending"]), (0, 2))
            self.assertTrue(core.extend(sid, 0, "and replay the saved order."))
            core.resolve(sid, 0)
        turns = records(sid)
        self.assertEqual(turns[1]["text"], "A unique key and replay the saved order.")
        self.assertEqual((turns[1]["question"], state(sid)["index"]), (0, 1))

    def test_text_changed_during_analysis_is_not_routed(self):
        sid = start()

        def slow(*_):
            core.extend(sid, 0, "more")
            return partial()

        with patch("backend.llm.analyze", side_effect=slow):
            say(sid, "first")
        self.assertEqual((state(sid)["pending"], state(sid)["index"]), (2, 0))

    def test_time_limit_keeps_speech(self):
        for complete, quality in ((True, "clear"), (False, "incomplete")):
            sid = start(voice=True)
            edit(sid, left=19)
            with tx() as db:
                s, _ = core.read(db, sid)
                core.tick(db, s, True)
            self.assertEqual(state(sid)["status"], "Active")
            core.conclude(sid, 0, "The safeguard is a constraint", complete)
            self.assertEqual(records(sid)[-1]["quality"], quality)
            self.assertEqual(state(sid)["end"], "Time limit")

    def test_sweep_skips_healthy_sessions(self):
        sid = start(voice=True)
        with patch("backend.core.tick") as fn:
            core.sweep()
            self.assertNotIn(sid, [c.args[1]["id"] for c in fn.call_args_list])
            edit(sid, beat=time.time() - 10)
            core.sweep()
            self.assertIn(sid, [c.args[1]["id"] for c in fn.call_args_list])

    def test_retention_follows_consent(self):
        def age(sid, days):
            with tx() as db:
                db.execute(
                    core.update(sessions)
                    .where(sessions.c.id == sid)
                    .values(created=time.time() - days * 86400)
                )

        def exists(sid):
            with tx() as db:
                return bool(
                    db.scalar(core.select(sessions.c.id).where(sessions.c.id == sid))
                )

        current, old = start(), start()
        with tx() as db:
            s, _ = core.read(db, old)
            del s["retention_days"]  # Consent given under the 24-hour disclosure.
            core.save(db, s)
        age(current, 2)
        age(old, 2)
        core.purge()
        self.assertEqual((exists(current), exists(old)), (True, False))
        age(current, 31)
        core.purge()
        self.assertFalse(exists(current))

    def test_parallel_evaluation_and_retry(self):
        sid = start()
        with patch("backend.llm.analyze", side_effect=partial):
            for _ in seed["questions"]:
                say(sid, "I would use a unique key.")
        with tx() as db:
            s, _ = core.read(db, sid)
            core.finish(db, s, "Completed")

        together = threading.Barrier(len(seed["questions"]))

        def rate(q, turns, rules):
            together.wait(5)  # Raises unless every question is scored at once.
            return dict(level=2, reason=q["id"], quotes=[])

        with patch("backend.llm.evaluate", side_effect=rate):
            while state(sid)["status"] == "Processing":
                core.evaluate_one()
        with tx() as db:
            result = db.scalar(
                core.select(core.jobs.c.result).where(core.jobs.c.sid == sid)
            )
        self.assertEqual(
            [x["reason"] for x in result["items"]], [q["id"] for q in seed["questions"]]
        )
        self.assertEqual(state(sid)["status"], "Ready")


    def test_scoring_retry_keeps_finished_ratings(self):
        sid = start()
        with patch("backend.llm.analyze", side_effect=partial):
            for _ in seed["questions"]:
                say(sid, "I would use a unique key.")
        with tx() as db:
            core.finish(db, core.read(db, sid)[0], "Completed")
        calls = []

        def rate(q, turns, rules):
            calls.append(q["id"])
            if q["id"] == seed["questions"][1]["id"] and calls.count(q["id"]) < 5:
                raise TimeoutError  # Longer than the old limit of three attempts.
            return dict(level=2, reason=q["id"], quotes=[])

        staff = TestClient(app)
        staff.post("/api/login", json=dict(password="test"))
        with (
            patch("backend.llm.evaluate", side_effect=rate),
            patch("backend.core.RETRY_DELAYS", (0,) * 5),
        ):
            core.evaluate_one()
            self.assertIsNone(staff.get("/api/report/" + sid).json()["report"])
            while state(sid)["status"] == "Processing":
                core.evaluate_one()
        self.assertEqual(state(sid)["status"], "Ready")
        self.assertEqual(
            [calls.count(q["id"]) for q in seed["questions"]], [1, 5, 1]
        )

    def test_answer_with_a_repeat_request_is_evidence(self):
        repeat = llm.Analysis(intent="repeat", coverage="none", gaps=[])
        words = "I would put a unique constraint on the request key, sorry can you repeat the question"
        for text, quality in (
            (words, "clear"),
            ("sorry the audio dropped can you repeat the question for me", "repeat"),
        ):
            sid = start()
            with patch("backend.llm.analyze", return_value=repeat):
                say(sid, text)
            turn = [t for t in records(sid) if t["speaker"] == "candidate"][0]
            self.assertEqual((turn["quality"], turn["action"]), (quality, "REPEAT"))

    def test_unreliable_turn_does_not_erase_a_clear_answer(self):
        turn = lambda n, quality: dict(
            id=n, speaker="candidate", quality=quality, text="Use a unique key."
        )
        rating = llm.Rating(
            level=2, reason="r", quotes=[dict(turn=1, text="unique key")]
        )
        for quality in ("disputed", "incomplete"):
            with patch("backend.llm.rate", return_value=rating) as rate:
                item = llm.evaluate(Q, [turn(1, "clear"), turn(2, quality)], [])
            self.assertEqual((item["level"], item["left_out"]), (2, [2]))
            self.assertEqual([t["turn"] for t in rate.call_args.args[2]], [1])
            v = overview(
                dict(end="Completed"), dict(questions=[Q]), [], dict(items=[item])
            )
            self.assertIn("leave out", v["cautions"][0])
            alone = llm.evaluate(Q, [turn(2, quality)], [])
            self.assertIsNone(alone["level"])

    def test_rate_limited_backup_is_not_asked_again(self):
        asked = []

        def call(prefix, schema, instruction, data, target=None):
            asked.append(schema.__name__)
            if schema is llm.Overlap:
                said = data["next_question"] == Q["probes"][0]["ask"]
                return llm.Overlap(
                    reply_found="x" if said else "none",
                    amount="all" if said else "nothing",
                )
            return llm.Analysis(
                intent="answer", coverage="partial", gaps=[Q["probes"][0]["gap"]]
            )

        models = [(llm.GNANI, "m", "k"), ("http://x", "m", "k")]
        with (
            patch("backend.llm.live_models", return_value=models),
            patch("backend.llm.call", side_effect=call),
            patch.dict(llm.limited, until=time.monotonic() + 60),
        ):
            a = llm.analyze(Q, [], "I would use a unique key.")
        self.assertNotIn("Gaps", asked)
        self.assertEqual(asked.count("Overlap"), len(Q["probes"]))
        self.assertEqual(a.gaps, [])


class Http(unittest.TestCase):
    def setUp(self):
        api.failures.clear()
        self.staff = TestClient(app)
        self.staff.post("/api/login", json=dict(password="test"))

    def publish(self):
        body = dict(role=seed["role"], ref="P", questions=seed["questions"])
        url = self.staff.post("/api/approve", json=body).json()["url"]
        return url.split("/")[-1]

    def test_login_limit(self):
        guest = TestClient(app)

        def attempt(password, ip):
            return guest.post(
                "/api/login",
                json=dict(password=password),
                headers={"x-forwarded-for": "1.2.3.4, " + ip},
            ).status_code

        self.assertEqual([attempt("no", "9.9.9.9") for _ in range(8)], [401] * 8)
        self.assertEqual(attempt("test", "9.9.9.9"), 429)
        self.assertEqual(attempt("test", "8.8.8.8"), 200)

    def test_reissue_moves_a_session(self):
        first, second = TestClient(app), TestClient(app)
        first.post("/api/redeem", json=dict(token=self.publish()))
        first.post("/api/action", json=dict(action="consent"))
        sid = self.staff.get("/api/workspace").json()["sessions"][0]["id"]
        self.assertEqual(
            first.post("/api/reissue", json=dict(sid=sid)).status_code, 401
        )
        link = self.staff.post("/api/reissue", json=dict(sid=sid)).json()
        self.assertEqual(first.get("/api/me").status_code, 401)
        token = dict(token=link.split("/")[-1])
        self.assertEqual(second.post("/api/redeem", json=token).status_code, 200)
        self.assertEqual(second.get("/api/me").json()["status"], "Consented")

    def test_invite_keeps_an_interview_in_progress(self):
        body = dict(role=seed["role"], questions=seed["questions"])
        role = self.staff.post("/api/roles", json=body).json()
        invite = dict(role=role, ref="Same")
        url = self.staff.post("/api/invite", json=invite).json()
        c = TestClient(app)
        c.post("/api/redeem", json=dict(token=url.split("/")[-1]))
        for action in ("consent", "start"):
            c.post("/api/action", json=dict(action=action))
        sid = self.staff.get("/api/workspace").json()["sessions"][0]["id"]
        self.staff.post("/api/reissue", json=dict(sid=sid))
        self.staff.post("/api/invite", json=invite)
        self.assertEqual(self.staff.get("/api/report/" + sid).status_code, 200)

    def test_large_bodies_are_refused_before_sign_in(self):
        guest = TestClient(app)
        files = dict(file=("a.txt", b"x" * (4 * 1024 * 1024)))
        self.assertEqual(guest.post("/api/resume", files=files).status_code, 413)
        chunks = guest.post("/api/login", content=iter([b"{}"]))
        self.assertEqual(chunks.status_code, 411)

    def test_voice_question_text_needs_captions(self):
        c = TestClient(app)
        c.post("/api/redeem", json=dict(token=self.publish()))
        sid = self.staff.get("/api/workspace").json()["sessions"][0]["id"]
        with tx() as db:
            s, r = core.read(db, sid)
            s["voice"] = True
            core.begin(db, s, r)
        me = c.get("/api/me").json()
        self.assertTrue(me["prompted"])
        self.assertNotIn(Q["ask"], str(me))
        for _ in range(60):  # A full activity log cannot hide the request.
            c.post("/api/signal", json=dict(kind="hidden", ms=1))
        c.post("/api/signal", json=dict(kind="captions"))
        self.assertIn(Q["ask"], c.get("/api/me").json()["prompt"])
        report = self.staff.get("/api/report/" + sid).json()
        self.assertTrue(report["integrity"]["captions"])

    def finished(self, role, ref, levels):
        """Complete a synthetic interview with the given ratings."""
        invite = dict(role=role, ref=ref)
        url = self.staff.post("/api/invite", json=invite).json()
        c = TestClient(app)
        c.post("/api/redeem", json=dict(token=url.split("/")[-1]))
        for action in ("consent", "start"):
            c.post("/api/action", json=dict(action=action))
        with patch("backend.llm.analyze", side_effect=partial):
            for _ in seed["questions"]:
                seq = c.get("/api/me").json()["seq"]
                body = dict(action="answer", seq=seq, text="Use a key")
                c.post("/api/action", json=body)
        c.post("/api/action", json=dict(action="finish"))
        ids = {q["id"]: n for q, n in zip(seed["questions"], levels)}

        def rate(q, *_):
            return dict(level=ids[q["id"]], reason="r", quotes=[])

        sid = next(
            s["id"]
            for s in self.staff.get("/api/workspace").json()["sessions"]
            if s["ref"] == ref and s["role"] == role
        )
        with patch("backend.llm.evaluate", side_effect=rate):
            while state(sid)["status"] == "Processing":
                core.evaluate_one()
        return sid, c

    def template(self):
        body = dict(role=seed["role"], questions=seed["questions"])
        return self.staff.post("/api/roles", json=body).json()

    def test_compare(self):
        role = self.template()
        first, _ = self.finished(role, "Zed", [2, 1, 0])
        self.finished(role, "Amy", [2, 2, None])
        self.staff.post("/api/invite", json=dict(role=role, ref="Not started"))
        note = dict(outcome="Advance", note="n")
        self.staff.post("/api/report/" + first, json=note)
        path = "/api/compare/" + role
        self.assertEqual(TestClient(app).get(path).status_code, 401)
        data = self.staff.get(path).json()
        self.assertEqual([c["ref"] for c in data["candidates"]], ["Zed", "Amy"])
        zed, amy = data["candidates"]
        self.assertEqual([x["level"] for x in zed["items"]], [2, 1, 0])
        self.assertEqual((zed["decision"], zed["confidence"]), ("Advance", "High"))
        self.assertEqual((amy["decision"], amy["confidence"]), (None, "Medium"))
        self.publish()
        personal = self.staff.get("/api/workspace").json()["sessions"][0]["role"]
        self.assertEqual(self.staff.get("/api/compare/" + personal).status_code, 409)

    def test_delete_candidate(self):
        role = self.template()
        kept, _ = self.finished(role, "Keep", [2, 2, 2])
        gone, c = self.finished(role, "Gone", [2, 2, 2])
        path = "/api/report/" + gone
        self.staff.post(path, json=dict(outcome="Reject", note="n"))
        self.assertEqual(c.delete(path).status_code, 401)
        hostile = {"origin": "https://evil.example"}
        self.assertEqual(self.staff.delete(path, headers=hostile).status_code, 403)
        self.assertEqual(self.staff.delete(path).status_code, 200)
        self.assertEqual(self.staff.delete(path).status_code, 404)
        self.assertEqual(c.get("/api/me").status_code, 401)
        with tx() as db:
            for table in (core.turns, core.jobs, core.reviews, core.quotes):
                rows = core.select(table).where(table.c.sid == gone)
                self.assertIsNone(db.execute(rows).first())
        self.assertEqual(self.staff.get("/api/report/" + kept).status_code, 200)
        self.publish()
        newest = self.staff.get("/api/workspace").json()["sessions"][0]
        self.staff.delete("/api/report/" + newest["id"])
        ids = [r["id"] for r in self.staff.get("/api/workspace").json()["roles"]]
        self.assertNotIn(newest["role"], ids)
        self.assertIn(role, ids)

    def test_browser_consent_payload(self):
        c = TestClient(app)
        c.post("/api/redeem", json=dict(token=self.publish()))
        seq = c.get("/api/me").json()["seq"]
        self.assertIsNone(seq)
        for action in ("consent", "start"):
            body = dict(action=action, text="", seq=seq)
            self.assertEqual(c.post("/api/action", json=body).status_code, 200)

    def test_invitation_window(self):
        token = self.publish()
        sid = self.staff.get("/api/workspace").json()["sessions"][0]["id"]
        edit(sid, invited=time.time() - 6 * 86400)
        self.assertEqual(
            TestClient(app).post("/api/redeem", json=dict(token=token)).status_code, 200
        )
        token = self.publish()
        sid = self.staff.get("/api/workspace").json()["sessions"][0]["id"]
        edit(sid, invited=time.time() - 8 * 86400)
        self.assertEqual(
            TestClient(app).post("/api/redeem", json=dict(token=token)).status_code, 410
        )

    def test_report_context(self):
        c = TestClient(app)
        c.post("/api/redeem", json=dict(token=self.publish()))
        for action in ("consent", "start"):
            c.post("/api/action", json=dict(action=action))
        kinds = (dict(kind="hidden", ms=4000), dict(kind="captions"))
        for body in (*kinds, dict(kind="reload")):
            self.assertEqual(c.post("/api/signal", json=body).status_code, 200)
        self.assertNotIn("signals", c.get("/api/me").json())
        with patch("backend.llm.analyze", side_effect=partial):
            for _ in seed["questions"]:
                seq = c.get("/api/me").json()["seq"]
                c.post(
                    "/api/action", json=dict(action="answer", seq=seq, text="Use a key")
                )
        # Leaving during the last question is still reported on return.
        late = dict(kind="hidden", ms=2000)
        self.assertEqual(c.post("/api/signal", json=late).status_code, 200)
        c.post("/api/action", json=dict(action="finish"))
        self.assertEqual(c.post("/api/signal", json=late).status_code, 409)
        sid = self.staff.get("/api/workspace").json()["sessions"][0]["id"]
        while state(sid)["status"] == "Processing":
            core.evaluate_one()
        path = "/api/report/" + sid
        report = self.staff.get(path).json()
        self.assertEqual(report["integrity"]["away_seconds"], 6)
        self.assertEqual(report["integrity"]["reloads"], 1)
        self.assertTrue(report["integrity"]["captions"])
        self.assertEqual(report["summary"]["confidence"], "Low")
        self.assertEqual(self.staff.post(path + "/evaluate").status_code, 200)
        self.assertEqual(self.staff.post(path + "/evaluate").status_code, 409)
        while state(sid)["status"] == "Processing":
            core.evaluate_one()
        self.assertEqual(state(sid)["status"], "Needs review")

    def test_start_waits_for_a_free_interviewer(self):
        with tx() as db:
            db.execute(core.delete(sessions))
        busy = start()
        c = TestClient(app)
        c.post("/api/redeem", json=dict(token=self.publish()))
        c.post("/api/action", json=dict(action="consent"))
        go = lambda: c.post("/api/action", json=dict(action="start"))
        with patch.object(api, "MAX_INTERVIEWS", 1):
            refused = go()
            self.assertEqual(refused.status_code, 503)
            self.assertIn("busy", refused.json()["detail"])
            self.assertEqual(c.get("/api/me").json()["status"], "Consented")
            edit(busy, beat=time.time() - 100)  # That candidate has gone.
            self.assertEqual(go().status_code, 200)

    def test_health_and_metrics(self):
        guest = TestClient(app)
        self.assertEqual(guest.get("/api/health").status_code, 200)
        api.cached["at"] = float("-inf")
        sid = start()
        with patch("backend.llm.analyze", side_effect=partial):
            say(sid, "private words")
        response = guest.get("/api/metrics")
        self.assertGreaterEqual(response.json()["analysis"]["count"], 1)
        self.assertNotIn("private", response.text)

    def test_overview(self):
        rubric = dict(questions=[dict(criterion=c) for c in "abcd"])
        items = [dict(level=x, reason="r") for x in (2, 1, 0, None)]
        v = overview(dict(end="Completed"), rubric, [], dict(items=items))
        self.assertEqual([x["criterion"] for x in v["strengths"]], ["a"])
        self.assertEqual([x["criterion"] for x in v["concerns"]], ["c"])
        self.assertEqual((v["assessed"], v["confidence"]), (3, "Medium"))


class Room(unittest.TestCase):
    def test_agent_request_is_throttled(self):
        sid = start(voice=True)
        with (
            patch("backend.api.voice", True),
            patch("backend.api.dispatch", return_value=True) as fn,
        ):
            self.assertTrue(api.agent(sid))
            self.assertFalse(api.agent(sid))
            self.assertEqual(fn.call_count, 1)


class Dialogue(unittest.TestCase):
    """What the interviewer says between questions."""

    def test_declining_skips_without_asking_to_end(self):
        for text in (
            "I am sorry I can't answer this questions",
            "Sorry, I don't know.",
            "I have no idea about this one",
            "No clue, sorry.",
            "I'm not sure.",
        ):
            sid = start()
            with patch("backend.llm.analyze") as model:
                say(sid, text)
            model.assert_not_called()
            s = state(sid)
            self.assertEqual((s["status"], s["index"]), ("Active", 1), text)
            self.assertIn("we can skip that one", s["prompt"])
        for text in (
            "I don't know the formula but I would weigh cost against revenue",
            "I'm not sure, maybe a lock around the insert",
        ):
            self.assertIsNone(quick(text), text)

    def test_asking_for_time_or_attention_is_not_an_answer(self):
        for text in (
            "Give me five minutes",
            "Please wait",
            "Can you give me some time",
            "Excuse me, hello hello hello",
            "I need a few more seconds",
        ):
            self.assertEqual(quick(text), "filler", text)
        self.assertIsNone(quick("It would take ten minutes to run"))

    def test_unclear_audio_does_not_skip_the_question(self):
        sid = start()
        noise = llm.Analysis(intent="unclear", coverage="none", gaps=[])
        with patch("backend.llm.analyze", return_value=noise):
            for _ in range(4):
                say(sid, "the uh blue when")
        self.assertEqual(state(sid)["index"], 0)

    def test_model_stop_label_needs_the_words(self):
        stop = llm.Analysis(intent="stop", coverage="none", gaps=[])
        for text, want in (
            ("Honestly this is something I cannot really help with", "pass"),
            ("I would stop the rollout and revert", "answer"),
            ("I want to leave the interview now because I am busy", "stop"),
        ):
            self.assertEqual(core.checked(stop, text).intent, want, text)

    def test_long_answer_labelled_pass_is_kept(self):
        a = llm.Analysis(intent="pass", coverage="none", gaps=[])
        text = "I would store a request key with each order and replay it on retry"
        self.assertEqual(core.checked(a, text).intent, "answer")
        sid = start()
        with patch("backend.llm.analyze", return_value=a):
            say(sid, "I cannot recall much but a unique key would help there")
        self.assertEqual(records(sid)[1]["quality"], "clear")

    def test_questions_are_announced(self):
        sid = start()
        total = len(seed["questions"])
        self.assertIn("Let's start with question 1.", state(sid)["prompt"])
        answer = llm.Analysis(
            intent="answer",
            coverage="complete",
            gaps=[],
            reply="You would use a unique key.",
        )
        for n in range(2, total + 1):
            with patch("backend.llm.analyze", return_value=answer):
                say(sid, "I would use a unique key.")
            s = state(sid)
            where = "the last question" if n == total else f"question {n}"
            self.assertEqual(
                s["prompt"],
                f"You would use a unique key. Let's move to {where}. " + s["ask"],
            )
            self.assertEqual(s["ask"], seed["questions"][n - 1]["ask"])

    def test_follow_up_refers_to_the_answer(self):
        probe = Q["probes"][0]
        for followup, words in (
            ("", "You would check the ID. " + probe["ask"]),
            ("With that check, what if two copies arrive?", None),
        ):
            a = llm.Analysis(
                intent="answer",
                coverage="partial",
                gaps=[probe["gap"]],
                reply="You would check the ID.",
                followup=followup,
            )
            sid = start()
            with patch("backend.llm.analyze", return_value=a):
                say(sid, "I would check the ID.")
            self.assertEqual(state(sid)["prompt"], words or followup)
            self.assertEqual(state(sid)["ask"], followup or probe["ask"])

    def test_model_wording_cannot_coach_or_judge(self):
        text = "I filled the missing ages with the median"
        ok = "You filled missing ages with the median."
        self.assertEqual(
            policy.safe_reply(ok, text),
            "I heard that you filled missing ages with the median.",
        )
        for bad in (
            "You should check the distribution afterwards.",
            "You filled missing ages with the median, which is excellent.",
            "I'd check the query plan.",
            "You filled missing ages?",
            "",
        ):
            self.assertEqual(policy.safe_reply(bad, text), "", bad)
        ask, question = "How did you check the result?", "How did you clean it?"
        good = "After the median, how did you check the result?"
        self.assertEqual(policy.safe_followup(good, ask, question, text), good)
        for bad in (
            "Did you check the result with a holdout set?",
            "What about the median?",
            "Check the result.",
        ):
            self.assertEqual(policy.safe_followup(bad, ask, question, text), "", bad)

    def test_analysis_started_during_a_pause_is_reused(self):
        sid = start()
        with patch("backend.llm.analyze", side_effect=partial) as model:
            core.prepare(sid, 0, "I would use a unique key.")
            say(sid, "I would use a unique key.")
            self.assertEqual((model.call_count, state(sid)["index"]), (1, 1))
            core.prepare(sid, 0, "I would")
            say(sid, "I would compare traces.")
            self.assertEqual((model.call_count, state(sid)["index"]), (3, 2))

    def test_gnani_leads_and_the_other_model_backs_it_up(self):
        import os

        keys = dict(
            GNANI_API_KEY="g",
            GNANI_LIVE_MODEL="",
            LIVE_API_KEY="k",
            LIVE_MODEL="m",
            LIVE_ENDPOINT="https://backup.example/v1",
        )
        used = []

        def call(prefix, schema, instruction, data, target=None):
            used.append((schema.__name__, target[1]))
            if schema is llm.Gaps:
                return llm.Gaps(
                    intent="answer", coverage="partial", gaps=[Q["probes"][1]["gap"]]
                )
            return llm.Analysis(
                intent="answer", coverage="partial", gaps=[Q["probes"][0]["gap"]]
            )

        with patch.dict(os.environ, keys), patch("backend.llm.call", side_effect=call):
            a = llm.analyze(Q, [], "A unique key")
            self.assertEqual(a.gaps, [Q["probes"][1]["gap"]])
            self.assertEqual(set(used), {("Analysis", "evon-v3.5"), ("Gaps", "m")})
            used.clear()
            llm.analyze(Q, [], "A unique key", 1)
            self.assertEqual(used, [("Analysis", "m")])
            with patch.dict(os.environ, GNANI_LIVE_MODEL="off"):
                self.assertEqual([m[1] for m in llm.live_models()], ["m"])

    def test_answered_follow_up_is_dropped(self):
        import os

        def call(prefix, schema, instruction, data, target=None):
            if schema is llm.Overlap:
                return llm.Overlap(reply_found="replay the saved order", amount="all")
            return llm.Analysis(
                intent="answer", coverage="partial", gaps=[Q["probes"][0]["gap"]]
            )

        keys = dict(GNANI_API_KEY="g", LIVE_API_KEY="")
        with patch.dict(os.environ, keys), patch("backend.llm.call", side_effect=call):
            self.assertEqual(llm.analyze(Q, [], "A key").gaps, [])

    def test_placeholder_scoring_is_retried(self):
        import json
        import os

        import httpx

        from backend import drafting

        def reply(strong):
            item = dict(
                criterion="SQL",
                ask="How would you join these tables?",
                anchors={"0": "Uses a cross join.", "1": "Joins only.", "2": strong},
                probes=[dict(when="x", ask="Why?"), dict(when="y", ask="How?")],
            )
            items = [item, {**item, "ask": "How would you test it?"}]
            content = json.dumps(dict(total=2, questions=items))
            return httpx.Response(
                200,
                request=httpx.Request("POST", "https://example.invalid"),
                json={"choices": [{"message": {"content": content}}]},
            )

        body = drafting.DraftRequest(
            role="Analyst", resume="Built a churn classifier on many rows."
        )
        good = "Explains why unmatched rows are kept."
        replies = [reply("strong reasoning"), reply(good)]
        with (
            patch.dict(os.environ, GNANI_API_KEY="g"),
            patch("backend.drafting.httpx.post", side_effect=replies) as post,
        ):
            draft = drafting.generate(body)
        self.assertEqual(post.call_count, 2)
        self.assertEqual(draft["questions"][0]["anchors"]["2"], good)

    def test_job_description_shapes_the_draft(self):
        import json
        import os

        import httpx

        from backend import drafting

        body = drafting.DraftRequest(
            role="Data Science Intern",
            resume="Built a churn classifier on fifty thousand rows.",
            job_description="Needs SQL window functions. Apply at jobs@example.org",
        )
        sent = {}

        def post(url, **kwargs):
            sent.update(json.loads(kwargs["json"]["messages"][1]["content"]))
            raise httpx.ConnectError("stop here")

        with (
            patch.dict(os.environ, GNANI_API_KEY="g"),
            patch("backend.drafting.httpx.post", side_effect=post),
            self.assertRaises(drafting.HTTPException),
        ):
            drafting.generate(body)
        self.assertIn("SQL window functions", sent["job_description"])
        self.assertNotIn("jobs@example.org", sent["job_description"])


if __name__ == "__main__":
    unittest.main()
