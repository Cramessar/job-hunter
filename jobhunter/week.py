"""Weekly application goal, the "new since yesterday" badge, and the morning search that runs by itself.

The weekly goal is saved as "weekly_goal" in profile.json. Weeks start on Monday, in your computer's time zone.
The morning search is a Windows scheduled task that runs `main.py morning` once a day: it only finds and
scores jobs. It never applies to anything. On a Mac or Linux the page shows the cron line to add instead.
"""
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys

DEFAULT_GOAL = 10
WEEKS_SHOWN = 8
TASK_NAME = "Job Hunter morning search"
NEW_HOURS = 24


# --------------------------------------------------------------------------- dates
def _local(iso):
    """A saved date (UTC timestamp or plain YYYY-MM-DD) as a local date, or None."""
    if not iso:
        return None
    s = str(iso)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return dt.date.fromisoformat(s)
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone().date()


def week_start(day):
    return day - dt.timedelta(days=day.weekday())


def is_new(first_seen, now=None, hours=NEW_HOURS):
    """True when Job Hunter first found the job in the last 24 hours."""
    if not first_seen:
        return False
    try:
        d = dt.datetime.fromisoformat(str(first_seen).replace("Z", "+00:00"))
    except ValueError:
        return False
    d = d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
    now = now or dt.datetime.now(dt.timezone.utc)
    return (now - d).total_seconds() < hours * 3600


def new_cutoff(now=None, hours=NEW_HOURS):
    now = now or dt.datetime.now(dt.timezone.utc)
    return (now - dt.timedelta(hours=hours)).isoformat()


# --------------------------------------------------------------------------- weekly goal
def goal(profile):
    try:
        return max(1, min(100, int(profile.get("weekly_goal") or DEFAULT_GOAL)))
    except (TypeError, ValueError):
        return DEFAULT_GOAL


def set_goal(profile, value, save):
    """Set weekly_goal (1 to 100) and save the profile with save(profile)."""
    value = max(1, min(100, int(value)))
    profile["weekly_goal"] = value
    save(profile)
    return value


def weekly_counts(applied_dates, today=None, weeks=WEEKS_SHOWN):
    """[(monday, count)] for the last `weeks` weeks, oldest first, ending with this week."""
    today = today or dt.date.today()
    this = week_start(today)
    starts = [this - dt.timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    counts = {s: 0 for s in starts}
    for iso in applied_dates:
        d = _local(iso)
        if d is None:
            continue
        s = week_start(d)
        if s in counts:
            counts[s] += 1
    return [(s, counts[s]) for s in starts]


def streak(weeks, target):
    """Weeks in a row that met the goal, counting back from last week (this week counts once it's met)."""
    n = 0
    hist = list(weeks)
    if hist and hist[-1][1] >= target:
        n += 1
    for _, c in reversed(hist[:-1]):
        if c >= target:
            n += 1
        else:
            break
    return n


CSS = """.goalbox .gbar{position:relative;height:26px;background:var(--line);border-radius:7px;overflow:visible;margin:10px 0 18px}
.goalbox .gfill{height:100%;background:var(--acc);border-radius:7px;max-width:100%}
.goalbox .gline{position:absolute;top:-5px;bottom:-5px;width:0;border-left:3px dashed var(--ink)}
.goalbox .glab{position:absolute;top:100%;transform:translateX(-50%);font-size:12px;color:var(--mute);white-space:nowrap;margin-top:4px}
.goalbox svg{display:block;width:100%;height:auto;max-height:150px}.goalbox svg text{fill:var(--mute);font:12px system-ui,sans-serif}
.goalbox svg .wb{fill:var(--acc)}.goalbox svg .wb.miss{fill:color-mix(in srgb,var(--acc) 45%,var(--card))}.goalbox svg .wb.now{fill:var(--warn)}
.goalbox svg .gl{stroke:var(--ink);stroke-width:2;stroke-dasharray:6 4}.goalbox svg .gt{fill:var(--ink);font-weight:600}
.goalbox form input[type=number]{width:5em;padding:4px 6px;font:inherit;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink)}
.newbadge{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;background:var(--warn);color:var(--bg);border-radius:5px;padding:1px 6px;margin-right:6px;vertical-align:2px}
"""


def chart(weeks, target):
    """Inline SVG: one column per week, with a dashed line at the goal."""
    w, h, left, bottom, top = 640, 180, 30, 24, 16
    peak = max([c for _, c in weeks] + [target, 1])
    peak = peak + max(1, peak // 5)
    step = (w - left - 8) / len(weeks)
    y = lambda v: top + (h - top - bottom) * (1 - v / peak)
    bars = []
    for i, (start, c) in enumerate(weeks):
        x = left + i * step + step * 0.18
        bw = step * 0.64
        now = i == len(weeks) - 1
        cls = "wb now" if now else ("wb" if c >= target else "wb miss")
        bh = max(0, y(0) - y(c))
        bars.append(f'<rect class="{cls}" x="{x:.1f}" y="{y(c):.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3">'
                    f'<title>Week of {start.strftime("%b %d").replace(" 0", " ")}: {c} application{"s" if c != 1 else ""}</title></rect>'
                    f'<text x="{x + bw / 2:.1f}" y="{y(c) - 4:.1f}" text-anchor="middle">{c}</text>'
                    f'<text x="{x + bw / 2:.1f}" y="{h - 6}" text-anchor="middle">{"This wk" if now else start.strftime("%b %d").replace(" 0", " ")}</text>')
    gy = y(target)
    return (f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Applications per week for the last {len(weeks)} weeks, goal {target}">'
            f'{"".join(bars)}<line class="gl" x1="{left}" x2="{w - 4}" y1="{gy:.1f}" y2="{gy:.1f}"/>'
            f'<text class="gt" x="{left - 4}" y="{gy + 4:.1f}" text-anchor="end">{target}</text></svg>')


def goal_card(applied_dates, target, back="/", today=None):
    weeks = weekly_counts(applied_dates, today)
    this = weeks[-1][1]
    pct = min(100, round(100 * this / target)) if target else 0
    scale = max(target, this) * 1.15 or 1
    fill = min(100, 100 * this / scale)
    line = 100 * target / scale
    left = target - this
    today = today or dt.date.today()
    days_left = 6 - today.weekday()
    note = (f"🎉 Goal met for this week ({this} of {target})." if left <= 0 else
            f"{left} more to reach your goal" + (f", {days_left} day{'s' if days_left != 1 else ''} left this week." if days_left else ", last day of the week."))
    st = streak(weeks, target)
    hit = sum(1 for _, c in weeks[:-1] if c >= target)
    return f"""<div class="card goalbox" id="goal"><div class="row"><div><b>This week: {this} of {target} applications</b>
<span class="mute"> · {html.escape(note)}</span></div>
<form method="post" action="/goal" style="display:flex;gap:6px;align-items:center;margin:0"><input type="hidden" name="back" value="{html.escape(back)}">
<label class="mute" for="goal-n" style="display:inline;margin:0">Weekly goal</label><input id="goal-n" type="number" name="goal" min="1" max="100" value="{target}" style="width:5em;margin:0"> <button>Set</button></form></div>
<div class="gbar" role="img" aria-label="{this} of {target} applications this week ({pct}%)"><div class="gfill" style="width:{fill:.1f}%"></div>
<div class="gline" style="left:{line:.1f}%"></div><div class="glab" style="left:{line:.1f}%">goal {target}</div></div>
<details{' open' if hit or this else ''}><summary class="mute">Last {len(weeks)} weeks · goal met {hit} of {len(weeks) - 1} past weeks{f' · {st}-week streak' if st > 1 else ''}</summary>
{chart(weeks, target)}<p class="mute" style="margin:4px 0 0;font-size:13px">Each column is one week (Monday to Sunday); the dashed line is your goal.
Counts every job you marked Applied, including ones you later moved to Interview, Offer, Rejected or Ghosted.</p></details></div>"""


# --------------------------------------------------------------------------- morning search
def _run(args):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(args, capture_output=True, text=True, creationflags=flags, timeout=30)


def pythonw():
    exe = sys.executable
    if os.name == "nt":
        cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(cand):
            return cand
    return exe


def task_xml(args, workdir, hhmm):
    """Task Scheduler definition: daily at hhmm, catch up after the PC was off, never wake the PC.
    args: what to pass to Python, e.g. ["C:\\...\\main.py", "morning"]."""
    start = f"{dt.date.today().isoformat()}T{hhmm}:00"
    esc = html.escape
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Job Hunter: finds and scores new job listings once a day. It never applies to anything.</Description></RegistrationInfo>
  <Triggers><CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>
    <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger></Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable><WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT1H</ExecutionTimeLimit><Enabled>true</Enabled></Settings>
  <Actions Context="Author"><Exec><Command>{esc(pythonw())}</Command><Arguments>{esc(subprocess.list2cmdline(args))}</Arguments>
    <WorkingDirectory>{esc(workdir)}</WorkingDirectory></Exec></Actions>
</Task>"""


def cron_line(args, workdir, hhmm):
    import shlex
    return (f"{int(hhmm[:2])} {int(hhmm[3:])} * * * cd {shlex.quote(workdir)} && "
            + " ".join(shlex.quote(a) for a in [sys.executable] + list(args)))


def schedule(args, workdir, hhmm, scratch_dir):
    """Create or replace the daily task. Returns (ok, message)."""
    if os.name != "nt":
        return False, ("Automatic morning search is set up for Windows. On a Mac or Linux, run `crontab -e` and add "
                       "this line: " + cron_line(args, workdir, hhmm))
    xml_path = os.path.join(scratch_dir, "morning_task.xml")
    with open(xml_path, "w", encoding="utf-16") as f:
        f.write(task_xml(args, workdir, hhmm))
    try:
        r = _run(["schtasks", "/Create", "/TN", TASK_NAME, "/XML", xml_path, "/F"])
    finally:
        try:
            os.remove(xml_path)
        except OSError:
            pass
    if r.returncode != 0:
        return False, "Windows didn't accept the task: " + (r.stderr or r.stdout).strip()[:300]
    return True, f"Morning search is on: every day at {nice_time(hhmm)}. If the PC is off then, it runs as soon as you log in."


def unschedule():
    if os.name != "nt":
        return False, "Remove the main.py morning line with `crontab -e`."
    r = _run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"])
    return (r.returncode == 0,
            "Morning search is off." if r.returncode == 0 else "Couldn't remove the task: " + (r.stderr or r.stdout).strip()[:300])


def scheduled_time():
    """'07:00' if the daily task exists, '' if not, None if we can't tell (not Windows)."""
    if os.name != "nt":
        return None
    try:
        r = _run(["schtasks", "/Query", "/TN", TASK_NAME, "/XML"])
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return ""
    m = re.search(r"<StartBoundary>[^T<]*T(\d{2}:\d{2})", r.stdout)
    return m.group(1) if m else "on"


def nice_time(hhmm):
    try:
        return dt.datetime.strptime(hhmm, "%H:%M").strftime("%I:%M %p").lstrip("0")
    except ValueError:
        return hhmm


def last_run(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_run(path, **info):
    data = dict(info, at=dt.datetime.now().isoformat(timespec="seconds"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def new_line(n_new, filter_url, last, sched):
    """'12 new since yesterday · Morning search: 7:00 AM daily (last ran 7:02 AM)'."""
    esc = html.escape
    bits = [f'<a href="{esc(filter_url)}"><b>{n_new} new since yesterday</b></a>' if n_new else
            "<span class='mute'>No new jobs since yesterday</span>"]
    when = ""
    if last.get("at"):
        try:
            t = dt.datetime.fromisoformat(last["at"])
            day = "today" if t.date() == dt.date.today() else "yesterday" if t.date() == dt.date.today() - dt.timedelta(days=1) \
                else t.strftime("%b %d").replace(" 0", " ")
            when = f"last search {day} at {t.strftime('%I:%M %p').lstrip('0')}"
            if last.get("error"):
                when += " (failed)"
            elif "added" in last:
                when += f", {last['added']} new"
        except ValueError:
            pass
    if sched:
        bits.append(f"Morning search: {nice_time(sched)} daily")
    elif sched == "":
        bits.append("<a href='#morning'>Turn on morning search</a>")
    if when:
        bits.append(when)
    return "<p class='mute' style='margin:6px 0'>" + " · ".join(bits) + "</p>"


def morning_form(sched, cron=""):
    if sched is None and os.name != "nt":
        return (f'<details class="card" id="morning"><summary><b>Morning search</b> <span class="mute">(Mac and Linux)</span></summary>'
                f'<p class="mute">To have Job Hunter look for new jobs by itself every morning at 7:00, run <code>crontab -e</code> '
                f'and add this line. It only searches; it never applies.</p><pre>{html.escape(cron)}</pre></details>') if cron else ""
    on = bool(sched)
    t = sched if sched and sched != "on" else "07:00"
    return f"""<details class="card" id="morning"{' open' if not on else ''}><summary><b>Morning search</b>
<span class="mute">{'On: every day at ' + nice_time(t) if on else 'Off'}</span></summary>
<p class="mute">Job Hunter can look for new jobs by itself every morning, so new matches are waiting with a
<span class="newbadge">New</span> tag when you open it. It only searches and scores; it never applies. It runs quietly in the
background (no window), even if this page is closed. If your PC is off at that time, it runs when you next log in.</p>
<form method="post" action="/morning" style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
<label>Time <input type="time" name="time" value="{html.escape(t)}" required></label>
<button class="p">{'Change time' if on else 'Turn on morning search'}</button></form>
{'<form method="post" action="/morning" style="margin-left:8px"><input type="hidden" name="off" value="1"><button>Turn off</button></form>' if on else ''}
</details>"""
