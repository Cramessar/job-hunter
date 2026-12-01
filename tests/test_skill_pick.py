"""Offline tests for the skills checklist and the How scoring works page."""
import os
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from jobhunter import config, skillpick, web  # noqa: E402
from collections import Counter  # noqa: E402


class SectionTests(unittest.TestCase):
    def test_every_profile_skill_shows_once_and_ticked(self):
        mine = ["zendesk", "sql", "kronos", "excel"]
        secs = skillpick.sections(mine, ["zendesk", "jira"], "zendesk jira kronos", Counter({"okta": 5, "sql": 3}))
        seen = [t for _, _, items in secs for t, _, _ in items]
        self.assertEqual(len(seen), len(set(seen)), "a skill appears twice")
        ticked = {t for _, _, items in secs for t, on, _ in items if on}
        self.assertEqual(ticked, set(mine))
        d = {k: [t for t, _, _ in items] for k, _, items in secs}
        self.assertEqual(d["resume"], ["zendesk", "jira", "kronos"])   # kronos is on the resume text
        self.assertEqual(d["asked"], ["okta"])                         # sql is already yours
        self.assertIn("sql", d["software"])
        self.assertEqual(d["own"], [])

    def test_chosen_keeps_order_and_adds_typed_skills(self):
        out = skillpick.chosen(["jira", "Zendesk", "okta"], "Kronos, ,  medicaid billing", ["zendesk", "excel", "jira"])
        self.assertEqual(out, ["zendesk", "jira", "okta", "kronos", "medicaid billing"])


class PickPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config.set_home(tempfile.mkdtemp())
        p = config._merge(config.DEFAULT_PROFILE, {"skills": ["zendesk", "kronos"], "target_titles": ["IT Support"]})
        config.save_profile(p)
        cls.srv = web.QuietHTTPServer(("127.0.0.1", 0), web.Handler)
        web.PORT = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{web.PORT}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def get(self, path):
        with urllib.request.urlopen(self.base + path) as r:
            return r.read().decode()

    def post(self, path, pairs):
        req = urllib.request.Request(self.base + path, data=urllib.parse.urlencode(pairs).encode(), method="POST",
                                     headers={"Origin": self.base})
        with urllib.request.urlopen(req) as r:
            return r.read().decode()

    def test_pages_render(self):
        page = self.get("/skills/pick")
        self.assertIn("Step 3: Browse by field", page)
        self.assertIn('value="kronos" checked', page)
        how = self.get("/how")
        self.assertIn("Match: is this the kind of job you want?", how)
        self.assertIn("IT Support", how)

    def test_save_replaces_skills(self):
        page = self.post("/skills/pick", [("picker", "1"), ("skill", "zendesk"), ("skill", "okta"),
                                          ("extra", "Medicaid billing")])
        self.assertIn("Saved 3 skills", page)
        self.assertEqual(config.load_profile()["skills"], ["zendesk", "okta", "medicaid billing"])

    def test_post_without_marker_changes_nothing(self):
        before = config.load_profile()["skills"]
        self.post("/skills/pick", [("skill", "python")])
        self.assertEqual(config.load_profile()["skills"], before)


if __name__ == "__main__":
    unittest.main()
