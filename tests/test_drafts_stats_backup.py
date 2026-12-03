"""Offline tests for drafts, tailoring, interview questions, response rates, reposts, duplicates, the weekly
summary, backup and restore, saved searches, keywords, the Help menu and the glossary."""
import datetime as dt
import io
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from jobhunter import backup, config, drafts, glossary, help as guide, stats, store  # noqa: E402

TODAY = dt.date(2026, 12, 7)      # a Monday


def job(**kw):
    base = {"id": "j1", "title": "IT Support Specialist", "company": "Acme", "status": "applied", "source": "greenhouse",
            "url": "https://acme.example/1", "apply_url": "https://acme.example/1", "description": "", "posted": None,
            "applied_at": "2026-11-28T12:00:00+00:00", "updated": None, "followed_up_at": None, "interview_stage": None,
            "next_interview": None, "interview_at": None, "closed_at": None, "first_seen": None, "workplace": "remote",
            "resume": 0, "repost_count": 0}
    base.update(kw)
    return base


PROFILE = {"first_name": "Jordan", "last_name": "Rivera", "phone": "555-0100", "linkedin": "linkedin.com/in/example"}


class DraftTests(unittest.TestCase):
    def test_follow_up_and_thank_you_never_send(self):
        people = [{"name": "Sam Lee", "role": "Recruiter", "email": "sam@acme.example"}]
        html = drafts.job_cards(job(), people, PROFILE, {"matched": ["okta"], "missing": []}, "okta", {}, str)
        self.assertIn('id="followup-draft"', html)
        self.assertIn("Hi Sam,", html)
        self.assertIn("Jordan Rivera", html)
        self.assertIn('data-mail="sam@acme.example"', html)
        self.assertIn("Nothing is sent from here", html)
        self.assertNotIn("<form", html)          # no server-side send: copy or open in your own mail app
        html = drafts.job_cards(job(status="interview", interview_stage="Interview 2", next_interview="2026-12-04"),
                                [{"name": "Pat Kim", "role": "Interviewer", "email": ""}], PROFILE,
                                {"matched": [], "missing": []}, "", {}, str)
        self.assertIn('id="thanks-draft"', html)
        self.assertIn("on December 4", html)
        self.assertNotIn("followup-draft", html)

    def test_tailoring_mirrors_posting_words_and_never_invents(self):
        r = job(status="saved", description="We use Active Directory daily. Active Directory and Okta. Need Jamf.")
        html = drafts.tailoring(r, {"matched": ["active directory", "okta"], "missing": ["jamf"]},
                                "managed AD accounts and okta", {"active directory": ["ad"]}, str)
        self.assertLess(html.index("active directory"), html.index("okta"))
        self.assertIn("your resume says <b>ad</b>", html)
        self.assertIn("Add one only if you have really used it", html)

    def test_questions_from_requirements(self):
        desc = "About us\nResponsibilities:\n- Resolve tickets for 300 remote employees\nRequirements:\n- 2+ years of help desk support\n"
        self.assertEqual(drafts.requirement_lines(desc), [("do", "Resolve tickets for 300 remote employees"),
                                                          ("need", "2+ years of help desk support")])
        html = drafts.questions(job(description=desc), {"matched": ["okta"], "missing": ["jamf"]}, str)
        self.assertIn("Resolve tickets for 300 remote employees", html)
        self.assertIn("Why do you want to work at Acme?", html)


class StatsTests(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        cols = ", ".join(f"{k} TEXT" for k in job())
        self.con.execute(f"CREATE TABLE jobs ({cols})")
        stats.setup(self.con)

    def add(self, **kw):
        j = job(**kw)
        self.con.execute(f"INSERT INTO jobs ({', '.join(j)}) VALUES ({', '.join('?' * len(j))})", list(j.values()))

    def test_duplicates(self):
        key = store.company_key
        self.add(id="a", title="Help Desk Analyst (Remote)", url="https://x/1", source="lever")
        self.add(id="b", title="Help Desk Analyst - Remote", url="https://y/2", source="greenhouse")
        self.add(id="c", title="Help Desk Analyst (Canada)", url="https://y/3", source="greenhouse")
        self.add(id="d", title="Help Desk Analyst", url="https://y/4", source="greenhouse")   # same site, other opening
        idx = stats.dup_index(self.con, key)
        row = lambda i: self.con.execute("SELECT * FROM jobs WHERE id=?", (i,)).fetchone()
        self.assertEqual(stats.dup_others(row("a"), idx, key), ["b", "d"])
        self.assertEqual(stats.dup_others(row("b"), idx, key), ["a"])
        self.assertEqual(stats.dup_others(row("c"), idx, key), [])
        self.assertIn("Possible duplicate", stats.pill(row("a"), idx, {}, key))
        stats.note(self.con, "c", "lever", "https://x/9", "2026-12-01")
        stats.note(self.con, "c", "greenhouse", "https://y/3", "2026-12-01")
        stats.note(self.con, "c", "greenhouse", "https://y/3", "2026-12-02")
        self.assertIn("Also on 1 other site<", stats.pill(row("c"), idx, stats.sighting_counts(self.con), key))

    def test_rates_reposts_and_summary(self):
        self.add(id="a", status="interview", interview_at="2026-12-02T10:00:00", applied_at="2026-12-01T10:00:00",
                 next_interview="2026-12-09", interview_stage="Interview 2")
        self.add(id="b", status="rejected", closed_at="2026-12-03T10:00:00", applied_at="2026-11-20T10:00:00",
                 source="lever", resume=1)
        self.add(id="c", status="applied", applied_at="2026-12-04T10:00:00", posted="2026-12-06", repost_count=1)
        rows = self.con.execute("SELECT * FROM jobs").fetchall()
        by_board = dict((g, (a, rep, iv)) for g, a, rep, iv in stats.rates(rows, lambda r: r["source"]))
        self.assertEqual(by_board, {"greenhouse": (2, 1, 1), "lever": (1, 1, 0)})
        self.assertIn("By workplace setup", stats.rates_html(self.con, lambda i: f"R{i}", lambda t: "IT"))
        self.assertEqual([r["id"] for r in stats.reposted(self.con)], ["c"])
        s = stats.summary(self.con, TODAY)
        self.assertEqual((s["start"], s["end"]), (dt.date(2026, 11, 30), dt.date(2026, 12, 6)))
        self.assertEqual(sorted(r["id"] for r in s["applied"]), ["a", "c"])
        self.assertEqual([r["id"] for r in s["upcoming"]], ["a"])
        self.assertIn("weekly summary", stats.monday_banner(TODAY))
        self.assertEqual(stats.monday_banner(TODAY + dt.timedelta(days=1)), "")


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        config.set_home(self.home)
        p = config._merge(config.DEFAULT_PROFILE, {"first_name": "Jordan"})
        config.save_profile(p)
        with open(os.path.join(self.home, "resumes", "cv.txt"), "w") as f:
            f.write("Help desk, Okta")
        store.db().execute("INSERT INTO jobs (id, title, company, status) VALUES ('x', 'Tech', 'Acme', 'applied')").connection.commit()

    def test_round_trip_with_safety_copy(self):
        data = backup.make_zip(self.home)
        names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        for n in ("jobs.db", "profile.json", "resumes/cv.txt", "manifest.json"):
            self.assertIn(n, names)
        con = store.db()
        con.execute("DELETE FROM jobs")
        con.commit()
        os.remove(os.path.join(self.home, "resumes", "cv.txt"))
        ok, msg = backup.restore(self.home, data)
        self.assertTrue(ok, msg)
        self.assertEqual(store.db().execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)
        self.assertTrue(os.path.isfile(os.path.join(self.home, "resumes", "cv.txt")))
        self.assertEqual(len(backup.safety_list(self.home)), 1)
        self.assertNotIn("backups/", " ".join(zipfile.ZipFile(io.BytesIO(backup.make_zip(self.home))).namelist()))

    def test_rejects_bad_files_without_changing_anything(self):
        for bad in (b"not a zip", self._zip({"profile.json": "{}"}),
                    self._zip({"manifest.json": json.dumps({"app": "Job Hunter"}), "../evil.json": "{}"}),
                    self._zip({"manifest.json": json.dumps({"app": "Job Hunter"}), "resumes/x.exe": "MZ"}),
                    self._zip({"manifest.json": json.dumps({"app": "Job Hunter"}), "profile.json": "{broken"})):
            ok, msg = backup.restore(self.home, bad)
            self.assertFalse(ok)
            self.assertIn("Nothing was changed", msg)
        self.assertEqual(backup.safety_list(self.home), [])

    def _zip(self, files):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for n, t in files.items():
                z.writestr(n, t)
        return buf.getvalue()

    def test_saved_searches(self):
        self.assertEqual(backup.clean_view("/?s=new&wp=remote&fit=55&evil=1&q=help+desk"),
                         "/?s=new&wp=remote&fit=55&q=help+desk")
        backup.save_search(self.home, "Remote IT", "/?s=new&wp=remote", 70000, 0, "NY")
        backup.save_search(self.home, "remote it", "/?s=saved", 0, 0, "")      # same name replaces it
        self.assertEqual([s["view"] for s in backup.load_saved(self.home)], ["/?s=saved"])
        self.assertIn("Give the search a name", backup.save_search(self.home, "  ", "/", 0, 0, ""))
        backup.delete_search(self.home, "remote it")
        self.assertEqual(backup.load_saved(self.home), [])


class HelpAndGlossaryTests(unittest.TestCase):
    def test_help_menu_and_glossary(self):
        bar = guide.tips_bar(True)
        for text in ("Take the tour", 'href="/glossary"', 'href="/summary"', 'href="/backup"'):
            self.assertIn(text, bar)
        body = glossary.body()
        for term in ("Freshness tag", "Ghost risk", "Match", "Fit", "Saved Searches", "Backup and restore"):
            self.assertIn(f'id="{glossary.anchor(term)}"', body)
        for a in set(__import__("re").findall(r'href="#(g-[^"]+)"', body)):
            self.assertIn(f'id="{a}"', body, a)      # every link on the sample card points at a term


class PagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config.set_home(tempfile.mkdtemp())
        p = config._merge(config.DEFAULT_PROFILE, {})
        p["target_titles"] = ["IT Support Specialist"]
        p["first_name"] = "Jordan"
        p["search"]["min_salary"] = 60000
        config.save_profile(p)
        from jobhunter import web
        from http.server import ThreadingHTTPServer
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        web.PORT = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{web.PORT}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        con = store.db()
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        for jid, title, st in (("a", "Help Desk Technician", "new"), ("b", "Payroll Clerk", "new"),
                               ("c", "IT Support Specialist", "applied")):
            con.execute("INSERT INTO jobs (id, source, title, company, location, url, apply_url, description, score, fit, "
                        "status, first_seen, posted, applied_at, resume, matched, missing) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,'[]','[]')",
                        (jid, "lever", title, "Acme", "Remote", f"https://x/{jid}", f"https://x/{jid}",
                         "Requirements:\n- Two years of help desk support work", 80, 60, st, now, now,
                         now if st == "applied" else None))
        con.commit()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def post(self, path, fields, headers=None):
        req = urllib.request.Request(self.base + path, data=urllib.parse.urlencode(fields).encode(), method="POST",
                                     headers=dict({"Content-Type": "application/x-www-form-urlencoded"}, **(headers or {})))
        with urllib.request.urlopen(req) as r:
            return r.read().decode()

    def get(self, path):
        with urllib.request.urlopen(self.base + path) as r:
            return r.read().decode()

    def test_keywords_saved_search_and_pages(self):
        page = self.get("/?s=new&age=0&q=help+desk")
        self.assertIn("Help Desk Technician", page)
        self.assertNotIn("Payroll Clerk", page)
        self.assertIn("Saved Searches", page)
        page = self.post("/saved/add", {"name": "Help desk", "view": "/?s=new&age=0&q=help+desk"})
        self.assertIn("Saved this setup", page)
        p = config.load_profile()
        p["search"]["min_salary"] = 0
        config.save_profile(p)
        page = self.post("/saved/use", {"name": "Help desk"})
        self.assertIn("Switched to", page)
        self.assertNotIn("Payroll Clerk", page)
        self.assertEqual(config.load_profile()["search"]["min_salary"], 60000)
        self.post("/saved/delete", {"name": "Help desk", "back": "/"})
        self.assertIn("None yet.", self.get("/"))

        job = self.get("/job?id=c")
        self.assertIn('id="followup-draft"', job)
        self.assertIn("Likely interview questions", job)
        self.assertIn("Two years of help desk support work", job)
        progress = self.get("/progress")
        self.assertIn("Response rates", progress)
        self.assertIn("Weekly summary", self.get("/summary"))
        self.assertIn("Glossary", self.get("/glossary"))
        self.assertIn("Download backup", self.get("/backup"))
        with urllib.request.urlopen(self.base + "/backup/download") as r:
            self.assertEqual(r.headers["Content-Type"], "application/zip")
            self.assertIn("jobs.db", zipfile.ZipFile(io.BytesIO(r.read())).namelist())

    def test_restore_needs_this_page(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.post("/backup/restore", {})
        self.assertEqual(e.exception.code, 403)
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.post("/backup/restore", {}, {"Origin": "http://evil.example"})
        self.assertEqual(e.exception.code, 403)


if __name__ == "__main__":
    unittest.main()
