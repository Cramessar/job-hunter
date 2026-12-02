"""Ghost job risk: how likely a listing is a "ghost job", one that stays up without anyone really hiring for it.

No tool can prove a posting is fake, so this gives a 0 to 100 risk score with the reasons behind it.
Every signal is something Job Hunter can see for itself: how long the listing has been up, whether it keeps
getting reposted, what the text says, and where it was found. It never contacts the company or any other site.

The "Ghosted" job status is different: that one means a company never replied after you applied.
"""
import datetime as dt
import html
import re

# Risk bands, lowest first: (lowest score in the band, name, one-line meaning).
BANDS = [
    (0, "Low", "Looks like a real, current opening."),
    (25, "Some", "A sign or two worth a quick check. Usually still real."),
    (50, "High", "Several warning signs. Check the company's own careers page before spending time on it."),
    (75, "Very high", "Probably not a live opening, or a possible scam. Skip it unless you can confirm it."),
]

# Text that says this posting is collecting resumes for later rather than filling a seat now. Kept strict: company
# boilerplate like "we're always looking for great people" or "join our talent network" doesn't count.
_THIS = r"(?:this|the) (?:role|position|posting|requisition|req|opening|job)"
PIPELINE_RE = re.compile(
    r"(?i)\b(evergreen (?:role|position|requisition|req|posting|opening|job)|this is an evergreen|"
    r"pipeline (?:role|position|requisition|req|posting)|"
    + _THIS + r"\b.{0,60}\b(?:talent (?:pool|pipeline|community)|pipeline|future (?:openings|vacancies|needs))|"
    r"general application|not (?:currently|actively) hiring for|no (?:current|immediate) (?:openings?|vacanc)|"
    r"(?:may|might) not be (?:an )?(?:immediately|currently) (?:open|available)|as positions become available|"
    r"anticipated (?:openings?|vacanc|needs?))")

# Common scam patterns (fake recruiters using real company names).
SCAM_RE = re.compile(
    r"(?i)(\b(?:telegram|whatsapp|signal app|google hangouts?|wire app)\b.{0,60}\b(?:interview|chat|contact|reach)|"
    r"\b(?:interview|contact|reach|chat)\b.{0,60}\b(?:telegram|whatsapp|google hangouts?)\b|"
    r"\b(?:purchase|buy|pay for)\b.{0,40}\b(?:equipment|laptop|software|training|starter kit)\b|"
    r"\b(?:send|deposit|cash)\b.{0,30}\bchecks?\b|\bcheck\b.{0,30}\b(?:deposit|purchase equipment)\b|"
    r"\b(?:gift ?cards?|crypto(?:currency)? payment|bitcoin)\b|"
    r"\b[\w.+-]+@(?:gmail|yahoo|outlook|hotmail|aol|proton(?:mail)?)\.(?:com|me)\b|"
    r"\bno (?:experience|interview) (?:needed|required)\b.{0,80}\$\s?\d{2,3}(?:\.\d+)?\s*(?:/|per|an)\s*h)")

# Sites that run the company's own careers pages: a listing found there is the company's own posting.
OWN_SITE_SOURCES = {"greenhouse", "lever", "ashby", "workday", "usajobs", "nycjobs", "nystate", "stategov"}
OWN_SITE_HOSTS = re.compile(r"(?i)(greenhouse\.io|lever\.co|ashbyhq\.com|myworkdayjobs\.com|usajobs\.gov|"
                            r"cityjobs\.nyc\.gov|statejobs\.ny\.gov|careers\.|/careers|jobs\.)")
BOARD_HOSTS = re.compile(r"(?i)(linkedin\.com|indeed\.com|ziprecruiter\.com|glassdoor\.com|monster\.com|"
                         r"simplyhired\.com|talent\.com|jooble\.org)")


def _when(iso):
    if not iso:
        return None
    try:
        d = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        try:
            d = dt.datetime.fromisoformat(str(iso)[:10])
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


_NEGATION = re.compile(r"(?i)\b(never|not|won't|will not|don't|do not|doesn't|beware|fraud|scam|phishing|impersonat|"
                       r"official|legitimate|caution|be aware|recruitment fraud)")


def _warning_text(text, start):
    """True when a scam phrase sits in the company's own warning ("we will never ask you to buy equipment")."""
    return bool(_NEGATION.search(text[max(0, start - 160):start]))


def band(score):
    """(name, meaning) for a 0 to 100 risk score."""
    name, meaning = BANDS[0][1], BANDS[0][2]
    for low, n, m in BANDS:
        if score >= low:
            name, meaning = n, m
    return name, meaning


def rate(r, now=None):
    """Ghost job risk for one job row (a dict or sqlite Row).

    Returns {"score": 0-100, "band": "Low"|"Some"|"High"|"Very high", "reasons": [(points, text)], "good": [text]}.
    """
    get = (lambda k: r[k] if k in r.keys() else None) if hasattr(r, "keys") else r.get
    now = now or dt.datetime.now(dt.timezone.utc)
    reasons, good = [], []
    desc = get("description") or ""
    source = (get("source") or "").lower()
    url = " ".join(x for x in (get("url"), get("apply_url")) if x)
    status = get("status") or "new"

    # 1. How long it has been up. Measured from the posted date (or when Job Hunter first saw it) to the last
    #    time a search still found it.
    start = min([d for d in (_when(get("posted")), _when(get("first_seen"))) if d] or [now])
    last = _when(get("last_seen")) or _when(get("first_seen")) or now
    days_up = max(0, (last - start).days)
    if days_up >= 90:
        reasons.append((35, f"Still listed {days_up} days after it was posted. Real openings usually fill in 30 to 45 days."))
    elif days_up >= 60:
        reasons.append((25, f"Still listed {days_up} days after it was posted."))
    elif days_up >= 45:
        reasons.append((15, f"Listed for {days_up} days, longer than most openings stay up."))
    elif days_up >= 30:
        reasons.append((8, f"Listed for {days_up} days."))
    elif get("posted"):
        good.append("Posted recently.")

    # 2. Reposted: the same company and title came back with a newer posted date.
    reposts = int(get("repost_count") or 0)
    if reposts:
        reasons.append((min(30, 15 * reposts), f"Reposted {reposts} time{'s' if reposts != 1 else ''} with the same title. "
                        "Companies sometimes refresh a listing to keep it near the top without hiring."))

    # 3. The text says it's a pipeline or talent pool posting.
    m = PIPELINE_RE.search(desc)
    if m:
        reasons.append((30, f"The description says \"{m.group(0).strip()}\", which usually means they're collecting "
                        "resumes for later, not filling a seat now."))

    # 4. Scam patterns.
    m = next((x for x in SCAM_RE.finditer(desc) if not _warning_text(desc, x.start())), None)
    if m:
        bit = re.sub(r"\s+", " ", m.group(0)).strip()[:70]
        reasons.append((45, f"Possible scam: the text mentions \"{bit}\". Real employers don't interview only over chat apps, "
                        "ask you to buy equipment, send checks, or use personal email addresses."))

    # 5. Where it was found.
    if source in OWN_SITE_SOURCES or (source == "manual" and OWN_SITE_HOSTS.search(url) and not BOARD_HOSTS.search(url)):
        good.append("Found on the company's own careers site.")
    elif source == "manual" and BOARD_HOSTS.search(url):
        reasons.append((10, "Found on a job board, not the company's own careers site. Look for the same job on their "
                        "careers page: if it isn't there, be careful."))
    elif source and source != "manual":
        reasons.append((5, "Found on a remote-jobs board, not the company's own careers site."))

    # 6. Thin or vague description.
    words = len(re.findall(r"\w+", desc))
    if desc and words < 120:
        reasons.append((10, f"Very short description ({words} words), with few details about the actual work."))
    elif not desc:
        reasons.append((5, "No description saved, so the text couldn't be checked."))

    # 7. No pay listed. NY, CA, CO, WA and others require a range, so leaving it out is a mild warning sign.
    if not (get("salary_min") or get("salary_max")) and not re.search(r"\$\s?\d{2,3}(?:,\d{3}|k)", desc, re.I):
        reasons.append((5, "No pay range listed, though many states now require one."))
    else:
        good.append("Pay range listed.")

    # Things you've already learned override the guesswork: a company that interviews you is hiring.
    if status in ("interview", "offer"):
        return {"score": 0, "band": "Low", "reasons": [], "good": ["You're interviewing, so this one is real."]}
    score = max(0, min(100, sum(p for p, _ in reasons)))
    return {"score": score, "band": band(score)[0], "reasons": sorted(reasons, key=lambda x: -x[0]), "good": good}


def pill(g):
    """Small 'Ghost risk: Low' tag for job cards, with the reasons on hover."""
    tip = "; ".join(t for _, t in g["reasons"]) or "No warning signs found."
    cls = {"Low": "gr0", "Some": "gr1", "High": "gr2", "Very high": "gr3"}[g["band"]]
    return (f'<a class="pill ghost {cls}" href="/ghost" title="Ghost job risk {g["score"]}/100. {html.escape(tip)} '
            f'Click to see how this works.">Ghost risk: {g["band"]} ({g["score"]})</a>')


def card(g):
    """The job page box: score, band, and each reason with its points."""
    name, meaning = band(g["score"])
    items = "".join(f"<li><b>+{p}</b> {html.escape(t)}</li>" for p, t in g["reasons"])
    goods = "".join(f"<li>{html.escape(t)}</li>" for t in g["good"])
    return (f'<div class="card" id="ghost"><b>Ghost job risk: {g["score"]}/100 · {name}</b> '
            f'<span class="mute">{html.escape(meaning)}</span>{scale_bar(g["score"])}'
            + (f"<p style='margin:8px 0 2px'>Warning signs:</p><ul style='margin:0'>{items}</ul>" if items else
               "<p class='mute' style='margin:8px 0 2px'>No warning signs found.</p>")
            + (f"<p style='margin:8px 0 2px'>Good signs:</p><ul style='margin:0'>{goods}</ul>" if goods else "")
            + "<p class='mute' style='margin:8px 0 0'>This is an estimate, not proof. "
              "<a href='/ghost'>How the ghost job rating works</a></p></div>")


def scale_bar(score=None):
    """The 0 to 100 scale with its four bands, and a marker for this job's score."""
    segs = "".join(f'<div class="gseg gr{i}" style="left:{low}%;width:{(BANDS[i + 1][0] if i + 1 < len(BANDS) else 100) - low}%">'
                   f'<span>{n}</span></div>' for i, (low, n, _) in enumerate(BANDS))
    mark = (f'<div class="gmark" style="left:{max(0, min(100, score))}%" title="This job: {score}"></div>'
            if score is not None else "")
    return f'<div class="gscale" aria-hidden="true">{segs}{mark}</div>'


CSS = """.pill.ghost{text-decoration:none;font-weight:600}.pill.gr0{color:var(--acc);border-color:var(--acc)}
.pill.gr1{color:var(--warn);border-color:var(--warn)}.pill.gr2,.pill.gr3{color:var(--rej);border-color:var(--rej)}
.pill.gr3{background:color-mix(in srgb,var(--rej) 14%,var(--card))}
.gscale{position:relative;height:26px;margin:10px 0 4px;border-radius:6px;overflow:hidden}
.gseg{position:absolute;top:0;bottom:0;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:600}
.gseg.gr0{background:color-mix(in srgb,var(--acc) 30%,var(--card))}.gseg.gr1{background:color-mix(in srgb,var(--warn) 35%,var(--card))}
.gseg.gr2{background:color-mix(in srgb,var(--rej) 35%,var(--card))}.gseg.gr3{background:color-mix(in srgb,var(--rej) 60%,var(--card))}
.gmark{position:absolute;top:0;bottom:0;width:4px;margin-left:-2px;background:var(--ink);border-radius:2px}
table.gtab{border-collapse:collapse;width:100%;font-size:14px}table.gtab td,table.gtab th{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
"""


def how_body(counts=None):
    """The /ghost page: what a ghost job is, the scale, and every signal with its points."""
    counts = counts or {}
    dist = ""
    if counts:
        dist = ("<p>Your jobs right now: " + ", ".join(f"<b>{counts.get(n, 0)}</b> {n.lower()}" for _, n, _ in BANDS)
                + ". Jobs you've marked Interview or Offer always count as Low.</p>")
    bands = "".join(f"<tr><td><b>{low} to {(BANDS[i + 1][0] - 1) if i + 1 < len(BANDS) else 100}</b></td><td><b>{n}</b></td>"
                    f"<td>{html.escape(m)}</td></tr>" for i, (low, n, m) in enumerate(BANDS))
    sig = [
        ("How long it has been up", "+8 at 30 days, +15 at 45, +25 at 60, +35 at 90 or more",
         "Measured from the posted date (or the day Job Hunter first saw it) to the last search that still found it. "
         "Most real openings fill within 30 to 45 days."),
        ("Reposted", "+15 each time, up to +30",
         "The same company and job title shows up again with a newer posted date. Some companies refresh a listing "
         "to keep it near the top of job boards."),
        ("Pipeline wording", "+30",
         "Phrases like \"evergreen role\", \"general application\", \"no current openings\" or \"this position is for our "
         "talent pool\" mean they're collecting resumes, not filling a seat now. Friendly boilerplate such as \"we're "
         "always looking for great people\" or \"join our talent network\" doesn't count."),
        ("Scam patterns", "+45",
         "Interviews only over Telegram or WhatsApp, buying your own equipment, sending or depositing checks, gift "
         "cards or crypto, or a recruiter using a Gmail or Outlook address. A company's own warning (\"we will never "
         "ask you to buy equipment\") doesn't count."),
        ("Where it was found", "+5 remote-jobs board, +10 LinkedIn or Indeed link, 0 for the company's own site",
         "A job on the company's own careers page (Greenhouse, Lever, Ashby, Workday, government sites) is the "
         "strongest sign it's real. A board-only listing is worth checking against their careers page."),
        ("Thin description", "+10 under 120 words",
         "Real openings usually describe the team, the tools and the day-to-day work."),
        ("No pay listed", "+5",
         "New York, California, Colorado, Washington and other states require a pay range, so leaving it out is a "
         "mild warning sign."),
    ]
    rows = "".join(f"<tr><td><b>{html.escape(a)}</b></td><td>{html.escape(b)}</td><td>{html.escape(c)}</td></tr>"
                   for a, b, c in sig)
    return f"""<h1>How the ghost job rating works</h1>
<p>A <b>ghost job</b> is a listing that stays up without anyone really hiring for it. Companies leave them up to
collect resumes, to look like they're growing, or simply forget to take them down. Each job gets a <b>ghost risk
score from 0 to 100</b>: the higher it is, the more likely the listing isn't a live opening.</p>
<p class="mute">This is different from the <b>Ghosted</b> tab, which holds jobs where the company never replied after you applied.</p>
{dist}
<div class="card"><b>The scale</b>{scale_bar()}<table class="gtab">{bands}</table></div>
<div class="card"><b>What adds to the score</b><p class="mute">Each warning sign adds points; the total is capped at 100.
Hover over a job's ghost risk tag to see its reasons, or open the job for the full list.</p>
<div class="scroll"><table class="gtab"><tr><th>Sign</th><th>Points</th><th>Why it matters</th></tr>{rows}</table></div></div>
<div class="card"><b>Good to know</b><ul>
<li><b>It learns over time.</b> Each search notes which jobs are still listed and whether they were reposted, so
the age and repost signs get sharper the longer you use Job Hunter. Jobs found before this feature start with
only their posted date.</li>
<li><b>Interviews settle it.</b> Once you mark a job Interview or Offer, its risk drops to 0.</li>
<li><b>It's an estimate, not proof.</b> Plenty of real jobs have one or two signs. Use it to decide where to
spend time first, and check the company's own careers page when the risk is High.</li>
<li><b>Quick checks you can do:</b> search the company's careers page for the same title; look at the recruiter on
LinkedIn; search the company name with "layoffs" or "hiring freeze"; never pay for anything to get a job.</li>
<li>It never contacts the company or any website; it only uses what Job Hunter already saved.</li></ul></div>"""
