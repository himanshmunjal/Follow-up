import os
import tempfile
import time
import unittest
from unittest.mock import patch

tmp = tempfile.TemporaryDirectory()
os.environ.update(
    DATABASE_URL=os.getenv("TEST_DATABASE_URL") or "sqlite:///" + tmp.name + "/test.db",
    MODE="text",
    LIVE_ENDPOINT="http://model.invalid",
    LIVE_MODEL="test-model",
    LIVE_API_KEY="",
    GNANI_API_KEY="",
    EVAL_API_KEY="",
    RECRUITER_PASSWORD="test",
    ORIGIN="http://testserver",
)
from fastapi.testclient import TestClient

from backend.paths import FIXTURES
from backend.api import Role, app
from backend.core import (
    begin,
    delete,
    engine,
    evaluate_one,
    history,
    insert,
    jobs,
    json,
    llm,
    meta,
    purge,
    quotes,
    read,
    resolve,
    reviews,
    roles,
    route,
    save,
    seed,
    select,
    sessions,
    submit,
    tick,
    turns,
    tx,
    uid,
    update,
)

meta.create_all(engine)


class Check(unittest.TestCase):
    def test_workflow(self):
        admin = TestClient(app)
        c = TestClient(app)
        self.assertEqual(c.get("/api/workspace").status_code, 401)
        admin.post("/api/login", json=dict(password="test"))
        role = admin.post(
            "/api/roles", json=dict(role=seed["role"], questions=seed["questions"])
        ).json()

        def invite():
            return (
                admin.post("/api/invite", json=dict(role=role, ref="P1"))
                .json()
                .split("/")[-1]
            )

        first = invite()
        second = invite()

        def redeem(token):
            return c.post("/api/redeem", json=dict(token=token)).status_code

        self.assertEqual(
            [redeem(first), redeem(second), redeem(second)], [410, 200, 410]
        )
        sid = admin.get("/api/workspace").json()["sessions"][0]["id"]
        url = "/api/report/" + sid
        self.assertEqual(c.get(url).status_code, 401)

        def action(a, seq=0, text=""):
            return c.post(
                "/api/action", json=dict(action=a, seq=seq, text=text)
            ).status_code

        self.assertEqual(action("start"), 409)
        self.assertEqual(action("consent"), 200)
        self.assertEqual(action("start"), 200)
        self.assertEqual(action("answer", 1, "Check for the request ID"), 200)
        self.assertEqual(action("answer", 1, "Duplicate"), 409)
        self.assertIn("two copies", c.get("/api/me").json()["prompt"])
        self.assertEqual(action("dispute", 2), 200)
        for n in (3, 5, 7):
            self.assertEqual(action("answer", n, "More evidence."), 200)
        self.assertEqual(c.get("/api/me").json()["status"], "Closing")
        self.assertEqual(action("dispute", 8), 200)
        self.assertEqual(action("finish"), 200)
        self.assertTrue(evaluate_one())
        self.assertFalse(evaluate_one())
        report = admin.get(url).json()
        self.assertEqual(len(report["turns"]), 8)
        self.assertIsNone(report["report"]["items"][0]["level"])
        for outcome in ("Needs review", "Advance"):
            self.assertEqual(
                admin.post(url, json=dict(note="human", outcome=outcome)).status_code,
                200,
            )
        self.assertEqual(len(admin.get(url).json()["reviews"]), 2)
        self.assertEqual(redeem(invite()), 200)
        self.assertEqual(action("decline"), 200)
        self.assertEqual(action("consent"), 409)
        with tx() as db:
            db.execute(update(sessions).values(created=0))
        purge()
        self.assertEqual(admin.get(url).status_code, 404)
        with tx() as db:
            for table in (jobs, turns, reviews, quotes):
                self.assertFalse(db.execute(select(table)).first())

    def test_quote(self):
        self.assertEqual(llm.locate("Yes,   2.5!", "yes 2.5"), (0, 10))
        for source, quote in [
            ("not valid", "valid"),
            ("2.5", "25"),
            ("no no", "no"),
            ("C++", "C#"),
            ("never one", "one"),
        ]:
            self.assertRaises(ValueError, llm.locate, source, quote)

    def test_policy(self):
        f = json.loads((FIXTURES / "review-cases.json").read_text())
        for case in f["cases"] + f["routing_checks"]:
            q = next(
                x
                for x in seed["questions"]
                if x["id"] == case.get("question_id", "retry")
            )
            a = llm.analyze(q, [], case["first"])
            self.assertEqual(
                route(q, 0, 300, [], a)[::2], (case["action"], case["gap"])
            )
            for left, used in [(174, []), (300, ["PROBE"]), (72, [])]:
                self.assertEqual(route(q, 0, left, used, a)[0], "NEXT")

    def test_clock(self):
        s = dict(status="Active", tick=0, beat=0, left=360, pause=90)
        with patch("backend.core.save"), patch("backend.core.finish") as finish:
            tick(None, s, True, 36)
            self.assertEqual((s["left"], s["pause"]), (354, 60))
            tick(None, s, False, 102)
            finish.assert_called_once_with(None, s, "Interrupted")

    def test_verification_and_retry(self):
        row = dict(id=4, text="Use a unique key.", speaker="candidate", quality="clear")
        valid = llm.Rating(
            level=2, reason="Synthetic", quotes=[dict(turn=4, text="UNIQUE key")]
        )
        invalid = llm.Rating(
            level=1, reason="Synthetic", quotes=[dict(turn=3, text="key")]
        )
        with patch("backend.llm.rate", side_effect=[invalid, valid]) as fn:
            self.assertEqual(
                llm.evaluate({}, [row], [])["quotes"][0]["text"], "unique key"
            )
            self.assertEqual(fn.call_count, 2)
        with patch("backend.llm.rate", return_value=invalid):
            self.assertIsNone(llm.evaluate({}, [row], [])["level"])
        with patch("backend.llm.rate", return_value=valid) as fn:
            self.assertIsNone(
                llm.evaluate({}, [{**row, "quality": "disputed"}], [])["level"]
            )
            fn.assert_not_called()

    def test_recovery(self):
        sid = uid()
        rid = uid()
        with tx() as db:
            db.execute(insert(roles).values(id=rid, rubric=seed))
            s = dict(id=sid, consent=time.time())
            db.execute(
                insert(sessions).values(id=sid, role=rid, created=time.time(), state=s)
            )
            begin(db, s, seed)
        with patch("backend.core.resolve"):
            submit(sid, 1, "Check for the request ID")
        with tx() as db:
            s, _ = read(db, sid)
            self.assertEqual(s["pending"], 2)
            s["generation"] = 1
            save(db, s)
        resolve(sid, 0)
        with tx() as db:
            self.assertEqual(len(history(db, sid)), 2)
        resolve(sid, 1)
        resolve(sid, 1)
        with tx() as db:
            self.assertEqual(len(history(db, sid)), 3)
            self.assertIn("two copies", read(db, sid)[0]["prompt"])
            db.execute(delete(sessions).where(sessions.c.id == sid))

    def test_unknown_gap(self):
        with (
            patch.dict(os.environ, {"LIVE_API_KEY": "fake"}),
            patch(
                "backend.llm.call",
                return_value=llm.Analysis(
                    coverage="partial", intent="answer", gaps=["unapproved"]
                ),
            ),
        ):
            a = llm.analyze(seed["questions"][0], [], "answer")
        self.assertEqual((a.coverage, a.gaps), ("partial", []))

    def test_publish_validation(self):
        import copy

        q = copy.deepcopy(seed["questions"])
        q[0]["anchors"]["1"] = " "
        with self.assertRaises(ValueError):
            Role(role="test", questions=q)
        q = copy.deepcopy(seed["questions"])
        q[0]["probes"][1]["gap"] = "concurrency"
        with self.assertRaises(ValueError):
            Role(role="test", questions=q)

    def test_groq_request_contracts(self):
        import httpx

        endpoint = "https://api.groq.com/openai/v1/chat/completions"
        env = {
            f"{prefix}_{key}": value
            for prefix, size in (("LIVE", 20), ("EVAL", 120))
            for key, value in (
                ("MODEL", f"openai/gpt-oss-{size}b"),
                ("ENDPOINT", endpoint),
                ("API_KEY", "fake"),
            )
        }

        def reply(value):
            return httpx.Response(
                200,
                request=httpx.Request("POST", endpoint),
                json={"choices": [{"message": {"content": json.dumps(value)}}]},
            )

        q = seed["questions"][0]
        with (
            patch.dict(os.environ, env),
            patch.object(
                llm._client,
                "post",
                side_effect=[
                    reply(
                        dict(intent="answer", coverage="partial", gaps=["retry_result"])
                    ),
                    reply(dict(level=None, reason="insufficient", quotes=[])),
                ],
            ) as post,
        ):
            a = llm.analyze(
                q, [], "A shared unique constraint prevents a duplicate write."
            )
            self.assertEqual(a.gaps, ["retry_result"])
            llm.rate(q, seed["rules"], [dict(turn=1, text="unsure")])
            live, evaluation = [c.kwargs["json"] for c in post.call_args_list]
            self.assertEqual(post.call_args_list[0].kwargs["timeout"], 1.5)
            self.assertEqual(live["reasoning_effort"], "low")
            self.assertEqual(evaluation["reasoning_effort"], "medium")
            for req in (live, evaluation):
                self.assertTrue(req["response_format"]["json_schema"]["strict"])
            schema = live["response_format"]["json_schema"]["schema"]
            self.assertEqual(
                schema["properties"]["gaps"]["items"]["enum"],
                [p["gap"] for p in q["probes"]],
            )
            payload = json.loads(evaluation["messages"][1]["content"])
            self.assertEqual(payload["anchors"], q["anchors"])
            self.assertNotIn("probes", payload)
            self.assertFalse(any("probe" in rule.lower() for rule in payload["rules"]))

    def test_conflicting_analysis_keeps_the_gap(self):
        with (
            patch.dict(os.environ, {"LIVE_API_KEY": "fake"}),
            patch(
                "backend.llm.call",
                return_value=llm.Analysis(
                    intent="answer", coverage="complete", gaps=["concurrency"]
                ),
            ),
        ):
            a = llm.analyze(seed["questions"][0], [], "answer")
        self.assertEqual((a.coverage, a.gaps), ("partial", ["concurrency"]))

    def test_smoke_diagnostics(self):
        import httpx
        from scripts.checks import diagnostic

        self.assertEqual(diagnostic(ValueError("unsupported")), "unsupported")
        self.assertEqual(diagnostic(httpx.ReadTimeout("private")), "ReadTimeout")
        self.assertEqual(diagnostic(ValueError("private")), "ValueError")
        self.assertEqual(
            diagnostic(
                httpx.HTTPStatusError(
                    "private",
                    request=httpx.Request("POST", "https://example.invalid"),
                    response=httpx.Response(429),
                )
            ),
            "HTTP 429",
        )

    def test_resume_approval_and_variable_interviews(self):
        import httpx
        import copy

        staff = TestClient(app)
        guest = TestClient(app)
        staff.post("/api/login", json={"password": "test"})
        text = "Designed mobile onboarding flows and tested prototypes. private@example.org"
        body = dict(role="Product Designer", resume=text)
        self.assertEqual(guest.post("/api/draft", json=body).status_code, 401)
        self.assertEqual(guest.post("/api/approve", json={}).status_code, 401)
        self.assertEqual(
            staff.post("/api/draft", json={**body, "resume": " "}).status_code, 422
        )
        reply = {
            "questions": [
                dict(
                    criterion=skill,
                    ask="How did you approach " + skill + "?",
                    anchors={
                        "0": "Contradicts requirements",
                        "1": "Partial method",
                        "2": "Method and verification",
                    },
                    probes=[
                        dict(when="No rationale", ask="Why this method?"),
                        dict(when="Missing outcome", ask="How did you verify?"),
                    ],
                )
                for skill in ("mobile onboarding", "prototyping", "user research")
            ]
        }
        response = httpx.Response(
            200,
            request=httpx.Request("POST", "https://example.invalid"),
            json={"choices": [{"message": {"content": json.dumps(reply)}}]},
        )
        before = staff.get("/api/workspace").json()
        with (
            patch.dict(os.environ, {"GNANI_API_KEY": "fake"}),
            patch("backend.drafting.httpx.post", return_value=response) as call,
        ):
            draft = staff.post("/api/draft", json=body)
            self.assertEqual(draft.status_code, 200, draft.text)
            payload = call.call_args.kwargs["json"]
            self.assertIn("mobile onboarding", payload["messages"][1]["content"])
            self.assertNotIn("private@example.org", str(payload))
        self.assertEqual(before, staff.get("/api/workspace").json())
        base = draft.json()["questions"]
        for count in (1, 4, 6):
            questions = []
            for i in range(count):
                q = copy.deepcopy(base[i % 3])
                q.update(id=str(i), ask=f"Edited question {i}?")
                for j, p in enumerate(q["probes"]):
                    p["gap"] = f"g{i}_{j}"
                questions.append(q)
            result = staff.post(
                "/api/approve",
                json=dict(role=body["role"], ref="Applicant", questions=questions),
            )
            self.assertEqual(result.status_code, 200, result.text)
            rid = result.json()["id"]
            self.assertEqual(
                staff.post("/api/invite", json=dict(role=rid, ref="Other")).status_code,
                409,
            )
            url = result.json()["url"]
            c = TestClient(app)
            self.assertEqual(
                c.post("/api/redeem", json={"token": url.split("/")[-1]}).status_code,
                200,
            )
            self.assertEqual(
                staff.post(
                    "/api/invite", json=dict(role=rid, ref="Applicant")
                ).status_code,
                409,
            )
            for action in ("consent", "start"):
                self.assertEqual(
                    c.post("/api/action", json={"action": action}).status_code, 200
                )
            for i in range(count):
                me = c.get("/api/me").json()
                self.assertEqual(me["count"], count)
                self.assertIn(questions[i]["ask"], me["prompt"])
                self.assertNotIn("anchors", me)
                self.assertEqual(
                    c.post(
                        "/api/action",
                        json=dict(
                            action="answer", seq=me["seq"], text="Example answer"
                        ),
                    ).status_code,
                    200,
                )
            self.assertEqual(c.get("/api/me").json()["status"], "Closing")
            c.post("/api/action", json=dict(action="finish"))
            self.assertTrue(evaluate_one())
            employee = next(
                s
                for s in staff.get("/api/workspace").json()["sessions"]
                if s["role"] == rid
            )
            report = staff.get("/api/report/" + employee["id"]).json()
            self.assertEqual(len(report["report"]["items"]), count)
            self.assertNotIn("private@example.org", str(report))
            with tx() as db:
                db.execute(
                    update(sessions).where(sessions.c.role == rid).values(created=0)
                )
            purge()
            with tx() as db:
                self.assertIsNone(
                    db.scalar(select(roles.c.id).where(roles.c.id == rid))
                )
        for invalid in ([], base * 3):
            self.assertEqual(
                staff.post(
                    "/api/approve",
                    json=dict(role="Designer", ref="A", questions=invalid),
                ).status_code,
                422,
            )
        analysis = llm.Analysis(intent="answer", coverage="partial", gaps=["q1_gap1"])
        self.assertEqual(route(base[0], 0, 300, [], analysis, total=6)[0], "NEXT")
        self.assertEqual(route(base[0], 0, 100, [], analysis, total=1)[0], "PROBE")

    def test_resume_file_and_provider_errors(self):
        import httpx

        staff = TestClient(app)
        staff.post("/api/login", json={"password": "test"})
        text = "Built customer onboarding for a retail payments platform."
        data = {"role": "Designer", "resume": text}
        for name, contents, expected in [
            ("resume.txt", text.encode(), 200),
            ("image.pdf", b"invalid PDF", 422),
            ("resume.txt", b"x" * (2 * 1024 * 1024 + 1), 413),
        ]:
            response = staff.post("/api/resume", files={"file": (name, contents)})
            self.assertEqual(response.status_code, expected)
        for status, content in [
            (403, {}),
            (200, {"choices": [{"message": {"content": "{}"}}]}),
        ]:
            mocked = httpx.Response(
                status,
                json=content,
                request=httpx.Request("POST", "https://example.invalid"),
            )
            with (
                patch.dict(os.environ, {"GNANI_API_KEY": "fake"}),
                patch("backend.drafting.httpx.post", return_value=mocked),
            ):
                response = staff.post("/api/draft", json=data)
                self.assertEqual(response.status_code, 502)
                self.assertNotIn(text, response.text)
                if status == 403:
                    self.assertIn("LLM access", response.text)

    def test_duration_batches(self):
        import httpx
        from backend.drafting import DraftRequest, generate

        def provider(url, **kwargs):
            context = json.loads(kwargs["json"]["messages"][1]["content"])
            offset = len(context["previous"])
            self.assertEqual(context["duration_minutes"], minutes)
            self.assertLessEqual(context["minimum_total"], count)
            self.assertGreaterEqual(context["maximum_total"], count)
            if offset:
                self.assertEqual(context["total"], count)
            batch = [
                dict(
                    ask=f"How did you test feature {i}?",
                    criterion=f"Skill {i}",
                    anchors={"0": "wrong", "1": "partial", "2": "complete"},
                    probes=[
                        dict(when=f"Missing {j}", ask=f"Follow-up {j}?")
                        for j in range(2 + i % 2)
                    ],
                )
                for i in range(offset, min(offset + 5, count))
            ]
            result = json.dumps({"total": count, "questions": batch})
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={"choices": [{"message": {"content": result}}]},
            )

        for minutes, count in ((10, 5), (20, 10), (40, 17), (60, 20), (120, 60)):
            with (
                patch.dict(os.environ, {"GNANI_API_KEY": "fake"}),
                patch("backend.drafting.httpx.post", side_effect=provider) as post,
            ):
                result = generate(
                    DraftRequest(
                        role="QA",
                        duration_minutes=minutes,
                        resume="Tested the billing workflow for a payment application.",
                    )
                )
                self.assertEqual(len(result["questions"]), count)
                self.assertEqual(post.call_count, (count + 4) // 5)
                snapshot = Role(
                    role="QA", duration_minutes=minutes, questions=result["questions"]
                ).snapshot()
                self.assertEqual(snapshot["duration_seconds"], minutes * 60)
                self.assertEqual(
                    len(snapshot["questions"][-1]["probes"]), 2 + (count - 1) % 2
                )
        for invalid in (2, 121, 10.5, "30"):
            with self.assertRaises(ValueError):
                Role(role="QA", duration_minutes=invalid, questions=seed["questions"])
        for n in (1, 4):
            q = {
                **seed["questions"][0],
                "probes": [
                    dict(when="Gap", ask=f"Probe {i}", gap=f"g{i}") for i in range(n)
                ],
            }
            with self.assertRaises(ValueError):
                Role(role="QA", duration_minutes=30, questions=[q])

    def test_longer_interview_followups(self):
        import copy

        q = copy.deepcopy(seed["questions"][0])
        q["probes"].append(
            dict(gap="extra", when="No verification", ask="How would you verify this?")
        )
        rubric = Role(
            role="Developer", duration_minutes=30, questions=[q, seed["questions"][1]]
        ).snapshot()
        sid, rid = uid(), uid()
        with tx() as db:
            db.execute(insert(roles).values(id=rid, rubric=rubric))
            s = dict(id=sid)
            db.execute(
                insert(sessions).values(id=sid, role=rid, created=time.time(), state=s)
            )
            begin(db, s, rubric)
            self.assertEqual(s["left"], 1800)
            self.assertEqual(history(db, sid)[0]["seconds"], 0)

        def classify(current, history, text, attempt=0):
            available = [p["gap"] for p in current["probes"]]
            return llm.Analysis(intent="answer", coverage="partial", gaps=available[:1])

        with patch("backend.llm.analyze", side_effect=classify):
            for seq in [1, 3, 5, 7]:
                submit(sid, seq, "Partial response")
        with tx() as db:
            s, _ = read(db, sid)
            self.assertEqual(s["index"], 1)
            self.assertEqual(s["asked"], [])
            self.assertEqual(
                [t["gap"] for t in history(db, sid) if t.get("gap")],
                ["concurrency", "retry_result", "extra"],
            )
            db.execute(delete(sessions).where(sessions.c.id == sid))
            db.execute(delete(roles).where(roles.c.id == rid))
        a = llm.Analysis(intent="answer", coverage="partial", gaps=["concurrency"])
        self.assertEqual(
            route(q, 0, 360, [], a, total=2, duration=1800, max_probes=3)[0], "NEXT"
        )
        self.assertEqual(
            route(q, 0, 361, [], a, total=2, duration=1800, max_probes=3)[0], "PROBE"
        )
        self.assertEqual(
            route(
                q,
                0,
                900,
                ["PROBE"],
                a,
                total=2,
                duration=1800,
                max_probes=3,
                asked=["concurrency"],
            )[0],
            "NEXT",
        )
