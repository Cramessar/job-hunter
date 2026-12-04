"""The setup walkthrough (/welcome): five short steps for a new user, and re-runnable any time.

1. Resumes: upload one or more and give each your own name ("Nursing", "Marketing", "IT Support"...).
2. Jobs you want: the job titles and extra search words that decide what is searched for, plus the
   simple filters (words to skip, remote / hybrid / on-site, your area).
3. Which resume for which job: pick the resume each job title uses (or let the app pick).
4. Your skills: the skills checklist.
5. Finish: a summary and the first search.

New users land here automatically until they finish or skip. People who already had a profile before
the walkthrough existed are never sent here; they can open it from My profile.
"""
import html
import os
import re

from . import config
from . import skills as sk

esc = html.escape

STEPS = ["Your resumes", "Jobs you want", "Which resume for which job", "Your skills", "Finish"]
LAST = len(STEPS)

LABEL_EXAMPLES = "for example Nursing, Marketing, IT Support, Teaching, Warehouse"

CSS = """
.wsteps{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 14px;padding:0;list-style:none;counter-reset:w}
.wsteps li{font-size:13px}.wsteps a,.wsteps span{display:inline-block;padding:4px 10px;border:1px solid var(--line);border-radius:999px;color:var(--mute);text-decoration:none;background:var(--card)}
.wsteps .on span{background:var(--acc);border-color:var(--acc);color:var(--bg);font-weight:600}
.wsteps .done a{color:var(--acc);border-color:var(--acc)}
.wnav{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-top:14px}
.rlist{list-style:none;padding:0;margin:0}.rlist li{display:grid;grid-template-columns:1fr 1.3fr;gap:10px;align-items:center;margin:6px 0}
.rlist .f{color:var(--mute);font-size:13px;overflow-wrap:anywhere}
table.wmap{border-collapse:collapse;width:100%}table.wmap td{padding:6px 4px;border-bottom:1px solid var(--line)}table.wmap td:first-child{width:55%}
@media (max-width:560px){.rlist li{grid-template-columns:1fr}table.wmap td{display:block;width:auto!important;border:0;padding:2px 0}table.wmap tr{display:block;border-bottom:1px solid var(--line);padding:6px 0}}
"""


def split_list(v):
    """Comma or new-line separated text -> clean list, duplicates removed (first spelling kept)."""
    out, seen = [], set()
    for x in re.split(r"[,\n]", v or ""):
        x = re.sub(r"\s+", " ", x).strip()
        if x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out


def step_bar(step, reached):
    items = []
    for i, name in enumerate(STEPS, 1):
        if i == step:
            items.append(f'<li class="on"><span>{i}. {esc(name)}</span></li>')
        else:
            cls = ' class="done"' if i < max(step, reached) else ""
            items.append(f'<li{cls}><a href="/welcome?step={i}">{i}. {esc(name)}</a></li>')
    return f'<ol class="wsteps">{"".join(items)}</ol>'


def frame(step, reached, body, flash_html="", next_link=True, first_run=False):
    """Wrap one step: the step bar, the step's content, and Back / Next / Skip setup."""
    back = f'<a class="b" href="/welcome?step={step - 1}">Back</a>' if step > 1 else "<span></span>"
    nxt = (f'<a class="b" href="/welcome?step={step + 1}">Next without saving</a>'
           if next_link and step < LAST else "")
    skip = ('<form class="inline" method="post" action="/welcome/skip"><button title="Go straight to the app. You '
            'can come back to this walkthrough from My profile.">' + ("Skip setup" if first_run else "Leave setup")
            + '</button></form>') if step < LAST else ""
    return (f'<h2 style="margin-bottom:2px">Set up Job Hunter</h2>{step_bar(step, reached)}{flash_html}{body}'
            f'<div class="wnav">{back}<span class="btns" style="margin:0">{nxt}{skip}</span></div>')


NEXT_LOCAL = ("Next, check your contact details in My profile (they fill in applications), then search. The first "
              "search takes a minute or two. Job Hunter fills in applications for you to check, and you always click "
              "Submit yourself.")
NEXT_DOCKER = ("Next, check your contact details in My profile (they go into your cover letters), then search. The "
               "first search takes a minute or two. Then open a job, check its cover letter, and click Open listing "
               "to apply on the company's site.")


# --------------------------------------------------------------------------- step 1: resumes

def resumes_step(p):
    resumes = (p or {}).get("resumes") or []
    applying = ("and links to the application on the company's site. Pre-fill (filling in the form for you) "
                "needs Job Hunter running outside Docker, so here you apply on the site yourself."
                if config.IN_CONTAINER else
                "and fills in the application for you to check and submit yourself. It never clicks Submit.")
    intro = ("<p>Welcome! Job Hunter reads your resume, searches job boards and company career sites for jobs "
             f"that fit, scores each one, drafts a cover letter, {applying} Five short steps get you started; you "
             "can skip any of them and change everything later in <b>My profile</b>.</p>") if not resumes else ""
    have = ""
    if resumes:
        rows = "".join(
            f'<li><input type="hidden" name="file" value="{esc(r["file"])}">'
            f'<input type="text" name="label" value="{esc(r.get("label") or "")}" aria-label="Name for this resume" '
            f'placeholder="Name this resume" required>'
            f'<span class="f">{esc(os.path.basename(r["file"]))}</span></li>' for r in resumes)
        have = (f'<div class="card"><h2 style="margin-top:0">Your resumes</h2>'
                f'<p class="mute">Give each resume a name that says what kind of job it\'s for ({LABEL_EXAMPLES}). '
                f'You choose which resume goes with which job in step 3.</p>'
                f'<form method="post" action="/welcome/labels"><ul class="rlist">{rows}</ul>'
                f'<div class="btns"><button class="p">Save names and continue</button></div></form></div>')
    heading = "Add another resume" if resumes else "Upload your resume"
    extra = ("Have different resumes for different kinds of jobs? Upload each one and name it."
             if resumes else "If you have more than one kind of resume, upload one now and add the others after.")
    upload = f"""<div class="card"><h2 style="margin-top:0">{heading}</h2>
<p class="mute">Word (.docx), PDF or text. It stays {config.data_place()}. {extra}</p>
<form method="post" action="/upload" enctype="multipart/form-data">
<input type="hidden" name="next" value="/welcome?step=1">
<input type="file" name="resume" accept=".docx,.pdf,.txt,.md" required>
<label>Name for this resume ({LABEL_EXAMPLES})</label>
<input type="text" name="label" placeholder="e.g. Nursing">
<div class="btns"><button class="{"" if resumes else "p"}">Upload and read it</button></div></form></div>"""
    return intro + have + upload


def save_labels(p, form):
    """Rename resumes from the step 1 form (parallel lists of file and label)."""
    names = dict(zip(form.get("file", []), form.get("label", [])))
    for r in p.get("resumes") or []:
        new = re.sub(r"\s+", " ", names.get(r["file"], "")).strip()[:60]
        if new:
            r["label"] = new
    return p


# --------------------------------------------------------------------------- step 2: jobs you want

def jobs_step(p, suggested):
    s = p["search"]
    mine = p.get("target_titles") or []
    lower = {t.lower() for t in mine}
    sugg = [t for t in dict.fromkeys(suggested) if t and t.lower() not in lower]
    chip = lambda t, on: (f'<label class="chip{" on" if on else ""}"><input type="checkbox" name="title" value="{esc(t)}"'
                          f'{" checked" if on else ""}> {esc(t)}</label>')
    chips = "".join(chip(t, True) for t in mine) + "".join(chip(t, False) for t in sugg)
    extras = [k for k in s.get("keywords") or [] if k.lower() not in lower]
    wp = set(s.get("workplace") or [])
    boxes = "".join(f'<label><input type="checkbox" name="workplace" value="{v}"{" checked" if v in wp else ""}> {lab}</label>'
                    for v, lab in (("remote", "Remote"), ("hybrid", "Hybrid"), ("onsite", "On-site")))
    found = ('<p class="mute">Ticked titles are what you\'re looking for now. The others were found on your '
             'resumes; tick any you want.</p>') if chips else ""
    return f"""<form method="post" action="/welcome/jobs">
<div class="card"><h2 style="margin-top:0">What jobs do you want?</h2>
<p class="mute">Job Hunter searches for these job titles and scores each job by how close its title is to one of them.
Use plain titles, like "Registered Nurse", "Marketing Coordinator" or "Help Desk Technician".</p>
{found}<div class="chips">{chips}</div>
<label>Add job titles (comma separated)</label>
<input type="text" name="more_titles" placeholder="e.g. Patient Care Coordinator, Clinical Educator">
<label>Extra search words (optional, comma separated)</label>
<input type="text" name="extra_keywords" value="{esc(", ".join(extras))}" placeholder="e.g. Salesforce, telehealth, bilingual">
<p class="mute" style="margin:4px 0 0">Searched along with your titles. Job boards are asked about the first five or six
titles and words, so put the most important first.</p></div>
<div class="card"><h2 style="margin-top:0">Filter what you see</h2>
<label>Skip jobs whose title contains (comma separated)</label>
<input type="text" name="exclude_words" value="{esc(", ".join(s.get("exclude_words") or []))}" placeholder="e.g. intern, night shift, commission">
<label>Work arrangement</label><div class="checks">{boxes}</div>
<label>Your area for hybrid and on-site jobs (City, State)</label>
<input type="text" name="location" value="{esc(s.get("location") or "")}" placeholder="e.g. Columbus, OH">
<p class="mute" style="margin:6px 0 0">Pay, distance and how old a listing can be are in <a href="/settings">My profile</a>.</p></div>
<div class="btns"><button class="p">Save and continue</button></div></form>
<script>document.querySelectorAll('.chip input').forEach(function(b){{b.addEventListener('change',function(){{
b.parentNode.classList.toggle('on',b.checked);}});}});</script>"""


def save_jobs(p, form):
    """Apply step 2. Returns an error message, or "" when saved."""
    titles = split_list("\n".join(form.get("title", [])) + "\n" + (form.get("more_titles") or [""])[0])
    if not titles:
        return "Tick or type at least one job title, so Job Hunter knows what to search for."
    extras = split_list((form.get("extra_keywords") or [""])[0])
    p["target_titles"] = titles
    s = p["search"]
    s["keywords"] = split_list("\n".join(titles + extras))
    s["exclude_words"] = split_list((form.get("exclude_words") or [""])[0])
    s["workplace"] = [w for w in form.get("workplace", []) if w in ("remote", "hybrid", "onsite")] or ["remote"]
    s["location"] = (form.get("location") or [""])[0].strip()
    keep = {t.lower() for t in titles}
    for r in p.get("resumes") or []:
        if "titles" in r:
            r["titles"] = [t for t in r["titles"] if t.lower() in keep]
    return ""


# --------------------------------------------------------------------------- step 3: resume for each job

def match_step(p):
    resumes = p.get("resumes") or []
    titles = p.get("target_titles") or []
    if not titles:
        return ('<div class="card"><p>Add the job titles you want in <a href="/welcome?step=2">step 2</a> first.</p>'
                '</div>')
    if len(resumes) < 2:
        only = esc(resumes[0].get("label") or "your resume") if resumes else "your resume"
        return (f'<div class="card"><h2 style="margin-top:0">Which resume for which job</h2><p>You have one resume, '
                f'so <b>{only}</b> is used for every job. If you have a different resume for another kind of job, add '
                f'it in <a href="/welcome?step=1">step 1</a> and come back here.</p>'
                f'<div class="btns"><a class="b p" href="/welcome?step=4">Continue</a></div></div>')
    owner = {}
    for i, r in enumerate(resumes):
        for t in r.get("titles") or []:
            owner.setdefault(t.lower(), i)
    rows = []
    for n, t in enumerate(titles):
        cur = owner.get(t.lower())
        opts = '<option value="">Let Job Hunter pick</option>' + "".join(
            f'<option value="{i}"{" selected" if cur == i else ""}>{esc(r.get("label") or os.path.basename(r["file"]))}</option>'
            for i, r in enumerate(resumes))
        rows.append(f'<tr><td><b>{esc(t)}</b><input type="hidden" name="t{n}" value="{esc(t)}"></td>'
                    f'<td><select name="r{n}" aria-label="Resume for {esc(t)}">{opts}</select></td></tr>')
    return f"""<form method="post" action="/welcome/match"><div class="card">
<h2 style="margin-top:0">Which resume for which job</h2>
<p class="mute">For each kind of job, choose the resume to send. A job is matched to the title it's closest to.
<b>Let Job Hunter pick</b> uses the resume that covers the most of the skills the listing asks for.</p>
<table class="wmap">{"".join(rows)}</table></div>
<div class="btns"><button class="p">Save and continue</button></div></form>"""


def save_match(p, form):
    resumes = p.get("resumes") or []
    picks = {i: [] for i in range(len(resumes))}
    n = 0
    while f"t{n}" in form:
        t = (form.get(f"t{n}") or [""])[0].strip()
        r = (form.get(f"r{n}") or [""])[0]
        if t and r.isdigit() and int(r) in picks:
            picks[int(r)].append(t)
        n += 1
    for i, r in enumerate(resumes):
        r["titles"] = picks[i]
    return p


# --------------------------------------------------------------------------- step 5: finish

def finish_step(p):
    s = p["search"]
    resumes = p.get("resumes") or []
    rl = "".join(
        f'<li><b>{esc(r.get("label") or os.path.basename(r["file"]))}</b>'
        f'{" for " + esc(", ".join(r["titles"])) if r.get("titles") else (" for every job" if len(resumes) == 1 else " (Job Hunter picks when to use it)")}</li>'
        for r in resumes) or '<li class="mute">No resume yet</li>'
    wp = {"remote": "Remote", "hybrid": "Hybrid", "onsite": "On-site"}
    where = ", ".join(wp[w] for w in s.get("workplace") or [] if w in wp) or "Remote"
    if s.get("location") and set(s.get("workplace") or []) & {"hybrid", "onsite"}:
        where += f' near {esc(s["location"])}'
    extras = [k for k in s.get("keywords") or [] if k.lower() not in {t.lower() for t in p.get("target_titles") or []}]
    return f"""<div class="card"><h2 style="margin-top:0">You're set up</h2><ul>
<li><b>Resumes:</b><ul>{rl}</ul></li>
<li><b>Job titles:</b> {esc(", ".join(p.get("target_titles") or []) or "none yet")}</li>
{f'<li><b>Extra search words:</b> {esc(", ".join(extras))}</li>' if extras else ""}
<li><b>Where:</b> {where}</li>
{f'<li><b>Skipping titles with:</b> {esc(", ".join(s.get("exclude_words")))}</li>' if s.get("exclude_words") else ""}
<li><b>Skills:</b> {len(p.get("skills") or [])} ({esc(", ".join(sk.display(x) for x in (p.get("skills") or [])[:10]))}{"…" if len(p.get("skills") or []) > 10 else ""})</li>
</ul>
<p class="mute">{NEXT_DOCKER if config.IN_CONTAINER else NEXT_LOCAL}</p>
<form method="post" action="/welcome/finish" class="btns">
<button class="p" name="then" value="search">Finish and search for jobs</button>
<button name="then" value="profile">Finish and check My profile</button></form></div>"""
