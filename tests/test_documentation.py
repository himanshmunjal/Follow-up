"""Keep the documented API and public architecture assets in sync."""

import re
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text()


class Documentation(unittest.TestCase):
    def test_http_contracts(self):
        from backend.api import Approval, app
        from backend.drafting import DraftRequest

        actual = {
            (method, route.path)
            for route in app.routes
            if route.path.startswith("/api/")
            for method in route.methods
        }
        documented = set(
            re.findall(r"\| (GET|POST|PUT|PATCH|DELETE) \| `(/api/[^`]+)`", README)
        )
        self.assertSetEqual(actual, documented)
        examples = re.findall(r"`{3}json\n(.*?)`{3}", README, re.DOTALL)
        self.assertTrue(examples)
        for example in examples:
            model = Approval if '"questions"' in example else DraftRequest
            model.model_validate_json(example)

    def test_architecture_assets(self):
        files = re.findall(
            r"!\[[^\]]*\]\((frontend/public/diagrams/[^)]+\.png)\)", README
        )
        self.assertTrue(files)
        page = (ROOT / "frontend/app/architecture/page.tsx").read_text()
        self.assertEqual(
            {Path(f).stem for f in files},
            set(re.findall(r'<Diagram name="([^"]+)"', page)),
        )
        for file in files:
            header = (ROOT / file).read_bytes()[:24]
            self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", header[16:]), (2400, 1620))
