"""Drafts and prep on the job page: thank-you notes, follow-up check-ins, resume tailoring hints and likely
interview questions.

Nothing here sends anything. A draft is text you can edit, copy, or open in your own email app, where you
read it and click Send yourself.
"""
import datetime as dt
import html
import re
import urllib.parse

FOLLOW_UP_FROM = 7      # a check-in draft appears this many days after you apply
FOLLOW_UP_TO = 10       # and is flagged as "a good time" until this many days


def _first(name):
    return (name or "").strip().split(" ")[0]


def _sig(profile):
    name = f"{profile.get('first_name', '')} {profile.get('last_name', '')}".strip()
    lines = [name, profile.get("phone") or "", profile.get("linkedin") or ""]
    return "\n".join(x for x in lines if x)


def _greeting(people):
    names = [_first(p["name"]) for p in people if p["name"]]
    if not names:
        return "Hello,"
    if len(names) == 1:
        return f"Hi {names[0]},"
    return "Hi " + ", ".join(names[:-1]) + f" and {names[-1]},"


def _when(iso):
    try:
        d = dt.date.fromisoformat((iso or "")[:10])
    except ValueError:
        return ""
    return d.strftime("%B %d").replace(" 0", " ")


def _skills_line(matched, pretty):
    top = [pretty(s) for s in matched[:2]]
    if not top:
        return ""
    return (f"My experience with {' and '.join(top)} lines up well with what the team needs, "
            "and I'd welcome the chance to put it to work there.\n\n")


def thank_you(r, people, profile, matched=(), pretty=str):
    """(subject, body) for a thank-you note after an interview."""
    stage = r["interview_stage"] or "interview"
    when = _when(r["next_interview"])
    subject = f"Thank you: {r['title']} {stage.lower() if stage.lower().startswith('interview') else stage}"
    body = (f"{_greeting(people)}\n\n"
            f"Thank you for taking the time to speak with me{' on ' + when if when else ''} about the {r['title']} role "
            f"at {r['company']}. I enjoyed learning about [something specific you discussed], and it made me even more "
            f"interested in joining the team.\n\n"
            + _skills_line(list(matched), pretty)
            + "Please let me know if there's anything else I can share. I look forward to hearing about next steps.\n\n"
            f"Best regards,\n{_sig(profile)}")
    return subject, body


def follow_up(r, people, profile, days):
    """(subject, body) for a polite check-in a week or so after applying."""
    when = _when(r["applied_at"])
    subject = f"Following up: {r['title']} application"
    body = (f"{_greeting(people) if people else 'Hello ' + (r['company'] or '') + ' hiring team,'}\n\n"
            f"I applied for the {r['title']} position at {r['company']}{' on ' + when if when else ''} and wanted to "
            "follow up to say I'm still very interested. I'd love to learn whether the role is still open and "
            "where things stand in the process.\n\n"
            "I'm happy to share anything else that would help. Thank you for your time.\n\n"
            f"Best regards,\n{_sig(profile)}")
    return subject, body


def draft_box(box_id, title, note, subject, body, to=()):
    """An editable draft with Copy and Open-in-email buttons. Opening in email only creates a draft there."""
    esc = html.escape
    to_txt = ",".join(t for t in to if t)
    return f"""<div class="card draft" id="{esc(box_id)}"><b>{esc(title)}</b> <span class="mute">{esc(note)}</span>
<label class="mute" style="display:block;margin-top:8px">Subject <input class="in dsub" type="text" value="{esc(subject)}" style="width:100%"></label>
<textarea class="dbody" style="min-height:220px">{esc(body)}</textarea>
<div class="btns"><button type="button" class="p" data-copy>Copy text</button>
<a class="b" href="#" data-mail="{esc(to_txt)}">Open as a draft in my email app</a>
<span class="mute" style="align-self:center">Nothing is sent from here. Fill in the [brackets], read it over, and send it yourself.</span></div></div>"""


DRAFT_JS = """<script>(function(){document.querySelectorAll('.card.draft').forEach(function(c){
var b=c.querySelector('.dbody'),s=c.querySelector('.dsub');
var cp=c.querySelector('[data-copy]');if(cp)cp.addEventListener('click',function(){var t='Subject: '+s.value+'\\n\\n'+b.value;
(navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(function(){cp.textContent='Copied';setTimeout(function(){cp.textContent='Copy text'},1500)},
function(){b.select();document.execCommand('copy');cp.textContent='Copied'});});
var m=c.querySelector('[data-mail]');if(m)m.addEventListener('click',function(e){e.preventDefault();
location.href='mailto:'+encodeURIComponent(m.getAttribute('data-mail')).replace(/%2C/g,',')+'?subject='+encodeURIComponent(s.value)+'&body='+encodeURIComponent(b.value);});
});})();</script>"""


# --------------------------------------------------------------------------- resume tailoring

def _mentions(term, text):
    return len(re.findall(r"(?<![a-z0-9])" + re.escape(term) + r"s?(?![a-z0-9])", text))


def _first_pos(term, text):
    m = re.search(r"(?<![a-z0-9])" + re.escape(term), text)
    return m.start() if m else 10 ** 9


def tailoring(r, gap, resume_text, synonyms, pretty, skills_link="/skills/pick"):
    """Which skills you have that this listing stresses (move them up), which of the posting's words to mirror,
    and which asked-for skills aren't on your resume (only add them if you've really used them)."""
    esc = html.escape
    jd = (r["description"] or "").lower()
    rt = (resume_text or "").lower()
    if not gap or not (gap.get("matched") or gap.get("missing")):
        return ("<div class='card' id='tailor'><b>Tailor your resume</b> <span class='mute'>No recognisable skills in "
                "this listing, so there's nothing specific to suggest. Mirror the job title in your summary if it's accurate.</span></div>")
    ranked = sorted(gap["matched"], key=lambda s: (-_mentions(s, jd), _first_pos(s, jd)))
    up = "".join(f"<li><b>{esc(pretty(s))}</b> <span class='mute'>(mentioned {_mentions(s, jd)}×)</span></li>" for s in ranked[:6])
    mirror = []
    for s in ranked:
        if not re.search(r"(?<![a-z0-9])" + re.escape(s), rt):
            alt = next((x for x in synonyms.get(s, []) if x in rt), "")
            if alt:
                mirror.append(f"<li>The posting says <b>{esc(s)}</b>; your resume says <b>{esc(alt)}</b>. Using their word helps "
                              "keyword filters, if it describes what you did.</li>")
    title = esc(r["title"] or "")
    missing = ", ".join(esc(pretty(s)) for s in gap.get("missing", []))
    return f"""<div class="card" id="tailor"><b>Tailor your resume for this job</b>
<span class="mute">Suggestions only. Never add a skill you don't have.</span>
<p style="margin:8px 0 2px">Skills you have that this listing stresses. Move them near the top (summary or first bullets):</p>
<ol style="margin:0">{up or '<li class="mute">None found.</li>'}</ol>
{('<p style="margin:8px 0 2px">Use the posting&#39;s words:</p><ul style="margin:0">' + ''.join(mirror) + '</ul>') if mirror else ''}
<p style="margin:8px 0 2px">Mirror the job title <b>{title}</b> in your summary line if it honestly fits your experience.</p>
{f'<p style="margin:8px 0 0">Asked for but not on your resume: {missing}. Add one only if you have really used it; if you have, tick it in <a href="{skills_link}">My skills checklist</a> too.</p>' if missing else ''}
</div>"""


# --------------------------------------------------------------------------- interview questions

_HEAD = re.compile(r"(?i)^\s*(requirements?|qualifications?|what you('|’)?ll (need|bring|do)|what we('|’)?re looking for|"
                   r"about you|you have|you bring|must[- ]haves?|minimum qualifications|preferred qualifications|"
                   r"responsibilities|key responsibilities|what you will do|in this role|the role|duties)\b.{0,30}$")
_BULLET = re.compile(r"^\s*([-*•·▪◦‣–]|\d+[.)])\s+")
_DOING = re.compile(r"(?i)responsib|you('|’)?ll do|will do|in this role|duties|the role")


def requirement_lines(description, limit=8):
    """Bullet lines from the listing's requirements and responsibilities sections: [(kind, text)]."""
    out, kind = [], None
    for raw in (description or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if _HEAD.match(line.rstrip(":")) and len(line) < 60:
            kind = "do" if _DOING.search(line) else "need"
            continue
        text = _BULLET.sub("", line).strip(" .;")
        if kind and 20 <= len(text) <= 220 and (_BULLET.match(line) or len(text) < 160):
            out.append((kind, text))
        elif kind and len(line) > 220:
            kind = None          # a paragraph: the list is over
        if len(out) >= limit:
            break
    return out


STANDARD = [
    "Tell me about yourself and why you're interested in this role.",
    "Why do you want to work at {company}?",
    "Tell me about a time you helped a frustrated customer, client or coworker. What did you do, and how did it end?",
    "How do you prioritize when several urgent tasks or requests come in at once?",
    "Describe a problem you couldn't solve right away. How did you work it out?",
    "Do you have any questions for us?",
]


def questions(r, gap, pretty):
    """Likely interview questions built from this listing, plus common ones. Answer with STAR."""
    esc = html.escape
    qs = []
    for kind, text in requirement_lines(r["description"]):
        q = (f"This role involves “{text}”. Tell me about a time you did something like that." if kind == "do"
             else f"They ask for “{text}”. What's your best example of that?")
        qs.append(q)
    for s in (gap or {}).get("matched", [])[:4]:
        qs.append(f"Walk me through how you've used {pretty(s)} in a past role.")
    for s in (gap or {}).get("missing", [])[:3]:
        qs.append(f"This role uses {pretty(s)}. You haven't listed it: how would you get up to speed quickly?")
    qs += [q.format(company=r["company"] or "us") for q in STANDARD]
    items = "".join(f"<li>{esc(q)}</li>" for q in qs)
    return f"""<details class="card" id="questions"><summary><b>Likely interview questions ({len(qs)})</b>
<span class="mute">from this listing's requirements, plus common ones</span></summary>
<p class="mute" style="margin:8px 0">Answer each with a short story: the <b>Situation</b>, your <b>Task</b>, the <b>Action</b>
you took, and the <b>Result</b>. Keep notes in Company notes so they're there next round.</p><ol>{items}</ol></details>"""


def days_since(iso, today=None):
    today = today or dt.date.today()
    try:
        return (today - dt.date.fromisoformat((iso or "")[:10])).days
    except ValueError:
        return None


def job_cards(r, people_rows, profile, gap, resume_text, synonyms, pretty):
    """All the cards for the job page, in order, for this job's status."""
    st = r["status"]
    out = []
    emails = [p["email"] for p in people_rows if p["email"]]
    if st in ("interview", "offer"):
        met = [p for p in people_rows if p["role"] in ("Interviewer", "Hiring manager", "Recruiter")]
        subj, body = thank_you(r, met, profile, (gap or {}).get("matched", []), pretty)
        out.append(draft_box("thanks-draft", "Thank-you note", "(send within a day of each interview)", subj, body,
                             [p["email"] for p in met if p["email"]]))
    if st == "applied":
        d = days_since(r["applied_at"] or r["updated"])
        rec = [p for p in people_rows if p["role"] in ("Recruiter", "Hiring manager", "Referral")]
        subj, body = follow_up(r, rec, profile, d)
        timing = ("(a good time to check in: it's been {} days)".format(d) if d is not None and FOLLOW_UP_FROM <= d <= FOLLOW_UP_TO
                  else "(best sent 7 to 10 days after you apply; it's been {} days)".format(d) if d is not None
                  else "(best sent 7 to 10 days after you apply)")
        if r["followed_up_at"]:
            timing = f"(you followed up on {r['followed_up_at'][:10]})"
        out.append(draft_box("followup-draft", "Follow-up check-in", timing, subj, body,
                             [p["email"] for p in rec if p["email"]] or emails[:1]))
    if st in ("new", "saved", "applied"):
        out.append(tailoring(r, gap, resume_text, synonyms, pretty))
    if st in ("saved", "applied", "interview", "offer", "ghosted"):
        out.append(questions(r, gap, pretty))
    return "".join(out) + (DRAFT_JS if any("card draft" in c for c in out) else "")


def link(jid, anchor, label):
    return f'<a class="b" href="/job?id={urllib.parse.quote(jid)}#{anchor}">{html.escape(label)}</a>'
