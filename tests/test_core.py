"""Offline tests: no network, no real personal data. Run with: python -m unittest discover tests"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from jobhunter import config, locations, matching, resume, sources, store  # noqa: E402

SAMPLE = os.path.join(ROOT, "examples", "sample_resume.txt")
SAMPLE_DOCX = os.path.join(ROOT, "examples", "sample_resume.docx")


def profile_from_sample():
    from jobhunter.web import apply_parsed
    parsed = resume.parse_resume(resume.extract_text(SAMPLE))
    p = apply_parsed(config._merge(config.DEFAULT_PROFILE, {}), parsed, overwrite_empty_only=False)
    p["resumes"] = [{"label": "Sample", "file": "resumes/sample_resume.txt"}]
    return p


def fake_job(title, location, desc="", source="greenhouse", hint=None, salary=(None, None)):
    return sources.job(source, uuid.uuid4().hex[:8], title, "Acme", location, "https://example.com/j",
                       "https://example.com/j/apply", desc, None, salary, hint)


class ResumeTests(unittest.TestCase):
    def test_parse_txt_and_docx(self):
        for f in (SAMPLE, SAMPLE_DOCX):
            r = resume.parse_resume(resume.extract_text(f))
            self.assertEqual((r["first_name"], r["last_name"]), ("Jordan", "Rivera"))
            self.assertEqual(r["email"], "jordan.rivera@example.com")
            self.assertEqual((r["city"], r["state"]), ("Brooklyn", "NY"))
            self.assertIn("IT Support Specialist", r["target_titles"])
            self.assertIn("okta", r["skills"])
            self.assertGreaterEqual(r["years_experience"], 6)
            self.assertTrue(any("40%" in a for a in r["achievements"]))

    def test_core_title(self):
        self.assertEqual(resume.core_title("Senior IT Support Specialist II"), "IT Support Specialist")


class LocationTests(unittest.TestCase):
    def test_workplace(self):
        self.assertEqual(locations.workplace("Remote - US"), "remote")
        self.assertEqual(locations.workplace("New York, NY (Hybrid)"), "hybrid")
        self.assertEqual(locations.workplace("New York, NY", "You'll work 3 days a week in the office."), "hybrid")
        self.assertEqual(locations.workplace("Austin, TX", "Join our team."), "onsite")
        self.assertEqual(locations.workplace("Chicago, IL", "", "OnSite"), "onsite")

    def test_local(self):
        self.assertTrue(locations.is_local("Jersey City, NJ", "Brooklyn", "NY"))
        self.assertTrue(locations.is_local("New York, New York, United States", "New York", "NY"))
        self.assertFalse(locations.is_local("Albany, New York", "New York", "NY"))
        self.assertFalse(locations.is_local("San Francisco, CA", "New York", "NY"))
        # A metro place name in another state isn't local.
        self.assertFalse(locations.is_local("Brooklyn, OH", "New York", "NY"))
        self.assertFalse(locations.is_local("Queens, TX", "Brooklyn", "NY"))
        self.assertTrue(locations.is_local("Columbus, OH; Brooklyn, NY", "New York", "NY"))
        self.assertTrue(locations.is_local("Stamford, CT", "New York", "NY"))
        self.assertFalse(locations.is_local("Arlington, TX", "Washington", "DC"))
        self.assertTrue(locations.is_local("Arlington, VA", "Washington", "DC"))
        self.assertTrue(locations.is_local("Springfield, IL", "Decatur", "IL"))   # small town: same state

    def test_remote_country(self):
        self.assertTrue(locations.remote_ok_for("Remote - USA"))
        self.assertTrue(locations.remote_ok_for("Anywhere in the world"))
        self.assertTrue(locations.remote_ok_for("Remote (Texas)"))
        self.assertFalse(locations.remote_ok_for("Remote - EMEA"))
        self.assertFalse(locations.remote_ok_for("Toronto, Canada"))
        self.assertTrue(locations.remote_ok_for("Toronto, Canada", "CA"))


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.p = profile_from_sample()
        self.p["search"]["location"] = "New York, NY"
        self.rlow = matching.resume_low(self.p, [resume.extract_text(SAMPLE)])

    def score(self, j):
        return matching.score_job(j, self.p, self.rlow)

    def test_good_remote_match(self):
        r = self.score(fake_job("IT Support Specialist", "Remote - US", "Okta, Jamf, ServiceNow, Microsoft 365"))
        self.assertIsNotNone(r)
        self.assertGreaterEqual(r[0], 60)

    def test_unrelated_title_dropped(self):
        self.assertIsNone(self.score(fake_job("Marketing Manager", "Remote - US")))
        self.assertIsNone(self.score(fake_job("Software Engineer", "Remote - US")))

    def test_location_and_workplace_filters(self):
        self.assertIsNotNone(self.score(fake_job("Help Desk Technician", "Manhattan, NY")))
        self.assertIsNone(self.score(fake_job("Help Desk Technician", "Denver, CO")))
        self.p["search"]["workplace"] = ["remote"]
        self.assertIsNone(self.score(fake_job("Help Desk Technician", "Manhattan, NY")))

    def test_salary_floor(self):
        self.p["search"]["min_salary"] = 70000
        self.assertIsNone(self.score(fake_job("IT Support Specialist", "Remote", salary=(40000, 50000))))
        self.assertIsNotNone(self.score(fake_job("IT Support Specialist", "Remote", salary=(75000, 90000))))

    def test_pay_target_is_clamped_and_used_by_prefill(self):
        from jobhunter import config, prefill
        self.p["search"]["min_salary"] = 450000
        self.assertEqual(config.pay_target(self.p), 300000)
        self.p["search"]["min_salary"] = -5
        self.assertEqual(config.pay_target(self.p), 0)
        self.assertEqual(prefill.field_value("salary", {"cover_letter": ""}, self.p), "")
        self.p["search"]["min_salary"] = "85000"
        self.assertEqual(prefill.field_value("salary", {"cover_letter": ""}, self.p), "$85,000+ (flexible)")

    def test_pay_range_max_and_prefill(self):
        from jobhunter import config, prefill
        self.p["search"]["min_salary"], self.p["search"]["max_salary"] = 70000, 90000
        self.assertIsNone(self.score(fake_job("IT Support Specialist", "Remote", salary=(95000, 120000))))
        self.assertIsNotNone(self.score(fake_job("IT Support Specialist", "Remote", salary=(80000, 100000))))
        self.assertIsNotNone(self.score(fake_job("IT Support Specialist", "Remote")))
        self.assertEqual(prefill.field_value("salary", {"cover_letter": ""}, self.p), "$70,000 - $90,000 (flexible)")
        self.p["search"]["max_salary"] = 300000  # handle at the far right = no maximum
        self.assertEqual(config.pay_cap(self.p), 0)

    def test_pay_range_boxes(self):
        from jobhunter.payrange import read_pay_range
        self.assertEqual(read_pay_range("70k", "", 300000), (70000, 0))
        self.assertEqual(read_pay_range("$72,500", "90000", 300000), (72500, 90000))
        self.assertEqual(read_pay_range("", "300000", 300000), (0, 0))
        for lo, hi in (("80000", "70000"), ("abc", ""), ("0", "0"), ("1", "400000"), ("-5", "")):
            with self.assertRaises(ValueError):
                read_pay_range(lo, hi, 300000)

    def test_gap_analysis(self):
        g = matching.gap_analysis("We use Okta, Jamf, Splunk and Kubernetes. 3+ years of experience.", self.rlow,
                                  self.p["skills"], 8)
        self.assertIn("okta", g["matched"])
        self.assertIn("splunk", g["missing"])
        self.assertIn("kubernetes", g["missing"])
        self.assertEqual(g["fit"], 50)


class SourceParsingTests(unittest.TestCase):
    def test_parsers(self):
        canned = {
            "greenhouse": {"jobs": [{"id": 1, "title": "IT Support Specialist", "location": {"name": "New York, NY"},
                                     "content": "&lt;p&gt;Hybrid, 3 days a week in the office. Salary: $70,000 - $85,000&lt;/p&gt;",
                                     "absolute_url": "https://x/1", "updated_at": "2026-11-01T00:00:00Z"}]},
            "lever": [{"id": "a", "text": "Help Desk Technician", "categories": {"location": "Remote - US"},
                       "workplaceType": "remote", "hostedUrl": "https://jobs.lever.co/x/a", "descriptionPlain": "Jamf",
                       "createdAt": 1767225600000}],
            "ashby": {"jobs": [{"id": "z", "title": "IT Support Specialist", "location": "Brooklyn, NY",
                                "workplaceType": "OnSite", "jobUrl": "https://jobs.ashbyhq.com/x/z",
                                "descriptionPlain": "Okta"}]},
        }
        orig = sources.http_json
        try:
            sources.http_json = lambda url, **kw: canned["greenhouse"] if "greenhouse" in url else (
                canned["lever"] if "lever" in url else canned["ashby"])
            g = sources.src_greenhouse("x")[0]
            self.assertEqual((g["workplace"], g["salary_min"], g["salary_max"]), ("hybrid", 70000, 85000))
            self.assertEqual(sources.src_lever("x")[0]["workplace"], "remote")
            self.assertEqual(sources.src_ashby("x")[0]["workplace"], "onsite")
        finally:
            sources.http_json = orig

    def test_usajobs(self):
        def item(i, remote, telework, loc):
            return {"MatchedObjectId": i, "MatchedObjectDescriptor": {
                "PositionTitle": "IT Specialist (CUSTSPT)", "OrganizationName": "Internal Revenue Service",
                "PositionURI": f"https://www.usajobs.gov/job/{i}", "ApplyURI": [f"https://www.usajobs.gov/job/{i}?a=1"],
                "PositionLocation": [{"LocationName": loc}], "PublicationStartDate": "2026-11-25T00:00:00Z",
                "PositionRemuneration": [{"MinimumRange": "40", "MaximumRange": "50", "RateIntervalCode": "PH"}],
                "UserArea": {"Details": {"JobSummary": "Help desk support", "MajorDuties": ["Resolve tickets"],
                                         "RemoteIndicator": remote, "TeleworkEligible": telework}}}}
        urls = []

        def fake(url, **kw):
            urls.append(url)
            if "RemoteIndicator=True" in url:
                return {"SearchResult": {"SearchResultItems": [item("1", True, False, "Anywhere in the U.S.")]}}
            guard = item("3", False, False, "Troy, New York")
            guard["MatchedObjectDescriptor"]["UserArea"]["Details"]["HiringPath"] = ["nguard", "fed-internal-search"]
            return {"SearchResult": {"SearchResultItems": [item("1", True, False, "x"),
                                                           item("2", False, True, "New York, New York"), guard]}}
        orig = sources.http_json
        try:
            sources.http_json = fake
            q = {"keys": {"usajobs_email": "a@example.com", "usajobs_key": "k"}, "keywords": ["help desk"],
                 "workplace": ["remote", "hybrid"], "location": "New York, NY", "radius_miles": 30, "max_age_days": 30}
            got = sources.src_usajobs(q)
        finally:
            sources.http_json = orig
        self.assertEqual(len(got), 2)      # same job from both searches kept once; Guard-only job left out
        self.assertTrue(all("WhoMayApply=public" in u for u in urls))
        self.assertEqual([j["workplace"] for j in got], ["remote", "hybrid"])
        self.assertEqual(got[0]["location"], "Remote, United States")
        self.assertEqual((got[0]["salary_min"], got[0]["salary_max"]), (83200, 104000))
        self.assertIn("Resolve tickets", got[0]["description"])
        self.assertEqual(sources.src_usajobs(dict(q, keys={})), [])

    def test_salary(self):
        self.assertEqual(sources.parse_salary("$35/hr"), (72800, 72800))
        self.assertEqual(sources.parse_salary("$60k - $80k"), (60000, 80000))
        self.assertEqual(sources.parse_salary("€50,000"), (None, None))


class GovernmentTests(unittest.TestCase):
    def test_nycjobs_filters(self):
        from jobhunter import government
        rows = [
            {"job_id": "1", "agency": "DEPT OF FINANCE", "business_title": "IT Support Specialist",
             "job_description": "Hybrid schedule. Support Okta and Jamf.", "salary_range_from": "70000",
             "salary_range_to": "80000", "salary_frequency": "Annual",
             "residency_requirement": "New York City Residency is not required for this position",
             "posting_date": "2026-11-18T00:00:00.000"},
            {"job_id": "2", "business_title": "IT Support Specialist", "job_description": "x",
             "residency_requirement": "New York City residency is generally required within 90 days"},
            {"job_id": "3", "business_title": "IT Support Specialist",
             "job_description": "This position is open only to City employees", "residency_requirement": "not required"},
            {"job_id": "4", "business_title": "Bookbinder", "job_description": "x", "residency_requirement": "not required"},
        ]
        got = government.src_nycjobs(["IT Support Specialist"], fetch=lambda url, **kw: rows)
        self.assertEqual([j["id"] for j in got], ["nycjobs:1"])
        self.assertEqual((got[0]["workplace"], got[0]["salary_min"], got[0]["url"]),
                         ("hybrid", 70000, "https://cityjobs.nyc.gov/job/1"))
        lives = government.src_nycjobs(["IT Support Specialist"], lives_in_nyc=True, fetch=lambda url, **kw: rows)
        self.assertEqual(len(lives), 2)                          # residency rule no longer drops job 2

    def test_nystate_parse(self):
        from jobhunter import government
        table = ('<tr><td>9</td><td><a title="Helpdesk Technician" href="vacancyDetailsView.cfm?id=9">Helpdesk '
                 'Technician</a></td></tr><tr><td>8</td><td><a href="vacancyDetailsView.cfm?id=8">Youth Aide</a></td></tr>')
        page = ''.join(f'<span class="leftCol">{k}</span><span class="rightCol">{v}</span>' for k, v in [
            ("Date Posted", "11&#x2f;20&#x2f;26"), ("Agency", "Tax Department"), ("Title", "Helpdesk Technician"),
            ("Salary Range", "From $59049 to $84286 Annually"), ("Telecommuting allowed?", "Yes"), ("City", "Albany"),
            ("Duties Description", "Support Windows."), ("City", "Somewhere else")])
        got = government.src_nystate(["Helpdesk Technician"], get=lambda url: table if "Table" in url else page,
                                     sleep=lambda s: None)
        self.assertEqual(len(got), 1)
        j = got[0]
        self.assertEqual((j["location"], j["workplace"], j["salary_max"]), ("Albany, NY", "hybrid", 84286))
        self.assertEqual(j["posted"][:10], "2026-11-20")

    def test_chosen_state_keeps_far_jobs(self):
        p = profile_from_sample()        # lives in Brooklyn, NY
        p["search"] = dict(p["search"])  # don't change the shared defaults
        p["search"]["workplace"] = ["remote", "onsite", "hybrid"]
        far = fake_job("IT Support Specialist", "Wake County, NC", "Okta", source="stategov", hint="onsite")
        rlow = matching.resume_low(p, [])
        self.assertIsNone(matching.score_job(far, p, rlow))     # no state picked: too far away
        p["search"]["gov_state"] = "NC"
        self.assertIsNotNone(matching.score_job(far, p, rlow))
        company = fake_job("IT Support Specialist", "Wake County, NC", "Okta", hint="onsite")
        self.assertIsNone(matching.score_job(company, p, rlow))  # only government boards get the state rule

    def test_state_tasks(self):
        from jobhunter import government
        p = profile_from_sample()
        p["search"] = dict(p["search"], gov_state="")
        self.assertEqual(government.tasks(p, ["x"]), [])
        p["search"]["gov_state"] = "NY"
        self.assertEqual([n for n, _ in government.tasks(p, ["x"])], ["NYC Jobs", "StateJobsNY"])
        p["search"]["gov_state"] = "OR"
        self.assertEqual([n for n, _ in government.tasks(p, ["x"])], ["State of Oregon"])
        p["search"]["gov_state"] = "TX"
        self.assertEqual(government.tasks(p, ["x"]), [])
        self.assertEqual(government.state_boards("ME"), ["State of Maine careers"])


class AppFlowTests(unittest.TestCase):
    """Upload a resume through the web page, save settings, store jobs, draft a letter."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        config.set_home(cls.tmp)
        from jobhunter import web
        from http.server import ThreadingHTTPServer
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        web.PORT = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{web.PORT}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def post(self, path, body, ctype):
        req = urllib.request.Request(self.base + path, data=body, headers={"Content-Type": ctype}, method="POST")
        with urllib.request.urlopen(req) as r:
            return r.read().decode()

    def get(self, path):
        with urllib.request.urlopen(self.base + path) as r:
            return r.read().decode()

    def test_flow(self):
        setup = self.get("/")
        self.assertIn("upload your resume", setup.lower())
        self.assertNotIn("Search for new jobs", setup)
        boundary = "XyZ" + uuid.uuid4().hex
        with open(SAMPLE_DOCX, "rb") as fh:
            data = fh.read()
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"label\"\r\n\r\nIT\r\n"
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"resume\"; filename=\"my resume.docx\"\r\n"
                f"Content-Type: application/octet-stream\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
        page = self.post("/upload", body, f"multipart/form-data; boundary={boundary}")
        self.assertIn("Read your resume", page)
        self.assertIn("jordan.rivera@example.com", page)
        p = config.load_profile()
        self.assertEqual(p["search"]["location"], "Brooklyn, NY")
        self.assertEqual(p["resumes"][0]["file"], "resumes/my_resume.docx")

        jobs = [fake_job("IT Support Specialist", "Remote - US", "Okta and Jamf. Splunk a plus."),
                fake_job("Help Desk Technician", "New York, NY (Hybrid)", "ServiceNow"),
                fake_job("Help Desk Technician", "Denver, CO", "ServiceNow", source="themuse"),
                fake_job("Nurse Practitioner", "Remote - US", "")]
        self.assertEqual(store.save_matches(jobs, p), 2)
        from jobhunter.letters import draft_letters
        os.environ.pop("ANTHROPIC_API_KEY", None)
        self.assertEqual(draft_letters(p)[0], 2)
        row = store.db().execute("SELECT * FROM jobs WHERE workplace='remote'").fetchone()
        self.assertIn("Jordan Rivera", row["cover_letter"])
        self.assertIn("splunk", row["missing"])
        listing = self.get("/?wp=hybrid")
        self.assertIn("Help Desk Technician", listing)
        self.assertNotIn("Remote - US", listing)
        self.assertIn("Cover letter", self.get("/job?id=" + urllib.request.quote(row["id"])))

        # Saving settings with only remote drops the hybrid job.
        form = urllib.parse.urlencode({"first_name": "Jordan", "target_titles": "IT Support Specialist\nHelp Desk Technician",
                                       "keywords": "IT Support", "skills": "Okta, Jamf", "workplace": "remote",
                                       "min_match": "40", "location": "New York, NY"}).encode()
        page = self.post("/settings", form, "application/x-www-form-urlencoded")
        self.assertIn("Removed 1 jobs", page)
        self.assertEqual(config.load_profile()["search"]["workplace"], ["remote"])

        # Interview stages: mark interview, save a date, move to the next round.
        jid = row["id"]
        enc = lambda d: urllib.parse.urlencode(d).encode()
        form_ct = "application/x-www-form-urlencoded"
        self.post("/action", enc({"id": jid, "do": "interview", "back": "/"}), form_ct)
        r = store.db().execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        self.assertEqual((r["status"], r["interview_stage"]), ("interview", "Interview 1"))
        back = "/job?id=" + urllib.parse.quote(jid)
        page = self.post("/stage", enc({"id": jid, "back": back, "full": "1", "stage": "Interview 2", "next": "2026-12-01",
                                         "notes": "Met the IT manager"}), form_ct)
        self.assertIn("Interview details saved", page)
        self.assertIn("Interview 2 · next Tue, Dec 1", page)
        self.assertIn("Met the IT manager", page)
        self.assertIn("Enter the date", self.post("/stage", enc({"id": jid, "back": back, "stage": "Interview 2",
                                                                  "next": "next week"}), form_ct))
        page = self.post("/action", enc({"id": jid, "do": "nextround", "back": "/progress"}), form_ct)
        self.assertIn("to Interview 3", page)
        self.assertIn("Interviewing (1)", page)
        r = store.db().execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        self.assertEqual((r["interview_stage"], r["next_interview"]), ("Interview 3", None))
        self.assertIn("Interview 3", self.get("/?s=interview"))
        self.assertEqual(store.next_stage("Final round"), "Final round")
        self.assertEqual(store.next_stage("Interview 3"), "Interview 4")

        # Adjusting rounds by hand: back a round, type any round, keep counting past 3.
        self.assertIn("back to Interview 2",
                      self.post("/action", enc({"id": jid, "do": "prevround", "back": "/progress"}), form_ct))
        self.post("/stage", enc({"id": jid, "back": "/?s=interview", "stage": "  Interview   4 "}), form_ct)
        r = store.db().execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        self.assertEqual((r["interview_stage"], r["interview_notes"]), ("Interview 4", "Met the IT manager"))
        self.post("/action", enc({"id": jid, "do": "nextround", "back": "/"}), form_ct)
        self.assertIn("Interview 5", self.get("/?s=interview"))
        self.post("/stage", enc({"id": jid, "back": back, "full": "1", "stage": "Panel", "next": "", "notes": ""}),
                  form_ct)
        r = store.db().execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        self.assertEqual((r["interview_stage"], r["interview_notes"]), ("Panel", None))
        self.assertEqual(store.next_stage("Panel"), "Final round")
        self.assertEqual(store.prev_stage("Final round"), "Interview 3")
        self.assertEqual(store.prev_stage("Interview 1"), "Phone screen")
        self.assertEqual(store.next_stage("Phone screen"), "Interview 1")

        # Company notes: saved with the round, shared by jobs at the same company, deletable.
        page = self.post("/cnote/add", enc({"id": jid, "back": back + "#company-notes", "stage": "Panel",
                                            "note": "Uses Okta & Jamf; ask about the on-call rotation"}), form_ct)
        self.assertIn("Note saved", page)
        self.assertIn("Uses Okta &amp; Jamf", page)
        self.assertIn("Company notes (1)", self.get("/?s=interview"))
        self.assertIn("Type a note first", self.post("/cnote/add", enc({"id": jid, "back": back, "note": " "}),
                                                     form_ct))
        con = store.db()
        con.execute("INSERT INTO jobs (id, source, title, company, location, url, apply_url, status) VALUES "
                    "('other', 'manual', 'Desktop Support', 'acme, Inc.', 'Remote', 'https://example.com/2', "
                    "'https://example.com/2', 'applied')")
        con.commit()
        self.assertEqual(store.company_key("Acme"), store.company_key("acme, Inc."))
        self.assertIn("ask about the on-call rotation", self.get("/job?id=other"))
        nid = store.company_notes(con, "Acme")[0]["id"]
        self.post("/cnote/delete", enc({"id": jid, "back": back, "nid": nid}), form_ct)
        self.assertEqual(store.company_notes(con, "Acme"), [])

        # USAJOBS: off by default, set up on its own page, and saving My profile keeps the key.
        self.assertFalse(config.load_profile()["api_keys"]["usajobs_enabled"])
        self.assertIn("Request a key", self.get("/usajobs"))
        form = urllib.parse.urlencode({"usajobs_email": "jordan@example.com", "usajobs_key": "abc",
                                       "usajobs_enabled": "1"}).encode()
        self.assertIn("USAJOBS search is on", self.post("/usajobs", form, "application/x-www-form-urlencoded"))
        self.post("/settings", urllib.parse.urlencode({"first_name": "Jordan", "workplace": "remote"}).encode(),
                  "application/x-www-form-urlencoded")
        k = config.load_profile()["api_keys"]
        self.assertEqual((k["usajobs_key"], k["usajobs_enabled"]), ("abc", True))
        orig = sources.http_json
        try:
            sources.http_json = lambda url, **kw: {"SearchResult": {"SearchResultCountAll": 42}}
            self.assertIn("42 open IT Specialist jobs", self.post("/usajobs/test", b"", "application/x-www-form-urlencoded"))
        finally:
            sources.http_json = orig

    def test_cross_site_post_blocked(self):
        req = urllib.request.Request(self.base + "/search", data=b"", method="POST",
                                     headers={"Origin": "https://evil.example"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        self.assertEqual(e.exception.code, 403)

    def test_prefill_in_container_explains_instead_of_launching(self):
        from jobhunter import web
        if config.load_profile() is None:
            config.save_profile(profile_from_sample())
        orig_flag, orig_popen = config.IN_CONTAINER, web.subprocess.Popen
        launched = []
        try:
            config.IN_CONTAINER = True
            web.subprocess.Popen = lambda *a, **kw: launched.append(a)
            page = self.post("/action", urllib.parse.urlencode({"id": "greenhouse:x", "do": "fill"}).encode(),
                             "application/x-www-form-urlencoded")
        finally:
            config.IN_CONTAINER, web.subprocess.Popen = orig_flag, orig_popen
        self.assertIn("can&#x27;t happen inside Docker", page)
        self.assertEqual(launched, [])


import urllib.parse  # noqa: E402
import urllib.error  # noqa: E402

if __name__ == "__main__":
    unittest.main()
