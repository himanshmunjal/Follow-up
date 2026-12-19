import json
import os
import time
import unittest
from unittest.mock import patch

import test_app  # noqa: F401  Sets the isolated environment.
import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.api import app
from backend.drafting import GROUP_PROMPT, OPENING, PROMPT

JOB = "Build reliable web services in Python and explain database choices."


class Group(unittest.TestCase):
    def setUp(self):
        self.staff = TestClient(app)
        self.staff.post("/api/login", json=dict(password="test"))

    def draft(self, count, path="draft", **body):
        """Answer as a provider that plans `count` questions in total."""
        self.seen = []

        def provider(url, **kwargs):
            system, user = kwargs["json"]["messages"]
            context = json.loads(user["content"])
            self.seen.append((system["content"], context))
            done = len(context["previous"])
            batch = [
                dict(
                    ask=f"How would you handle case {i}?",
                    criterion=f"Skill {i}",
                    anchors={"0": "wrong", "1": "partial", "2": "complete"},
                    probes=[
                        dict(when="No reason", ask="Why?"),
                        dict(when="No check", ask="How would you check?"),
                    ],
                )
                for i in range(done, min(done + 5, count))
            ]
            text = json.dumps({"total": count, "questions": batch})
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={"choices": [{"message": {"content": text}}]},
            )

        with (
            patch.dict(os.environ, GNANI_API_KEY="fake"),
            patch("backend.drafting.httpx.post", side_effect=provider),
        ):
            return self.staff.post("/api/" + path, json=body)

    def test_group_draft(self):
        for minutes, count in ((3, 2), (15, 6), (15, 7), (40, 17)):
            res = self.draft(
                count,
                role="Developer",
                duration_minutes=minutes,
                job_description=JOB,
                group=True,
                level="Final-year students",
            )
            self.assertEqual(res.status_code, 200, res.text)
            questions = res.json()["questions"]
            self.assertEqual(len(questions), count)
            self.assertEqual(
                [q["ask"] for q in questions].count(OPENING["ask"]), 1
            )
            self.assertEqual(questions[0]["ask"], OPENING["ask"])
            self.assertEqual(
                [q["id"] for q in questions], [f"q{i + 1}" for i in range(count)]
            )
            for system, context in self.seen:
                self.assertEqual(system, GROUP_PROMPT)
                self.assertNotIn("resume", context)
                self.assertEqual(context["candidate_level"], "Final-year students")
            # The draft can be approved for everyone without changes.
            saved = self.staff.post(
                "/api/roles",
                json=dict(
                    role="Developer", duration_minutes=minutes, questions=questions
                ),
            )
            self.assertEqual(saved.status_code, 200, saved.text)

    def test_sources(self):
        resume = "Built a payments service and tested failure handling."
        for body in (
            dict(group=True),
            dict(group=True, job_description="Too short"),
            dict(group=True, job_description=JOB, resume=resume),
            dict(job_description=JOB),
        ):
            res = self.draft(5, role="Developer", duration_minutes=15, **body)
            self.assertEqual(res.status_code, 422, body)
            self.assertEqual(self.seen, [])

    def test_slow_batch_keeps_the_connection_open(self):
        body = dict(role="Developer", group=True, job_description=JOB)

        def slow(_):
            time.sleep(0.3)
            return {"total": 2}

        def failing(_):
            time.sleep(0.3)
            raise HTTPException(502, "Provider failed")

        for work, expected in (
            (slow, {"total": 2}),
            (failing, {"error": "Provider failed", "status": 502}),
        ):
            with (
                patch("backend.api.DRAFT_WAIT", 0.05),
                patch("backend.drafting.generate_batch", side_effect=work),
            ):
                res = self.staff.post("/api/draft/batch", json=body)
            self.assertEqual(res.status_code, 200)
            self.assertTrue(res.text.startswith(" "))
            self.assertEqual(res.json(), expected)
        # A quick failure still has its own status code.
        with patch(
            "backend.drafting.generate_batch",
            side_effect=HTTPException(502, "Provider failed"),
        ):
            res = self.staff.post("/api/draft/batch", json=body)
        self.assertEqual((res.status_code, res.json()["detail"]), (502, "Provider failed"))

    def test_single_candidate_is_unchanged(self):
        res = self.draft(
            5,
            role="Developer",
            duration_minutes=15,
            resume="Built a payments service and tested failure handling.",
        )
        self.assertEqual(len(res.json()["questions"]), 5)
        self.assertNotIn(OPENING["ask"], res.text)
        system, context = self.seen[0]
        self.assertEqual(system, PROMPT)
        self.assertIn("payments", context["resume"])


if __name__ == "__main__":
    unittest.main()
