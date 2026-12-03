"""Freshness: how recently a job was posted, a filter for "posted in the last N days", and an Apply-now score.

Applying in the first few days after a job is posted gets your resume read before the pile builds up, so the
Jobs page shows only recent posts by default (the last 7 days; change it with the "Posted within" buttons).

Freshness score: 100 the day it's posted, dropping about 3 points a day to 0 at 30 days.
Apply-now score: the average of Match and Freshness, so a good match posted yesterday comes before an equally
good match posted three weeks ago.
When a site doesn't give a posted date, the day Job Hunter first found the job is used instead (marked "found").
"""
import datetime as dt
import html

CHOICES = [(1, "24 hours"), (3, "3 days"), (7, "7 days"), (14, "14 days"), (30, "30 days"), (0, "Any time")]
DEFAULT_DAYS = 7
FADE_DAYS = 30

# Bands, freshest first: (up to this many days old, name, css class, tip)
BANDS = [
    (2, "Fresh", "f0", "Posted in the last 2 days: the best time to apply."),
    (7, "Recent", "f1", "Posted this week: still early."),
    (14, "Aging", "f2", "1 to 2 weeks old: many people have applied already."),
    (10 ** 6, "Old", "f3", "Over 2 weeks old: apply if it's a strong match, and check it's still open."),
]


def _when(iso):
    if not iso:
        return None
    s = str(iso)
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        try:
            d = dt.datetime.fromisoformat(s[:10])
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def _get(r, k):
    try:
        return r[k]
    except (KeyError, IndexError):
        return None


def age(r, now=None):
    """(days old, True if from the posted date / False if from when Job Hunter found it), or (None, False)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    p = _when(_get(r, "posted"))
    if p:
        return max(0, (now - p).days), True
    f = _when(_get(r, "first_seen"))
    if f:
        return max(0, (now - f).days), False
    return None, False


def score(days):
    """Freshness 0 to 100: 100 on the day it's posted, 0 at 30 days or older."""
    if days is None:
        return 50
    return max(0, round(100 - 100 * days / FADE_DAYS))


def band(days):
    if days is None:
        return "Unknown", "f2", "No posted date."
    for top, name, cls, tip in BANDS:
        if days <= top:
            return name, cls, tip
    return BANDS[-1][1:]


def apply_now(match, days):
    """Apply-now score: the average of Match and Freshness."""
    return round(((match or 0) + score(days)) / 2)


def within(r, max_days, now=None):
    """True if the job was posted (or found) within max_days. max_days 0 means any time."""
    if not max_days:
        return True
    d, _ = age(r, now)
    return d is None or d <= max_days


def hours_old(r, now=None):
    """Hours since the job was posted (or found), or None when that date has no time of day (date only)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    raw = _get(r, "posted") or _get(r, "first_seen")
    if not raw or len(str(raw)) <= 10:     # just a date, so hours would be a guess
        return None
    w = _when(raw)
    return None if w is None else max(0, int((now - w).total_seconds() // 3600))


def ago_text(days, posted, hours=None):
    """Roughly when it was posted: hours in the first day, days after that."""
    verb = "Posted" if posted else "Found"
    if days is None:
        return "Posting date unknown"
    if hours is not None and hours < 24:
        return f"{verb} under an hour ago" if hours < 1 else f"{verb} {hours}h ago"
    if days == 0:
        return f"{verb} today"
    return f"{verb} {days} day{'s' if days != 1 else ''} ago"


def tag(r, now=None):
    """'Fresh · Posted 5h ago' / 'Recent · Posted 3 days ago' tag for job cards, with the freshness score on hover."""
    d, posted = age(r, now)
    name, cls, tip = band(d)
    extra = "" if posted else " This site doesn't give a posted date, so this is when Job Hunter first found it."
    return (f'<span class="fresh {cls}" title="Freshness {score(d)}/100. {html.escape(tip)}{extra}">'
            f'{name} · {ago_text(d, posted, hours_old(r, now))}</span>')


def days_from(value, default=DEFAULT_DAYS):
    try:
        v = int(value)
    except (TypeError, ValueError):
        return default
    return v if v in {d for d, _ in CHOICES} else default


CSS = """.fresh{display:inline-block;font-size:12px;font-weight:600;border-radius:999px;padding:1px 8px;margin-left:6px;border:1px solid var(--line)}
.fresh.f0{color:var(--acc);border-color:var(--acc);background:var(--acc2)}.fresh.f1{color:var(--acc);border-color:var(--acc)}
.fresh.f2{color:var(--warn);border-color:var(--warn)}.fresh.f3{color:var(--mute)}
.score .an{font-weight:700}
"""

HELP = ("<b>Freshness</b> is how recently the job was posted: <b>Fresh</b> (2 days or less), <b>Recent</b> (this week), "
        "<b>Aging</b> (1 to 2 weeks) and <b>Old</b>. Applying in the first few days gets your resume seen before the "
        "pile builds up. <b>Apply now</b> sorts by the average of Match and Freshness, so the best recent matches come first.")
