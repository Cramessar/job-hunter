"""Interviews on your calendar, and the people you deal with at each company.

Add to calendar: a .ics file (opens in Outlook, Apple Calendar, or imports into Google Calendar) and a direct
Google Calendar link. Times are your local time.

Contacts: recruiters, hiring managers, interviewers and referrals, kept per company (like company notes), so
they show on every job at that company. After an interview date passes, the Progress page reminds you to send
a thank-you note to the people you met.
"""
import datetime as dt
import html
import re
import urllib.parse

ROLES = ["Recruiter", "Hiring manager", "Interviewer", "Referral", "Employee I know", "Other"]


# --------------------------------------------------------------------------- calendar
def _ics_text(s):
    return (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _fold(line):
    """iCalendar lines are at most 75 bytes; longer ones continue on the next line after a space."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > 73:
            out.append(cur)
            cur = " " + ch
        else:
            cur += ch
    out.append(cur)
    return "\r\n".join(out)


def clean_time(t):
    return t if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t or "") else ""


def event(r):
    """Title, details, start and end for a job's next interview, or None if no date is set."""
    day = (r["next_interview"] or "")[:10]
    try:
        d = dt.date.fromisoformat(day)
    except ValueError:
        return None
    keys = r.keys() if hasattr(r, "keys") else r
    t = clean_time(r["next_interview_time"] if "next_interview_time" in keys else "")
    mins = 60
    if "interview_minutes" in keys and r["interview_minutes"]:
        try:
            mins = max(15, min(480, int(r["interview_minutes"])))
        except (TypeError, ValueError):
            pass
    stage = r["interview_stage"] or "Interview"
    title = f"{stage}: {r['company'] or ''} – {r['title'] or ''}".strip()
    details = "\n".join(x for x in (
        f"{r['title'] or ''} at {r['company'] or ''}",
        f"Round: {stage}",
        f"Job listing: {r['url']}" if r["url"] else "",
        "",
        (r["interview_notes"] or "").strip(),
        "",
        "Added by Job Hunter") if x is not None)
    if t:
        start = dt.datetime.combine(d, dt.time.fromisoformat(t))
        return {"title": title, "details": details, "start": start, "end": start + dt.timedelta(minutes=mins), "all_day": False}
    return {"title": title, "details": details, "start": d, "end": d + dt.timedelta(days=1), "all_day": True}


def ics(r, now=None):
    """The .ics file text for a job's next interview (with a reminder 1 hour before, or the evening before)."""
    ev = event(r)
    if not ev:
        return None
    now = now or dt.datetime.now(dt.timezone.utc)
    fmt = (lambda x: x.strftime("%Y%m%d")) if ev["all_day"] else (lambda x: x.strftime("%Y%m%dT%H%M%S"))
    kind = ";VALUE=DATE" if ev["all_day"] else ""
    uid = re.sub(r"[^A-Za-z0-9]", "", str(r["id"]))[:40] + "-" + fmt(ev["start"]) + "@jobhunter.local"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Job Hunter//Interview//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{now.strftime('%Y%m%dT%H%M%SZ')}",
             f"DTSTART{kind}:{fmt(ev['start'])}", f"DTEND{kind}:{fmt(ev['end'])}",
             f"SUMMARY:{_ics_text(ev['title'])}", f"DESCRIPTION:{_ics_text(ev['details'])}"]
    if r["url"]:
        lines.append(f"URL:{r['url']}")
    lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_ics_text(ev['title'])}",
              "TRIGGER:-PT1H" if not ev["all_day"] else "TRIGGER:-PT6H", "END:VALARM", "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"


def ics_filename(r):
    base = re.sub(r"[^A-Za-z0-9]+", "-", f"interview {r['company'] or ''} {(r['next_interview'] or '')[:10]}").strip("-")
    return (base or "interview")[:80] + ".ics"


def google_link(r):
    ev = event(r)
    if not ev:
        return ""
    fmt = (lambda x: x.strftime("%Y%m%d")) if ev["all_day"] else (lambda x: x.strftime("%Y%m%dT%H%M%S"))
    q = {"action": "TEMPLATE", "text": ev["title"], "dates": f"{fmt(ev['start'])}/{fmt(ev['end'])}", "details": ev["details"]}
    return "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode(q)


def calendar_buttons(r):
    """'Add to calendar' (.ics download) + 'Google Calendar' link, when the job has a next interview date."""
    if not (r["next_interview"] or "").strip() or not event(r):
        return ""
    jid = urllib.parse.quote(r["id"])
    return (f'<a class="b" href="/ics?id={jid}" title="Downloads a calendar file. Opens in Outlook or Apple Calendar.">'
            f'📅 Add to calendar</a><a class="b" href="{html.escape(google_link(r))}" target="_blank" rel="noopener">'
            f'Google Calendar</a>')


# --------------------------------------------------------------------------- contacts
def setup(con):
    con.execute("""CREATE TABLE IF NOT EXISTS contacts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, company_key TEXT, company TEXT, job_id TEXT, name TEXT, role TEXT,
        link TEXT, email TEXT, note TEXT, created TEXT, last_contact TEXT, thanked_at TEXT)""")


def for_company(con, key):
    return con.execute("SELECT * FROM contacts WHERE company_key=? ORDER BY "
                       "CASE role WHEN 'Referral' THEN 0 WHEN 'Recruiter' THEN 1 WHEN 'Hiring manager' THEN 2 "
                       "WHEN 'Interviewer' THEN 3 ELSE 4 END, name", (key,)).fetchall()


def count(con, key):
    return con.execute("SELECT COUNT(*) FROM contacts WHERE company_key=?", (key,)).fetchone()[0]


def clean_link(link):
    link = (link or "").strip()[:300]
    if link and not re.match(r"(?i)^https?://", link):
        link = "https://" + link
    return link if re.match(r"(?i)^https?://[^\s\"'<>]+$", link) else ""


def clean_email(e):
    e = (e or "").strip()[:200]
    return e if re.fullmatch(r"[^@\s\"'<>]+@[^@\s\"'<>]+\.[^@\s\"'<>]+", e) else ""


def add(con, key, company, job_id, form, now):
    name = (form.get("name") or "").strip()[:120]
    if not name:
        return "Type the person's name first."
    role = form.get("role") if form.get("role") in ROLES else "Other"
    con.execute("INSERT INTO contacts(company_key, company, job_id, name, role, link, email, note, created) "
                "VALUES (?,?,?,?,?,?,?,?,?)", (key, company, job_id, name, role, clean_link(form.get("link")),
                                                clean_email(form.get("email")), (form.get("note") or "").strip()[:4000], now))
    con.commit()
    return f"Saved {name}."


def thank_due(con, today=None):
    """Interviews from the last 3 days with no thank-you recorded since: [(job row, [contacts to thank])]."""
    today = today or dt.date.today()
    out = []
    rows = con.execute("SELECT * FROM jobs WHERE status IN ('interview','offer') AND next_interview IS NOT NULL").fetchall()
    for r in rows:
        try:
            d = dt.date.fromisoformat((r["next_interview"] or "")[:10])
        except ValueError:
            continue
        if not (0 <= (today - d).days <= 3):
            continue
        people = [c for c in con.execute("SELECT * FROM contacts WHERE company_key=? AND role IN "
                                         "('Interviewer','Hiring manager','Recruiter')",
                                         (_key(r["company"]),)).fetchall()
                  if not c["thanked_at"] or c["thanked_at"][:10] < d.isoformat()]
        if people or not con.execute("SELECT 1 FROM contacts WHERE company_key=? AND thanked_at >= ?",
                                     (_key(r["company"]), d.isoformat())).fetchone():
            out.append((r, people))
    return out


def _key(name):
    k = re.sub(r"[^a-z0-9]", "", (name or "").lower())
    return re.sub(r"(inc|llc|ltd|corp|corporation|co)$", "", k) or k


def _contact_row(c, jid, back):
    esc = html.escape
    bits = [esc(c["role"] or "")]
    if c["link"]:
        bits.append(f'<a href="{esc(c["link"])}" target="_blank" rel="noopener">profile</a>')
    if c["email"]:
        bits.append(f'<a href="mailto:{esc(c["email"])}">{esc(c["email"])}</a>')
    if c["last_contact"]:
        bits.append(f"last in touch {esc(c['last_contact'][:10])}")
    if c["thanked_at"]:
        bits.append(f"thanked {esc(c['thanked_at'][:10])}")
    hidden = (f'<input type="hidden" name="id" value="{esc(jid)}"><input type="hidden" name="cid" value="{c["id"]}">'
              f'<input type="hidden" name="back" value="{esc(back)}#contacts">')
    return (f'<div class="card" style="margin:8px 0"><div class="row"><div><b>{esc(c["name"] or "")}</b> '
            f'<span class="mute">· {" · ".join(bits)}</span>'
            + (f'<div style="white-space:pre-wrap;margin-top:4px">{esc(c["note"])}</div>' if c["note"] else "")
            + f'</div><div class="btns" style="margin:0">'
            f'<form method="post" action="/contact/touch">{hidden}<input type="hidden" name="what" value="contact"><button>I reached out today</button></form>'
            f'<form method="post" action="/contact/touch">{hidden}<input type="hidden" name="what" value="thanks"><button>Sent thank-you</button></form>'
            f'<form method="post" action="/contact/delete" onsubmit="return confirm(\'Delete this contact?\')">{hidden}<button>Delete</button></form>'
            f'</div></div></div>')


def card(con, r, back):
    esc = html.escape
    rows = for_company(con, _key(r["company"]))
    items = "".join(_contact_row(c, r["id"], back) for c in rows)
    opts = "".join(f"<option>{x}</option>" for x in ROLES)
    return f"""<div class="card" id="contacts"><b>People at {esc(r['company'] or 'this company')}</b>
<span class="mute">(recruiters, hiring managers, interviewers and referrals; shared by every job at this company)</span>
{items or '<p class="mute">No contacts yet. A referral or a note to the recruiter can make a real difference.</p>'}
<details{' open' if not rows else ''}><summary class="mute">Add a person</summary>
<form method="post" action="/contact/add" style="display:grid;gap:8px;margin-top:8px;grid-template-columns:repeat(auto-fit,minmax(200px,1fr))">
<input type="hidden" name="id" value="{esc(r['id'])}"><input type="hidden" name="back" value="{esc(back)}#contacts">
<input class="in" type="text" name="name" placeholder="Name" required maxlength="120">
<select name="role" style="padding:8px;font:inherit;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink)">{opts}</select>
<input class="in" type="text" name="link" placeholder="LinkedIn or profile link (optional)" maxlength="300">
<input class="in" type="text" name="email" placeholder="Email (optional)" maxlength="200">
<textarea class="ans" name="note" placeholder="How you know them, what you talked about, what they suggested" style="grid-column:1/-1"></textarea>
<div><button class="p">Save person</button></div></form></details></div>"""


def link(con, r):
    n = count(con, _key(r["company"]))
    return (f'<a class="b" href="/job?id={urllib.parse.quote(r["id"])}#contacts">'
            f'Contacts{f" ({n})" if n else ""}</a>')


def thanks_html(due):
    """The Progress page box: 'Send a thank-you note' for interviews in the last 3 days."""
    esc = html.escape
    if not due:
        return ""
    cards = []
    for r, people in due:
        who = ", ".join(f"{p['name']} ({p['role']})" for p in people) if people else "the people you met (add them under Contacts)"
        cards.append(f'<div class="card row"><div><div class="t"><a href="/job?id={urllib.parse.quote(r["id"])}#contacts">'
                     f'{esc(r["title"] or "")}</a></div><div class="mute">{esc(r["company"] or "")} · '
                     f'{esc(r["interview_stage"] or "interview")} on {esc((r["next_interview"] or "")[:10])} · thank {esc(who)}</div></div>'
                     f'<div class="btns"><a class="b" href="/job?id={urllib.parse.quote(r["id"])}#thanks-draft">Draft the note</a>'
                     f'<a class="b" href="/job?id={urllib.parse.quote(r["id"])}#contacts">Open contacts</a></div></div>')
    return (f"<h2>Thank-you notes ({len(due)})</h2><p class='mute'>Interviews from the last 3 days. A short thank-you "
            f"within a day helps you stand out. Click <b>Sent thank-you</b> next to each person once you've sent it.</p>"
            + "".join(cards))
