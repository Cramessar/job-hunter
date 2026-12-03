"""Response rates, repost alerts, duplicate listings and the Monday weekly summary.

Response rates: of the jobs you applied to, how many companies answered and how many led to an interview,
split by resume, job board and job type, so you can see what works.
Repost alerts: a company you applied to put the same role up again (they may still be looking, or it may be a
ghost job). Duplicates: the same job seen on more than one site, or two listings that look like the same job.
Weekly summary: last week's applications and replies, and what's coming up this week. Shown on Mondays.
"""
import datetime as dt
import html
import re
import urllib.parse

APPLIED_SQL = ("status IN ('applied','interview','offer','rejected','declined','ghosted') OR applied_at IS NOT NULL")
MODE_LABEL = {"remote": "Remote", "hybrid": "Hybrid", "onsite": "On-site"}


def setup(con):
    """Every site where a job was seen, so a job listed on several boards shows them all."""
    con.execute("""CREATE TABLE IF NOT EXISTS job_sightings (
        job_id TEXT, source TEXT, url TEXT, first_seen TEXT, last_seen TEXT, PRIMARY KEY (job_id, source))""")


def note(con, job_id, source, url, now_iso):
    if not job_id or not source:
        return
    con.execute("INSERT INTO job_sightings (job_id, source, url, first_seen, last_seen) VALUES (?,?,?,?,?) "
                "ON CONFLICT(job_id, source) DO UPDATE SET last_seen=excluded.last_seen, url=COALESCE(excluded.url, url)",
                (job_id, source, url, now_iso, now_iso))


# --------------------------------------------------------------------------- response rates

def _replied(r):
    return bool(r["interview_at"]) or r["status"] in ("interview", "offer", "rejected")


def _interviewed(r):
    return bool(r["interview_at"]) or r["status"] in ("interview", "offer")


def rates(rows, key):
    """[(group, applied, replied, interviews)] for the rows grouped by key(row), biggest first."""
    groups = {}
    for r in rows:
        g = key(r) or "Unknown"
        a = groups.setdefault(g, [0, 0, 0])
        a[0] += 1
        a[1] += _replied(r)
        a[2] += _interviewed(r)
    return sorted(((g, *v) for g, v in groups.items()), key=lambda x: (-x[1], x[0]))


def _pct(n, d):
    return f"{round(100 * n / d)}%" if d else "–"


def rates_html(con, resume_label, role_for):
    rows = con.execute(f"SELECT * FROM jobs WHERE {APPLIED_SQL}").fetchall()
    if not rows:
        return ("<h2 id='rates'>Response rates</h2><p class='mute'>Once you've applied to a few jobs, this shows which "
                "resume, job board and job type get the most replies.</p>")
    esc = html.escape
    tables = []
    for title, key in (("By resume", lambda r: resume_label(r["resume"])),
                       ("By job board", lambda r: r["source"]),
                       ("By job type", lambda r: role_for(r["title"])),
                       ("By workplace setup", lambda r: MODE_LABEL.get(r["workplace"] or "", "Not stated"))):
        body = "".join(f"<tr><td>{esc(str(g))}</td><td>{a}</td><td>{rep} <span class='mute'>({_pct(rep, a)})</span></td>"
                       f"<td>{iv} <span class='mute'>({_pct(iv, a)})</span></td></tr>" for g, a, rep, iv in rates(rows, key))
        tables.append(f"<div><b>{title}</b><table class='gtab'><tr><th></th><th>Applied</th><th>Heard back</th>"
                      f"<th>Interview</th></tr>{body}</table></div>")
    return (f"<h2 id='rates'>Response rates</h2><p class='mute'>Out of {len(rows)} applications: how many companies "
            "answered (an interview or a rejection) and how many led to an interview. With only a few applications in a "
            "group, treat the percentages as a rough hint.</p><div class='rgrid'>" + "".join(tables) + "</div>")


# --------------------------------------------------------------------------- repost alerts

def _date(iso):
    try:
        return dt.date.fromisoformat((iso or "")[:10])
    except ValueError:
        return None


def reposted(con):
    """Jobs you applied to that the company has posted again since you applied."""
    out = []
    for r in con.execute("SELECT * FROM jobs WHERE status IN ('applied','interview','ghosted','rejected','declined') "
                         "AND COALESCE(repost_count,0) > 0").fetchall():
        p, a = _date(r["posted"]), _date(r["applied_at"])
        if p and a and p > a:
            out.append(r)
    return sorted(out, key=lambda r: r["posted"] or "", reverse=True)


def repost_html(rows, status_label):
    if not rows:
        return ""
    esc = html.escape
    items = "".join(
        f'<div class="card row"><div><div class="t"><a href="/job?id={urllib.parse.quote(r["id"])}">{esc(r["title"] or "")}</a></div>'
        f'<div class="mute">{esc(r["company"] or "")} · {esc(status_label(r["status"]))} · you applied {esc((r["applied_at"] or "")[:10])} · '
        f'posted again {esc((r["posted"] or "")[:10])}</div></div><div class="btns">'
        f'<a class="b" href="{esc(r["url"] or "")}" target="_blank" rel="noopener">See the new listing</a>'
        f'<a class="b" href="/job?id={urllib.parse.quote(r["id"])}#followup-draft">Draft a check-in</a></div></div>' for r in rows)
    return (f"<h2 id='reposts'>Reposted after you applied ({len(rows)})</h2><p class='mute'>These companies put the same role "
            "up again after you applied. They may still be looking, so a short check-in can help. Repeated reposts can "
            "also be a sign of a ghost job.</p>" + items)


# --------------------------------------------------------------------------- duplicates

# Words that only say where or how a job is worked. They're dropped anywhere in the title, including in brackets,
# so "Help Desk (Remote)" and "Help Desk - Remote" match. Everything else is kept: a tier, region, shift, level or
# item number ("Enterprise", "(Canada)", "Weekends", "2", "Item #00450") makes it a different job.
_NOISE = re.compile(r"\b(remote|hybrid|on-?site|in-?office|us|usa|u\.s\.|united states|full[- ]time|part[- ]time|"
                    r"contract|temp|nyc|new york|ny|anywhere|work from home|wfh)\b")
_REQ = re.compile(r"(?<![a-z0-9])(?:r|req|jr|job|item)?[-_ #:]*(\d{5,})(?![0-9])", re.I)


def norm_title(t):
    t = _NOISE.sub(" ", (t or "").lower())
    return re.sub(r"[^a-z0-9]", "", t)


def _req_ids(r):
    text = " ".join(str(r[k] or "") for k in ("title", "url", "apply_url") if k in r.keys())
    return {m.group(1).lstrip("0") for m in _REQ.finditer(text)}


def _distinct(a, b):
    """True when two same-titled jobs are clearly separate openings."""
    ra, rb = _req_ids(a), _req_ids(b)
    if ra and rb and not ra & rb:
        return True            # different requisition / item numbers
    if (a["source"] or "") == (b["source"] or "") and a["url"] and b["url"] and a["url"] != b["url"]:
        return True            # one site listing two openings, not one job on two sites
    return False


def dup_index(con, company_key):
    """{(company, title) key: [job rows]} for jobs you haven't skipped."""
    idx = {}
    for r in con.execute("SELECT id, company, title, source, url, apply_url FROM jobs "
                         "WHERE status NOT IN ('skipped')").fetchall():
        k = (company_key(r["company"]), norm_title(r["title"]))
        if k[1]:
            idx.setdefault(k, []).append(r)
    return idx


def dup_others(r, idx, company_key):
    """Job ids that look like the same job as r."""
    group = idx.get((company_key(r["company"]), norm_title(r["title"])), [])
    return [o["id"] for o in group if o["id"] != r["id"] and not _distinct(r, o)]


def sightings(con, job_id):
    return con.execute("SELECT * FROM job_sightings WHERE job_id=? ORDER BY first_seen", (job_id,)).fetchall()


def sighting_counts(con):
    return dict(con.execute("SELECT job_id, COUNT(*) FROM job_sightings GROUP BY job_id").fetchall())


def pill(r, idx, counts, company_key):
    """'Also on 2 other sites' or 'Possible duplicate' tag for a job card."""
    others = dup_others(r, idx, company_key)
    extra = max(0, counts.get(r["id"], 0) - 1)
    if others:
        return (f'<a class="pill dup" href="/job?id={urllib.parse.quote(r["id"])}#dupes" title="Another job here has the same '
                f'company and a very similar title. Open to compare.">Possible duplicate</a>')
    if extra:
        return (f'<a class="pill dup" href="/job?id={urllib.parse.quote(r["id"])}#dupes" title="The same job is listed on '
                f'more than one site. One card is shown.">Also on {extra} other site{"s" if extra != 1 else ""}</a>')
    return ""


def dup_card(con, r, company_key, status_label):
    esc = html.escape
    seen = sightings(con, r["id"])
    others = dup_others(r, dup_index(con, company_key), company_key)
    if len(seen) < 2 and not others:
        return ""
    parts = []
    if len(seen) >= 2:
        parts.append("<p style='margin:8px 0 2px'>Seen on:</p><ul style='margin:0'>" + "".join(
            f"<li>{esc(s['source'] or '')}"
            + (f" · <a href='{esc(s['url'])}' target='_blank' rel='noopener'>listing</a>" if s["url"] else "")
            + f" <span class='mute'>(last seen {esc((s['last_seen'] or '')[:10])})</span></li>" for s in seen) + "</ul>")
    if others:
        rows = [con.execute("SELECT id, title, company, status, source FROM jobs WHERE id=?", (i,)).fetchone() for i in others]
        parts.append("<p style='margin:8px 0 2px'>Looks like the same job:</p><ul style='margin:0'>" + "".join(
            f"<li><a href='/job?id={urllib.parse.quote(x['id'])}'>{esc(x['title'] or '')}</a> "
            f"<span class='mute'>· {esc(x['source'] or '')} · {esc(status_label(x['status']))}</span></li>" for x in rows if x)
            + "</ul><p class='mute' style='margin:6px 0 0'>If it's the same job, apply once and Skip the other copy.</p>")
    return f"<div class='card' id='dupes'><b>Same job, more than one listing</b>{''.join(parts)}</div>"


# --------------------------------------------------------------------------- weekly summary

def last_week(today=None):
    today = today or dt.date.today()
    start = today - dt.timedelta(days=today.weekday() + 7)
    return start, start + dt.timedelta(days=6)


def _in(iso, a, b):
    d = _date(iso)
    return d is not None and a <= d <= b


def summary(con, today=None):
    today = today or dt.date.today()
    a, b = last_week(today)
    rows = con.execute("SELECT * FROM jobs").fetchall()
    applied = [r for r in rows if _in(r["applied_at"], a, b)]
    interviews = [r for r in rows if _in(r["interview_at"], a, b)]
    rejected = [r for r in rows if r["status"] == "rejected" and _in(r["closed_at"], a, b)]
    offers = [r for r in rows if r["status"] == "offer" and _in(r["closed_at"], a, b)]
    found = sum(1 for r in rows if _in(r["first_seen"], a, b))
    upcoming = sorted((r for r in rows if r["status"] in ("interview", "offer") and _date(r["next_interview"])
                       and today <= _date(r["next_interview"]) <= today + dt.timedelta(days=7)),
                      key=lambda r: r["next_interview"])
    return {"start": a, "end": b, "applied": applied, "interviews": interviews, "rejected": rejected,
            "offers": offers, "found": found, "upcoming": upcoming}


def _fmt(d):
    return d.strftime("%a, %b %d").replace(" 0", " ")


def summary_html(s, follow_ups, thanks, goal, nice_date):
    esc = html.escape

    def lst(rows, extra=lambda r: ""):
        return "<ul style='margin:4px 0 0'>" + "".join(
            f"<li><a href='/job?id={urllib.parse.quote(r['id'])}'>{esc(r['title'] or '')}</a> "
            f"<span class='mute'>· {esc(r['company'] or '')}{extra(r)}</span></li>" for r in rows) + "</ul>" if rows else ""
    span = f"{_fmt(s['start'])} to {_fmt(s['end'])}"
    met = "met" if len(s["applied"]) >= goal else "short of"
    return f"""<h1>Weekly summary</h1><p class="mute">Last week, {span}. A new summary is ready every Monday.</p>
<div class="card"><b>Last week</b>
<div class="wgrid"><div><span class="big">{len(s['applied'])}</span>applied <span class="mute">({met} your goal of {goal})</span></div>
<div><span class="big">{len(s['interviews'])}</span>new interviews</div><div><span class="big">{len(s['rejected'])}</span>rejections</div>
<div><span class="big">{len(s['offers'])}</span>offers</div><div><span class="big">{s['found']}</span>new jobs found</div></div>
{('<p style="margin:10px 0 0">Applied:</p>' + lst(s['applied'])) if s['applied'] else ''}
{('<p style="margin:10px 0 0">Interviews:</p>' + lst(s['interviews'])) if s['interviews'] else ''}
{('<p style="margin:10px 0 0">Rejections:</p>' + lst(s['rejected'])) if s['rejected'] else ''}</div>
<div class="card"><b>Coming up this week</b>
{lst(s['upcoming'], lambda r: ' · ' + esc(r['interview_stage'] or 'interview') + ' on ' + esc(nice_date(r['next_interview']))) or '<p class="mute" style="margin:4px 0 0">No interviews in the next 7 days.</p>'}
<p style="margin:10px 0 0">Follow-ups due: <b>{follow_ups}</b> · Thank-you notes due: <b>{thanks}</b>
· <a href="/progress">Open Progress</a></p></div>"""


def monday_banner(today=None):
    """On Mondays, a dismissible line at the top of the Jobs page pointing to the summary."""
    today = today or dt.date.today()
    if today.weekday() != 0:
        return ""
    a, b = last_week(today)
    wk = a.isoformat()
    return (f'<p class="flash" id="wk-banner" data-week="{wk}">Your weekly summary for {_fmt(a)} to {_fmt(b)} is ready. '
            f'<a href="/summary">Open it</a> · <a href="#" id="wk-hide">Hide</a></p>'
            "<script>(function(){var b=document.getElementById('wk-banner');if(!b)return;var k='jh_wk_'+b.getAttribute('data-week');"
            "try{if(localStorage.getItem(k))b.remove();}catch(e){}var h=document.getElementById('wk-hide');"
            "if(h)h.addEventListener('click',function(e){e.preventDefault();try{localStorage.setItem(k,'1')}catch(x){}b.remove();});})();</script>")


CSS = """.pill.dup{display:inline-block;white-space:nowrap;text-decoration:none;color:var(--warn);border-color:var(--warn)}
.rgrid{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(280px,1fr))}
.wgrid{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));margin-top:8px}
.wgrid .big{display:block;font-size:26px;font-weight:700}
"""
