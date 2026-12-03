"""Morning digest: after the morning search, a short list of the best new matches, for you only.

It goes three places, each of which you can turn off on the Morning digest page:
  - a notification on Windows ("Job Hunter: 6 new matches"); clicking it opens the digest
  - my-data/digest.html (opens without the app running)
  - optionally an email to your own address (the one in My profile, and only that one), sent through your
    email provider's SMTP server. This needs an app password saved in my-data/digest_password.txt (or the
    JOBHUNTER_SMTP_PASSWORD environment variable). It's never put in backups or anywhere else.
Nothing is ever sent to employers or anyone else.
"""
import base64
import datetime as dt
import html
import json
import os
import smtplib
import ssl
import subprocess
import sys
import urllib.parse
from email.message import EmailMessage

FILE = "digest.json"
PASSWORD_FILE = "digest_password.txt"
OUT = "digest.html"
DEFAULTS = {"notify": True, "email": False, "top": 10, "min_match": 0, "smtp_host": "smtp.gmail.com", "smtp_port": 587,
            "last_run": "", "last_count": 0, "last_email": ""}


def load(home):
    try:
        with open(os.path.join(home, FILE), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    return dict(DEFAULTS, **(d if isinstance(d, dict) else {}))


def save(home, cfg):
    p = os.path.join(home, FILE)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(p + ".tmp", p)


def password(home):
    pw = os.environ.get("JOBHUNTER_SMTP_PASSWORD", "")
    if not pw:
        try:
            with open(os.path.join(home, PASSWORD_FILE), encoding="utf-8") as f:
                pw = f.read().strip()
        except OSError:
            pw = ""
    return pw.replace(" ", "")


def pick(con, since, cfg, threshold):
    """New jobs found since `since` (ISO time), best Match first."""
    lo = max(threshold, int(cfg.get("min_match") or 0))
    return con.execute("SELECT * FROM jobs WHERE status='new' AND first_seen >= ? AND score >= ? "
                       "ORDER BY score DESC, first_seen DESC LIMIT ?", (since, lo, int(cfg.get("top") or 10))).fetchall()


def app_url():
    return f"http://127.0.0.1:{os.environ.get('JOBHUNTER_PORT', '8765')}"


def _job_line(r, fit, pay, standalone):
    esc = html.escape
    app = f"{app_url()}/job?id={urllib.parse.quote(r['id'])}"
    listing = r["apply_url"] or r["url"] or app
    f = fit(r)
    return (f"<tr><td style='padding:8px 0;border-bottom:1px solid #ddd'><a href='{esc(listing)}' style='font-weight:600'>"
            f"{esc(r['title'] or '')}</a><br><span style='color:#666'>{esc(r['company'] or '')} · {esc(r['location'] or 'Remote')}"
            f"{' · ' + esc(pay(r)) if pay(r) else ''}</span><br><span style='font-size:13px'>Match {r['score']}"
            f"{f' · Fit {f}' if f is not None else ''} · <a href='{esc(app)}'>open in Job Hunter</a></span></td></tr>")


def render(rows, total_new, fit, pay, when, standalone=True):
    esc = html.escape
    if rows:
        lines = "".join(_job_line(r, fit, pay, standalone) for r in rows)
        more = (f"<p style='color:#666'>{total_new - len(rows)} more new jobs are waiting in Job Hunter.</p>"
                if total_new > len(rows) else "")
        body = f"<table style='border-collapse:collapse;width:100%'>{lines}</table>{more}"
    else:
        body = "<p>No new matches this morning.</p>"
    head = f"Job Hunter: {len(rows)} new match{'es' if len(rows) != 1 else ''}"
    inner = (f"<h2 style='margin:0 0 4px'>{esc(head)}</h2><p style='color:#666;margin:0 0 10px'>Morning search, "
             f"{esc(when)}. Job Hunter never applies for you; open a job to pre-fill it, then review and submit "
             f"yourself.</p>{body}<p style='font-size:13px;color:#666'>Links that say “open in Job Hunter” work "
             f"while the app is running.</p>")
    if not standalone:      # inside the app: use the page's colours so it follows light and dark mode
        return inner.replace("color:#666", "color:var(--mute)").replace("#ddd", "var(--line)")
    return (f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{esc(head)}</title></head><body style='font-family:Segoe UI,system-ui,sans-serif;max-width:680px;"
            f"margin:20px auto;padding:0 16px;color:#222;background:#fff'>{inner}</body></html>")


def text_version(rows, fit, pay):
    out = []
    for r in rows:
        f = fit(r)
        out.append(f"- {r['title']} at {r['company']} ({r['location'] or 'Remote'})"
                   f"{', ' + pay(r) if pay(r) else ''}. Match {r['score']}{f', Fit {f}' if f is not None else ''}.\n"
                   f"  {r['apply_url'] or r['url']}")
    return "\n".join(out) or "No new matches this morning."


def notify(title, line, target):
    """A Windows notification that opens `target` when clicked. Quietly does nothing elsewhere."""
    if sys.platform != "win32":
        return False
    esc = html.escape
    xml = (f"<toast activationType='protocol' launch='{esc(target)}'><visual><binding template='ToastGeneric'>"
           f"<text>{esc(title)}</text><text>{esc(line)}</text></binding></visual></toast>")
    ps = ("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
          "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null;"
          "$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml(@'\n" + xml + "\n'@);"
          "$t = [Windows.UI.Notifications.ToastNotification]::new($x);"
          "$id = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
          "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show($t)")
    enc = base64.b64encode(ps.encode("utf-16-le")).decode("ascii")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc], timeout=30,
                       capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def send_email(cfg, profile, pw, subject, text, html_body):
    """Email the digest to your own address. Raises on failure."""
    me = (profile.get("email") or "").strip()
    if not me or "@" not in me:
        raise ValueError("there's no email address in your profile")
    if not pw:
        raise ValueError("no app password saved yet (see the steps on the Morning digest page)")
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, me, me
    msg.set_content(text)
    msg.add_alternative(html_body, subtype="html")
    with smtplib.SMTP(cfg.get("smtp_host") or "smtp.gmail.com", int(cfg.get("smtp_port") or 587), timeout=30) as s:
        s.starttls(context=ssl.create_default_context())
        s.login(me, pw)
        s.send_message(msg, from_addr=me, to_addrs=[me])     # to you, and only you
    return me


def run(home, con, since, profile, threshold, fit, pay, log=print):
    """Called by the morning search once it has finished."""
    cfg = load(home)
    rows = pick(con, since, cfg, threshold)
    total = con.execute("SELECT COUNT(*) FROM jobs WHERE status='new' AND first_seen >= ?", (since,)).fetchone()[0]
    when = dt.datetime.now().strftime("%A %b %d, %I:%M %p").replace(" 0", " ")
    page = render(rows, total, fit, pay, when)
    path = os.path.join(home, OUT)
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    cfg.update(last_run=dt.datetime.now().isoformat(timespec="seconds"), last_count=len(rows), last_since=since)
    title = f"Job Hunter: {len(rows)} new match{'es' if len(rows) != 1 else ''}"
    line = (f"Top: {rows[0]['title']} at {rows[0]['company']} (Match {rows[0]['score']})" if rows
            else "No new matches this morning.")
    if cfg.get("notify") and rows:
        notify(title, line, "file:///" + path.replace("\\", "/").lstrip("/"))
    if cfg.get("email") and rows:
        try:
            send_email(cfg, profile, password(home), title, text_version(rows, fit, pay), page)
            cfg["last_email"] = "sent " + cfg["last_run"]
            log("Digest emailed to you.")
        except Exception as e:
            cfg["last_email"] = f"failed {cfg['last_run']}: {str(e)[:160]}"
            log(f"Digest email failed: {e}")
    save(home, cfg)
    log(f"Digest: {len(rows)} new match{'es' if len(rows) != 1 else ''}.")
    return rows


def page(home, con, profile, threshold, fit, pay, flash=""):
    esc = html.escape
    cfg = load(home)
    since = cfg.get("last_since") or (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).isoformat()
    rows = pick(con, since, cfg, threshold)
    total = con.execute("SELECT COUNT(*) FROM jobs WHERE status='new' AND first_seen >= ?", (since,)).fetchone()[0]
    when = (cfg.get("last_run") or "")[:16].replace("T", " ") or "not run yet"
    me = esc(profile.get("email") or "(no email in your profile)")
    has_pw = bool(password(home))
    flash_html = f'<p class="flash">{esc(flash)}</p>' if flash else ""
    chk = lambda k: " checked" if cfg.get(k) else ""
    status = esc(cfg.get("last_email") or "")
    setup = f"""<details class="card"{' open' if cfg.get('email') and not has_pw else ''}><summary><b>Set up the email (optional)</b>
<span class="mute"> · {'app password saved' if has_pw else 'no app password saved yet'}</span></summary>
<p>The digest is emailed from your own account to your own address, {me}, and nowhere else. Your email provider
needs an <i>app password</i> for that (a separate password just for Job Hunter that you can cancel any time):</p>
<ol><li>Gmail: turn on 2-Step Verification, then open
<a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noopener">Google app passwords</a>, name it Job Hunter and copy the 16 letters.</li>
<li>In your data folder (<code>my-data</code>), make a text file named <code>{PASSWORD_FILE}</code> and paste the 16 letters into it. Save it.</li>
<li>Tick “Email it to me” below and click <b>Send a test email to me</b>.</li></ol>
<p class="mute">The password file stays on this computer. It isn't put in backups, and Job Hunter only uses it to send the digest to you.
For Outlook or another provider, change the server below.</p></details>"""
    return f"""<h2>Morning digest</h2>{flash_html}
<p class="mute">After the morning search, Job Hunter picks the best new matches and lets you know. Nothing is sent to
employers or anyone else. Last digest: {esc(when)}{f" · email {status}" if status else ""}.</p>
<form method="post" action="/digest/settings" class="card oform"><b>Settings</b><div class="ogrid" style="margin-top:8px">
<label class="ofld"><span><input type="checkbox" name="notify" value="1"{chk('notify')}> Notification <small class="mute">(Windows only)</small></span></label>
<label class="ofld"><span><input type="checkbox" name="email" value="1"{chk('email')}> Email it to me <small class="mute">({me})</small></span></label>
<label class="ofld"><span>How many jobs</span><input class="in" type="text" name="top" inputmode="numeric" value="{int(cfg.get('top') or 10)}"></label>
<label class="ofld"><span>Lowest Match to include <small class="mute">0 = everything shown on the Jobs page</small></span>
<input class="in" type="text" name="min_match" inputmode="numeric" value="{int(cfg.get('min_match') or 0)}"></label>
<label class="ofld"><span>Email server <small class="mute">SMTP, port 587</small></span><input class="in" type="text" name="smtp_host" value="{esc(cfg.get('smtp_host') or '')}"></label>
</div><div class="btns"><button class="p">Save</button></div></form>
<form method="post" action="/digest/test" class="btns"><button{'' if has_pw else ' disabled title="Save an app password first"'}>Send a test email to me</button>
<span class="mute">Sends the digest below to {me}.</span></form>
{setup}
<div class="card">{render(rows, total, fit, pay, when, standalone=False)}</div>"""
