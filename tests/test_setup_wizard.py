"""Offline tests for the setup walkthrough (/welcome) and choosing a resume for each kind of job."""
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from jobhunter import config, web  # noqa: E402
from jobhunter.matching import pick_resume  # noqa: E402

SAMPLE_DOCX = os.path.join(ROOT, "examples", "sample_resume.docx")
NURSE_TXT = """Sam Lee
sam.lee@example.com | (555) 010-2020 | Columbus, OH

Registered Nurse
Riverside Hospital, Columbus, OH | 2018 - Present
- Cared for 6 patients per shift on a medical-surgical unit, using Epic for charting
- Trained 12 new nurses on patient safety and medication administration

Skills
Patient care, Epic, BLS, ACLS, medication administration, patient education, HIPAA
"""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


class SetupWizardTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        config.set_home(self.home)
        self.srv = web.QuietHTTPServer(("127.0.0.1", 0), web.Handler)
        web.PORT = self.srv.server_address[1]
        self.base = f"http://127.0.0.1:{web.PORT}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        shutil.rmtree(self.home, ignore_errors=True)

    def get(self, path):
        with urllib.request.urlopen(self.base + path) as r:
            return r.read().decode()

    def where(self, path):
        """The Location a GET redirects to, or None if it doesn't redirect."""
        opener = urllib.request.build_opener(NoRedirect)
        try:
            opener.open(self.base + path)
            return None
        except urllib.error.HTTPError as e:
            return e.headers.get("Location")

    def post(self, path, fields):
        data = urllib.parse.urlencode(fields, doseq=True).encode()
        req = urllib.request.Request(self.base + path, data=data, method="POST", headers={"Origin": self.base})
        with urllib.request.urlopen(req) as r:
            return r.read().decode()

    def upload(self, filename, data, **fields):
        b = "B" + uuid.uuid4().hex
        body = b"".join(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
                        for k, v in fields.items())
        body += (f"--{b}\r\nContent-Disposition: form-data; name=\"resume\"; filename=\"{filename}\"\r\n"
                 f"Content-Type: application/octet-stream\r\n\r\n").encode() + data + f"\r\n--{b}--\r\n".encode()
        req = urllib.request.Request(self.base + "/upload", data=body, method="POST",
                                     headers={"Content-Type": f"multipart/form-data; boundary={b}",
                                              "Origin": self.base})
        with urllib.request.urlopen(req) as r:
            return r.read().decode()

    def test_walkthrough_from_first_upload_to_finish(self):
        page = self.get("/")
        self.assertIn("Set up Job Hunter", page)
        self.assertIn("Upload your resume", page)
        self.assertIn("Skip setup", page)

        with open(SAMPLE_DOCX, "rb") as f:
            page = self.upload("tech.docx", f.read(), label="IT Support", next="/welcome?step=1")
        self.assertIn("Read IT Support", page)
        page = self.upload("nurse.txt", NURSE_TXT.encode(), label="  Nursing  ", next="/welcome?step=1")
        self.assertIn("Read Nursing", page)
        p = config.load_profile()
        self.assertEqual(p["setup"], "started")
        self.assertEqual([r["label"] for r in p["resumes"]], ["IT Support", "Nursing"])

        # Leaving and coming back lands on the walkthrough, not an empty job list.
        self.assertTrue(self.where("/").startswith("/welcome?step=1"))

        # Step 1: rename a resume.
        page = self.post("/welcome/labels", {"file": [r["file"] for r in p["resumes"]],
                                              "label": ["Help desk", "Nursing"]})
        self.assertIn("What jobs do you want?", page)
        self.assertEqual(config.load_profile()["resumes"][0]["label"], "Help desk")

        # Step 2: job titles, extra search words and filters.
        page = self.post("/welcome/jobs", {"title": ["IT Support Specialist"],
                                            "more_titles": "Registered Nurse, registered nurse, Clinical Educator",
                                            "extra_keywords": "telehealth", "exclude_words": "intern, night shift",
                                            "workplace": ["remote", "hybrid"], "location": "Columbus, OH"})
        self.assertIn("Which resume for which job", page)
        p = config.load_profile()
        self.assertEqual(p["target_titles"], ["IT Support Specialist", "Registered Nurse", "Clinical Educator"])
        self.assertEqual(p["search"]["keywords"][-1], "telehealth")
        self.assertEqual(p["search"]["exclude_words"], ["intern", "night shift"])
        self.assertEqual(p["search"]["workplace"], ["remote", "hybrid"])
        self.assertEqual(p["setup_step"], 3)

        # Step 3: map each title to a resume.
        page = self.post("/welcome/match", {"t0": "IT Support Specialist", "r0": "0",
                                             "t1": "Registered Nurse", "r1": "1",
                                             "t2": "Clinical Educator", "r2": ""})
        self.assertIn("Save skills and continue", page)
        p = config.load_profile()
        self.assertEqual(p["resumes"][0]["titles"], ["IT Support Specialist"])
        self.assertEqual(p["resumes"][1]["titles"], ["Registered Nurse"])

        # Step 4: the skills checklist goes on to step 5.
        page = self.post("/skills/pick", {"picker": "1", "skill": ["epic", "bls"], "extra": "Phlebotomy",
                                           "next": "/welcome?step=5"})
        self.assertIn("set up</h2>", page)
        self.assertIn("for Registered Nurse", page)
        self.assertIn("phlebotomy", config.load_profile()["skills"])

        # Finish: the walkthrough is done and the job list opens normally.
        self.post("/welcome/finish", {"then": "profile"})
        self.assertEqual(config.load_profile()["setup"], "done")
        self.assertIsNone(self.where("/"))

    def test_existing_profile_is_never_sent_to_the_walkthrough(self):
        config.save_profile({"first_name": "Pat", "resumes": [{"label": "IT", "file": "resumes/a.docx"},
                                                                {"label": "General", "file": "resumes/b.docx"}],
                             "target_titles": ["IT Support Specialist"], "skills": ["windows"]})
        before = open(config.path("profile.json"), encoding="utf-8").read()
        self.assertIsNone(self.where("/"))
        self.assertIn("Run setup again", self.get("/settings"))
        # Just looking at the walkthrough changes nothing.
        for step in range(1, 6):
            self.get(f"/welcome?step={step}")
        self.assertEqual(open(config.path("profile.json"), encoding="utf-8").read(), before)
        page = self.get("/welcome?step=1")
        self.assertIn('value="IT"', page)
        self.assertIn('value="General"', page)
        self.assertIn("Leave setup", page)

    def test_skip_and_validation(self):
        with open(SAMPLE_DOCX, "rb") as f:
            self.upload("tech.docx", f.read(), next="/welcome?step=1")
        page = self.post("/welcome/jobs", {"more_titles": " , "})
        self.assertIn("at least one job title", page)
        page = self.post("/welcome/skip", {})
        self.assertIn("Setup skipped", page)
        self.assertEqual(config.load_profile()["setup"], "done")
        self.assertIsNone(self.where("/"))

    def test_steps_after_one_need_a_resume(self):
        self.assertTrue(self.where("/welcome?step=3").startswith("/welcome?step=1"))


class PickResumeTests(unittest.TestCase):
    RESUMES = [("IT", "windows active directory help desk ticketing"), ("Nursing", "epic patient care bls")]

    def test_chosen_resume_wins_for_matching_titles(self):
        p = {"target_titles": ["IT Support Specialist", "Registered Nurse"],
             "resumes": [{"label": "IT", "file": "a"}, {"label": "Nursing", "file": "b", "titles": ["Registered Nurse"]}]}
        # The description mentions IT skills, but the title says nurse, and you chose Nursing for nurse jobs.
        self.assertEqual(pick_resume("Registered Nurse - Telehealth", "windows active directory", p, self.RESUMES), 1)

    def test_falls_back_to_skill_coverage(self):
        p = {"target_titles": ["IT Support Specialist", "Registered Nurse"],
             "resumes": [{"label": "IT", "file": "a"}, {"label": "Nursing", "file": "b", "titles": ["Registered Nurse"]}]}
        self.assertEqual(pick_resume("IT Support Specialist", "windows active directory", p, self.RESUMES), 0)
        p["resumes"][1]["titles"] = []
        self.assertEqual(pick_resume("Registered Nurse", "epic and bls", p, self.RESUMES), 1)



class DockerTextTests(unittest.TestCase):
    """In the Docker image the walkthrough names the Docker volume and doesn't promise pre-fill."""

    def pages(self):
        from jobhunter import wizard
        p = config._merge(config.DEFAULT_PROFILE, {})
        return wizard.resumes_step(p) + wizard.finish_step(p)

    def test_text_outside_and_inside_docker(self):
        orig = config.IN_CONTAINER
        try:
            config.IN_CONTAINER = False
            local = self.pages()
            config.IN_CONTAINER = True
            docker = self.pages()
        finally:
            config.IN_CONTAINER = orig
        self.assertIn("<code>my-data</code> folder", local)
        self.assertIn("fills in the application for you", local)
        self.assertNotIn("Docker", local)
        self.assertIn("<code>jobhunter-data</code>", docker)
        self.assertNotIn("my-data", docker)
        self.assertNotIn("fills in", docker)
        self.assertIn("Open listing", docker)


if __name__ == "__main__":
    unittest.main()
