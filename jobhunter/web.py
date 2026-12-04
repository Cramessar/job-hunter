"""The local web page (http://127.0.0.1:8765). It only listens on your own computer."""
import datetime as dt
import email.parser
import email.policy
import html
import json
import os
import re
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import answers as ab
from . import backup
from . import company
from . import config
from . import digest
from . import drafts
from . import fresh as freshness
from . import ghost
from . import glossary
from . import learn
from . import people
from . import week
from . import help as guide
from . import impact
from . import insights
from . import offers
from . import payrange
from . import scoring_help
from . import skillpick
from . import skills as sk
from . import stats
from . import wizard
from . import sources
from .letters import draft_letters
from .resume import US_STATES, extract_text, parse_resume
from .search import run_search
from .store import (company_key, INTERVIEW_STAGES, STAGE_SUGGESTIONS, STATUSES, status_label, add_company_note, add_manual, clean_stage,
                    company_notes, count_company_notes, db, delete_company_note, next_stage, prev_stage, rescore,
                    salary_str, set_interview, set_status)

PORT = int(os.environ.get("JOBHUNTER_PORT", "8765"))
# Address the server listens on. Only your own computer by default; the Docker image sets 0.0.0.0 so the
# port can be published, and docker-compose.yml publishes it on 127.0.0.1 only.
HOST = os.environ.get("JOBHUNTER_HOST", "127.0.0.1")
# Set inside the Docker image: there is no screen there, so no browser window can open.
IN_CONTAINER = os.environ.get("JOBHUNTER_CONTAINER") == "1"
MAX_UPLOAD = 10 * 1024 * 1024
SEARCH = {"running": False, "log": [], "finished": None, "started": None}
_SEARCH_LOCK = threading.Lock()
esc = html.escape

# Colours. Light and dark use the same names, so every page (and anything added later that sticks to
# var(--...) colours) switches with them. "Auto" follows the computer's own light/dark setting; picking
# Light or Dark from the Theme menu at the top of each page overrides it and is remembered by the browser.
LIGHT = ("--bg:#f7f7f5;--card:#fff;--ink:#1d1d1b;--mute:#6b6b66;--line:#e4e3de;--acc:#2f6f4f;--acc2:#e9f2ec;"
         "--warn:#9a4b16;--warn2:#fbefe6;--rej:#c2453b;color-scheme:light")
DARK = ("--bg:#161615;--card:#20201e;--ink:#ecebe6;--mute:#a3a298;--line:#3a3934;--acc:#7cc39c;--acc2:#1f2e25;"
        "--warn:#e0a070;--warn2:#33261c;--rej:#e0675c;color-scheme:dark")
# Dark-only touches: the guided tour's dimmed backdrop has to be darker to show on a dark page, and its
# card gets a lighter edge because a shadow can't be seen against black.
DARK_EXTRA = ("#tourcard{border-color:var(--mute)}",
              ".tour-hi{box-shadow:0 0 0 4px var(--acc),0 0 0 100vmax rgba(0,0,0,.72)!important}",
              "#tourdim{background:rgba(0,0,0,.72)}",
              "#tourhole{box-shadow:0 0 0 200vmax rgba(0,0,0,.72)}")


def _dark(root):
    """Dark colours plus the dark-only rules, for one selector that means "dark mode is on"."""
    return root + "{" + DARK + "}" + "".join(f"{root} {r}" for r in DARK_EXTRA)


THEME_CSS = (":root{" + LIGHT + "}\n"
             "@media (prefers-color-scheme:dark){" + _dark(":root:not([data-theme=light])") + "}\n"
             + _dark(":root[data-theme=dark]") + "\n")

# Runs in <head> before the page is drawn, so a saved choice never flashes the wrong colours. It then adds
# the Theme menu (Auto / Light / Dark) to the top menu of every page. Other open tabs follow along.
THEME_JS = """<script>(function(){var K='jh-theme',d=document.documentElement;
function get(){try{var v=localStorage.getItem(K);return v==='light'||v==='dark'?v:'';}catch(e){return '';}}
function use(v){if(v)d.setAttribute('data-theme',v);else d.removeAttribute('data-theme');}
use(get());
addEventListener('storage',function(e){if(e.key===K){use(get());var s=document.getElementById('jh-theme');if(s)s.value=get();}});
document.addEventListener('DOMContentLoaded',function(){var n=document.querySelector('header nav');if(!n)return;
var l=document.createElement('label');l.className='theme';
l.title='Auto matches your computer\\'s light or dark setting. Your choice is remembered in this browser.';
l.innerHTML='Theme <select id="jh-theme"><option value="">Auto</option><option value="light">Light</option><option value="dark">Dark</option></select>';
var s=l.querySelector('select');s.value=get();
s.onchange=function(){var v=s.value;use(v);try{if(v)localStorage.setItem(K,v);else localStorage.removeItem(K);}catch(e){}};
n.appendChild(l);});})();</script>"""

CSS = THEME_CSS + payrange.PAY_RANGE_CSS + """
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
.wrap{max-width:980px;margin:0 auto;padding:20px 16px 60px}h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:18px 0 6px}.mute{color:var(--mute)}
details.navmenu{position:relative}details.navmenu summary{list-style:none;cursor:pointer;padding:5px 12px;border:1px solid var(--line);border-radius:999px;background:var(--card);color:var(--ink);font-size:14px}
details.navmenu summary::-webkit-details-marker{display:none}details.navmenu summary::after{content:" \\25BE";color:var(--mute)}
details.navmenu[open] summary{border-color:var(--acc)}details.navmenu summary:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
details.navmenu .menu{position:absolute;z-index:50;top:calc(100% + 6px);left:0;width:min(280px,calc(100vw - 32px));background:var(--card);border:1px solid var(--line);border-radius:10px;box-shadow:0 8px 24px rgba(0,0,0,.18);padding:6px}
details.navmenu .menu a{display:block;border:0;border-radius:7px;padding:8px 10px;background:none;text-decoration:none;color:var(--ink)}
details.navmenu .menu a:hover,details.navmenu .menu a:focus-visible{background:var(--acc2);outline:none}
details.navmenu .menu small{display:block;color:var(--mute);font-size:12px;margin-top:2px}
@media (max-width:640px){header{position:relative}details.navmenu{position:static}details.navmenu .menu{left:0;right:0;width:auto}}
header{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}header a{color:var(--ink)}
nav{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}nav a{padding:5px 12px;border:1px solid var(--line);border-radius:999px;color:var(--ink);text-decoration:none;background:var(--card);font-size:14px}
nav a.on{background:var(--acc);border-color:var(--acc);color:var(--bg)}nav .lab{align-self:center;color:var(--mute);font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:10px 0}
.row{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}.row>div:first-child{flex:1;min-width:0}
.t{font-weight:600;font-size:16px}.t a{color:var(--ink)}.score{font-variant-numeric:tabular-nums;background:var(--acc2);color:var(--acc);border-radius:6px;padding:2px 8px;font-weight:600;white-space:nowrap}
.pill{font-size:12px;border:1px solid var(--line);border-radius:999px;padding:1px 8px;margin-left:6px;color:var(--mute)}
.why{font-size:13px;color:var(--mute);margin-top:4px}.btns{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px}
button,.b{font:inherit;font-size:14px;padding:6px 12px;border-radius:7px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer;text-decoration:none;display:inline-block}
button.p,.b.p{background:var(--acc);border-color:var(--acc);color:var(--bg)}
textarea,input[type=text],input[type=number],input[type=email],input[type=date],select{width:100%;font:14px/1.5 system-ui,sans-serif;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink)}
textarea{min-height:90px}textarea.letter{min-height:340px}label{display:block;font-size:13px;color:var(--mute);margin:10px 0 3px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:0 14px}.checks label{display:inline-flex;gap:6px;align-items:center;margin-right:16px;color:var(--ink);font-size:15px}
pre{white-space:pre-wrap;font:14px/1.5 system-ui,sans-serif;max-height:420px;overflow:auto}form.inline{display:inline}input.round{width:9em;margin-right:4px;padding:5px 8px}
.flash{background:var(--acc2);color:var(--acc);padding:8px 12px;border-radius:8px}.warn{background:var(--warn2);color:var(--warn);padding:8px 12px;border-radius:8px}
.log{font:13px/1.45 ui-monospace,Menlo,Consolas,monospace;white-space:pre-wrap;color:var(--mute)}
a{color:var(--acc)}table.heat th a{color:var(--ink)}.due{color:var(--warn);font-weight:600}.scroll{overflow-x:auto}
table.heat{border-collapse:collapse;font-size:13px;min-width:100%}table.heat th,table.heat td{border:1px solid var(--line);padding:6px 8px;text-align:center}
table.heat th{font-weight:600;background:var(--card)}table.heat th.role{text-align:left;white-space:nowrap}table.heat th.sk{writing-mode:vertical-rl;transform:rotate(180deg);white-space:nowrap;vertical-align:bottom;padding:8px 4px}
table.heat td a{color:var(--ink);text-decoration:none;display:block}.bar{height:22px;background:var(--acc);border-radius:5px;min-width:2px}.bar.rej{background:var(--rej)}.bar.dec{background:var(--mute)}
h3.sec{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--mute);margin:14px 0 -4px}
.filters{display:flex;gap:6px 28px;flex-wrap:wrap}.filters nav{margin:8px 0 4px}
.frow{display:grid;grid-template-columns:150px 1fr 60px;gap:10px;align-items:center;margin:6px 0}
nav label.theme{display:inline-flex;gap:6px;align-items:center;margin:0 0 0 4px;font-size:13px;color:var(--mute)}
nav label.theme select{width:auto;padding:3px 8px;font-size:13px;border-radius:999px;background:var(--card)}
"""


def search_bar():
    """The "Search for new jobs" button shown on every page, or a progress note while a search runs."""
    if SEARCH["running"]:
        mins = int((dt.datetime.now() - SEARCH["started"]).total_seconds() // 60) if SEARCH["started"] else 0
        latest = (SEARCH["log"] or ["Starting…"])[-1]
        return (f'<div class="flash" data-tour="search">Searching for new jobs{f" ({mins} min so far)" if mins else ""}. This usually '
                f'takes 1 to 3 minutes, and you can keep using the app meanwhile. <a href="/">Jobs</a> refreshes on '
                f'its own.<div class="log">{esc(latest)}</div></div>')
    last = f'<span class="mute">Last search: {esc(SEARCH["finished"])}</span>' if SEARCH["finished"] else ""
    return ('<form method="post" action="/search" class="btns" style="align-items:center;margin:8px 0">'
            f'<button class="p" data-tour="search">Search for new jobs</button>{last}</form>')


# Reload the job list every few seconds while a search runs, but never while you're typing or have
# text you typed but haven't saved in a box (for example a half-pasted job link).
AUTO_REFRESH_JS = """<script>(function(){var done=false;function tick(){if(done)return;var a=document.activeElement;
var typing=a&&/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName);
var filled=[].some.call(document.querySelectorAll('textarea,input[type=text],input:not([type])'),function(e){return e.value!==e.defaultValue});
if(typing||filled){setTimeout(tick,4000);return;}done=true;location.reload();}
window.addEventListener('load',function(){setTimeout(tick,4000);});})();</script>"""


# The "Skills" entry in the top menu opens a small menu with the two skills pages. It's a <details> element,
# so it works with the keyboard (Enter or Space) and without JavaScript; the script only closes it when you
# click elsewhere or press Escape.
SKILLS_MENU = ('<details class="navmenu" data-tour="skills-menu"><summary>Skills</summary><div class="menu">'
               '<a href="/skills"><b>Skills heat map and study plan</b><small>What job listings ask for, and free courses and certifications for it</small></a>'
               '<a href="/skills/pick"><b>My skills checklist</b><small>Tick the skills you have; they drive Match and Fit</small></a>'
               '</div></details>')

MENU_JS = """<script>(function(){var m=document.querySelectorAll('details.navmenu');
document.addEventListener('click',function(e){m.forEach(function(d){if(d.open&&!d.contains(e.target))d.open=false;});});
document.addEventListener('keydown',function(e){if(e.key==='Escape')m.forEach(function(d){if(d.open){d.open=false;d.querySelector('summary').focus();}});});
})();</script>"""


def shell(title, body, refresh=False, search=True, page=None):
    meta = THEME_JS + (AUTO_REFRESH_JS if refresh else "")
    p = config.load_profile() if search else None
    show_tips = True if p is None else p.get("show_tips", True) is not False
    page = page or guide.PAGE_FOR_TITLE.get(title, "job")
    auto = bool(p) and show_tips and page not in (p.get("tour_seen") or []) and not refresh
    tour = guide.tour_script(page, auto) if p else ""
    out = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
           f'content="width=device-width,initial-scale=1">{meta}<title>{esc(title)}</title>'
           f'<style>{CSS}{guide.CSS}{skillpick.PICK_CSS}{scoring_help.CSS}{wizard.CSS}{freshness.CSS}{ghost.CSS}{glossary.CSS}{stats.CSS}{backup.CSS}{company.CSS}{offers.CSS}{impact.CSS}{learn.CSS}{week.CSS}</style></head><body class="{"tips" if show_tips else ""}"><div class="wrap">'
           f'<header><h1><a href="/" style="text-decoration:none">Job Hunter</a></h1>'
           f'<nav style="margin:0" data-tour="nav"><a href="/">Jobs</a><a href="/progress">Progress</a><a href="/offers">Offers</a>'
           f'{SKILLS_MENU}<a href="/answers">Answers</a><a href="/settings#resumes">Resumes</a><a href="/settings">My profile</a></nav></header>'
           f'{guide.tips_bar(show_tips) if p else ""}'
           f'{search_bar() if search else ""}{body}</div>{tour}{MENU_JS}</body></html>')
    return guide.add_tips(out)


def post_btn(action, fields, label, primary=False, confirm=""):
    hidden = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(str(v))}">' for k, v in fields.items())
    ask = f' onsubmit="return confirm({esc(json.dumps(confirm))})"' if confirm else ""
    return (f'<form class="inline" method="post" action="{action}"{ask}>{hidden}'
            f'<button class="{"p" if primary else ""}">{esc(label)}</button></form>')


REMOVE_ASK = "Remove this job you added? It will be deleted from Job Hunter."


def remove_btn(r, f):
    """Delete button for a job you added yourself (paste-a-link or the form). Found jobs use Skip instead."""
    return post_btn("/action", dict(f, do="remove"), "Remove", confirm=REMOVE_ASK) if r["source"] == "manual" else ""


def flash_html(msg):
    return f'<p class="flash">{esc(msg)}</p>' if msg else ""


# --------------------------------------------------------------------------- setup / profile

UPLOAD_FORM = """<div class="card"><h2 style="margin-top:0">{heading}</h2>
<p class="mute">Word (.docx), PDF or text. It stays on this computer, in the <code>my-data</code> folder.
{extra}</p>
<form method="post" action="/upload" enctype="multipart/form-data">
<input type="file" name="resume" accept=".docx,.pdf,.txt,.md" required>
<label>Name for this resume (optional, for example "IT" or "General")</label><input type="text" name="label">
<div class="btns"><button class="p">Upload and analyze</button></div></form></div>"""


def setup_page(flash=""):
    """The first page a new user sees: step 1 of the setup walkthrough."""
    return welcome_page(None, 1, flash)


def resume_title_suggestions(p):
    """Job titles found on your resumes, as plain titles ("Senior IT Support Specialist" -> "IT Support Specialist")."""
    from .resume import core_title
    from .store import resume_texts
    out = []
    for _, text in resume_texts(p):
        if text:
            parsed = parse_resume(text)
            out += parsed["target_titles"] + [core_title(t) for t in parsed["titles_found"]]
    return [t for t in dict.fromkeys(out) if t][:12]


def welcome_page(p, step, flash=""):
    """One step of the setup walkthrough (see wizard.py)."""
    step = max(1, min(wizard.LAST, step))
    first_run = p is None or p.get("setup") == "started"
    reached = int((p or {}).get("setup_step") or 1) if first_run else wizard.LAST
    if step == 1:
        body = wizard.resumes_step(p)
    elif step == 2:
        body = wizard.jobs_step(p, resume_title_suggestions(p))
    elif step == 3:
        body = wizard.match_step(p)
    elif step == 4:
        body = skill_pick_body(p, next_url="/welcome?step=5")
    else:
        body = wizard.finish_step(p)
    return shell("Set up Job Hunter", wizard.frame(step, reached, body, flash_html(flash), next_link=step != 5,
                                                   first_run=first_run), search=False)


def _file_date(rel):
    try:
        return dt.datetime.fromtimestamp(os.path.getmtime(config.path(rel))).strftime("%b %d, %Y").replace(" 0", " ")
    except OSError:
        return ""


def _lines(v):
    return "\n".join(v or [])


def fmt_pay(n):
    return f"${n:,}" if n else "Any pay"


def pay_slider(p):
    """The pay range: a two-handle slider plus type-in boxes. It's the only place the app takes your pay from."""
    widget = payrange.pay_range_html(config.pay_target(p), config.pay_cap(p), config.PAY_MAX)
    return (f'<div class="pay" data-tour="pay"><label>Pay range: the yearly pay you want (USD)</label>{widget}'
            '<p class="mute" style="font-size:13px;margin:2px 0 10px">Drag the handles or type an amount (like 72500 '
            'or 72.5k) and the slider jumps to it. Jobs listing pay below your minimum, or starting above your maximum, '
            'are hidden; the range counts toward the Match score, and pre-fill uses it when an application asks for '
            'your desired salary. Leave Maximum blank for no maximum.</p></div>' + payrange.PAY_RANGE_JS)


def gov_state_select(cur):
    """Drop-down of US states for government jobs; states with a connected state board say so."""
    from .government import state_boards
    cur = (cur or "").upper()
    opts = [f'<option value=""{" selected" if not cur else ""}>None</option>']
    for code, name in sorted(US_STATES.items(), key=lambda x: x[1]):
        tag = " (state + federal)" if state_boards(code) else ""
        opts.append(f'<option value="{code}"{" selected" if code == cur else ""}>{esc(name)}{tag}</option>')
    return f'<select id="gov_state" name="gov_state">{"".join(opts)}</select>'


def settings_page(p, flash=""):
    s = p["search"]
    used_for = lambda r: (f' <span class="mute">· used for {esc(", ".join(r["titles"]))}</span>' if r.get("titles") else "")
    k = p.get("api_keys") or {}
    wp = set(s.get("workplace") or [])
    resumes = "".join(
        f'<li style="margin-bottom:10px"><b>{esc(r.get("label") or "")}</b>{used_for(r)} <span class="mute">({esc(os.path.basename(r["file"]))}'
        f'{", updated " + _file_date(r["file"]) if _file_date(r["file"]) else ""})</span> '
        f'{post_btn("/resume/remove", {"file": r["file"]}, "Remove")}'
        f'<form method="post" action="/upload" enctype="multipart/form-data" class="btns" style="margin-top:6px;align-items:center">'
        f'<input type="hidden" name="replace" value="{esc(r["file"])}">'
        f'<input type="file" name="resume" accept=".docx,.pdf,.txt,.md" required>'
        f'<button>Upload new version</button></form></li>' for r in p.get("resumes") or [])
    yn = lambda name, v: (f'<select name="{name}"><option value="">Leave for me to answer</option>'
                          + "".join(f'<option value="{o}"{" selected" if v == o else ""}>{o.title()}</option>'
                                    for o in ("yes", "no")) + "</select>")
    inp = lambda name, v, typ="text": f'<input type="{typ}" name="{name}" value="{esc(str(v or ""))}">'
    body = f"""{flash_html(flash)}
<p class="mute">This is what Job Hunter found on your resume. Fix anything that's wrong, then save.
Your search uses the <b>job titles</b> and <b>search keywords</b>; your <b>skills</b> decide the Match and Fit scores.</p>
<div class="card"><b>Setup walkthrough</b> <span class="mute">Upload and name resumes, choose the jobs you want, pick
which resume goes with which job, and tick your skills, one step at a time.</span>
<div class="btns"><a class="b" href="/welcome">Run setup again</a></div></div>
<div class="card" id="resumes" data-tour="resumes"><h2 style="margin-top:0">Resumes</h2><ul>{resumes or '<li class="mute">None yet</li>'}</ul>
<p class="mute" style="margin:0 0 8px"><a href="/welcome?step=1">Rename your resumes</a> ·
<a href="/welcome?step=3">Choose which resume goes with which job</a></p>
<details><summary>Add another resume</summary>{UPLOAD_FORM.format(heading="Upload another version", extra="For each job, the app uses the resume that covers the most of the skills it asks for.")}</details></div>
<form method="post" action="/settings">
<div class="card" data-tour="looking-for"><h2 style="margin-top:0">What to look for</h2>
<label>Job titles you want (one per line)</label><textarea name="target_titles">{esc(_lines(p.get("target_titles")))}</textarea>
<label>Search keywords sent to job boards (one per line; usually the same as your titles)</label><textarea name="keywords">{esc(_lines(s.get("keywords")))}</textarea>
<label>Skip jobs whose title contains (comma separated)</label>{inp("exclude_words", ", ".join(s.get("exclude_words") or []))}
<label>Work arrangement</label><div class="checks">
{''.join(f'<label><input type="checkbox" name="workplace" value="{v}"{" checked" if v in wp else ""}> {lab}</label>' for v, lab in (("remote", "Remote"), ("hybrid", "Hybrid"), ("onsite", "On-site")))}</div>
{pay_slider(p)}
<div class="grid"><div><label>Your area for hybrid and on-site jobs (City, State)</label>{inp("location", s.get("location"))}</div>
<div><label>Distance in miles (Adzuna and USAJOBS)</label>{inp("radius_miles", s.get("radius_miles"), "number")}</div>
<div><label>Remote jobs must be open to people in (country code)</label>{inp("remote_country", s.get("remote_country"))}</div>
<div><label>Ignore listings older than (days)</label>{inp("max_age_days", s.get("max_age_days"), "number")}</div>
<div><label>Only show jobs with a Match of at least</label>{inp("min_match", s.get("min_match"), "number")}</div></div></div>

<div class="card"><h2 style="margin-top:0">Government jobs</h2>
<label for="gov_state">State</label>{gov_state_select(s.get("gov_state"))}
<p class="mute">For the state you pick, Job Hunter searches the state's own job board where it allows automated
searching (marked "state + federal") and federal jobs located there (USAJOBS, if you've added a key below).
Government jobs in that state show even outside your area. Other states post on GovernmentJobs.com, which doesn't
allow automated searching, so only their federal jobs show.</p></div>

<div class="card"><h2 style="margin-top:0">Your skills</h2>
<p class="mute" style="margin:0">Easiest: <a href="/skills/pick">choose from the skills checklist</a>. Or type them here.</p>
<label>Comma separated. Add skills you have that your resume doesn't mention yet.</label>
<textarea name="skills">{esc(", ".join(sk.display(x) for x in p.get("skills") or []))}</textarea>
<label>Achievements used in template cover letters (one per line, from your resume)</label>
<textarea name="achievements">{esc(_lines(p.get("achievements")))}</textarea></div>

<div class="card" data-tour="details"><h2 style="margin-top:0">Your details (used to fill in applications)</h2><div class="grid">
<div><label>First name</label>{inp("first_name", p.get("first_name"))}</div><div><label>Last name</label>{inp("last_name", p.get("last_name"))}</div>
<div><label>Email</label>{inp("email", p.get("email"), "email")}</div><div><label>Phone</label>{inp("phone", p.get("phone"))}</div>
<div><label>City</label>{inp("city", p.get("city"))}</div><div><label>State</label>{inp("state", p.get("state"))}</div>
<div><label>ZIP / postal code</label>{inp("postal_code", p.get("postal_code"))}</div><div><label>Country</label>{inp("country", p.get("country"))}</div>
<div><label>LinkedIn URL</label>{inp("linkedin", p.get("linkedin"))}</div><div><label>Website / portfolio</label>{inp("website", p.get("website"))}</div>
<div><label>GitHub</label>{inp("github", p.get("github"))}</div><div><label>Time zone</label>{inp("timezone", p.get("timezone"))}</div>
<div><label>Current or last employer</label>{inp("current_company", p.get("current_company"))}</div><div><label>Current or last title</label>{inp("current_title", p.get("current_title"))}</div>
<div><label>Years of experience</label>{inp("years_experience", p.get("years_experience"), "number")}</div><div><label>Notice period / start date</label>{inp("notice_period", p.get("notice_period"))}</div>
<div><label>Legally authorized to work in this country?</label>{yn("work_authorized", p.get("work_authorized"))}</div>
<div><label>Need visa sponsorship?</label>{yn("needs_sponsorship", p.get("needs_sponsorship"))}</div></div></div>

<details class="card"><summary><b>Optional: more job sources (free API keys)</b></summary>
<p class="mute">Adzuna covers jobs at local employers in any US city, which is the best source for on-site and hybrid roles.
Get a free key at developer.adzuna.com.</p>
<p><b>USAJOBS (US federal government jobs): {"On" if k.get("usajobs_enabled") and k.get("usajobs_key") else "Off"}.</b>
It needs a little extra setup: your own free API key. <a href="/usajobs">Set up USAJOBS</a></p><div class="grid">
<div><label>Adzuna app ID</label>{inp("adzuna_app_id", k.get("adzuna_app_id"))}</div><div><label>Adzuna app key</label>{inp("adzuna_app_key", k.get("adzuna_app_key"))}</div>
<div><label>The Muse key (optional, raises its rate limit)</label>{inp("themuse_key", k.get("themuse_key"))}</div></div></details>
<div class="btns"><button class="p">Save profile</button></div></form>"""
    return shell("My profile", body)


def usajobs_page(p, flash=""):
    """Step-by-step setup for the optional USAJOBS (federal jobs) search."""
    k = p.get("api_keys") or {}
    on = bool(k.get("usajobs_enabled"))
    ready = bool(k.get("usajobs_email") and k.get("usajobs_key"))
    status = ("On" if on and ready else "Off (add your key first)" if on else "Off")
    body = f"""{flash_html(flash)}
<div class="card"><h2 style="margin-top:0">Set up USAJOBS (federal government jobs)</h2>
<p>USAJOBS is the official site for US federal jobs. Searching it needs a little extra setup: <b>your own free API key</b>.
Each person who uses Job Hunter requests their own key; keys aren't shared. Your key is saved only in your
<code>my-data</code> folder on this computer, which is never uploaded to GitHub.</p>
<p><b>Status: {status}</b></p>
<ol>
<li><b>Request a key.</b> Open <a href="https://developer.usajobs.gov/apirequest/" target="_blank" rel="noopener">developer.usajobs.gov/apirequest</a>,
fill in your name and email, and submit. It's free.</li>
<li><b>Check your email.</b> USAJOBS emails you the key, usually within minutes. Check spam if it doesn't arrive.</li>
<li><b>Enter it below</b> with <b>the same email you used to request it</b>. USAJOBS checks that the two match.</li>
<li><b>Turn on USAJOBS search</b>, then click <b>Save</b>.</li>
<li><b>Click Test my key.</b> Job Hunter runs one small search and tells you whether USAJOBS accepted it.</li>
<li><b>Search for new jobs</b> from the Jobs page. Federal matches say "usajobs" next to the company. You apply on
USAJOBS itself, which signs you in with Login.gov; Job Hunter never submits anything for you.</li>
</ol>
<p class="mute">Pick a state under <b>Government jobs</b> in <a href="/settings">My profile</a> to also get federal
jobs located in that state.</p>
<form method="post" action="/usajobs"><div class="grid">
<div><label>Email you requested the key with</label><input type="email" name="usajobs_email" value="{esc(k.get("usajobs_email") or "")}"></div>
<div><label>USAJOBS API key</label><input type="password" name="usajobs_key" value="{esc(k.get("usajobs_key") or "")}" autocomplete="off"></div></div>
<div class="checks"><label><input type="checkbox" name="usajobs_enabled" value="1"{" checked" if on else ""}> Turn on USAJOBS search</label></div>
<div class="btns"><button class="p">Save</button></div></form>
<div class="btns">{post_btn("/usajobs/test", {}, "Test my key")}</div></div>"""
    return shell("USAJOBS setup", body, page="usajobs")


def apply_parsed(p, parsed, overwrite_empty_only):
    """Copy what the resume parser found into the profile."""
    for key in ("first_name", "last_name", "email", "phone", "linkedin", "github", "website", "city", "state",
                "postal_code", "current_title"):
        if parsed.get(key) and (not overwrite_empty_only or not p.get(key)):
            p[key] = parsed[key]
    if parsed.get("years_experience") and (not overwrite_empty_only or not p.get("years_experience")):
        p["years_experience"] = parsed["years_experience"]
    p["target_titles"] = list(dict.fromkeys((p.get("target_titles") or []) + parsed["target_titles"]))[:8]
    p["skills"] = list(dict.fromkeys((p.get("skills") or []) + parsed["skills"]))
    p["achievements"] = list(dict.fromkeys((p.get("achievements") or []) + parsed["achievements"]))[:15]
    s = p["search"]
    s["keywords"] = list(dict.fromkeys((s.get("keywords") or []) + parsed["search_keywords"]))[:8]
    if not s.get("location") and p.get("city"):
        s["location"] = ", ".join(x for x in (p.get("city"), p.get("state")) if x)
    return p


def save_settings_form(p, f):
    split_lines = lambda v: [x.strip() for x in (v or "").splitlines() if x.strip()]
    split_commas = lambda v: [x.strip() for x in (v or "").split(",") if x.strip()]
    num = lambda v, d=0: int(float(v)) if str(v or "").strip() else d
    for key in ("first_name", "last_name", "email", "phone", "city", "state", "postal_code", "country", "linkedin",
                "website", "github", "timezone", "current_company", "current_title", "notice_period",
                "work_authorized", "needs_sponsorship"):
        p[key] = (f.get(key) or [""])[0].strip()
    p["years_experience"] = num((f.get("years_experience") or [""])[0])
    p["target_titles"] = split_lines((f.get("target_titles") or [""])[0])
    p["skills"] = [sk.norm(x) for x in split_commas((f.get("skills") or [""])[0])]
    p["achievements"] = split_lines((f.get("achievements") or [""])[0])
    s = p["search"]
    s["keywords"] = split_lines((f.get("keywords") or [""])[0])
    s["exclude_words"] = split_commas((f.get("exclude_words") or [""])[0])
    s["workplace"] = [w for w in f.get("workplace", []) if w in ("remote", "hybrid", "onsite")] or ["remote"]
    s["location"] = (f.get("location") or [""])[0].strip()
    s["remote_country"] = ((f.get("remote_country") or ["US"])[0].strip() or "US").upper()
    s["radius_miles"] = num((f.get("radius_miles") or [""])[0], 30)
    try:
        if "pay_min" in f or "pay_max" in f:
            s["min_salary"], s["max_salary"] = payrange.read_pay_range(
                (f.get("pay_min") or [""])[0], (f.get("pay_max") or [""])[0], config.PAY_MAX)
        elif "min_salary" in f:
            s["min_salary"] = max(0, min(config.PAY_MAX, num((f.get("min_salary") or [""])[0])))
    except ValueError as e:
        p["_pay_error"] = str(e)  # keep the old range; the page says why
    s["max_age_days"] = num((f.get("max_age_days") or [""])[0], 30)
    s["min_match"] = num((f.get("min_match") or [""])[0], 40)
    g = (f.get("gov_state") or [""])[0].strip().upper()
    s["gov_state"] = g if g in US_STATES else ""
    for key in ("adzuna_app_id", "adzuna_app_key", "themuse_key"):     # USAJOBS has its own page: /usajobs
        p.setdefault("api_keys", {})[key] = (f.get(key) or [""])[0].strip()
    return p


# --------------------------------------------------------------------------- job list / job page

def ago(iso):
    if not iso:
        return ""
    try:
        d = dt.datetime.fromisoformat(iso)
    except ValueError:
        return ""
    days = (dt.datetime.now(dt.timezone.utc) - (d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc))).days
    return "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"


def nice_date(iso):
    """'2026-12-01' -> 'Tue, Dec 1'."""
    try:
        d = dt.date.fromisoformat(iso or "")
    except ValueError:
        return iso or ""
    return f"{d:%a}, {d:%b} {d.day}"


def stage_text(r):
    """'Interview 2 · next Tue, Dec 1' for jobs you're interviewing for."""
    if r["status"] != "interview":
        return ""
    bits = [r["interview_stage"] or INTERVIEW_STAGES[1]]
    if r["next_interview"]:
        bits.append("next " + nice_date(r["next_interview"]))
    return " · ".join(bits)


def track_line(r):
    """'Applied 9 days ago · follow-up due' for jobs you've applied to."""
    bits = []
    if stage_text(r):
        bits.append(stage_text(r))
    if r["applied_at"]:
        bits.append("Applied " + ago(r["applied_at"]))
    if r["interview_at"]:
        bits.append("interview " + ago(r["interview_at"]))
    if r["followed_up_at"]:
        bits.append("followed up " + ago(r["followed_up_at"]))
    elif r["status"] == "applied" and r["applied_at"]:
        try:
            days = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(r["applied_at"])).days
        except (ValueError, TypeError):
            days = 0
        if days >= insights.FOLLOW_UP_DAYS:
            return " · ".join(bits) + ' · <span class="due">follow-up due</span>'
    return esc(" · ".join(bits))


TURN_DOWN_ASK = ("Mark this job as turned down? Use this when you withdraw or say no to an offer. "
                 "Undo is on the Progress page.")


def turn_down_btn(f):
    return post_btn("/action", dict(f, do="declined"), "I turned it down", confirm=TURN_DOWN_ASK)


def status_buttons(r, f):
    st = r["status"]
    if st == "applied":
        acts = [post_btn("/action", dict(f, do="interview"), "Got an interview", True)]
        if not r["followed_up_at"]:
            acts.append(post_btn("/action", dict(f, do="followed"), "I followed up"))
        return acts + [company_notes_link(r), people.link(db(), r), post_btn("/action", dict(f, do="rejected"), "Mark rejected"), turn_down_btn(f)]
    if st == "interview":
        return [post_btn("/action", dict(f, do="nextround"), "Next round", True),
                post_btn("/action", dict(f, do="prevround"), "Back a round"), stage_quick(r, f.get("back", "/")),
                people.calendar_buttons(r), company_notes_link(r), people.link(db(), r),
                post_btn("/action", dict(f, do="offer"), "Got an offer"),
                post_btn("/action", dict(f, do="rejected"), "Mark rejected"), turn_down_btn(f)]
    if st == "offer":
        return [company_notes_link(r), people.link(db(), r), turn_down_btn(f), post_btn("/action", dict(f, do="new"), "Move back to New")]
    if st == "declined":
        return [company_notes_link(r), post_btn("/action", dict(f, do="applied"), "Undo: back to Applied")]
    if st == "ghosted":
        return [post_btn("/action", dict(f, do="interview"), "They replied: interview", True),
                post_btn("/action", dict(f, do="rejected"), "Rejected"), turn_down_btn(f),
                post_btn("/action", dict(f, do="new"), "Move back to New")]
    if st == "rejected":
        return [post_btn("/action", dict(f, do="applied"), "Undo"), post_btn("/action", dict(f, do="new"), "Move back to New")]
    return [post_btn("/action", dict(f, do="new"), "Move back to New")]


def list_page(p, status, wp="", min_fit=0, sort="match", flash="", miss="", fresh=False, age=None, kw=""):
    con = db()
    insights.mark_ghosted(con)
    counts = {s: con.execute("SELECT COUNT(*) FROM jobs WHERE status=?", (s,)).fetchone()[0] for s in STATUSES}
    q, args = "SELECT * FROM jobs WHERE status=?", [status]
    if wp:
        q += " AND workplace=?"
        args.append(wp)
    if min_fit:
        q += " AND fit>=?"
        args.append(min_fit)
    if miss:
        q += " AND missing LIKE ?"
        args.append('%' + json.dumps(miss) + '%')
    cutoff = week.new_cutoff()
    if fresh:
        q += " AND first_seen >= ?"
        args.append(cutoff)
    n_new = con.execute("SELECT COUNT(*) FROM jobs WHERE status='new' AND first_seen >= ?", (cutoff,)).fetchone()[0]
    q += " ORDER BY " + ("fit DESC, score DESC" if sort == "fit" else "score DESC, fit DESC") + " LIMIT 1000"
    rows = con.execute(q, args).fetchall()
    # Posted within: New and Saved show recent posts only (default 7 days, "posted_within_days" in the profile).
    if age is None:
        age = freshness.days_from(p.get("posted_within_days"), freshness.DEFAULT_DAYS)
    use_age = status in ("new", "saved")
    older = 0
    if use_age:
        kept = [r for r in rows if freshness.within(r, age)]
        older, rows = len(rows) - len(kept), kept
    terms = keyword_terms(kw)
    if terms:          # keywords: any of the comma-separated words in the title, company or location
        rows = [r for r in rows if any(t in " ".join(str(r[c] or "") for c in ("title", "company", "location")).lower()
                                       for t in terms)]
    days_of = lambda r: freshness.age(r)[0]
    if sort == "fresh":
        rows = sorted(rows, key=lambda r: (days_of(r) if days_of(r) is not None else 999, -r["score"]))
    elif sort == "now":
        rows = sorted(rows, key=lambda r: (freshness.apply_now(r["score"], days_of(r)), r["score"]), reverse=True)
    link = lambda **a: "/?" + urllib.parse.urlencode({k: v for k, v in dict(
        dict(s=status, wp=wp, fit=min_fit or "", sort=sort if sort != "match" else "", miss=miss,
             new="1" if fresh else "", age=str(age), q=kw), **a).items() if v})
    nav = "".join(f'<a class="{"on" if s == status else ""}" href="{link(s=s)}">{status_label(s)} ({counts[s]})</a>'
                  for s in STATUSES)
    filt = ('<div class="filters" data-tour="filters"><section><h3 class="sec">Workplace Setup</h3><nav>'
            + "".join(f'<a class="{"on" if v == wp else ""}" href="{link(wp=v)}">{lab}</a>'
                      for v, lab in (("", "All"), ("remote", "Remote"), ("hybrid", "Hybrid"), ("onsite", "On-site")))
            + '</nav></section><section><h3 class="sec">Job Fit</h3><nav>'
            + "".join(f'<a class="{"on" if v == min_fit else ""}" href="{link(fit=v)}">{lab}</a>'
                      for v, lab in ((0, "Any"), (35, "Fair+"), (55, "Good+"), (75, "Strong")))
            + '<span class="lab">Sort by:</span>'
            + "".join(f'<a class="{"on" if k == sort else ""}" href="{link(sort=k)}">{lab}</a>'
                      for k, lab in (("match", "Match"), ("fit", "Fit"), ("fresh", "Freshest"), ("now", "Apply now")))
            + "</nav>" + keyword_form(link, status, wp, min_fit, sort, age, miss, kw) + "</section></div>")
    if use_age:
        filt = ('<section data-tour="posted-within"><h3 class="sec">Posted within</h3><nav>'
                + "".join(f'<a class="{"on" if d == age else ""}" href="{link(age=str(d))}">{lab}</a>'
                          for d, lab in freshness.CHOICES)
                + (f'<span class="lab">{older} older job{"s" if older != 1 else ""} hidden</span>' if older else "")
                + f'</nav><p class="mute">{freshness.HELP}</p></section>' + filt)
    if miss:
        filt += (f'<p class="mute">Showing jobs that ask for <b>{esc(sk.display(miss))}</b>, which isn\'t on your '
                 f'resume. <a href="{link(miss="")}">Show all</a></p>')
    if fresh:
        filt += f'<p class="mute">Showing only jobs found in the last 24 hours. <a href="{link(new="")}">Show all</a></p>'
    back = link()
    dups, seen_on = stats.dup_index(con, company_key), stats.sighting_counts(con)
    cards = []
    for r in rows:
        f = {"id": r["id"], "back": back}
        acts = []
        if status in ("new", "saved"):
            acts += [post_btn("/action", dict(f, do="fill"), "Pre-fill application", True),
                     f'<a class="b" href="{esc(r["apply_url"])}" target="_blank" rel="noopener">Open listing</a>',
                     post_btn("/action", dict(f, do="applied"), "Mark applied")]
            if status == "new":
                acts.append(post_btn("/action", dict(f, do="saved"), "Save for later"))
            acts.append(post_btn("/action", dict(f, do="skipped"), "Skip"))
        else:
            acts += status_buttons(r, f)
        if status in ("new", "saved"):
            acts.append(people.link(con, r))
        acts.append(remove_btn(r, f))
        sal = salary_str(r)
        newtag = '<span class="newbadge" title="Found in the last 24 hours">New</span>' if week.is_new(r["first_seen"]) else ""
        gpill = ghost.pill(ghost.rate(r)) if status in ("new", "saved", "applied", "ghosted") else ""
        gpill += stats.pill(r, dups, seen_on, company_key)
        missing = json.loads(r["missing"] or "[]")
        wp_label = {"remote": "Remote", "hybrid": "Hybrid", "onsite": "On-site"}.get(r["workplace"], "")
        cards.append(f"""<div class="card" data-tour="card"><div class="row"><div>
<div class="t">{newtag}<a href="/job?id={urllib.parse.quote(r['id'])}">{esc(r['title'])}</a><span class="pill">{wp_label}</span>{freshness.tag(r)}{gpill}</div>
<div class="mute">{esc(r['company'])} · {esc(r['location'] or '')}{' · ' + sal if sal else ''} · {esc(r['source'])}</div>
<div class="why">{esc(r['reasons'] or '')}</div>
{f'<div class="why">{track_line(r)}</div>' if r['applied_at'] or r['interview_at'] else ''}
{f'<div class="why">Missing: {esc(", ".join(sk.display(m) for m in missing[:8]))}</div>' if missing else ''}</div>
<span class="score tip-r" tabindex="0" data-tip="Match: how well the job fits what you're looking for (title, skills, pay, location). Fit: how much of the listing's skill list is on your resume.">Match {r['score']} · Fit {r['fit']}{f' · <span class="an">Apply now {freshness.apply_now(r["score"], days_of(r))}</span>' if sort in ("fresh", "now") else ''}</span></div>
<div class="btns" data-tour="card-actions">{''.join(acts)}</div></div>""")
    if not cards:
        cards.append('<p class="mute">Nothing here yet. Click <b>Search for new jobs</b>.</p>' if status == "new"
                     else '<p class="mute">Nothing here yet.</p>')
    running = SEARCH["running"]
    search_box = (f'<div class="card"><b>Search progress</b><div class="log">'
                  f'{esc(chr(10).join(SEARCH["log"][-12:]))}</div></div>') if running else (
        '<p class="mute">Searches for: '
        + esc(", ".join((p["search"].get("keywords") or p.get("target_titles") or [])[:6]) or "nothing yet: add job titles in My profile")
        + ". Change this in My profile.</p>")
    add = """<details class="card" data-tour="add"><summary><b>Add a job you found yourself</b></summary>
<p class="mute">Paste the link and click Add job. Job Hunter reads the title, company, location, pay and
description from the posting. Greenhouse, Lever and Ashby links always work; most other career sites do too.
If a site can't be read, fill in the details below yourself.</p>
<form method="post" action="/add"><label>Link to the job posting</label><input type="text" name="url" required>
<details><summary class="mute">Enter the details yourself (optional)</summary>
<div class="grid"><div><label>Job title</label><input type="text" name="title"></div>
<div><label>Company</label><input type="text" name="company"></div>
<div><label>Location</label><input type="text" name="location"></div></div>
<label>Job description (it improves the Fit rating and cover letter)</label><textarea name="description"></textarea></details>
<div class="btns"><button class="p">Add job</button></div></form></details>"""
    body = (f"{flash_html(flash)}{stats.monday_banner()}{search_box}{top_box(p, con, n_new, back)}<p class='mute'><b>Match</b> = how well the job fits what you're "
            "looking for (title, skills, pay, location). <b>Fit</b> = how many of the listing's skills are on your "
            f"resume (<a href='/how'>how scoring works</a>). Pre-fill opens the application with your details filled in; you check it and click Submit.</p>"
            f"<section class=\"status\" data-tour=\"tabs\"><h3 class=\"sec\">Job Status</h3><nav>{nav}</nav></section>"
            f"{backup.bar(config.home(), back, fmt_range)}{filt}{''.join(cards)}{add}{STAGE_LIST}")
    return shell("Job Hunter", body, refresh=running)


def keyword_terms(kw):
    return [t.strip().lower() for t in re.split(r"[,;]", kw or "") if t.strip()]


def keyword_form(link, status, wp, min_fit, sort, age, miss, kw):
    """Keywords box under Job Fit: keeps the other filters as hidden fields."""
    keep = "".join(f'<input type="hidden" name="{k}" value="{esc(str(v))}">'
                   for k, v in (("s", status), ("wp", wp), ("fit", min_fit), ("sort", sort if sort != "match" else ""),
                                ("age", "" if age is None else str(age)), ("miss", miss)) if v not in ("", None, 0))
    return (f'<form method="get" action="/" class="kw" role="search">{keep}'
            f'<input class="in" type="text" name="q" value="{esc(kw)}" placeholder="Keywords, e.g. help desk, IT support" '
            f'aria-label="Keywords: show jobs whose title, company or location has any of these words">'
            f'<button>Filter</button>' + (f' <a href="{link(q="")}">Clear</a>' if kw else "") + "</form>")


def fmt_range(lo, hi):
    lo, hi = int(lo or 0), int(hi or 0)
    if lo and hi:
        return f"${lo:,} to ${hi:,}"
    return f"${lo:,}+" if lo else (f"up to ${hi:,}" if hi else "any")


_SCHED = {"at": 0.0, "value": None}


def morning_time():
    """The morning search time from Windows Task Scheduler, checked at most once a minute."""
    import time
    if time.time() - _SCHED["at"] > 60:
        _SCHED.update(at=time.time(), value=week.scheduled_time())
    return _SCHED["value"]


def morning_args():
    """What the daily task runs: main.py morning, for this person's data folder."""
    return [os.path.join(config.APP_DIR, "main.py"), "--home", config.home(), "morning"]


def top_box(p, con, n_new, back):
    """Top of the Jobs page: new since yesterday, the weekly goal, and the morning search switch."""
    sched = morning_time()
    applied = [r[0] for r in con.execute("SELECT applied_at FROM jobs WHERE applied_at IS NOT NULL")]
    cron = "" if os.name == "nt" else week.cron_line(morning_args(), config.APP_DIR, "07:00")
    return (week.new_line(n_new, "/?s=new&new=1", week.last_run(config.path("last_search.json")), sched)
            + week.goal_card(applied, week.goal(p), back) + week.morning_form(sched, cron))


STAGE_LIST = ('<datalist id="stages">' + "".join(f'<option value="{esc(x)}">' for x in STAGE_SUGGESTIONS)
              + "</datalist>")


def company_notes_link(r, con=None):
    """'Company notes (3)' on list cards, linking to the notes on the job page."""
    n = count_company_notes(con or db(), r["company"])
    return (f'<a class="b" href="/job?id={urllib.parse.quote(r["id"])}#company-notes">'
            f'Company notes{f" ({n})" if n else ""}</a>')


def note_date(iso):
    """When a note was saved, as a local date like 'Mon, Nov 30'."""
    try:
        return nice_date(dt.datetime.fromisoformat(iso).astimezone().date().isoformat())
    except (TypeError, ValueError):
        return ""


def company_notes_card(con, r, back):
    """Running notes about the company: research, people you met, what each round covered."""
    rows = company_notes(con, r["company"])
    stage = ((r["interview_stage"] or INTERVIEW_STAGES[1]) if r["status"] == "interview"
             else "Before interviews" if r["status"] == "applied" else "")
    items = "".join(
        f'<div class="card"><div class="mute">{esc(note_date(n["created"]))}'
        f'{" · " + esc(n["stage"]) if n["stage"] else ""}</div>'
        f'<div style="white-space:pre-wrap;margin:6px 0">{esc(n["note"] or "")}</div>'
        f'<form method="post" action="/cnote/delete" onsubmit="return confirm(\'Delete this note?\')">'
        f'<input type="hidden" name="id" value="{esc(r["id"])}"><input type="hidden" name="nid" value="{n["id"]}">'
        f'<input type="hidden" name="back" value="{esc(back)}#company-notes"><button>Delete note</button></form></div>'
        for n in rows)
    return (f'<div class="card" id="company-notes" data-tour="company-notes"><b>What you\'ve learned about '
            f'{esc(r["company"] or "this company")}</b> <span class="mute">(kept from one round to the next, and '
            f'shared by every job at this company)</span>'
            f'<form method="post" action="/cnote/add"><input type="hidden" name="id" value="{esc(r["id"])}">'
            f'<input type="hidden" name="back" value="{esc(back)}#company-notes">'
            f'<textarea name="note" placeholder="Products, culture, people you spoke with, questions they asked, '
            f'what to prepare next time"></textarea>'
            f'<label>Round</label><input type="text" class="round" name="stage" list="stages" maxlength="40" '
            f'value="{esc(stage)}"><div class="btns"><button class="p">Add note</button></div></form>'
            f'{items or "<p class=mute>No notes yet.</p>"}</div>')


def stage_quick(r, back):
    """Small 'Round: [___] Set round' box on list cards, to type any round directly."""
    return (f'<form class="inline" method="post" action="/stage"><input type="hidden" name="id" value="{esc(r["id"])}">'
            f'<input type="hidden" name="back" value="{esc(back)}">'
            f'<input type="text" class="round" name="stage" list="stages" maxlength="40" '
            f'value="{esc(r["interview_stage"] or "")}" aria-label="Interview round">'
            f'<button>Set round</button></form>')


def stage_card(r, back):
    """The Interviews card: round, next interview date and notes."""
    if r["status"] not in ("applied", "interview", "offer"):
        return ""
    cur = (r["interview_stage"] or INTERVIEW_STAGES[1]) if r["status"] == "interview" else (r["interview_stage"] or "")
    return (f'<div class="card" data-tour="interviews"><b>Interviews</b> <span class="mute">(type or pick the round '
            f"you're at, e.g. Interview 4 or Panel; setting one moves this job to Interview. Add the date of your next "
            f'one so it shows on your lists)</span>'
            f'<form method="post" action="/stage"><input type="hidden" name="id" value="{esc(r["id"])}">'
            f'<input type="hidden" name="back" value="{esc(back)}"><input type="hidden" name="full" value="1">'
            f'<label>Round</label><input type="text" name="stage" list="stages" maxlength="40" '
            f'value="{esc(cur)}" placeholder="e.g. Interview 2">'
            f'<label>Next interview</label><input type="date" name="next" value="{esc(r["next_interview"] or "")}">'
            f'<div class="grid"><div><label>Time</label><input type="time" name="ntime" '
            f'value="{esc(people.clean_time(r["next_interview_time"] or ""))}"></div>'
            f'<div><label>Length</label><select name="mins">'
            + "".join(f'<option value="{m}"{" selected" if str(m) == str(r["interview_minutes"] or 60) else ""}>{m} min</option>'
                      for m in (15, 30, 45, 60, 90, 120, 180, 240))
            + f'</select></div></div>'
            f'<label>Notes (who you met, what they asked, what to prepare)</label>'
            f'<textarea name="notes">{esc(r["interview_notes"] or "")}</textarea>'
            f'<div class="btns"><button class="p">Save</button>{people.calendar_buttons(r)}'
            f'<span class="mute" style="align-self:center">Save first, then Add to calendar. No time = an all-day event.</span>'
            f'</div></form></div>')


def job_page(p, job_id, flash=""):
    con = db()
    r = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not r:
        return shell("Not found", "<p>Job not found. <a href='/'>Back</a></p>")
    back = f"/job?id={urllib.parse.quote(job_id)}"
    f = {"id": job_id, "back": back}
    matched = [sk.display(x) for x in json.loads(r["matched"] or "[]")]
    missing = [sk.display(x) for x in json.loads(r["missing"] or "[]")]
    flags = json.loads(r["flags"] or "[]")
    resumes = p.get("resumes") or []
    rname = resumes[r["resume"]]["label"] if resumes and r["resume"] < len(resumes) else "none"
    body = f"""<p><a href="/?s={r['status']}">&larr; Back</a></p>{flash_html(flash)}
<h1>{esc(r['title'])}</h1><p class="mute">{esc(r['company'])} · {esc(r['location'] or '')} · {esc(r['workplace'] or '')} ·
{salary_str(r) or 'pay not listed'} · status: {status_label(r['status'])}{esc(' (' + stage_text(r) + ')') if stage_text(r) else ''}</p>
<div class="btns" data-tour="job-actions">{post_btn('/action', dict(f, do='fill'), 'Pre-fill application', True)}
<a class="b" href="{esc(r['apply_url'])}" target="_blank" rel="noopener">Open listing</a>
{post_btn('/action', dict(f, do='applied'), 'Mark applied')}{post_btn('/action', dict(f, do='regen'), 'Rewrite cover letter')}
{post_btn('/action', dict(f, do='skipped', back='/'), 'Skip')}{turn_down_btn(f) if r['status'] in ('applied', 'interview', 'offer', 'ghosted') else ''}{remove_btn(r, dict(f, back='/'))}</div>
<div class="card" data-tour="scores"><b>Match {r['score']}/100</b> <span class="mute">{esc(r['reasons'] or '')}</span><br>
<b>Fit {r['fit']}/100 ({esc(r['fit_label'] or '')})</b> <span class="mute">share of this listing's skills that are on your resume</span><br>
<b>You have:</b> {esc(", ".join(matched) or "none of the skills it lists")}<br>
<b>Missing:</b> {esc(", ".join(missing) or "nothing it lists")}
{('<br><b>Watch:</b> ' + esc("; ".join(flags))) if flags else ''}<br><b>Resume used:</b> {esc(rname)}
<br><a href="/how">How scoring works</a> · <a href="/skills/pick">Have a missing skill? Tick it in your skills</a></div>
{stage_card(r, back)}{company.card(con, company_key(r['company']), r['company'], job_id)}{job_drafts(p, con, r)}{people.card(con, r, back)}{company_notes_card(con, r, back)}{ghost.card(ghost.rate(r))}{stats.dup_card(con, r, company_key, status_label)}{STAGE_LIST}
<div class="card" data-tour="letter"><b>Cover letter</b> <span class="mute">(edit and save; pre-fill uses this text)</span>
<form method="post" action="/letter"><input type="hidden" name="id" value="{esc(job_id)}">
<textarea class="letter" name="letter">{esc(r['cover_letter'] or '')}</textarea>
<div class="btns"><button class="p">Save letter</button></div></form></div>
<div class="card"><b>Job description</b><pre>{esc(r['description'] or '')}</pre></div>"""
    return shell(r["title"], body, page="job")


def job_drafts(p, con, r):
    """Thank-you and follow-up drafts, resume tailoring hints and likely interview questions for this job."""
    from .store import resume_texts
    texts = resume_texts(p)
    rt = texts[r["resume"]][1] if texts and 0 <= (r["resume"] or 0) < len(texts) else ""
    gap = {"matched": json.loads(r["matched"] or "[]"), "missing": json.loads(r["missing"] or "[]")}
    return drafts.job_cards(r, people.for_company(con, company_key(r["company"])), p, gap, rt, sk.SYNONYMS, sk.display)


# --------------------------------------------------------------------------- skills / progress / answers

def skill_pick_body(p, flash="", next_url=""):
    from .store import resume_texts
    texts = [t for _, t in resume_texts(p)]
    found = []
    for t in texts:
        found += parse_resume(t)["skills"]
    rows = db().execute("SELECT missing FROM jobs WHERE status != 'skipped'").fetchall()
    secs = skillpick.sections(p.get("skills") or [], found, " ".join(texts).lower(), skillpick.asked_counts(rows))
    return skillpick.page_body(secs, flash_html(flash), next_url)


def skill_pick_page(p, flash=""):
    return shell("My skills checklist", skill_pick_body(p, flash), page="pick")


SCOPES = {"active": ("Jobs you haven't skipped", "status != 'skipped'"),
          "good": ("Good matches (Match 60+)", "status != 'skipped' AND score >= 60"),
          "all": ("Every job found", "1=1")}


def learn_mark(p, skill, mark):
    """Learning / Done marks for the study plan, saved in learning.json. Done ticks the skill in your skills
    checklist (so it counts for Match and Fit); undoing Done takes it back off."""
    skill = sk.norm(skill)
    if not skill or skill not in sk.ALL_TERMS:
        return "Unknown skill."
    path = config.path("learning.json")
    marks = learn.load_marks(path)
    old = marks.get(skill)
    if mark in ("learning", "done"):
        marks[skill] = mark
    else:
        marks.pop(skill, None)
    learn.save_marks(path, marks)
    skills = [sk.norm(x) for x in p.get("skills") or []]
    if mark == "done":
        if skill not in skills:
            p["skills"] = skills + [skill]
            config.save_profile(p)
            rescore(p)
        return (f"Marked {sk.display(skill)} as done. It's ticked in your skills checklist and now counts toward "
                "Match and Fit. Add it to your resume too.")
    if old == "done" and skill in skills:
        p["skills"] = [x for x in skills if x != skill]
        config.save_profile(p)
        rescore(p)
        return f"Took {sk.display(skill)} back off your skills."
    return f"Marked {sk.display(skill)} as learning." if mark == "learning" else f"Stopped tracking {sk.display(skill)}."


def skills_page(p, scope="active", days=0, flash=""):
    con = db()
    label, where = SCOPES.get(scope, SCOPES["active"])
    q, args = f"SELECT title, missing, matched, flags, fit FROM jobs WHERE {where}", []
    if days:
        q += " AND first_seen >= ?"
        args.append((dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).isoformat())
    rows = con.execute(q, args).fetchall()
    targets = p.get("target_titles") or []
    hm = insights.heatmap(rows, targets)
    link = lambda **kw: "/skills?" + urllib.parse.urlencode(
        {k: v for k, v in dict(dict(scope=scope, days=days or ""), **kw).items() if v})
    filt = ('<nav data-tour="skill-filters"><span class="lab">Jobs:</span>'
            + "".join(f'<a class="{"on" if k == scope else ""}" href="{link(scope=k)}">{esc(v[0])}</a>'
                      for k, v in SCOPES.items())
            + '<span class="lab">Found in:</span>'
            + "".join(f'<a class="{"on" if d == days else ""}" href="{link(days=d)}">{lab}</a>'
                      for d, lab in ((0, "Any time"), (30, "Last 30 days"), (7, "Last 7 days")))
            + "</nav>")
    intro = ("<p class='mute'>The skills job listings ask for that aren't on your resume, by the kind of role. "
             "Each cell is the share of that role's jobs asking for the skill; darker means more jobs. Click a "
             "skill to see those jobs. If you already have a skill, tick it in <a href='/skills/pick'>your skills checklist</a>; "
             "if not, the top of this chart is what to learn next. The <a href='#study'><b>study plan</b></a> below lists "
             "free courses and certifications for each one.</p>")
    if not rows or not hm["skills"]:
        return shell("Skills heat map", flash_html(flash) + intro + filt
                     + '<p class="mute">No missing skills to show yet. Find some jobs first.</p>')
    head = ('<tr><th class="role">Role (jobs)</th>'
            + "".join(f'<th class="sk"><a href="/?s=new&miss={urllib.parse.quote(sname)}">{esc(sk.display(sname))}</a>'
                      f' ({n})</th>' for sname, n in hm["skills"]) + "</tr>")
    body_rows = []
    role_n, shown = dict(hm["roles"]), {sname for sname, _ in hm["skills"]}
    peak = max([100 * c / role_n[r] for (r, sname), c in hm["cells"].items() if sname in shown] or [1])
    for role, n in hm["roles"]:
        tds = []
        for sname, _ in hm["skills"]:
            c = hm["cells"].get((role, sname), 0)
            pct = round(100 * c / n) if n else 0
            shade = 0 if not c else 10 + round(75 * pct / peak)
            style = f' style="background:color-mix(in srgb,var(--warn) {shade}%,var(--card))"' if c else ""
            tds.append(f'<td{style} title="{c} of {n} {esc(role)} jobs ask for {esc(sk.display(sname))}">'
                       f'<a href="/?s=new&miss={urllib.parse.quote(sname)}">{f"{pct}%" if c else ""}</a></td>')
        body_rows.append(f'<tr><th class="role">{esc(role)} ({n})</th>{"".join(tds)}</tr>')
    table = f'<div class="card scroll" data-tour="heat"><table class="heat">{head}{"".join(body_rows)}</table></div>'
    top = ", ".join(f"{sk.display(sname)} ({n} jobs)" for sname, n in hm["skills"][:3])
    gaps = [{"matched": json.loads(r["matched"] or "[]"), "missing": json.loads(r["missing"] or "[]"),
             "flags": json.loads(r["flags"] or "[]"), "fit": r["fit"] or 0} for r in rows]
    study = (impact.section(gaps, learn, sk.display, lambda s: "/?s=new&miss=" + urllib.parse.quote(s))
             + learn.section(gaps, sk.display, learn.load_marks(config.path("learning.json")), link() + "#study", len(rows)))
    return shell("Skills heat map", f"{flash_html(flash)}{intro}{filt}<p><b>Missing most often:</b> {esc(top)}</p>{table}"
                 f"<p class='mute'>Based on {len(rows)} jobs. Roles come from the job titles in your profile; "
                 f"jobs that don't fit one are under Other.</p>{study}")


def offer_jobs():
    """Jobs you might get an offer from, for "Start from a job" on the Offer Evaluation page."""
    return db().execute("SELECT id, company, title, status FROM jobs WHERE status IN ('offer','interview','applied') "
                        "ORDER BY CASE status WHEN 'offer' THEN 0 WHEN 'interview' THEN 1 ELSE 2 END, updated DESC LIMIT 60").fetchall()


def offers_post(path, form):
    """Offer Evaluation form posts. Returns the message to show."""
    form = {k: v[0] for k, v in form.items()}
    home = config.home()
    data = offers.load(home)
    s, items = data["settings"], data["offers"]
    oid = form.get("oid", "")
    old = next((o for o in items if o["id"] == oid), None)
    if path == "/offers/settings":
        s["home"] = form.get("home", "").strip()[:120]
        s["gas_area"] = form.get("gas_area") if form.get("gas_area") in offers.GAS_AREAS else s["gas_area"]
        price = offers.num(form.get("gas_price"), s["gas_price"], 0.5, 15)
        if abs(price - s["gas_price"]) > 0.004:
            s.update(gas_price=price, gas_source="typed", gas_date="")
        s["mpg"] = offers.num(form.get("mpg"), s["mpg"], 5, 150)
        s["wear"] = offers.num(form.get("wear"), s["wear"], 0, 2)
        s["holidays"] = offers.num(form.get("holidays"), s["holidays"], 0, 30)
        msg = "Settings saved."
    elif path == "/offers/gas":
        try:
            price, week_of = offers.fetch_gas(s["gas_area"])
        except Exception as e:
            return f"Couldn't get the gas price ({str(e)[:120]}). You can type it in instead."
        s.update(gas_price=price, gas_date=week_of, gas_source="eia")
        msg = f"Gas price updated: ${price:.2f} a gallon in {s['gas_area']} (week of {week_of})."
    elif path == "/offers/save":
        o = offers.offer_from_form(form, old)
        j = db().execute("SELECT * FROM jobs WHERE id=?", (form["from_job"],)).fetchone() if form.get("from_job") and not old else None
        if j:
            o["job_id"] = j["id"]
            o["company"] = form.get("company") or j["company"] or "Offer"
            o["title"] = form.get("title") or j["title"] or ""
            o["location"] = form.get("location") or j["location"] or ""
            if not o["base"] and (j["salary_max"] or j["salary_min"]):
                o["base"] = float(j["salary_max"] or j["salary_min"])
            if not form.get("office_days"):
                o["office_days"] = {"onsite": 5, "hybrid": 2}.get(j["workplace"] or "", 0)
        if old:
            items[items.index(old)] = o
            msg = f"Saved {o['company']}."
        else:
            items.append(o)
            msg = f"Added {o['company']}." + (" Pay and office days came from the listing; check them against the offer." if j else "")
    elif path == "/offers/delete":
        if old:
            items.remove(old)
        msg = "Offer deleted."
    elif path == "/offers/distance":
        if not old:
            return "That offer no longer exists."
        if not (s.get("home") and old.get("location")):
            return "Add your home town in settings and the office address on the offer first."
        try:
            miles, minutes = offers.drive(s["home"], old["location"])
        except Exception as e:
            return f"Couldn't look up the distance ({str(e)[:120]}). You can type the miles and minutes in instead."
        old.update(miles=miles, minutes=minutes)
        msg = f"{old['company']}: {miles:g} miles, about {minutes} minutes each way without traffic."
    else:
        return "Unknown action."
    try:
        offers.save(home, data)
    except OSError as e:
        return f"Couldn't save: {e}"
    return msg


def digest_threshold(p):
    return int((p.get("search") or {}).get("min_match") or 40)


def digest_fit(r):
    return r["fit"]


def digest_page(p, flash=""):
    return shell("Morning digest", digest.page(config.home(), db(), p, digest_threshold(p), digest_fit, salary_str, flash),
                 page="digest")


def progress_page(p, flash=""):
    con = db()
    insights.mark_ghosted(con)
    fn = insights.funnel(con)
    stages = [("Applied", fn["applied"]), ("Heard back", fn["replied"]), ("Interview", fn["interview"]),
              ("Offer", fn["offer"]), ("Rejected", fn["rejected"]), ("Turned down", fn["declined"])]
    top = max(fn["applied"], 1)
    bars = "".join(f'<div class="frow"><div>{lab}</div><div><div class="{cls}" style="width:{round(100 * n / top)}%">'
                   f'</div></div><div><b>{n}</b>{f" <span class=mute>({round(100 * n / top)}%)</span>" if fn["applied"] and lab != "Applied" else ""}</div></div>'
                   for lab, n, cls in ((lab, n, {"Rejected": "bar rej", "Turned down": "bar dec"}.get(lab, "bar")) for lab, n in stages))
    due = insights.follow_ups_due(con)
    due_html = "".join(
        f'<div class="card row"><div><div class="t"><a href="/job?id={urllib.parse.quote(r["id"])}">{esc(r["title"])}</a></div>'
        f'<div class="mute">{esc(r["company"])} · applied {d} days ago</div></div><div class="btns">'
        f'<a class="b" href="{esc(r["url"])}" target="_blank" rel="noopener">Open listing</a>'
        f'{drafts.link(r["id"], "followup-draft", "Draft a check-in")}'
        f'{post_btn("/action", {"id": r["id"], "do": "followed", "back": "/progress"}, "I followed up", True)}'
        f'{post_btn("/action", {"id": r["id"], "do": "interview", "back": "/progress"}, "Got an interview")}'
        f'{post_btn("/action", {"id": r["id"], "do": "rejected", "back": "/progress"}, "Mark rejected")}{turn_down_btn({"id": r["id"], "back": "/progress"})}</div></div>'
        for r, d in due)
    due_ids = {r["id"] for r, _ in due}
    act = lambda r, do, label, primary=False: post_btn("/action", {"id": r["id"], "do": do, "back": "/progress"},
                                                         label, primary)
    when = lambda iso: ago(iso) or "date unknown"
    waiting = [r for r in con.execute("SELECT * FROM jobs WHERE status='applied' ORDER BY applied_at DESC").fetchall()
               if r["id"] not in due_ids]
    waiting_html = (f'<h2 data-tour="waiting">Waiting to hear back ({len(waiting)})</h2>'
                    '<p class="mute">Applications you haven\'t heard back on yet. When a company turns you down, click '
                    '<b>Mark rejected</b> to move the job to your Rejected list. If you withdraw or say no to an offer, click '
                    '<b>I turned it down</b>.</p>'
                    + ("".join(
                        f'<div class="card row"><div><div class="t"><a href="/job?id={urllib.parse.quote(r["id"])}">'
                        f'{esc(r["title"])}</a></div><div class="mute">{esc(r["company"])} · applied '
                        f'{when(r["applied_at"])}</div></div><div class="btns">'
                        f'{act(r, "interview", "Got an interview", True)}{act(r, "rejected", "Mark rejected")}'
                        f'{turn_down_btn({"id": r["id"], "back": "/progress"})}</div></div>'
                        for r in waiting) or '<p class="mute">Nothing else waiting.</p>'))
    interviewing = con.execute("SELECT * FROM jobs WHERE status='interview' "
                               "ORDER BY next_interview IS NULL, next_interview, interview_at DESC").fetchall()
    interviews_html = (f'<h2 data-tour="interviewing">Interviewing ({len(interviewing)})</h2>'
                       '<p class="mute">Jobs you\'re interviewing for, soonest interview first. Click <b>Next round</b> '
                       'after each interview, and add the date of the next one on the job page.</p>'
                       + ("".join(
                           f'<div class="card row"><div><div class="t"><a href="/job?id={urllib.parse.quote(r["id"])}">'
                           f'{esc(r["title"])}</a></div><div class="mute">{esc(r["company"])} · '
                           f'{esc(stage_text(r))}</div></div><div class="btns">'
                           f'{act(r, "nextround", "Next round", True)}{act(r, "prevround", "Back a round")}'
                           f'{stage_quick(r, "/progress")}{people.calendar_buttons(r)}{act(r, "offer", "Got an offer")}'
                           f'{act(r, "rejected", "Mark rejected")}{turn_down_btn({"id": r["id"], "back": "/progress"})}</div></div>'
                           for r in interviewing) or '<p class="mute">No interviews yet.</p>'))
    rejected = con.execute("SELECT * FROM jobs WHERE status='rejected' ORDER BY closed_at DESC").fetchall()
    rejected_html = (f'<h2 data-tour="rejected">Rejected ({len(rejected)})</h2>'
                     '<p class="mute">Jobs that turned you down. Marked one by mistake? Click <b>Undo</b> to move it '
                     'back to Applied.</p>'
                     + ("".join(
                         f'<div class="card row"><div><div class="t"><a href="/job?id={urllib.parse.quote(r["id"])}">'
                         f'{esc(r["title"])}</a></div><div class="mute">{esc(r["company"])}'
                         f'{" · applied " + when(r["applied_at"]) if r["applied_at"] else ""}'
                         f' · rejected {when(r["closed_at"])}</div></div><div class="btns">'
                         f'{act(r, "applied", "Undo")}</div></div>'
                         for r in rejected) or '<p class="mute">No rejections recorded.</p>'))
    declined = con.execute("SELECT * FROM jobs WHERE status='declined' ORDER BY closed_at DESC").fetchall()
    declined_html = (f'<h2 data-tour="declined">Turned down ({len(declined)})</h2>'
                     '<p class="mute">Jobs you withdrew from or said no to, newest first. Add why in <b>Company notes</b> '
                     'so you remember next time. <b>Undo</b> moves one back to Applied.</p>'
                     + ("".join(
                         f'<div class="card row"><div><div class="t"><a href="/job?id={urllib.parse.quote(r["id"])}">'
                         f'{esc(r["title"])}</a></div><div class="mute">{esc(r["company"])}'
                         f'{" · applied " + when(r["applied_at"]) if r["applied_at"] else ""}'
                         f' · turned down {when(r["closed_at"])}</div></div><div class="btns">'
                         f'{company_notes_link(r)}{act(r, "applied", "Undo")}</div></div>'
                         for r in declined) or '<p class="mute">Nothing turned down yet.</p>'))
    applied_dates = [x[0] for x in con.execute("SELECT applied_at FROM jobs WHERE applied_at IS NOT NULL")]
    goal = week.goal_card(applied_dates, week.goal(p), "/progress")
    thanks = people.thanks_html(people.thank_due(con))
    reposts = stats.repost_html(stats.reposted(con), status_label)
    resumes = p.get("resumes") or []
    resume_label = lambda i: (resumes[i].get("label") or "Resume " + str(i + 1)) if i is not None and 0 <= i < len(resumes) else "Unknown"
    rates = stats.rates_html(con, resume_label, lambda t: insights.role_for(t, p.get("target_titles")) or "Other")
    body = f"""{flash_html(flash)}<p class="mute"><a href="/summary">Weekly summary</a> · <a href="#rates">Response rates</a>
· <a href="/offers">Offer Evaluation</a> · <a href="/backup">Backup and restore</a></p>{goal}{thanks}{reposts}<div class="card" data-tour="funnel"><h2 style="margin-top:0">Your applications</h2>{bars}
<p class="mute">Waiting to hear back: {fn["waiting"]} · Rejected: {fn["rejected"]} · Turned down: {fn["declined"]} · No reply after {insights.GHOST_DAYS} days: {fn["ghosted"]}.
Jobs with no news {insights.GHOST_DAYS} days after you applied or followed up move to <a href="/?s=ghosted">Ghosted</a> on their own.</p></div>
<h2 data-tour="followups">Follow-ups due ({len(due)})</h2>
<p class="mute">Applications from {insights.FOLLOW_UP_DAYS}+ days ago that you haven't followed up on. A short, polite note to the
recruiter or hiring manager often gets a reply. Click <b>I followed up</b> once you've sent it.</p>
{due_html or '<p class="mute">Nothing due right now.</p>'}
{interviews_html}{waiting_html}{rejected_html}{declined_html}{rates}{STAGE_LIST}"""
    return shell("Progress", body)


def answers_page(flash=""):
    bank = ab.load()
    if ab.clean(bank):          # entries saved under a form's internal id instead of a real question
        ab.save(bank)
    items = ab.most_common(bank)
    cards = []
    for key, e in items:
        status = ('<span class="pill" style="color:var(--warn)">check before reuse</span>' if e.get("needs_review")
                  else '<span class="pill">no answer yet</span>' if not e.get("answer") else
                  '<span class="pill" style="color:var(--acc)">fills in automatically</span>')
        variants = e.get("variants") or []
        also = (f'<div class="why">Also asked as: {esc("; ".join(variants[:4]))}</div>' if variants else "")
        ok = (f'<label class="checks" style="margin:0"><input type="checkbox" name="ok::{esc(key)}" value="1"> '
              f'Looks good to reuse</label>' if e.get("needs_review") else "")
        cards.append(f"""<div class="card" data-tour="answer"><div class="row"><div><div class="t">{esc(e.get("question") or key)}{status}</div>
<div class="mute">Seen on {e.get("seen", 0)} application{"s" if e.get("seen", 0) != 1 else ""} · filled {e.get("uses", 0)} time{"s" if e.get("uses", 0) != 1 else ""}</div>{also}</div></div>
<textarea name="answer::{esc(key)}" placeholder="Your answer">{esc(e.get("answer") or "")}</textarea>
<div class="btns" style="align-items:center">{ok}<button formaction="/answers/delete" name="delete" value="{esc(key)}"
formnovalidate onclick="return confirm('Delete this question?')">Delete</button></div></div>""")
    body = f"""{flash_html(flash)}<p class="mute">The questions application forms ask that your profile doesn't cover,
most common first. Pre-fill notes each one it sees, and saves what you type into them when you close the window.
Give a question an answer here and pre-fill fills it in on every form that asks it, worded the same or close to it.
Similar questions, like "Why do you want to work at Acme?" and "What interests you about Globex?", share one answer.</p>
<p class="mute">Write <code>{{company}}</code> and <code>{{title}}</code> in an answer and they're replaced with each job's
company and title. Answers marked <b>check before reuse</b> named a specific company; edit them so they fit any
company, then save. You still review every form before you submit it.</p>
<details class="card" data-tour="add-question"><summary><b>Add a question</b></summary><form method="post" action="/answers/add">
<label>Question</label><input type="text" name="question" required placeholder="Why do you want to work at {{company}}?">
<label>Your answer</label><textarea name="answer"></textarea><div class="btns"><button class="p">Add</button></div></form></details>
{(f'<form method="post" action="/answers/save">{"".join(cards)}'
   f'<div class="btns" style="position:sticky;bottom:0;background:var(--bg);padding:10px 0">'
   f'<button class="p">Save all answers</button></div></form>') if cards
  else '<p class="mute">No questions yet. They appear here after you pre-fill an application.</p>'}"""
    return shell("Answers", body)


# --------------------------------------------------------------------------- server

def parse_multipart(content_type, body):
    """Return ({field: [values]}, {field: (filename, bytes)}) from a multipart/form-data body."""
    msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
        b"Content-Type: " + content_type.encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + body)
    fields, files = {}, {}
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        fn = part.get_filename()
        data = part.get_payload(decode=True) or b""
        if fn:
            files[name] = (fn, data)
        else:
            fields.setdefault(name, []).append(data.decode("utf-8", "replace"))
    return fields, files


def _start_search():
    """Start a search in the background. Returns False if one is already running."""
    with _SEARCH_LOCK:
        if SEARCH["running"]:
            return False
        SEARCH.update(running=True, log=[], started=dt.datetime.now())
    p = config.load_profile()

    def work():
        try:
            run_search(p, log=SEARCH["log"].append)
        except Exception as e:
            SEARCH["log"].append(f"Search failed: {type(e).__name__}: {e}")
        finally:
            SEARCH["running"] = False
            SEARCH["finished"] = dt.datetime.now().strftime("%b %d, %I:%M %p") + " · " + (SEARCH["log"] or [""])[-1]
    threading.Thread(target=work, daemon=True).start()
    return True


class QuietHTTPServer(ThreadingHTTPServer):
    """Don't print a traceback when the browser drops a connection early (a reload or a closed tab)."""

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, code=200):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, to, msg=""):
        to, hash_, frag = to.partition("#")
        if msg:
            to += ("&" if "?" in to else "?") + "m=" + urllib.parse.quote(msg)
        to += hash_ + frag
        self.send_response(303)
        self.send_header("Location", to)
        self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        g = lambda k, d="": q.get(k, [d])[0]
        p = config.load_profile()
        if u.path in ("/welcome", "/setup") or p is None:
            if p is None and u.path not in ("/", "/welcome", "/setup", "/settings", "/how", "/skills", "/skills/pick",
                                            "/progress", "/answers", "/job"):
                return self._send("Not found", 404)
            try:
                step = int(g("step", "1") or 1)
            except ValueError:
                step = 1
            if p is None and step > 1:
                return self._redirect("/welcome?step=1", "Upload a resume first.")
            return self._send(welcome_page(p, step, g("m")))
        if u.path == "/" and p.get("setup") == "started" and not g("m"):
            return self._redirect(f"/welcome?step={int(p.get('setup_step') or 1)}")
        if u.path == "/settings":
            return self._send(settings_page(p, g("m")))
        if u.path == "/job":
            return self._send(job_page(p, g("id"), g("m")))
        if u.path == "/how":
            return self._send(shell("How scoring works", scoring_help.page_body(p), page="how"))
        if u.path == "/skills/pick":
            return self._send(skill_pick_page(p, g("m")))
        if u.path == "/skills":
            try:
                days = max(0, int(g("days", "0") or 0))
            except ValueError:
                days = 0
            return self._send(skills_page(p, g("scope", "active") if g("scope") in SCOPES else "active", days, g("m")))
        if u.path == "/ghost":
            counts = {}
            for r in db().execute("SELECT * FROM jobs WHERE status IN ('new','saved','applied')").fetchall():
                b = ghost.rate(r)["band"]
                counts[b] = counts.get(b, 0) + 1
            return self._send(shell("Ghost job rating", ghost.how_body(counts), page="ghost"))
        if u.path == "/ics":
            r = db().execute("SELECT * FROM jobs WHERE id=?", (g("id"),)).fetchone()
            text = people.ics(r) if r else None
            if not text:
                return self._send(shell("No interview date", "<p>Set the next interview date on the job page first. "
                                        "<a href='/progress'>Back</a></p>", page="ghost"), 404)
            data = text.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/calendar; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="{people.ics_filename(r)}"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if u.path == "/progress":
            return self._send(progress_page(p, g("m")))
        if u.path == "/offers":
            return self._send(shell("Offer Evaluation", offers.page(offers.load(config.home()), offer_jobs(), g("m")),
                                    page="offers"))
        if u.path == "/digest":
            return self._send(digest_page(p, g("m")))
        if u.path == "/glossary":
            return self._send(shell("Glossary", glossary.body(), page="glossary"))
        if u.path == "/summary":
            con = db()
            body = stats.summary_html(stats.summary(con), len(insights.follow_ups_due(con)),
                                      len(people.thank_due(con)), week.goal(p), nice_date)
            return self._send(shell("Weekly summary", body, page="summary"))
        if u.path == "/backup":
            return self._send(shell("Backup and restore", backup.page(config.home(), g("m")), page="backup"))
        if u.path == "/backup/download":
            data = backup.make_zip(config.home())
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", f'attachment; filename="{backup.filename()}"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if u.path == "/usajobs":
            return self._send(usajobs_page(p, g("m")))
        if u.path == "/answers":
            return self._send(answers_page(g("m")))
        if u.path == "/":
            s = g("s", "new")
            try:
                mf = max(0, min(100, int(g("fit", "0") or 0)))
            except ValueError:
                mf = 0
            wp = g("wp") if g("wp") in ("remote", "hybrid", "onsite") else ""
            return self._send(list_page(p, s if s in STATUSES else "new", wp, mf,
                                        g("sort") if g("sort") in ("fit", "fresh", "now") else "match", g("m"), g("miss"),
                                        g("new") == "1", freshness.days_from(g("age"), None) if g("age") else None,
                                        g("q")[:200]))
        self._send("Not found", 404)

    def do_POST(self):
        # Only accept posts from this page, so other websites can't drive the app.
        origin = self.headers.get("Origin") or self.headers.get("Referer") or ""
        if origin and not origin.startswith((f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}")):
            return self._send("Forbidden", 403)
        n = int(self.headers.get("Content-Length", 0))
        if self.path == "/backup/restore":
            return self._restore(origin, n)
        if n > MAX_UPLOAD:
            return self._send("That file is too large (10 MB max).", 413)
        raw = self.rfile.read(n)
        ctype = self.headers.get("Content-Type", "")
        if ctype.startswith("multipart/form-data"):
            form, files = parse_multipart(ctype, raw)
        else:
            form, files = urllib.parse.parse_qs(raw.decode("utf-8"), keep_blank_values=True), {}
        g = lambda k: (form.get(k) or [""])[0]
        p = config.load_profile()
        if self.path == "/upload":
            return self._upload(p, files.get("resume"), g("label"), g("replace"), g("next"))
        if p is None:
            return self._redirect("/welcome")
        if self.path.startswith("/welcome/"):
            return self._welcome_post(p, form)
        if self.path == "/settings":
            p = save_settings_form(p, form)
            pay_err = p.pop("_pay_error", None)
            config.save_profile(p)
            dropped = rescore(p)
            return self._redirect("/settings", "Saved." + (f" Removed {dropped} jobs that no longer fit." if dropped else "")
                                  + (f" Your pay range wasn't changed: {pay_err}." if pay_err else ""))
        if self.path == "/skills/pick":
            return self._save_skill_pick(p, form)
        if self.path == "/usajobs":
            k = p.setdefault("api_keys", {})
            k["usajobs_email"], k["usajobs_key"] = g("usajobs_email").strip(), g("usajobs_key").strip()
            k["usajobs_enabled"] = bool(g("usajobs_enabled"))
            config.save_profile(p)
            msg = ("Saved. USAJOBS search is on. Click Test my key to check it." if k["usajobs_enabled"] and k["usajobs_key"]
                   else "Saved. USAJOBS search is on, but it won't run until you add your key." if k["usajobs_enabled"]
                   else "Saved. USAJOBS search is off.")
            return self._redirect("/usajobs", msg)
        if self.path == "/usajobs/test":
            k = p.get("api_keys") or {}
            ok, msg = sources.usajobs_test(k.get("usajobs_email"), k.get("usajobs_key"))
            if ok and not k.get("usajobs_enabled"):
                msg += " USAJOBS search is still off: tick Turn on USAJOBS search and click Save."
            return self._redirect("/usajobs", msg)
        if self.path == "/resume/remove":
            p["resumes"] = [r for r in p.get("resumes") or [] if r["file"] != g("file")]
            config.save_profile(p)
            return self._redirect("/settings", "Resume removed from your profile (the file is still in my-data/resumes).")
        if self.path == "/tips":
            p["show_tips"] = bool(g("on"))
            if p["show_tips"]:
                p["tour_seen"] = []          # turning tips back on replays each page's tour once
            config.save_profile(p)
            back = urllib.parse.urlparse(self.headers.get("Referer") or "/").path or "/"
            return self._redirect(back if back.startswith("/") else "/",
                                  "Tips and tours are on." if p["show_tips"] else
                                  "Tips and tours are off. Tick Show tips at the top to bring them back.")
        if self.path == "/tour/seen":
            page = g("page")
            if page in guide.TOURS and page not in (p.get("tour_seen") or []):
                p["tour_seen"] = (p.get("tour_seen") or []) + [page]
                config.save_profile(p)
            return self._send("ok")
        if self.path == "/search":
            started = _start_search()
            return self._redirect("/", "Search started. New matches appear under New when it finishes."
                                  if started else "A search is already running.")
        if self.path == "/add":
            return self._add_job(p, g)
        if self.path in ("/saved/add", "/saved/use", "/saved/delete"):
            return self._saved_search(p, g)
        if self.path.startswith("/offers/"):
            return self._redirect("/offers", offers_post(self.path, form))
        if self.path == "/company/lookup":
            con = db()
            r = con.execute("SELECT * FROM jobs WHERE id=?", (g("id"),)).fetchone()
            if not r:
                return self._send("Job not found", 404)
            info = company.lookup(con, company_key(r["company"]), r["company"], r["apply_url"] or r["url"])
            return self._send(company.body(info, r["company"], company.clean_name(r["company"])))
        if self.path == "/digest/settings":
            cfg = digest.load(config.home())
            cfg.update(notify=g("notify") == "1", email=g("email") == "1",
                       top=int(offers.num(g("top"), 10, 1, 50)), min_match=int(offers.num(g("min_match"), 0, 0, 100)),
                       smtp_host=re.sub(r"[^A-Za-z0-9.-]", "", g("smtp_host"))[:80] or "smtp.gmail.com")
            digest.save(config.home(), cfg)
            return self._redirect("/digest", "Saved.")
        if self.path == "/digest/test":
            home, cfg = config.home(), digest.load(config.home())
            since = cfg.get("last_since") or (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).isoformat()
            rows = digest.pick(db(), since, cfg, digest_threshold(p))
            page = digest.render(rows, len(rows), digest_fit, salary_str, "test")
            try:
                to = digest.send_email(cfg, p, digest.password(home), "Job Hunter: test digest",
                                       digest.text_version(rows, digest_fit, salary_str), page)
                msg = f"Test email sent to {to}. Check your inbox (and spam, the first time)."
            except Exception as e:
                msg = f"The test email didn't go through: {str(e)[:200]}"
            return self._redirect("/digest", msg)
        back = g("back") if g("back").startswith("/") and not g("back").startswith("//") else "/"
        if self.path == "/goal":
            try:
                n = week.set_goal(p, int(g("goal") or 0), config.save_profile)
                msg = f"Weekly goal set to {n} applications."
            except ValueError:
                msg = "Type a number from 1 to 100."
            return self._redirect(back + "#goal", msg)
        if self.path == "/morning":
            try:
                if g("off"):
                    ok, msg = week.unschedule()
                else:
                    ok, msg = week.schedule(morning_args(), config.APP_DIR, people.clean_time(g("time")) or "07:00",
                                            config.home())
            except (OSError, subprocess.SubprocessError) as e:
                msg = f"Couldn't change the morning search: {e}"
            _SCHED["at"] = 0.0
            return self._redirect("/", msg)
        if self.path == "/learn/mark":
            return self._redirect(back, learn_mark(p, g("skill"), g("mark")))
        if self.path == "/learn/check":
            bad = learn.check_links()
            return self._redirect("/skills#study", "All study links opened fine." if not bad else
                                  f"{len(bad)} link{'s' if len(bad) != 1 else ''} didn't open: "
                                  + "; ".join(f"{n} ({c})" for n, _, c in bad[:8])
                                  + ". They may be down for a moment; if not, please open an issue on GitHub.")
        if self.path in ("/contact/add", "/contact/touch", "/contact/delete"):
            con = db()
            r = con.execute("SELECT company FROM jobs WHERE id=?", (g("id"),)).fetchone()
            if not r:
                return self._redirect(back, "Couldn't find that job.")
            key = company_key(r["company"])
            now = dt.datetime.now(dt.timezone.utc).isoformat()
            if self.path == "/contact/add":
                msg = people.add(con, key, r["company"], g("id"), {k: v[0] for k, v in form.items()}, now)
            elif self.path == "/contact/delete":
                con.execute("DELETE FROM contacts WHERE id=? AND company_key=?", (g("cid"), key))
                con.commit()
                msg = "Contact deleted."
            else:
                col = "thanked_at" if g("what") == "thanks" else "last_contact"
                today = dt.date.today().isoformat()
                con.execute(f"UPDATE contacts SET {col}=?, last_contact=? WHERE id=? AND company_key=?",
                            (today, today, g("cid"), key))
                con.commit()
                msg = "Noted your thank-you note." if col == "thanked_at" else "Noted that you reached out today."
            return self._redirect(back, msg)
        if self.path in ("/answers/save", "/answers/delete"):
            # One form holds every answer, so save them all (a Delete click keeps your other edits too).
            bank = ab.load()
            changed = 0
            for k, v in form.items():
                key = k[len("answer::"):]
                if k.startswith("answer::") and key in bank and key != g("delete"):
                    e = bank[key]
                    edited = (v[0] or "").strip() != (e.get("answer") or "")
                    approve = g("ok::" + key) == "1" or edited or not e.get("needs_review")
                    changed += ab.set_answer(bank, key, v[0], approved=approve)
            if self.path == "/answers/delete":
                bank.pop(g("delete"), None)
                msg = "Question deleted." + (f" Saved {changed} other change{'s' if changed != 1 else ''}." if changed else "")
            else:
                msg = f"Saved {changed} answer{'s' if changed != 1 else ''}." if changed else "No changes to save."
            ab.save(bank)
            return self._redirect("/answers", msg)
        if self.path == "/answers/add":
            bank = ab.load()
            if ab.add_question(bank, g("question"), g("answer")):
                ab.save(bank)
                return self._redirect("/answers", "Question added.")
            return self._redirect("/answers", "Type a question first.")
        jid = g("id")
        con = db()
        now = dt.datetime.now(dt.timezone.utc).isoformat()
        if self.path == "/letter":
            con.execute("UPDATE jobs SET cover_letter=?, updated=? WHERE id=?", (g("letter"), now, jid))
            con.commit()
            return self._redirect(f"/job?id={urllib.parse.quote(jid)}", "Saved.")
        back = g("back") if g("back").startswith("/") and not g("back").startswith("//") else "/"
        if self.path == "/cnote/add":
            ok = add_company_note(con, jid, g("note"), g("stage"), now)
            return self._redirect(back, "Note saved." if ok else "Type a note first.")
        if self.path == "/cnote/delete":
            delete_company_note(con, jid, g("nid"))
            return self._redirect(back, "Note deleted.")
        if self.path == "/stage":
            # The job page sends round, date and notes; the quick box on the lists sends only the round.
            full = bool(g("full"))
            stage, nxt = clean_stage(g("stage")), g("next").strip()
            if nxt:
                try:
                    dt.date.fromisoformat(nxt)
                except ValueError:
                    return self._redirect(back, "Enter the date as YYYY-MM-DD.")
            row = con.execute("SELECT status FROM jobs WHERE id=?", (jid,)).fetchone()
            if not row:
                return self._redirect("/", "Job not found.")
            if stage and row["status"] != "interview":
                set_status(con, jid, "interview", now)
            if full:
                set_interview(con, jid, stage, nxt, g("notes").strip(), now, g("ntime"),
                              int(g("mins")) if g("mins").isdigit() else None)
                return self._redirect(back, "Interview details saved.")
            set_interview(con, jid, stage, now=now)
            return self._redirect(back, f"Set the round to {stage}." if stage else "Cleared the round.")
        action, msg = g("do"), ""
        if action in STATUSES:
            set_status(con, jid, action, now)
            msg = {"applied": "Marked as applied. Job Hunter will remind you to follow up in a week.",
                   "skipped": "Skipped.", "saved": "Saved for later.", "interview": "Nice! Marked as interview.",
                   "offer": "Congratulations! Marked as offer.", "rejected": "Marked as rejected.",
                   "declined": "Marked as turned down. It's under the Turned down tab and on the Progress page.",
                   "ghosted": "Marked as no reply.", "new": "Moved back to New."}[action]
        elif action in ("nextround", "prevround"):
            row = con.execute("SELECT company, status, interview_stage FROM jobs WHERE id=?", (jid,)).fetchone()
            if row:
                if row["status"] != "interview":
                    set_status(con, jid, "interview", now)
                    stage = INTERVIEW_STAGES[1]
                else:
                    cur = row["interview_stage"] or INTERVIEW_STAGES[1]
                    stage = next_stage(cur) if action == "nextround" else prev_stage(cur)
                con.execute("UPDATE jobs SET interview_stage=?, updated=? WHERE id=?", (stage, now, jid))
                if action == "nextround":   # the old date belonged to the round you just finished
                    con.execute("UPDATE jobs SET next_interview=NULL, next_interview_time=NULL WHERE id=?", (jid,))
                con.commit()
                msg = (f"Moved {row['company']} to {stage}. Add the date on the job page." if action == "nextround"
                       else f"Moved {row['company']} back to {stage}.")
        elif action == "followed":
            con.execute("UPDATE jobs SET followed_up_at=?, updated=? WHERE id=?", (now, now, jid))
            con.commit()
            msg = "Noted that you followed up."
        elif action == "fill" and IN_CONTAINER:
            msg = ("Pre-fill opens a browser window, which can't happen inside Docker. Click Open listing to apply "
                   "on the company's site, then Mark applied here. To use pre-fill, run Job Hunter without Docker.")
        elif action == "fill":
            log = open(config.path("fill.log"), "a", encoding="utf-8")
            log.write(f"\n===== {now}  fill {jid} =====\n")
            log.flush()
            flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
            main = os.path.join(config.APP_DIR, "main.py")
            subprocess.Popen([sys.executable, "-u", main, "--home", config.home(), "fill", jid], cwd=config.APP_DIR,
                             stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
            log.close()
            msg = "Opening the application in a new browser window. Check it, click Submit, then Mark applied here."
        elif action == "remove":
            gone = con.execute("DELETE FROM jobs WHERE id=? AND source='manual'", (jid,)).rowcount
            con.commit()
            msg = "Removed the job you added." if gone else "Only jobs you added yourself can be removed. Use Skip for the others."
            if back.startswith("/job?"):
                back = "/"
        elif action == "regen":
            con.execute("UPDATE jobs SET cover_letter=NULL WHERE id=?", (jid,))
            con.commit()
            draft_letters(p, job_id=jid)
            msg = "Cover letter rewritten."
        self._redirect(back, msg)

    def _restore(self, origin, n):
        """Put a backup back. Only this page may do it (a form on another site can't replace your data)."""
        if not origin:
            return self._send("Forbidden", 403)
        if n > backup.MAX_UPLOAD:
            return self._send("That file is too big to be a Job Hunter backup.", 413)
        ctype = self.headers.get("Content-Type", "")
        if not ctype.startswith("multipart/form-data"):
            return self._redirect("/backup", "Choose a backup file first.")
        _, files = parse_multipart(ctype, self.rfile.read(n))
        ok, msg = backup.restore(config.home(), (files.get("file") or ("", b""))[1])
        return self._redirect("/backup", msg)

    def _saved_search(self, p, g):
        """Save, switch to or delete a named Jobs page setup (filters, keywords, pay range, government-jobs state)."""
        home, s = config.home(), p.setdefault("search", {})
        back = g("back") if g("back").startswith("/") and not g("back").startswith("//") else "/"
        try:
            if self.path == "/saved/add":
                msg = backup.save_search(home, g("name"), g("view"), config.pay_target(p), config.pay_cap(p),
                                         s.get("gov_state", ""))
                return self._redirect(backup.clean_view(g("view")) + "#saved-nav", msg)
            if self.path == "/saved/delete":
                return self._redirect(back + "#saved-nav", backup.delete_search(home, g("name")))
        except OSError as e:
            return self._redirect(back, f"Couldn't change saved searches: {e}")
        found = backup.find(home, g("name"))
        if not found:
            return self._redirect("/", "That saved search no longer exists.")
        lo, hi = max(0, int(found.get("pay_min") or 0)), max(0, int(found.get("pay_max") or 0))
        gov = str(found.get("gov_state") or "").upper()
        changed = (lo, hi, gov) != (config.pay_target(p), config.pay_cap(p), s.get("gov_state", ""))
        msg = f"Switched to “{found['name']}”."
        if changed:
            s["min_salary"], s["max_salary"] = min(lo, config.PAY_MAX), (hi if hi and hi >= lo else 0)
            s["gov_state"] = gov if gov in US_STATES else ""
            config.save_profile(p)
            dropped = rescore(p)
            if dropped:
                msg += f" Removed {dropped} new job{'s' if dropped != 1 else ''} that no longer fit."
        return self._redirect(backup.clean_view(found.get("view")), msg)

    def _welcome_post(self, p, form):
        """Save one step of the setup walkthrough and go on to the next."""
        action = self.path[len("/welcome/"):]
        if action == "skip" or action == "finish":
            was_new = p.get("setup") == "started"
            p["setup"] = "done"
            config.save_profile(p)
            if action == "skip":
                return self._redirect("/", "Setup skipped. You can run it any time from My profile (Run setup again)."
                                      if was_new else "Left the setup walkthrough.")
            if (form.get("then") or [""])[0] == "search":
                _start_search()
                return self._redirect("/", "All set. Your first search has started; matches appear under New when it "
                                           "finishes.")
            return self._redirect("/settings", "All set. Check your contact details here; they fill in applications.")
        if action == "labels":
            wizard.save_labels(p, form)
            nxt, msg = 2, "Saved the names."
        elif action == "jobs":
            problem = wizard.save_jobs(p, form)
            if problem:
                return self._redirect("/welcome?step=2", problem)
            nxt, msg = 3, f"Saved {len(p['target_titles'])} job titles."
        elif action == "match":
            wizard.save_match(p, form)
            nxt, msg = 4, "Saved which resume goes with which job."
        else:
            return self._send("Not found", 404)
        if p.get("setup") == "started":
            p["setup_step"] = max(int(p.get("setup_step") or 1), nxt)
        config.save_profile(p)
        if action in ("jobs", "match"):
            dropped = rescore(p)
            if dropped:
                msg += f" Removed {dropped} waiting jobs that no longer fit."
        return self._redirect(f"/welcome?step={nxt}", msg)

    def _save_skill_pick(self, p, form):
        nxt = (form.get("next") or [""])[0]
        nxt = nxt if nxt.startswith("/welcome?step=") else ""
        if not (form.get("picker") or [""])[0]:
            return self._redirect(nxt or "/skills/pick", "Nothing saved. Please try again.")
        before = [sk.norm(x) for x in p.get("skills") or []]
        p["skills"] = skillpick.chosen(form.get("skill", []), (form.get("extra") or [""])[0], before)
        config.save_profile(p)
        dropped = rescore(p)
        added = [x for x in p["skills"] if x not in before]
        removed = [x for x in before if x not in p["skills"]]
        msg = f"Saved {len(p['skills'])} skills."
        if added:
            msg += " Added: " + ", ".join(sk.display(x) for x in added[:12]) + ("…" if len(added) > 12 else "") + "."
        if removed:
            msg += " Removed: " + ", ".join(sk.display(x) for x in removed[:12]) + ("…" if len(removed) > 12 else "") + "."
        msg += " Jobs waiting for review were scored again" + (
            f", and {dropped} that no longer fit were removed." if dropped else ".")
        if nxt:
            if p.get("setup") == "started":
                p["setup_step"] = max(int(p.get("setup_step") or 1), int(nxt.rsplit("=", 1)[1] or 1))
                config.save_profile(p)
            return self._redirect(nxt, msg)
        return self._redirect("/skills/pick", msg)

    def _add_job(self, p, g):
        url, title, company = g("url").strip(), g("title").strip(), g("company").strip()
        if not url:
            return self._redirect("/", "Paste a link to the job posting.")
        info = {}
        if not (title and company and g("description").strip()):
            try:
                from .linkinfo import lookup
                info = lookup(url)
            except Exception as e:
                if not (title and company):
                    return self._redirect("/", f"Couldn't read that page ({type(e).__name__}). Open \"Enter the "
                                               "details yourself\", fill in the title and company, and add it again.")
        title = title or info.get("title", "")
        company = company or info.get("company", "")
        if not (title and company):
            return self._redirect("/", "Couldn't find the job title and company on that page. Open \"Enter the "
                                       "details yourself\" and fill them in.")
        jid = add_manual(p, url, title, company, g("location").strip() or info.get("location", ""),
                         g("description").strip() or info.get("description", ""), info.get("salary") or (None, None),
                         info.get("workplace_hint"), info.get("apply_url", ""))
        draft_letters(p, job_id=jid)
        return self._redirect(f"/job?id={urllib.parse.quote(jid)}", f"Added {title} at {company}.")

    def _upload(self, p, upload, label, replace="", next_url=""):
        wiz = next_url if next_url.startswith("/welcome?step=") else ""
        back = wiz or ("/welcome" if p is None else "/settings")
        label = re.sub(r"\s+", " ", label or "").strip()[:60]
        if not upload or not upload[1]:
            return self._redirect(back, "Choose a resume file first.")
        name, data = upload
        ext = os.path.splitext(name)[1].lower()
        if ext not in (".docx", ".pdf", ".txt", ".md"):
            return self._redirect(back, "Please upload a .docx, .pdf or .txt file.")
        problem = check_resume_file(ext, data)
        if problem:
            return self._redirect(back, problem)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(name))[:80] or "resume" + ext
        rel = unused_resume_path(safe)
        with open(config.path(rel), "wb") as f:
            f.write(data)
        try:
            text = extract_text(config.path(rel))
        except RuntimeError as e:
            os.remove(config.path(rel))
            return self._redirect(back, str(e))
        if len(text.strip()) < 100:
            os.remove(config.path(rel))
            return self._redirect(back, "I couldn't read much text from that file. "
                                        "If it's a scanned PDF, upload a .docx instead.")
        parsed = parse_resume(text)
        first = p is None
        # A new profile made from the walkthrough brings you back to it until you finish or skip it.
        p = p or config._merge(config.DEFAULT_PROFILE, {"setup": "started", "setup_step": 1} if wiz else {})
        p = apply_parsed(p, parsed, overwrite_empty_only=not first)
        resumes = p.get("resumes") or []
        slot = next((r for r in resumes if replace and r["file"] == replace), None)
        if slot:
            old = slot["file"]
            slot["file"] = rel
            if label:
                slot["label"] = label
        else:
            resumes.append({"label": label or os.path.splitext(safe)[0].replace("_", " "), "file": rel})
        p["resumes"] = resumes
        config.save_profile(p)
        if wiz:
            name = slot["label"] if slot else resumes[-1]["label"]
            if not first:
                rescore(p)
            return self._redirect(wiz, f"Read {name}: found {len(parsed['skills'])} skills and "
                                       f"{len(parsed['titles_found'])} job titles. Check its name below, add another "
                                       "resume if you have one, then continue.")
        if first:
            msg = (f"Read your resume: found {len(parsed['skills'])} skills and {len(parsed['titles_found'])} job "
                   "titles. Check everything below, choose Remote / Hybrid / On-site and your area, then save. "
                   "Then open Skills > My skills checklist in the top menu to tick any skills the reader missed.")
            return self._redirect("/settings", msg)
        dropped = rescore(p)
        msg = (f"Updated {slot['label']} to {os.path.basename(rel)}. Your previous file ({os.path.basename(old)}) "
               "is still in my-data/resumes." if slot else
               f"Added {os.path.basename(rel)}: found {len(parsed['skills'])} skills.")
        msg += " Jobs waiting for review were scored again" + (
            f", and {dropped} that no longer fit were removed." if dropped else ".")
        return self._redirect("/settings#resumes", msg)


def check_resume_file(ext, data):
    """A reason the upload isn't a real resume file, or "" if it looks fine."""
    if ext == ".docx":
        import io
        import zipfile
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "word/document.xml" not in z.namelist():
                    raise zipfile.BadZipFile
        except zipfile.BadZipFile:
            return "That file doesn't look like a Word document. Save your resume as .docx and try again."
    elif ext == ".pdf" and not data.startswith(b"%PDF"):
        return "That file doesn't look like a PDF. Try saving it again as PDF, or upload a .docx."
    return ""


def unused_resume_path(filename):
    """resumes/<filename>, with today's date (and a number if needed) added so an older file is never overwritten."""
    base, ext = os.path.splitext(filename)
    rel = f"resumes/{filename}"
    n = 1
    while os.path.exists(config.path(rel)):
        rel = f"resumes/{base}_{dt.date.today().isoformat()}{'' if n == 1 else '_' + str(n)}{ext}"
        n += 1
    return rel


def serve(open_browser=True):
    srv = QuietHTTPServer((HOST, PORT), Handler)
    url = f"http://127.0.0.1:{PORT}/"
    print(f"Job Hunter is running at {url}  (press Ctrl+C to stop)", flush=True)
    if open_browser and not IN_CONTAINER:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
