"""The "How scoring works" page: Match, Fit and which resume is used, in plain words.

Keep this in step with matching.py. The numbers below are the ones the code uses.
"""
import html

from . import config
from . import skills as sk

esc = html.escape


def page_body(p):
    s = p.get("search") or {}
    titles = p.get("target_titles") or []
    n_skills = len(p.get("skills") or [])
    floor = int(float(s.get("min_salary") or 0))
    yrs = int(p.get("years_experience") or 0)
    min_match = int(s.get("min_match") or 40)
    resumes = p.get("resumes") or []
    you_titles = (", ".join(esc(t) for t in titles[:6]) + ("…" if len(titles) > 6 else "")) or "none yet"
    cap = config.pay_cap(p)
    pay = (f"${floor:,}" if floor else "not set (any pay)") + (f"; your maximum: ${cap:,}" if cap else "; no maximum")
    return f"""<h2>How scoring works</h2><p class="mute">Every job gets two scores from 0 to 100. They answer different questions, so they
often differ: a job can be exactly the role you want (high Match) and still list tools you don't have (lower Fit).</p>

<div class="card"><h2 style="margin-top:0">Match: is this the kind of job you want?</h2>
<p>Match adds up points for the job title, your skills, pay, location and level. Only jobs with a Match of at least
<b>{min_match}</b> are kept (change this in <a href="/settings">My profile</a>).</p>
<table class="pts"><tr><th>What</th><th>Points</th><th>How</th></tr>
<tr><td>Job title</td><td>up to 50</td><td>50 when one of your job titles appears in the job's title. Otherwise points
for the words they share (at least one must be a real word like "support" or "nurse", not just "manager" or
"senior"), plus 6 when the role word matches (specialist, analyst, nurse…). Under 15 and the job is dropped.
<br><span class="mute">Your titles: {you_titles}</span></td></tr>
<tr><td>Your skills</td><td>up to 30</td><td>3 points for each skill in your list that the listing mentions.
<br><span class="mute">You have {n_skills} skills. <a href="/skills/pick">Choose your skills</a></span></td></tr>
<tr><td>Location</td><td>+5</td><td>Hybrid or on-site jobs in your area. Remote jobs must be open to people in your
country; anything else is dropped.</td></tr>
<tr><td>Pay</td><td>+10 or +5</td><td>+10 when the lowest listed pay meets your minimum, +5 when only the top of the
range does (or pay is listed and you have no minimum). Jobs whose top pay is under your minimum, or whose lowest pay is
over your maximum, are dropped.
<br><span class="mute">Your minimum: {pay}</span></td></tr>
<tr><td>Level</td><td>+5 to −15</td><td>Senior titles: +5 if you have 7+ years, −15 if under 4. Junior titles: −5 if you
have 8+ years. −10 when the listing asks for more than 2 years beyond yours.
<br><span class="mute">Your years of experience: {yrs or "not set"}</span></td></tr>
<tr><td>Easy to apply</td><td>+5</td><td>Greenhouse, Lever and Ashby jobs, where pre-fill works best.</td></tr></table>
<p class="mute">The total is capped at 100. Jobs you add yourself are always kept. The grey line under each job lists
the reasons it scored what it did.</p></div>

<div class="card"><h2 style="margin-top:0">Fit: how much of the listing does your resume cover?</h2>
<p>Job Hunter finds the skills the listing asks for (from its built-in list of about {len(sk.ALL_TERMS)} skills
across many fields, plus any of your own), then checks which ones are on your resume or in your skills list.
Common other wordings count too ("Office 365" for "Microsoft 365", "troubleshoot" for "troubleshooting").</p>
<p><b>Fit = the share of the listing's skills you have</b>, minus 10 for each warning: the listing asks for more years
than you have, or says a degree is required. A listing that names no skills gets 50.</p>
<table class="pts"><tr><th>Fit</th><th>Label</th></tr><tr><td>75 and up</td><td>Strong</td></tr>
<tr><td>55 to 74</td><td>Good</td></tr><tr><td>35 to 54</td><td>Fair</td></tr><tr><td>under 35</td><td>Stretch</td></tr></table>
<p class="mute">The skills it couldn't find are shown as <b>Missing</b> on each job, and the <a href="/skills">Skills heat map</a>
page adds them up across all your matches.</p></div>

<div class="card"><h2 style="margin-top:0">Which resume is used</h2>
<p>{"You have one resume, so it's used for every job." if len(resumes) <= 1 else
    f"You have {len(resumes)} resumes. For each job, Job Hunter uses the one that covers the most of the skills the listing asks for (the first one wins a tie)."}
That resume is the one Fit is measured against, the one cover letters draw on, and the file pre-fill attaches. Each
job page shows <b>Resume used</b>.</p></div>

<div class="card"><h2 style="margin-top:0">Raising your scores honestly</h2>
<ul><li>Keep your <b>job titles</b> to the roles you actually want; they drive Match the most.</li>
<li>Use the <a href="/skills/pick">skills checklist</a> to tick skills you have that your resume doesn't mention, and
add them to your resume too, since employers only see the resume.</li>
<li>Upload a second version of your resume aimed at a different kind of role.</li></ul></div>"""


CSS = """
table.pts{border-collapse:collapse;width:100%;font-size:14px;margin:8px 0}table.pts th,table.pts td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
table.pts th{background:var(--bg)}table.pts td:nth-child(2){white-space:nowrap;font-variant-numeric:tabular-nums}
"""
