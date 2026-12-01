"""The skills checklist: pick the skills Job Hunter scores you on, instead of typing them.

It starts from what the resume reader found, adds the skills your job matches keep asking for, and
lists the whole skills vocabulary by field, so you only have to tick boxes. Every skill in your profile
shows up exactly once, ticked, so saving without changes keeps your list as it is.
"""
import html
import json
from collections import Counter

from . import skills as sk

esc = html.escape

FIELDS = {
    "it_support": "IT and tech support",
    "networking_security": "Networking and security",
    "cloud_devops": "Cloud and DevOps",
    "software": "Software and web",
    "data": "Data and reporting",
    "business_ops": "Business and operations",
    "customer": "Customer success and service",
    "sales_marketing": "Sales and marketing",
    "finance_accounting": "Finance and accounting",
    "healthcare": "Healthcare",
    "education_people": "Education and HR",
    "design_content": "Design and writing",
    "trades_field": "Trades, field work and retail",
    "soft_and_language": "Languages, AI and general",
}

ASKED_LIMIT = 15


def asked_counts(rows):
    """How many of your matched jobs list each skill you don't have yet ({term: jobs})."""
    c = Counter()
    for r in rows:
        try:
            c.update(set(json.loads(r["missing"] or "[]")))
        except (TypeError, ValueError):
            continue
    return c


def sections(profile_skills, resume_terms, resume_low, asked):
    """Group every skill into one section: on your resume, asked for by your jobs, by field, or your own.

    profile_skills: the skills saved in your profile (normalized); resume_terms: skills the resume reader
    found; resume_low: lowercased resume text; asked: Counter of skills your matches ask for.
    Returns a list of (key, heading, [(term, ticked, note)]).
    """
    mine = list(dict.fromkeys(sk.norm(s) for s in profile_skills if sk.norm(s)))
    ticked = set(mine)
    vocab = set(sk.ALL_TERMS)
    placed = set()

    def take(terms):
        out = []
        for t in terms:
            if t and t not in placed:
                placed.add(t)
                out.append(t)
        return out

    on_resume = take(list(dict.fromkeys(sk.norm(t) for t in resume_terms))
                     + [t for t in mine if sk.has_skill(t, resume_low)])
    top_asked = take([t for t, _ in asked.most_common() if t not in ticked][:ASKED_LIMIT])
    out = [("resume", "Found on your resume", [(t, t in ticked, "") for t in on_resume]),
           ("asked", "Your job matches keep asking for these",
            [(t, False, f"{asked[t]} job{'s' if asked[t] != 1 else ''}") for t in top_asked])]
    for key, label in FIELDS.items():
        terms = take(sk.VOCAB.get(key, []))
        out.append((key, label, [(t, t in ticked, f"{asked[t]} jobs" if asked.get(t, 0) > 1 else "")
                                 for t in terms]))
    own = take([t for t in mine if t not in vocab])
    out.append(("own", "Your own skills", [(t, True, "") for t in own]))
    return out


def chosen(form_values, extra_text, previous):
    """The new skills list from the ticked boxes and the "add your own" box, keeping your old order."""
    picked = [sk.norm(v) for v in form_values if sk.norm(v)]
    picked += [sk.norm(x) for x in (extra_text or "").replace("\n", ",").split(",") if sk.norm(x)]
    keep = [s for s in (sk.norm(x) for x in previous) if s in picked]
    return list(dict.fromkeys(keep + picked))


def page_body(secs, flash_html="", next_url=""):
    """The checklist form. With next_url (the setup walkthrough), saving goes on to that page."""
    total = sum(1 for _, _, items in secs for _, on, _ in items if on)
    save = "Save skills and continue" if next_url else "Save skills"
    nxt = f'<input type="hidden" name="next" value="{esc(next_url)}">' if next_url else ""
    parts = [f"""<h2>My skills checklist</h2>{flash_html}<p class="mute">Tick every skill you have and could talk about in an interview. Job Hunter uses
this list for both scores: a ticked skill adds to a job's <b>Match</b> when the listing mentions it, and counts as
yours for <b>Fit</b> even if your resume doesn't say it yet (so add it to your resume too).
<a href="/how">How scoring works</a></p>
<form method="post" action="/skills/pick" id="pick">
<input type="hidden" name="picker" value="1">{nxt}
<div class="pickbar" data-tour="pick-find"><input type="text" id="pickfind" placeholder="Find a skill, e.g. Excel" aria-label="Find a skill">
<span class="mute"><b id="pickn">{total}</b> ticked</span><button class="p">{save}</button></div>"""]
    for key, heading, items in secs:
        if not items and key not in ("own",):
            continue
        n_on = sum(1 for _, on, _ in items if on)
        boxes = "".join(
            f'<label class="chip{" on" if on else ""}"><input type="checkbox" name="skill" value="{esc(t)}"'
            f'{" checked" if on else ""}> {esc(sk.display(t))}{f" <small>{esc(note)}</small>" if note else ""}</label>'
            for t, on, note in items)
        if key == "resume":
            intro = ("<p class='mute'>The resume reader found these. Untick anything that's wrong.</p>"
                     if items else "<p class='mute'>Nothing found yet. Upload your resume in "
                                   "<a href='/settings#resumes'>My profile</a>.</p>")
            parts.append(f'<div class="card" data-tour="pick-resume"><h2 style="margin-top:0">Step 1: {esc(heading)}</h2>{intro}'
                         f'<div class="chips">{boxes}</div></div>')
        elif key == "asked":
            parts.append(f'<div class="card" data-tour="pick-asked"><h2 style="margin-top:0">Step 2: Do you have any of these?</h2>'
                         f'<p class="mute">{esc(heading)}, and they aren\'t in your profile. The number is how many '
                         f'of your matches list it. Tick the ones you really have; the rest are good ones to learn '
                         f'(see the <a href="/skills">Skills heat map</a>).</p><div class="chips">{boxes}</div></div>')
        elif key == "own":
            parts.append(f'<div class="card"><h2 style="margin-top:0">Step 4: {esc(heading)}</h2>'
                         f'<p class="mute">Skills you added that aren\'t in the built-in list. They count the same way.</p>'
                         f'<div class="chips">{boxes}</div><label>Add more (comma separated)</label>'
                         f'<input type="text" name="extra" placeholder="e.g. Kronos, Medicaid billing, forklift certified">'
                         f'</div>')
        else:
            if key == next((k for k, _, it in secs if k in FIELDS and it), None):
                parts.append('<h2>Step 3: Browse by field</h2><p class="mute">Open the fields you work in and tick '
                             'anything else you have. Skills already shown above aren\'t repeated.</p>')
            parts.append(f'<details class="card pickfield"{" open" if n_on else ""}><summary><b>{esc(heading)}</b> '
                         f'<span class="mute">({n_on} ticked of {len(items)})</span></summary>'
                         f'<div class="chips">{boxes}</div></details>')
    parts.append(f'<div class="btns"><button class="p">{save}</button></div></form>' + PICK_JS)
    return "".join(parts)


PICK_CSS = """
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.chip{display:inline-flex;align-items:center;gap:6px;margin:0;padding:4px 10px;border:1px solid var(--line);border-radius:999px;background:var(--bg);color:var(--ink);font-size:14px;cursor:pointer}
.chip.on{background:var(--acc2);border-color:var(--acc);color:var(--acc)}.chip small{color:var(--mute);font-size:12px}
.chip input{margin:0;accent-color:var(--acc)}.chip.hide{display:none}
.pickbar{position:sticky;top:0;z-index:5;display:flex;gap:10px;align-items:center;flex-wrap:wrap;background:var(--bg);padding:8px 0;border-bottom:1px solid var(--line)}
.pickbar input[type=text]{flex:1 1 200px;width:auto}
"""

PICK_JS = """<script>(function(){var f=document.getElementById('pick');if(!f)return;
function count(){document.getElementById('pickn').textContent=f.querySelectorAll('input[name=skill]:checked').length;}
f.addEventListener('change',function(e){var b=e.target;if(b.name==='skill'){b.parentNode.classList.toggle('on',b.checked);count();}});
var q=document.getElementById('pickfind');q.addEventListener('input',function(){var v=q.value.trim().toLowerCase();
f.querySelectorAll('.chip').forEach(function(c){c.classList.toggle('hide',!!v&&c.textContent.toLowerCase().indexOf(v)<0);});
if(v)f.querySelectorAll('details.pickfield').forEach(function(d){if(d.querySelector('.chip:not(.hide)'))d.open=true;});});
q.addEventListener('keydown',function(e){if(e.key==='Enter')e.preventDefault();});})();</script>"""
