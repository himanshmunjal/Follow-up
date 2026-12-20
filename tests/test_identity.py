import os
import re
import unittest
from unittest.mock import patch

import test_app  # noqa: F401  Sets the isolated environment.
from fastapi.testclient import TestClient

from backend.api import app
from backend.core import seed, select, sessions, tx, update

ASHA = dict(name="Asha Rao", email="asha@example.com")


class Identity(unittest.TestCase):
    def setUp(self):
        self.staff = TestClient(app)
        self.staff.post("/api/login", json=dict(password="test"))
        self.body = dict(role=seed["role"], questions=seed["questions"])
        self.role = self.staff.post("/api/roles", json=self.body).json()
        self.token = self.invite(email=ASHA["email"])

    def invite(self, ref="Asha", **extra):
        res = self.staff.post("/api/invite", json=dict(role=self.role, ref=ref, **extra))
        self.assertEqual(res.status_code, 200, res.text)
        return res.json().split("/")[-1]

    def call(self, path, token=None, client=None, **body):
        return (client or TestClient(app)).post(
            "/api/" + path, json=dict(token=token or self.token, **body)
        )

    def state(self):
        with tx() as db:
            return db.execute(
                select(sessions).where(sessions.c.role == self.role)
            ).first()

    def test_forwarded_link_is_refused_and_not_used_up(self):
        friend = TestClient(app)
        for body in (
            {},
            dict(name="Asha Rao"),
            dict(name="Friend", email="friend@example.com", confirm=True),
            ASHA,  # Has not confirmed being the candidate.
        ):
            self.assertIn(
                self.call("redeem", client=friend, **body).status_code, (403, 422)
            )
        self.assertEqual(friend.get("/api/me").status_code, 401)
        me = TestClient(app)
        ok = self.call("redeem", client=me, confirm=True, name="Asha", email=" ASHA@example.com ")
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(me.get("/api/me").status_code, 200)
        # Once opened, the same link and details do not work anywhere else.
        self.assertEqual(self.call("redeem", confirm=True, **ASHA).status_code, 410)
        sid = self.state().id
        state = self.staff.get("/api/report/" + sid).json()["state"]
        self.assertEqual(state["identity"]["check"], "email")
        self.assertNotIn("gate", state)

    def test_repeated_guesses_pause_the_link(self):
        for i in range(5):
            res = self.call("identify", name="X", email=f"x{i}@example.com")
            self.assertEqual(res.status_code, 403)
        self.assertEqual(self.call("redeem", confirm=True, **ASHA).status_code, 429)
        with patch("backend.api.LOCK", 0):
            self.assertEqual(
                self.call("redeem", confirm=True, **ASHA).status_code, 200
            )

    def test_emailed_code(self):
        with (
            patch.dict(os.environ, SMTP_HOST="mail.invalid"),
            patch("backend.mail.send") as send,
        ):
            wrong = self.call("identify", name="F", email="friend@example.com")
            self.assertEqual(wrong.status_code, 403)
            send.assert_not_called()
            self.assertEqual(self.call("identify", **ASHA).json(), {"code": True})
            to, _, text = send.call_args.args
            self.assertEqual(to, ASHA["email"])
            code = re.search(r"\b\d{6}\b", text)[0]
            bad = "000000" if code != "000000" else "111111"
            self.assertEqual(self.call("identify", **ASHA).status_code, 429)
            for attempt in ({}, dict(code=bad)):
                res = self.call("redeem", confirm=True, **ASHA, **attempt)
                self.assertEqual(res.status_code, 403)
            with patch("backend.api.CODE_LIFE", -1):
                res = self.call("redeem", confirm=True, code=code, **ASHA)
                self.assertIn("expired", res.json()["detail"])
            self.assertNotIn(code, str(self.state().state))
            res = self.call("redeem", confirm=True, code=code, **ASHA)
            self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(self.state().state["identity"]["check"], "code")

    def test_mail_failure_allows_a_retry(self):
        with patch.dict(os.environ, SMTP_HOST="mail.invalid"):
            with patch("backend.mail.send", side_effect=OSError):
                self.assertEqual(self.call("identify", **ASHA).status_code, 502)
            with patch("backend.mail.send"):
                self.assertEqual(self.call("identify", **ASHA).status_code, 200)

    def test_check_survives_replacement_and_old_links(self):
        self.token = self.invite()  # Same reference, no email given this time.
        self.assertEqual(self.call("redeem").status_code, 422)
        # Links from the first bulk release kept the email only in the reference.
        with tx() as db:
            db.execute(
                update(sessions)
                .where(sessions.c.role == self.role)
                .values(
                    ref="Asha Rao (asha@example.com)",
                    state=dict(id=self.state().id, status="Invited"),
                )
            )
        self.assertEqual(self.call("redeem").status_code, 422)
        self.assertEqual(self.call("redeem", confirm=True, **ASHA).status_code, 200)

    def test_single_approval_keeps_email_out_of_the_rubric(self):
        res = self.staff.post(
            "/api/approve", json=dict(self.body, ref="A", email=ASHA["email"])
        )
        self.assertEqual(res.status_code, 200, res.text)
        token = res.json()["url"].split("/")[-1]
        self.assertEqual(self.call("redeem", token).status_code, 422)
        shown = self.staff.get("/api/workspace").json()["roles"]
        rubric = next(r for r in shown if r["id"] == res.json()["id"])
        self.assertNotIn(ASHA["email"], str(rubric))
        bad = self.staff.post("/api/approve", json=dict(self.body, ref="A", email="x"))
        self.assertEqual(bad.status_code, 422)


if __name__ == "__main__":
    unittest.main()
