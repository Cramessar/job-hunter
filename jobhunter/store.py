"""The local job database (my-data/jobs.db) and the logic that turns fetched listings into saved matches."""
import datetime as dt
import json
import os
import re
import sqlite3

from . import company
from . import config
from . import people
from . import stats
from .matching import gap_analysis, pick_resume, resume_low, score_job
from .resume import extract_text

STATUSES = ["new", "saved", "applied", "interview", "offer", "rejected", "declined", "ghosted", "skipped"]
# Tab names that differ from the status word. "declined" = you turned the job down (withdrew or said no to an offer).
STATUS_LABELS = {"declined": "Turned down"}


def status_label(s):
    return STATUS_LABELS.get(s, (s or "").title())
# Columns added after the first release; db() adds them to older databases.
LATER_COLUMNS = {"applied_at": "TEXT", "interview_at": "TEXT", "followed_up_at": "TEXT", "closed_at": "TEXT",
                 "interview_stage": "TEXT", "next_interview": "TEXT", "interview_notes": "TEXT",
                 # ghost job rating: the last search that still found the job, and how often it was reposted
                 "last_seen": "TEXT", "repost_count": "INTEGER",
                 # add to calendar
                 "next_interview_time": "TEXT", "interview_minutes": "INTEGER"}
# Rounds of interviews, in order. A job marked "interview" starts at Interview 1.
INTERVIEW_STAGES = ["Phone screen", "Interview 1", "Interview 2", "Interview 3", "Final round"]


# Extra suggestions for the round box; you can also type any round name.
STAGE_SUGGESTIONS = INTERVIEW_STAGES + ["Interview 4", "Panel", "Take-home task"]


def _stage_number(stage):
    m = re.fullmatch(r"(?i)\s*(?:interview|round)\s*(\d+)\s*", stage or "")
    return int(m.group(1)) if m else None


def next_stage(stage):
    """One round on: Phone screen -> Interview 1 -> Interview 2 ... (keeps counting past 3)."""
    n = _stage_number(stage)
    if n is not None:
        return f"Interview {n + 1}"
    if not stage or stage == "Phone screen":
        return "Interview 1"
    return "Final round"


def prev_stage(stage):
    """One round back: Interview 2 -> Interview 1 -> Phone screen."""
    n = _stage_number(stage)
    if n is not None:
        return f"Interview {n - 1}" if n > 1 else "Phone screen"
    if stage == "Final round":
        return "Interview 3"
    return "Phone screen"


def clean_stage(text):
    """Any round name you type (e.g. Interview 4, Panel), tidied and kept short."""
    return re.sub(r"\s+", " ", text or "").strip()[:40]

COLUMNS = """id TEXT PRIMARY KEY, source TEXT, title TEXT, company TEXT, location TEXT, workplace TEXT,
    url TEXT, apply_url TEXT, description TEXT, posted TEXT, salary_min REAL, salary_max REAL,
    score INTEGER, fit INTEGER, fit_label TEXT, matched TEXT, missing TEXT, flags TEXT, reasons TEXT,
    resume INTEGER DEFAULT 0, cover_letter TEXT, status TEXT DEFAULT 'new', first_seen TEXT, updated TEXT,
    notes TEXT"""


def db():
    con = sqlite3.connect(config.path("jobs.db"), timeout=30)
    con.row_factory = sqlite3.Row
    con.execute(f"CREATE TABLE IF NOT EXISTS jobs ({COLUMNS})")
    have = {r[1] for r in con.execute("PRAGMA table_info(jobs)")}
    for col, typ in LATER_COLUMNS.items():
        if col not in have:
            con.execute(f"ALTER TABLE jobs ADD COLUMN {col} {typ}")
    # What you've learned about a company, kept across interview rounds and across jobs at that company.
    con.execute("""CREATE TABLE IF NOT EXISTS company_notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, company_key TEXT, company TEXT, created TEXT,
        stage TEXT, job_id TEXT, note TEXT)""")
    people.setup(con)    # contacts and referrals, per company
    stats.setup(con)     # every site each job was seen on
    company.setup(con)   # saved company info lookups
    return con


def company_key(name):
    """'Wealth.com', 'wealth com' and 'Wealth.com, Inc.' all count as the same company."""
    k = re.sub(r"[^a-z0-9]", "", (name or "").lower())
    return re.sub(r"(inc|llc|ltd|corp|corporation|co)$", "", k) or k


def company_notes(con, company):
    """Notes about this company, newest first."""
    return con.execute("SELECT * FROM company_notes WHERE company_key=? ORDER BY created DESC, id DESC",
                       (company_key(company),)).fetchall()


def count_company_notes(con, company):
    return con.execute("SELECT COUNT(*) FROM company_notes WHERE company_key=?",
                       (company_key(company),)).fetchone()[0]


def add_company_note(con, job_id, note, stage=None, now=None):
    """Save a note about the company behind this job. Returns False if the job or the note is missing."""
    r = con.execute("SELECT company FROM jobs WHERE id=?", (job_id,)).fetchone()
    note = (note or "").strip()
    if not r or not note:
        return False
    now = now or dt.datetime.now(dt.timezone.utc).isoformat()
    con.execute("INSERT INTO company_notes(company_key, company, created, stage, job_id, note) VALUES (?,?,?,?,?,?)",
                (company_key(r["company"]), r["company"], now, clean_stage(stage) or None, job_id, note[:20000]))
    con.commit()
    return True


def delete_company_note(con, job_id, note_id):
    """Delete a note, but only one about this job's company."""
    r = con.execute("SELECT company FROM jobs WHERE id=?", (job_id,)).fetchone()
    if r:
        con.execute("DELETE FROM company_notes WHERE id=? AND company_key=?", (note_id, company_key(r["company"])))
        con.commit()


def set_status(con, job_id, status, now=None):
    """Change a job's status and remember when it was applied to, interviewed or closed."""
    now = now or dt.datetime.now(dt.timezone.utc).isoformat()
    con.execute("UPDATE jobs SET status=?, updated=? WHERE id=?", (status, now, job_id))
    if status == "applied":   # also used to undo a rejection
        con.execute("UPDATE jobs SET applied_at=COALESCE(applied_at, ?), closed_at=NULL WHERE id=?", (now, job_id))
    elif status == "interview":
        con.execute("UPDATE jobs SET applied_at=COALESCE(applied_at, ?), interview_at=COALESCE(interview_at, ?), "
                    "interview_stage=COALESCE(interview_stage, ?), closed_at=NULL WHERE id=?",
                    (now, now, INTERVIEW_STAGES[1], job_id))
    elif status == "offer":
        con.execute("UPDATE jobs SET applied_at=COALESCE(applied_at, ?), closed_at=? WHERE id=?", (now, now, job_id))
    elif status in ("rejected", "declined", "ghosted"):
        con.execute("UPDATE jobs SET closed_at=? WHERE id=?", (now, job_id))
    elif status in ("new", "saved"):
        con.execute("UPDATE jobs SET applied_at=NULL, interview_at=NULL, followed_up_at=NULL, closed_at=NULL, "
                    "interview_stage=NULL, next_interview=NULL WHERE id=?", (job_id,))
    con.commit()


def set_interview(con, job_id, stage, next_date=None, notes=None, now=None, time=None, minutes=None):
    """Save the interview round and, when given, the next interview date (YYYY-MM-DD or ""), time (HH:MM or ""),
    length in minutes, and notes. Leave next_date and notes as None to change only the round."""
    now = now or dt.datetime.now(dt.timezone.utc).isoformat()
    con.execute("UPDATE jobs SET interview_stage=?, updated=? WHERE id=?", (stage or None, now, job_id))
    if next_date is not None or notes is not None:
        con.execute("UPDATE jobs SET next_interview=?, interview_notes=?, next_interview_time=?, interview_minutes=? "
                    "WHERE id=?", (next_date or None, notes or None, people.clean_time(time or "") or None,
                                   minutes or None, job_id))
    con.commit()


def resume_texts(profile):
    """[(label, text)] for every resume in the profile."""
    out = []
    for r in profile.get("resumes") or []:
        p = config.path(r["file"])
        try:
            out.append((r.get("label") or os.path.basename(p), extract_text(p)))
        except Exception:
            out.append((r.get("label") or os.path.basename(p), ""))
    return out


def dedupe_key(company, title):
    n = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())
    return n(company) + "|" + n(title)


def analyze(j, profile, resumes, rlow):
    """Scores for one job, or None if it doesn't fit."""
    res = score_job(j, profile, rlow)
    if not res:
        return None
    score, reasons = res
    ridx = pick_resume(j.get("title"), j.get("description"), profile, resumes)
    r_low = resume_low(profile, [resumes[ridx][1]]) if resumes else rlow
    g = gap_analysis(j.get("description"), r_low, profile.get("skills") or [],
                     int(profile.get("years_experience") or 0))
    return score, reasons, ridx, g


def save_matches(jobs, profile):
    resumes = resume_texts(profile)
    rlow = resume_low(profile, [t for _, t in resumes])
    s = profile["search"]
    threshold = int(s.get("min_match") or 40)
    max_age = int(s.get("max_age_days") or 30)
    con = db()
    known = {dedupe_key(r["company"], r["title"]): r
             for r in con.execute("SELECT id, company, title, posted FROM jobs")}
    seen = set(known)
    now = dt.datetime.now(dt.timezone.utc)
    added = 0
    added_ids = {}
    for j in jobs:
        k = dedupe_key(j["company"], j["title"])
        if k in known and j.get("source") != "manual":
            note_sighting(con, known[k], j, now)
            stats.note(con, known[k]["id"], j.get("source"), j.get("url"), now.isoformat())
        if j.get("posted"):
            try:
                if (now - dt.datetime.fromisoformat(j["posted"])).days > max_age:
                    continue
            except (ValueError, TypeError):
                pass
        if k in seen:
            if k in added_ids and j.get("source"):     # the same job on a second board in this search
                stats.note(con, added_ids[k], j.get("source"), j.get("url"), now.isoformat())
            continue
        a = analyze(j, profile, resumes, rlow)
        if not a or a[0] < threshold:
            continue
        seen.add(k)
        score, reasons, ridx, g = a
        con.execute("""INSERT OR IGNORE INTO jobs (id, source, title, company, location, workplace, url, apply_url,
            description, posted, salary_min, salary_max, score, fit, fit_label, matched, missing, flags, reasons,
            resume, status, first_seen, updated, last_seen)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'new',?,?,?)""",
                    (j["id"], j["source"], j["title"], j["company"], j["location"], j["workplace"], j["url"],
                     j["apply_url"], j["description"], j["posted"], j["salary_min"], j["salary_max"], score,
                     g["fit"], g["label"], json.dumps(g["matched"]), json.dumps(g["missing"]),
                     json.dumps(g["flags"]), "; ".join(reasons), ridx, now.isoformat(), now.isoformat(),
                     now.isoformat()))
        stats.note(con, j["id"], j.get("source"), j.get("url"), now.isoformat())
        added_ids[k] = j["id"]
        added += 1
    con.commit()
    return added


def _when(iso):
    try:
        d = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def note_sighting(con, known, j, now):
    """A search found a job we already have: remember it's still listed, and count a repost when the same company
    and title come back with a posted date more than a week newer. Both feed the ghost job rating."""
    con.execute("UPDATE jobs SET last_seen=? WHERE id=?", (now.isoformat(), known["id"]))
    new_p, old_p = _when(j.get("posted")), _when(known["posted"])
    if new_p and old_p and (new_p - old_p).days > 7:
        con.execute("UPDATE jobs SET posted=?, repost_count=COALESCE(repost_count,0)+1 WHERE id=?",
                    (j["posted"], known["id"]))
    elif new_p and not old_p:
        con.execute("UPDATE jobs SET posted=? WHERE id=?", (j["posted"], known["id"]))


def rescore(profile):
    """Re-check unreviewed jobs after you change your profile; drop the ones that no longer fit."""
    resumes = resume_texts(profile)
    rlow = resume_low(profile, [t for _, t in resumes])
    threshold = int(profile["search"].get("min_match") or 40)
    con = db()
    dropped = 0
    for r in con.execute("SELECT * FROM jobs WHERE status='new'").fetchall():
        a = analyze(dict(r), profile, resumes, rlow)
        if not a or a[0] < threshold:
            con.execute("DELETE FROM jobs WHERE id=?", (r["id"],))
            dropped += 1
            continue
        score, reasons, ridx, g = a
        con.execute("UPDATE jobs SET score=?, reasons=?, resume=?, fit=?, fit_label=?, matched=?, missing=?, "
                    "flags=? WHERE id=?", (score, "; ".join(reasons), ridx, g["fit"], g["label"],
                                           json.dumps(g["matched"]), json.dumps(g["missing"]),
                                           json.dumps(g["flags"]), r["id"]))
    con.commit()
    return dropped


def add_manual(profile, url, title, company, location="", description="", salary=(None, None), hint=None,
               apply_url=""):
    """A job you found yourself. It's always kept, whatever its score."""
    from .linkinfo import clean_url
    from .sources import job
    url = clean_url(url)
    j = job("manual", re.sub(r"[^a-z0-9]+", "-", (company + "-" + title).lower())[:80], title, company,
            location or "", url, apply_url or url, description, None, salary, hint)
    resumes = resume_texts(profile)
    rlow = resume_low(profile, [t for _, t in resumes])
    ridx = pick_resume(title, description, profile, resumes)
    g = gap_analysis(description, rlow, profile.get("skills") or [], int(profile.get("years_experience") or 0))
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    con = db()
    con.execute("""INSERT OR REPLACE INTO jobs (id, source, title, company, location, workplace, url, apply_url,
        description, salary_min, salary_max, score, fit, fit_label, matched, missing, flags, reasons, resume, status,
        first_seen, updated) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'new',?,?)""",
                (j["id"], "manual", title, company, location, j["workplace"], url, j["apply_url"], description,
                 j["salary_min"], j["salary_max"], 100, g["fit"],
                 g["label"], json.dumps(g["matched"]), json.dumps(g["missing"]), json.dumps(g["flags"]),
                 "added by you", ridx, now, now))
    con.commit()
    return j["id"]


def salary_str(r):
    a, b = r["salary_min"], r["salary_max"]
    if a and b and a != b:
        return f"${int(a):,} - ${int(b):,}"
    if a or b:
        return f"${int(a or b):,}"
    return ""
