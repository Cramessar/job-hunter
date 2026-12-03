"""Offline tests for the ghost job rating, study plan, weekly goal, new-since-yesterday, calendar and contacts."""
import datetime as dt
import os
import sqlite3
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from jobhunter import config, fresh, ghost, learn, people, skills, store, week  # noqa: E402

NOW = dt.datetime(2026, 12, 2, 15, 0, tzinfo=dt.timezone.utc)
ago = lambda days: (NOW - dt.timedelta(days=days)).isoformat()


def job(**kw):
    base = dict(source="greenhouse", description="word " * 300, posted=ago(3), first_seen=ago(3), last_seen=None,
                repost_count=0, status="new", salary_min=80000, salary_max=90000, url="", apply_url="")
    base.update(kw)
    return base


class GhostTests(unittest.TestCase):
    def test_fresh_job_on_company_site_is_low(self):
        g = ghost.rate(job(), NOW)
        self.assertEqual(g["band"], "Low")
        self.assertEqual(g["score"], 0)

    def test_old_reposted_board_job_is_high(self):
        g = ghost.rate(job(source="manual", url="https://www.linkedin.com/jobs/view/1", posted=ago(70),
                           first_seen=ago(70), last_seen=ago(0), repost_count=2, salary_min=None, salary_max=None), NOW)
        self.assertEqual(g["score"], 70)      # 25 for 70 days up + 30 for two reposts + 10 LinkedIn + 5 no pay
        self.assertEqual(g["band"], "High")

    def test_pipeline_wording_counts_but_boilerplate_does_not(self):
        self.assertEqual(ghost.rate(job(description="This is an evergreen role. " + "word " * 300), NOW)["score"], 30)
        boiler = "We are always looking for great people. Join our Talent Network. " + "word " * 300
        self.assertEqual(ghost.rate(job(description=boiler), NOW)["score"], 0)

    def test_company_scam_warning_is_not_a_scam(self):
        warn = "We will never ask you to purchase equipment or pay for training, gift cards or crypto. " + "word " * 300
        self.assertEqual(ghost.rate(job(description=warn), NOW)["score"], 0)
        scam = "Interviews are held on Telegram chat only. " + "word " * 300
        self.assertGreaterEqual(ghost.rate(job(description=scam), NOW)["score"], 45)

    def test_interview_means_real(self):
        self.assertEqual(ghost.rate(job(status="interview", posted=ago(200), repost_count=3), NOW)["score"], 0)

    def test_sightings_and_reposts_are_recorded(self):
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE jobs (id TEXT, posted TEXT, last_seen TEXT, repost_count INTEGER)")
        con.execute("INSERT INTO jobs VALUES ('a', ?, NULL, NULL)", (ago(30),))
        known = con.execute("SELECT * FROM jobs").fetchone()
        store.note_sighting(con, known, {"posted": ago(1)}, NOW)
        r = con.execute("SELECT * FROM jobs").fetchone()
        self.assertEqual(r["repost_count"], 1)
        self.assertEqual(r["last_seen"], NOW.isoformat())


class StudyPlanTests(unittest.TestCase):
    def test_every_resource_key_exists_and_links_are_https(self):
        for skill, (keys, _) in learn.SKILLS.items():
            for k in keys:
                self.assertIn(k, learn.R, skill)
        for kind, name, url, cost, hours in learn.R.values():
            self.assertIn(kind, ("course", "cert"))
            self.assertTrue(url.startswith("https://"), url)

    def test_catalog_skills_are_in_the_vocabulary(self):
        missing = [s for s in learn.SKILLS if s not in skills.ALL_TERMS]
        self.assertEqual(missing, [])

    def test_ranking_boost_and_cert_cover(self):
        gaps = [{"matched": ["sql"], "missing": ["linux", "aws"], "flags": [], "fit": 33},
                {"matched": ["sql", "api"], "missing": ["linux"], "flags": [], "fit": 67},
                {"matched": [], "missing": ["python"], "flags": [], "fit": 0}]
        self.assertEqual(learn.rank(gaps)[0], ("linux", 2))
        up = learn.boost(gaps)
        self.assertEqual(up["linux"], 2)          # 33 -> 67 (Fair -> Good) and 67 -> 100 (Good -> Strong)
        certs = dict((k, n) for k, n, _ in learn.cert_cover(gaps))
        self.assertEqual(certs["lpi_le"], 2)
        self.assertEqual(certs["aws_ccp"], 1)

    def test_section_renders_and_marks_round_trip(self):
        gaps = [{"matched": [], "missing": ["linux", "zendesk"], "flags": [], "fit": 0}]
        html_out = learn.section(gaps, skills.display, {"linux": "learning"}, "/skills#study", 1)
        self.assertIn("Study plan", html_out)
        self.assertIn("Learning", html_out)
        self.assertIn("training.zendesk.com", html_out)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "learning.json")
            learn.save_marks(path, {"linux": "done", "x": "bogus"})
            self.assertEqual(learn.load_marks(path), {"linux": "done"})


class WeekTests(unittest.TestCase):
    def test_weekly_counts_and_streak(self):
        dates = ["2026-12-01", "2026-11-30T03:00:00+00:00", "2026-11-24", "2026-11-25T12:00:00+00:00"]
        weeks = week.weekly_counts(dates, dt.date(2026, 12, 2))
        self.assertEqual(len(weeks), week.WEEKS_SHOWN)
        self.assertEqual(weeks[-1][0], dt.date(2026, 11, 30))
        self.assertEqual(sum(c for _, c in weeks), 4)
        self.assertEqual(week.streak([(0, 5), (0, 6), (0, 2)], 5), 2)
        self.assertEqual(week.streak([(0, 1), (0, 6), (0, 5)], 5), 2)

    def test_goal_card_shows_goal_line(self):
        out = week.goal_card(["2026-12-01"], 5, "/", dt.date(2026, 12, 2))
        self.assertIn("This week: 1 of 5", out)
        self.assertIn('class="gline"', out)
        self.assertIn("<svg", out)

    def test_new_since_yesterday(self):
        now = dt.datetime.now(dt.timezone.utc)
        self.assertTrue(week.is_new((now - dt.timedelta(hours=3)).isoformat()))
        self.assertFalse(week.is_new((now - dt.timedelta(hours=30)).isoformat()))

    def test_task_xml_never_applies_and_catches_up(self):
        x = week.task_xml([r"C:\app\main.py", "--home", r"C:\app\my-data", "morning"], r"C:\app", "07:00")
        self.assertIn("<StartWhenAvailable>true</StartWhenAvailable>", x)
        self.assertIn("morning", x)
        self.assertIn("T07:00:00", x)


class PeopleTests(unittest.TestCase):
    def row(self, **kw):
        r = dict(id="greenhouse:acme-1", next_interview="2026-12-07", next_interview_time="10:30", interview_minutes=45,
                 interview_stage="Interview 2", company="Acme, Inc.", title="IT Support", url="https://x.test/1",
                 interview_notes="Panel with the IT team")
        r.update(kw)
        return r

    def test_ics_timed_and_all_day(self):
        text = people.ics(self.row(), NOW)
        self.assertIn("DTSTART:20261207T103000", text)
        self.assertIn("DTEND:20261207T111500", text)
        self.assertTrue(all(len(line.encode()) <= 75 for line in text.split("\r\n")))
        allday = people.ics(self.row(next_interview_time=""), NOW)
        self.assertIn("DTSTART;VALUE=DATE:20261207", allday)
        self.assertIsNone(people.ics(self.row(next_interview="")))
        self.assertIn("calendar.google.com", people.google_link(self.row()))

    def test_contacts_and_thank_you_due(self):
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE jobs (id TEXT, company TEXT, title TEXT, status TEXT, next_interview TEXT, "
                    "interview_stage TEXT)")
        people.setup(con)
        con.execute("INSERT INTO jobs VALUES ('j1', 'Acme, Inc.', 'IT Support', 'interview', '2026-12-01', 'Interview 1')")
        key = store.company_key("Acme, Inc.")
        msg = people.add(con, key, "Acme, Inc.", "j1", {"name": "Sam Lee", "role": "Interviewer",
                                                         "link": "linkedin.com/in/sam", "email": "bad"}, NOW.isoformat())
        self.assertEqual(msg, "Saved Sam Lee.")
        c = con.execute("SELECT * FROM contacts").fetchone()
        self.assertEqual(c["link"], "https://linkedin.com/in/sam")
        self.assertEqual(c["email"], "")
        due = people.thank_due(con, dt.date(2026, 12, 2))
        self.assertEqual(len(due), 1)
        con.execute("UPDATE contacts SET thanked_at='2026-12-02'")
        self.assertEqual(people.thank_due(con, dt.date(2026, 12, 2)), [])


class FreshnessTests(unittest.TestCase):
    def test_age_uses_posted_then_found(self):
        self.assertEqual(fresh.age({"posted": ago(3), "first_seen": ago(1)}, NOW), (3, True))
        self.assertEqual(fresh.age({"posted": None, "first_seen": ago(1)}, NOW), (1, False))
        self.assertEqual(fresh.age({"posted": "2026-11-30", "first_seen": None}, NOW)[0], 2)

    def test_score_band_and_apply_now(self):
        self.assertEqual(fresh.score(0), 100)
        self.assertEqual(fresh.score(30), 0)
        self.assertEqual(fresh.band(1)[0], "Fresh")
        self.assertEqual(fresh.band(5)[0], "Recent")
        self.assertEqual(fresh.band(10)[0], "Aging")
        self.assertEqual(fresh.band(20)[0], "Old")
        self.assertGreater(fresh.apply_now(80, 1), fresh.apply_now(90, 25))

    def test_within_and_choices(self):
        self.assertTrue(fresh.within({"posted": ago(6)}, 7, NOW))
        self.assertFalse(fresh.within({"posted": ago(8)}, 7, NOW))
        self.assertTrue(fresh.within({"posted": ago(80)}, 0, NOW))
        self.assertEqual(fresh.days_from("14"), 14)
        self.assertEqual(fresh.days_from("bogus"), fresh.DEFAULT_DAYS)
        self.assertIn("Posted 1 day ago", fresh.tag({"posted": ago(1)}, NOW))
        self.assertIn("Found under an hour ago", fresh.tag({"posted": None, "first_seen": ago(0)}, NOW))

    def test_hours_then_days(self):
        hrs = lambda h: (NOW - dt.timedelta(hours=h)).isoformat()
        self.assertIn("Posted 5h ago", fresh.tag({"posted": hrs(5)}, NOW))
        self.assertIn("Posted 23h ago", fresh.tag({"posted": hrs(23.5)}, NOW))
        self.assertIn("Posted 1 day ago", fresh.tag({"posted": hrs(30)}, NOW))
        self.assertIn("Posted 3 days ago", fresh.tag({"posted": hrs(75)}, NOW))
        # a date with no time of day: no guessing at hours
        self.assertIn("Posted today", fresh.tag({"posted": NOW.date().isoformat()}, NOW))
        self.assertIn("Posted 2 days ago", fresh.tag({"posted": (NOW.date() - dt.timedelta(days=2)).isoformat()}, NOW))


if __name__ == "__main__":
    unittest.main()
