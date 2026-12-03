"""Backup and restore, and saved searches.

Backup: one .zip of your data folder (my-data): the jobs database (with notes, contacts and interview rounds),
settings, saved answers, saved searches, resumes and cover letters. Restore puts a backup back; before it does,
Job Hunter saves a safety backup of what's there now in my-data/backups, so a restore can itself be undone.

Saved searches: name the Jobs page view you're on (tab, workplace setup, fit, sort, posted within, keywords)
together with your pay range and government-jobs state, and switch back to it in one click.
"""
import datetime as dt
import html
import io
import json
import os
import re
import sqlite3
import tempfile
import urllib.parse
import zipfile

APP = "Job Hunter"
# digest_password.txt is never listed here, so it is never backed up or restored.
SETTINGS = ["profile.json", "companies.json", "answers.json", "learning.json", "saved_searches.json",
            "offers.json", "digest.json"]
FOLDERS = {"resumes": (".docx", ".pdf", ".txt", ".md"), "letters": (".txt", ".md")}
MAX_UPLOAD = 60 * 1024 * 1024
SAVED = "saved_searches.json"
_FILE = re.compile(r"[A-Za-z0-9 _().,'&+-]{1,150}")


def _stamp():
    return dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")


def make_zip(home):
    """The backup of the data folder (my-data) as bytes: jobs.db, settings, resumes and cover letters.
    The browser profile, fill.log and earlier safety backups are left out."""
    buf = io.BytesIO()
    files = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        db_path = os.path.join(home, "jobs.db")
        if os.path.isfile(db_path):
            with tempfile.TemporaryDirectory() as tmp:
                copy = os.path.join(tmp, "jobs.db")
                src, dst = sqlite3.connect(db_path), sqlite3.connect(copy)
                try:
                    src.backup(dst)        # a consistent copy even while the app is running
                finally:
                    dst.close()
                    src.close()
                z.write(copy, "jobs.db")
                files.append("jobs.db")
        for name in SETTINGS:
            p = os.path.join(home, name)
            if os.path.isfile(p):
                z.write(p, name)
                files.append(name)
        for folder in FOLDERS:
            d = os.path.join(home, folder)
            for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
                arc = f"{folder}/{name}"
                if _safe_name(arc) and os.path.isfile(os.path.join(d, name)):
                    z.write(os.path.join(d, name), arc)
                    files.append(arc)
        z.writestr("manifest.json", json.dumps({"app": APP, "created": dt.datetime.now().isoformat(timespec="seconds"),
                                                "files": files}, indent=2))
    return buf.getvalue()


def filename():
    return f"JobHunter_backup_{_stamp()}.zip"


def save_safety(home):
    os.makedirs(os.path.join(home, "backups"), exist_ok=True)
    path = os.path.join(home, "backups", f"before_restore_{_stamp()}.zip")
    with open(path, "wb") as f:
        f.write(make_zip(home))
    return path


def _safe_name(n):
    """Only the files a backup can hold, so a restore can't write anywhere else."""
    if n in ("jobs.db", "manifest.json") or n in SETTINGS:
        return n
    folder, _, name = n.partition("/")
    if folder in FOLDERS and _FILE.fullmatch(name) and not name.startswith(".") and name.lower().endswith(FOLDERS[folder]):
        return n
    return None


def _file_ok(n, b):
    low = n.lower()
    if low.endswith(".docx"):
        try:
            zipfile.ZipFile(io.BytesIO(b)).getinfo("word/document.xml")
        except (zipfile.BadZipFile, KeyError):
            return False
    if low.endswith(".pdf"):
        return b.startswith(b"%PDF")
    return True


def restore(home, data):
    """Check the backup, save a safety copy of the current state, then put the backup's files in place.
    Returns (ok, message)."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        man = json.loads(z.read("manifest.json"))
    except (zipfile.BadZipFile, KeyError, ValueError):
        return False, "That isn't a Job Hunter backup (.zip from the Backup page). Nothing was changed."
    if not isinstance(man, dict) or man.get("app") != APP:
        return False, "That .zip wasn't made by Job Hunter's Backup page. Nothing was changed."
    names = [n for n in z.namelist() if not n.endswith("/")]
    bad = [n for n in names if not _safe_name(n)]
    if bad:
        return False, f"The backup has unexpected files ({', '.join(bad[:3])}). Nothing was changed."
    staged = {}
    for n in names:
        if n == "manifest.json":
            continue
        b = z.read(n)
        if n.endswith(".json"):
            try:
                json.loads(b.decode("utf-8"))
            except ValueError:
                return False, f"{n} in the backup is damaged. Nothing was changed."
        if not _file_ok(n, b):
            return False, f"{n} in the backup is damaged. Nothing was changed."
        staged[n] = b
    if "jobs.db" in staged:
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "check.db")
            with open(p, "wb") as f:
                f.write(staged["jobs.db"])
            try:
                c = sqlite3.connect(p)
                ok = c.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and \
                    c.execute("SELECT name FROM sqlite_master WHERE name='jobs'").fetchone()
                c.close()
            except sqlite3.DatabaseError:
                ok = False
            if not ok:
                return False, "The jobs database in the backup is damaged. Nothing was changed."
    safety = save_safety(home)
    for n, b in staged.items():
        if n == "jobs.db":
            continue
        dest = os.path.join(home, *n.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".restoring"
        with open(tmp, "wb") as f:
            f.write(b)
        os.replace(tmp, dest)
    if "jobs.db" in staged:
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "restore.db")
            with open(p, "wb") as f:
                f.write(staged["jobs.db"])
            src, live = sqlite3.connect(p), sqlite3.connect(os.path.join(home, "jobs.db"))
            try:
                src.backup(live)        # copies into the open database file, so the app keeps running
            finally:
                live.close()
                src.close()
    when = str(man.get("created", ""))[:16].replace("T", " ")
    return True, (f"Restored the backup from {when}. What you had before is saved as "
                  f"backups/{os.path.basename(safety)} in your data folder, in case you want it back.")


def safety_list(home):
    d = os.path.join(home, "backups")
    if not os.path.isdir(d):
        return []
    return sorted((f for f in os.listdir(d) if f.endswith(".zip")), reverse=True)[:10]


def page(home, flash=""):
    esc = html.escape
    safes = safety_list(home)
    flash_html = f'<p class="flash">{esc(flash)}</p>' if flash else ""
    return f"""<h2>Backup and restore</h2>{flash_html}
<div class="card"><b>Back up</b><p class="mute" style="margin:6px 0">Saves one .zip with your jobs and their history,
interview notes, contacts, settings, saved answers, saved searches, resumes and cover letters. Keep it somewhere safe,
like a cloud drive or a USB stick. It holds personal details, so don't share it.</p>
<div class="btns"><a class="b p" href="/backup/download">Download backup</a></div></div>
<div class="card"><b>Restore</b><p class="mute" style="margin:6px 0">Replaces everything in Job Hunter with a backup.
A safety copy of what's here now is saved first in the <code>backups</code> folder inside your data folder.</p>
<form method="post" action="/backup/restore" enctype="multipart/form-data"
 onsubmit="return confirm('Replace all your current jobs and settings with this backup? A safety copy is saved first.')">
<input type="file" name="file" accept=".zip" required> <button>Restore this backup</button></form>
{('<p class="mute" style="margin:8px 0 0">Safety copies: ' + ', '.join(esc(s) for s in safes) + '</p>') if safes else ''}</div>"""


# --------------------------------------------------------------------------- saved searches

def load_saved(home):
    try:
        with open(os.path.join(home, SAVED), encoding="utf-8") as f:
            v = json.load(f)
        return [s for s in v if isinstance(s, dict) and s.get("name")] if isinstance(v, list) else []
    except (OSError, ValueError):
        return []


def write_saved(home, items):
    p = os.path.join(home, SAVED)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2)
    os.replace(p + ".tmp", p)


def clean_view(q):
    """Keep only the Jobs page filters from a query string like '/?s=new&wp=remote&fit=55'."""
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(q or "/").query)
    keep = {k: qs[k][0] for k in ("s", "wp", "fit", "sort", "age", "q", "miss") if k in qs and qs[k][0]}
    return "/?" + urllib.parse.urlencode(keep) if keep else "/"


def save_search(home, name, view, pay_min, pay_max, gov_state):
    name = re.sub(r"\s+", " ", (name or "")).strip()[:40]
    if not name:
        return "Give the search a name first."
    items = [s for s in load_saved(home) if s["name"].lower() != name.lower()]
    items.append({"name": name, "view": clean_view(view), "pay_min": int(pay_min or 0), "pay_max": int(pay_max or 0),
                  "gov_state": gov_state or ""})
    write_saved(home, items[-20:])
    return f"Saved this setup as “{name}”."


def delete_search(home, name):
    items = load_saved(home)
    left = [s for s in items if s["name"] != name]
    write_saved(home, left)
    return f"Deleted the saved search “{name}”." if len(left) < len(items) else "That saved search was already gone."


def find(home, name):
    return next((s for s in load_saved(home) if s["name"] == name), None)


def bar(home, back, fmt_range):
    """The Saved Searches strip on the Jobs page."""
    esc = html.escape
    items = load_saved(home)
    chips = "".join(
        f'<span class="ss"><form method="post" action="/saved/use"><input type="hidden" name="name" value="{esc(s["name"])}">'
        f'<button title="{esc(s["view"])} · pay {esc(fmt_range(s.get("pay_min", 0), s.get("pay_max", 0)))}'
        f'{" · gov: " + esc(s["gov_state"]) if s.get("gov_state") else ""}">{esc(s["name"])}</button></form>'
        f'<form method="post" action="/saved/delete" onsubmit="return confirm(\'Delete this saved search?\')">'
        f'<input type="hidden" name="name" value="{esc(s["name"])}"><input type="hidden" name="back" value="{esc(back)}">'
        f'<button class="x" title="Delete" aria-label="Delete {esc(s["name"])}">×</button></form></span>' for s in items)
    return (f"<section data-tour='saved'><h3 class='sec'>Saved Searches</h3><div id='saved-nav' class='ssbar'>{chips or '<span class=mute>None yet.</span>'}"
            f"<form method='post' action='/saved/add' class='ssadd'><input type='hidden' name='view' value='{esc(back)}'>"
            f"<input class='in' type='text' name='name' maxlength='40' placeholder='Name it, e.g. Remote only' aria-label='Name for this saved search' required>"
            f"<button>Save current setup</button></form></div>"
            f"<p class='mute' style='margin:4px 0 0'>A saved search remembers this page's filters and keywords, your pay range "
            f"and your government-jobs state. Click one to switch everything back in one go.</p></section>")


CSS = """.ssbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:8px}.ss{display:inline-flex;align-items:center}
.ss form{margin:0}.ss button{border-radius:999px 0 0 999px}.ss button.x{border-radius:0 999px 999px 0;border-left:0;padding-left:8px;padding-right:10px}
.ssadd{display:flex;gap:6px;flex-wrap:wrap;margin:0;align-items:center}.ssadd .in{width:16em;flex:0 1 16em;max-width:100%}
form.kw{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:8px 0 0}form.kw .in{width:20em;flex:0 1 20em;max-width:100%}
"""
