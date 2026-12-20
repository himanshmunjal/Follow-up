import base64
import io
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import test_app  # noqa: F401  Sets the isolated environment.
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from backend.api import app
from backend.core import seed

IST = timezone(timedelta(hours=5, minutes=30))


def sheet(rows):
    book, out = Workbook(), io.BytesIO()
    for row in rows:
        book.active.append(row)
    book.save(out)
    return out.getvalue()


def klass(n):
    return [["Roll No", "Student Name", "Email ID"]] + [
        [i, f"Student {i}", f"s{i}@example.com"] for i in range(1, n + 1)
    ]


class Bulk(unittest.TestCase):
    def setUp(self):
        self.staff = TestClient(app)
        self.staff.post("/api/login", json=dict(password="test"))
        self.body = dict(role=seed["role"], questions=seed["questions"])
        self.role = self.staff.post("/api/roles", json=self.body).json()

    def send(self, data, count, name="list.xlsx", client=None, **extra):
        return (client or self.staff).post(
            "/api/invite/bulk",
            data=dict(role=self.role, count=count, **extra),
            files=dict(file=(name, data)),
        )

    def sessions(self):
        every = self.staff.get("/api/workspace").json()["sessions"]
        return [s for s in every if s["role"] == self.role]

    def test_hundred_students(self):
        res = self.send(sheet(klass(100)), 100)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["created"], 100)
        self.assertEqual(len({r["link"] for r in body["rows"]}), 100)
        self.assertEqual(len(self.sessions()), 100)
        out = load_workbook(io.BytesIO(base64.b64decode(body["file"]))).active
        rows = list(out.iter_rows(values_only=True))
        self.assertEqual(rows[0][:3], ("Name", "Email", "Interview link"))
        self.assertEqual(rows[100][:2], ("Student 100", "s100@example.com"))
        token = rows[100][2].split("/")[-1]
        self.assertEqual(self.open(token, "s100@example.com"), 200)

    def open(self, token, email):
        body = dict(token=token, name="Student", email=email, confirm=True)
        return TestClient(app).post("/api/redeem", json=body).status_code

    def test_repeat_upload_keeps_links(self):
        first = self.send(sheet(klass(2)), 2).json()["rows"]
        token = first[0]["link"].split("/")[-1]
        again = self.send(sheet(klass(3)), 3).json()
        self.assertEqual([bool(r["link"]) for r in again["rows"]], [False, False, True])
        self.assertEqual(self.open(token, "S1@example.com"), 200)
        # Student 1 has opened the link, so only the unopened ones are replaced.
        swap = self.send(sheet(klass(3)), 3, replace="true").json()
        self.assertEqual([bool(r["link"]) for r in swap["rows"]], [False, True, True])
        old = first[1]["link"].split("/")[-1]
        self.assertEqual(self.open(old, "s2@example.com"), 410)
        self.assertEqual(len(self.sessions()), 3)

    def plan(self, n, days=1, **extra):
        first = (datetime.now(IST) + timedelta(days=days)).date()
        return self.send(
            sheet(klass(n)), n, first=first.isoformat(), zone=330, **extra
        )

    def role_of(self, minutes):
        return self.staff.post(
            "/api/roles", json=dict(self.body, duration_minutes=minutes)
        ).json()

    def test_time_slots(self):
        self.role = self.role_of(20)
        res = self.plan(100, opens="09:00", closes="17:00")
        self.assertEqual(res.status_code, 200, res.text)
        rows = res.json()["rows"]
        self.assertEqual(
            [r["time"] for r in rows[:3]],
            ["9:00 AM - 9:20 AM", "9:20 AM - 9:40 AM", "9:40 AM - 10:00 AM"],
        )
        # 24 interviews fill eight hours, then the next day starts at nine.
        self.assertEqual(rows[23]["time"], "4:40 PM - 5:00 PM")
        self.assertEqual(rows[24]["time"], "9:00 AM - 9:20 AM")
        self.assertNotEqual(rows[23]["date"], rows[24]["date"])
        self.assertEqual(len({(r["date"], r["time"]) for r in rows}), 100)
        out = load_workbook(
            io.BytesIO(base64.b64decode(res.json()["file"]))
        ).active
        self.assertEqual(out["F1"].value, "Interview time (UTC+05:30)")
        self.assertEqual(out["F2"].value, "9:00 AM - 9:20 AM")
        # Only new students take a slot when the list is uploaded again.
        again = self.plan(101, days=6).json()["rows"]
        self.assertNotIn("time", again[0])
        self.assertEqual(again[100]["time"], "9:00 AM - 9:20 AM")

    def test_slot_length_break_and_limits(self):
        self.role = self.role_of(10)
        rows = self.plan(2, gap=5).json()["rows"]
        self.assertEqual(
            [r["time"] for r in rows], ["9:00 AM - 9:10 AM", "9:15 AM - 9:25 AM"]
        )
        self.role = self.role_of(60)
        for days, extra, text in [
            (-1, {}, "later start"),
            (1, dict(opens="09:00", closes="09:30"), "too short"),
            (1, dict(opens="17:00", closes="09:00"), "too short"),
            (20, dict(opens="09:00", closes="10:00"), "must start before"),
        ]:
            res = self.plan(20, days=days, **extra)
            self.assertEqual(res.status_code, 422)
            self.assertIn(text, res.json()["detail"])
        self.assertEqual(self.sessions(), [])

    def test_link_lasts_until_its_slot(self):
        """A slot can be later than the usual seven days for opening a link."""
        res = self.plan(2, days=10)
        self.assertEqual(res.status_code, 200, res.text)
        row = res.json()["rows"][0]
        self.assertNotIn("ends", row)
        real = time.time
        sid = next(s["id"] for s in self.sessions() if "Student 1" in s["ref"])
        token = row["link"].split("/")[-1]
        link = self.staff.post("/api/reissue", json=dict(sid=sid)).json()
        self.assertEqual(self.open(token, "s1@example.com"), 410)
        token = link.split("/")[-1]
        with patch("backend.core.time.time", lambda: real() + 12 * 86400):
            self.assertEqual(self.open(token, "s1@example.com"), 410)
        with patch("backend.core.time.time", lambda: real() + 10 * 86400):
            self.assertEqual(self.open(token, "s1@example.com"), 200)

    def test_delete_candidates_and_template(self):
        self.send(sheet(klass(5)), 5)
        other = self.staff.post("/api/roles", json=self.body).json()
        self.staff.post("/api/invite", json=dict(role=other, ref="Keep"))
        every = self.staff.get("/api/workspace").json()["sessions"]
        keep = next(s["id"] for s in every if s["role"] == other)
        mine = [s["id"] for s in self.sessions()]
        guest = TestClient(app)
        for res in (
            guest.post("/api/candidates/delete", json=dict(role=self.role, ids=mine)),
            guest.delete("/api/roles/" + self.role),
        ):
            self.assertEqual(res.status_code, 401)
        # Someone from another interview is never deleted.
        body = dict(role=self.role, ids=mine[:3] + [keep])
        res = self.staff.post("/api/candidates/delete", json=body)
        self.assertEqual(res.json(), 3)
        self.assertEqual({s["id"] for s in self.sessions()}, set(mine[3:]))
        self.assertEqual(
            self.staff.delete("/api/roles/" + self.role).status_code, 200
        )
        self.assertEqual(
            self.staff.delete("/api/roles/" + self.role).status_code, 404
        )
        shown = self.staff.get("/api/workspace").json()
        self.assertNotIn(self.role, [r["id"] for r in shown["roles"]])
        self.assertIn(other, [r["id"] for r in shown["roles"]])
        self.assertIn(keep, [s["id"] for s in shown["sessions"]])
        self.assertEqual(self.sessions(), [])

    def test_no_slots_by_default(self):
        body = self.send(sheet(klass(1)), 1).json()
        self.assertNotIn("time", body["rows"][0])
        out = load_workbook(io.BytesIO(base64.b64decode(body["file"]))).active
        self.assertEqual(out.max_column, 4)

    def test_rejects_bad_lists(self):
        head = ["Name", "Email"]
        for rows, count, text in [
            (klass(3), 4, "asked for 4 but the file has 3"),
            ([["A", "B"], ["x", "y@example.com"]], 1, "heading row"),
            ([head, ["Asha", "nope"]], 1, "Row 2: check the email"),
            ([head, ["", "a@example.com"]], 1, "Row 2: check the name"),
            (
                [head, ["A", "a@example.com"], ["B", "A@example.com"]],
                2,
                "same email as row 2",
            ),
        ]:
            res = self.send(sheet(rows), count)
            self.assertEqual(res.status_code, 422)
            self.assertIn(text, res.json()["detail"])
        for name in ("list.xlsx", "list.xls"):
            self.assertEqual(self.send(b"not a sheet", 1, name).status_code, 422)
        self.assertEqual(self.send(sheet(klass(1)), 501).status_code, 422)
        self.assertEqual(self.sessions(), [])

    def test_access_and_template_only(self):
        res = self.send(sheet(klass(1)), 1, client=TestClient(app))
        self.assertEqual(res.status_code, 401)
        self.role = self.staff.post(
            "/api/approve", json=dict(self.body, ref="One")
        ).json()["id"]
        self.assertEqual(self.send(sheet(klass(1)), 1).status_code, 409)

    def test_csv_split_names_and_formulas(self):
        data = "First Name,Last Name,E-mail\n=1+1,Rao,a@example.com\n\n".encode()
        res = self.send(data, 1, "list.csv")
        self.assertEqual(res.status_code, 200, res.text)
        out = load_workbook(io.BytesIO(base64.b64decode(res.json()["file"]))).active
        self.assertEqual((out["A2"].value, out["A2"].data_type), ("=1+1 Rao", "s"))


if __name__ == "__main__":
    unittest.main()
