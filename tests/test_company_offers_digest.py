"""Offline tests for company info, Offer Evaluation, Fit gain and the morning digest. Nothing here goes online."""
import io
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from jobhunter import backup, company, config, digest, impact, learn, offers, store  # noqa: E402


class CompanyTests(unittest.TestCase):
    def test_entity_must_be_a_business_with_that_name(self):
        hits = [{"id": "Q1", "label": "Acme", "description": "fictional company in cartoons"},
                {"id": "Q2", "label": "Acme", "description": "software company in Ohio"}]
        self.assertEqual(company.pick_entity(hits, "Acme, Inc.")["id"], "Q1")
        self.assertIsNone(company.pick_entity([{"id": "Q3", "label": "Acme", "description": "peak in Colorado"}], "Acme"))
        self.assertIsNone(company.pick_entity([{"id": "Q4", "label": "Globex", "description": "company"}], "Acme"))

    def test_careers_url(self):
        self.assertEqual(company.careers_url("https://job-boards.greenhouse.io/acme/jobs/123"),
                         "https://job-boards.greenhouse.io/acme")
        self.assertEqual(company.careers_url("https://jobs.lever.co/acme/abc-123"), "https://jobs.lever.co/acme")
        self.assertEqual(company.careers_url("https://example.com/x", "https://acme.example/"), "https://acme.example/careers")

    def test_news_and_card(self):
        xml = b"""<rss><channel><item><title>Acme hires 200 - Daily News</title><source>Daily News</source>
<pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate><link>https://news.example/1</link></item></channel></rss>"""
        items = company.parse_news(xml)
        self.assertEqual(items, [{"title": "Acme hires 200", "source": "Daily News", "date": "2026-12-01",
                                  "url": "https://news.example/1"}])
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        company.setup(con)
        self.assertIn("Look up company info", company.card(con, "acme", "Acme", "j1"))
        orig = (company.wikidata, company.wikipedia_summary, company.news)
        company.wikidata = lambda n: {"employees": 1200, "industry": "Software", "wiki_title": "Acme"}
        company.wikipedia_summary = lambda t: {"summary": "Acme makes <b>things</b>."}
        company.news = lambda n: items + [{"title": "ACME sale on anvils", "source": "x", "date": "", "url": "https://n/2"}]
        try:
            info = company.lookup(con, "acme", "Acme", "https://jobs.lever.co/acme/1")
        finally:
            company.wikidata, company.wikipedia_summary, company.news = orig
        # no Wikidata profile and a short name: only headlines with the name written exactly
        self.assertEqual([n["title"] for n in info["news"]], ["Acme hires 200"])
        card = company.card(con, "acme", "Acme", "j1")
        self.assertIn("about 1,200 employees", card)
        self.assertIn("&lt;b&gt;things", card)          # escaped
        self.assertIn("https://jobs.lever.co/acme", card)
        self.assertIn("Refresh", card)
        self.assertFalse(company.is_stale(info))


class OfferTests(unittest.TestCase):
    def test_commute_costs_lower_real_hourly_pay(self):
        s = dict(offers.DEFAULTS, gas_price=3.0, mpg=30, wear=0.25, holidays=10)
        remote = offers.offer_from_form({"company": "Remote Co", "base": "70k", "pto": "15"})
        office = offers.offer_from_form({"company": "Office Co", "base": "$75,000", "pto": "15", "office_days": "5",
                                         "miles": "30", "minutes": "45", "parking": "10"})
        r, o = offers.evaluate(remote, s), offers.evaluate(office, s)
        self.assertNotEqual(remote["id"], office["id"])
        self.assertEqual(r["commute"], 0)
        self.assertEqual(o["office_days"], 235)
        self.assertAlmostEqual(o["gas"], 2 * 30 * 235 / 30 * 3.0)
        self.assertAlmostEqual(o["parking"], 2350)
        self.assertGreater(o["paid_hourly"], r["paid_hourly"])
        self.assertLess(o["eff_hourly"], r["eff_hourly"])       # the commute makes the bigger salary worth less per hour
        page = offers.page({"settings": s, "offers": [remote, office]}, [])
        self.assertIn("Best per hour", page)
        self.assertIn("would need about", page)

    def test_parse_gas_table(self):
        page = ("<table><tr><th></th><th>11/17/26</th><th>11/24/26</th><th>12/01/26</th></tr>"
                "<tr><td>U.S.</td><td>3.100</td><td>3.050</td><td>3.020</td><td>-0.030</td></tr>"
                "<tr><td>Ohio</td><td>2.900</td><td>2.880</td><td>2.850</td></tr></table>")
        self.assertEqual(offers.parse_gas(page, "U.S."), (3.02, "12/01/26"))
        self.assertIsNone(offers.parse_gas(page, "Texas"))

    def test_num(self):
        self.assertEqual(offers.num("$85k"), 85000)
        self.assertEqual(offers.num("abc", 7), 7)
        self.assertEqual(offers.num("9", 0, 0, 5), 5)


class ImpactTests(unittest.TestCase):
    def test_effect_and_section(self):
        gaps = [{"matched": ["okta"], "missing": ["jamf"], "flags": [], "fit": 50},
                {"matched": ["okta", "sql"], "missing": ["jamf", "intune"], "flags": [], "fit": 50},
                {"matched": ["okta"], "missing": [], "flags": [], "fit": 100}]
        e = impact.effect(gaps, ["jamf"])
        self.assertEqual(e["helped"], 2)
        self.assertEqual(e["new_good"], 2)        # 50 -> 100 and 50 -> 75
        self.assertEqual(e["new_strong"], 2)
        html = impact.section(gaps, learn, str, lambda s: "/?miss=" + s)
        self.assertIn("How much would it raise my Fit?", html)
        self.assertIn("jamf", html)


class DigestTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        config.set_home(self.home)
        self.con = store.db()
        for jid, score in (("a", 90), ("b", 70), ("c", 30)):
            self.con.execute("INSERT INTO jobs (id, title, company, location, url, apply_url, score, fit, status, first_seen) "
                             "VALUES (?,?,?,?,?,?,?,?,'new',?)", (jid, f"Job {jid}", "Acme", "Remote", f"https://x/{jid}",
                                                                 f"https://x/{jid}", score, 60, "2026-12-03T08:00:00+00:00"))
        self.con.commit()

    def test_pick_render_and_run_without_email(self):
        rows = digest.pick(self.con, "2026-12-03T00:00:00+00:00", digest.DEFAULTS, 40)
        self.assertEqual([r["id"] for r in rows], ["a", "b"])
        cfg = dict(digest.DEFAULTS, notify=False)
        digest.save(self.home, cfg)
        sent = []
        orig = digest.send_email
        digest.send_email = lambda *a: sent.append(a)
        try:
            digest.run(self.home, self.con, "2026-12-03T00:00:00+00:00", {"email": "me@example.com"}, 40,
                       lambda r: r["fit"], lambda r: "", log=lambda *a: None)
        finally:
            digest.send_email = orig
        self.assertEqual(sent, [])                  # email is off until you turn it on
        with open(os.path.join(self.home, "digest.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn("Job Hunter: 2 new matches", page)
        self.assertIn("never applies for you", page)
        self.assertEqual(digest.load(self.home)["last_count"], 2)

    def test_email_goes_only_to_you(self):
        with self.assertRaises(ValueError):
            digest.send_email(digest.DEFAULTS, {"email": ""}, "pw", "s", "t", "<p>h</p>")
        with self.assertRaises(ValueError):
            digest.send_email(digest.DEFAULTS, {"email": "me@example.com"}, "", "s", "t", "<p>h</p>")
        sent = {}

        class FakeSMTP:
            def __init__(self, host, port, timeout=30):
                sent["host"] = host

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def starttls(self, context=None):
                pass

            def login(self, user, pw):
                sent["login"] = user

            def send_message(self, msg, from_addr=None, to_addrs=None):
                sent["to"] = to_addrs
                sent["header_to"] = msg["To"]

        orig = digest.smtplib.SMTP
        digest.smtplib.SMTP = FakeSMTP
        try:
            digest.send_email(digest.DEFAULTS, {"email": "me@example.com"}, "abcd efgh", "s", "t", "<p>h</p>")
        finally:
            digest.smtplib.SMTP = orig
        self.assertEqual(sent["to"], ["me@example.com"])
        self.assertEqual(sent["header_to"], "me@example.com")

    def test_password_file_never_backed_up(self):
        with open(os.path.join(self.home, digest.PASSWORD_FILE), "w") as f:
            f.write("secret")
        self.assertEqual(digest.password(self.home), "secret")
        offers.save(self.home, {"settings": offers.DEFAULTS, "offers": []})
        names = zipfile.ZipFile(io.BytesIO(backup.make_zip(self.home))).namelist()
        self.assertIn("offers.json", names)
        self.assertNotIn(digest.PASSWORD_FILE, names)
        self.assertIsNone(backup._safe_name(digest.PASSWORD_FILE))


class PagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config.set_home(tempfile.mkdtemp())
        p = config._merge(config.DEFAULT_PROFILE, {})
        p["target_titles"] = ["IT Support Specialist"]
        p["email"] = "me@example.com"
        config.save_profile(p)
        from jobhunter import web
        from http.server import ThreadingHTTPServer
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        web.PORT = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{web.PORT}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        con = store.db()
        con.execute("INSERT INTO jobs (id, source, title, company, location, workplace, url, apply_url, score, fit, status, "
                    "salary_min, salary_max, missing, matched, flags) VALUES ('j1','lever','Help Desk','Acme','Albany, NY',"
                    "'hybrid','https://jobs.lever.co/acme/1','https://jobs.lever.co/acme/1',80,60,'interview',60000,70000,"
                    "'[\"jamf\"]','[\"okta\"]','[]')")
        con.commit()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def post(self, path, fields):
        req = urllib.request.Request(self.base + path, data=urllib.parse.urlencode(fields).encode(), method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req) as r:
            return r.read().decode()

    def get(self, path):
        with urllib.request.urlopen(self.base + path) as r:
            return r.read().decode()

    def test_offers_digest_company_and_impact_pages(self):
        self.assertIn('href="/offers"', self.get("/"))
        page = self.post("/offers/save", {"from_job": "j1"})
        self.assertIn("Added Acme", page)
        o = offers.load(config.home())["offers"][0]
        self.assertEqual((o["base"], o["office_days"], o["location"]), (70000.0, 2, "Albany, NY"))
        self.assertIn("Real hourly pay", page)
        self.assertIn("Settings saved", self.post("/offers/settings", {"home": "12345", "gas_price": "3.50", "mpg": "30",
                                                                       "wear": "0.2", "holidays": "10", "gas_area": "Ohio"}))
        self.assertEqual(offers.load(config.home())["settings"]["gas_area"], "Ohio")
        self.assertIn("Offer deleted", self.post("/offers/delete", {"oid": o["id"]}))

        self.assertIn("Morning digest", self.get("/digest"))
        self.post("/digest/settings", {"email": "1", "top": "5", "min_match": "50", "smtp_host": "smtp.example.com;rm"})
        cfg = digest.load(config.home())
        self.assertEqual((cfg["email"], cfg["top"], cfg["smtp_host"]), (True, 5, "smtp.example.comrm"))
        self.assertIn("no app password saved yet", self.post("/digest/test", {}))

        self.assertIn("Look up company info", self.get("/job?id=j1"))
        orig = company.lookup
        company.lookup = lambda con, key, name, url: {"fetched": "2026-12-03T00:00:00+00:00", "name": name,
                                                      "industry": "Software", "careers": "https://jobs.lever.co/acme"}
        try:
            self.assertIn("Software", self.post("/company/lookup", {"id": "j1"}))
        finally:
            company.lookup = orig
        self.assertIn("How much would it raise my Fit?", self.get("/skills"))


if __name__ == "__main__":
    unittest.main()
