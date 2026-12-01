"""State and city government job boards, chosen with the Government jobs menu in Settings.

For the state you pick, Job Hunter searches that state's own job board where its terms allow automated searching,
plus federal jobs located in the state (USAJOBS, if you've added a key). Jobs from these boards that are in your
chosen state are kept even when they are outside your usual area, since picking the state is how you ask for them.

Connected:
  New York        StateJobsNY (statejobs.ny.gov public vacancy list) and NYC Jobs (the City's open-data feed)
  Maine, Nebraska, North Carolina, Oklahoma, Oregon
                  the state's Workday career site (the same API the bank and insurer boards use)

Most other states post jobs on GovernmentJobs.com (NEOGOV), whose terms forbid automated searching, so they
aren't searched. If your state's official job board has an open API or an open-data feed, add it here and send
a pull request.
"""
import html
import re
import time
import urllib.parse
import urllib.request

from .config import UA
from .locations import _state_of, is_local
from .resume import US_STATES
from .sources import http_json, job, parse_date, src_workday, strip_html

GOV_SOURCES = ("usajobs", "stategov", "nycjobs", "nystate")

STATE_WORKDAY = {
    "ME": {"name": "State of Maine", "url": "https://maine.wd5.myworkdayjobs.com/Executive"},
    "NE": {"name": "State of Nebraska", "url": "https://son.wd108.myworkdayjobs.com/NebraskaStateCareers"},
    "NC": {"name": "State of North Carolina", "url": "https://nc.wd108.myworkdayjobs.com/NC_Careers"},
    "OK": {"name": "State of Oklahoma", "url": "https://okgov.wd1.myworkdayjobs.com/okgovjobs"},
    "OR": {"name": "State of Oregon", "url": "https://oregon.wd5.myworkdayjobs.com/SOR_External_Career_Site"},
}
STATE_TERMS = ["support", "help desk", "service desk", "information technology", "technical", "analyst"]


def state_boards(code):
    """Names of the state/city boards searched for a state (USAJOBS not included)."""
    if code == "NY":
        return ["StateJobsNY", "NYC Jobs"]
    return [STATE_WORKDAY[code]["name"] + " careers"] if code in STATE_WORKDAY else []


def in_chosen_state(j, profile):
    """A government job located in the state picked in Settings (kept even outside your usual area)."""
    code = (profile["search"].get("gov_state") or "").upper()
    return bool(code) and j.get("source") in GOV_SOURCES and code in _state_of(j.get("location") or "")


def _title_ok(title, targets):
    from .matching import title_score
    return title_score(title or "", targets)[0] >= 15


def _annual(amount, per="year"):
    try:
        n = float(str(amount).replace(",", "").replace("$", ""))
    except (TypeError, ValueError):
        return None
    return None if n <= 0 else n * 2080 if per == "hour" else n * 260 if per == "day" else n


def _get_text(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")

# ---------------------------------------------------------------------------------------------- NYC Jobs

NYC_FIELDS = ("job_id,agency,business_title,civil_service_title,title_classification,salary_range_from,"
              "salary_range_to,salary_frequency,work_location,job_description,minimum_qual_requirements,"
              "preferred_skills,additional_information,residency_requirement,posting_date,post_until")
# Postings only current City employees or people already on a civil service exam list can take.
NYC_CLOSED = re.compile(r"(?i)\b(open|available) only to\b|\bonly (open|available) to\b|"
                        r"must (currently )?(be|serve) permanent|permanent (civil service )?title of|"
                        r"passed the exam|final list number|reachable on the .{0,40}list")


def src_nycjobs(targets, lives_in_nyc=False, fetch=None):
    fetch = fetch or http_json
    since = time.strftime("%Y-%m-%dT00:00:00", time.gmtime(time.time() - 30 * 86400))
    q = urllib.parse.urlencode({"$select": NYC_FIELDS, "$limit": "5000", "$order": "posting_date DESC",
                                "$where": f"posting_type='External' AND posting_date > '{since}'"})
    out, seen = [], set()
    for r in fetch("https://data.cityofnewyork.us/resource/kpav-sd4t.json?" + q, timeout=60):
        jid, title = r.get("job_id"), (r.get("business_title") or "").strip()
        if not jid or jid in seen or not _title_ok(title, targets):
            continue
        seen.add(jid)
        text = "\n\n".join(x for x in (r.get("job_description"), r.get("minimum_qual_requirements"),
                                        r.get("preferred_skills"), r.get("additional_information")) if x)
        res = r.get("residency_requirement") or ""
        if NYC_CLOSED.search(text) or (res and not re.search(r"(?i)not required", res) and not lives_in_nyc):
            continue
        per = {"hourly": "hour", "daily": "day"}.get((r.get("salary_frequency") or "").lower(), "year")
        extra = [f"Civil service title: {r.get('civil_service_title')} ({r.get('title_classification')})",
                 f"Work location: {r.get('work_location')}" if r.get("work_location") else "",
                 f"Residency: {res}" if res else "", "New York City government job (NYC Jobs)."]
        url = f"https://cityjobs.nyc.gov/job/{jid}"
        mode = "hybrid" if re.search(r"(?i)\bhybrid\b|remote work|telework", text) else "onsite"
        out.append(job("nycjobs", jid, title.title() if title.isupper() else title,
                       "NYC " + (r.get("agency") or "").title(), "New York, NY", url, url,
                       strip_html(text) + "\n\n" + "\n".join(e for e in extra if e), parse_date(r.get("posting_date")),
                       (_annual(r.get("salary_range_from"), per), _annual(r.get("salary_range_to"), per)), mode))
    return out

# ---------------------------------------------------------------------------------------------- StateJobsNY

NYS = "https://statejobs.ny.gov/public/"


def _nys_fields(page):
    out = {}
    for lab, val in re.findall(r'<span class="leftCol">([\s\S]*?)</span>\s*<span class="rightCol">([\s\S]*?)</span>',
                               page):
        lab = html.unescape(re.sub(r"<[^>]+>", " ", lab)).strip()
        if lab and lab not in out:      # the contact block repeats City/State: keep the job's own
            out[lab] = strip_html(val)
    return out


def src_nystate(targets, get=None, sleep=time.sleep, max_details=60):
    """Only postings whose title fits are opened, one at a time with a pause."""
    get = get or _get_text
    picks = []
    for row in re.findall(r"<tr[^>]*>[\s\S]*?</tr>", get(NYS + "vacancyTable.cfm")):
        m = re.search(r'href="vacancyDetailsView\.cfm\?id=(\d+)"[^>]*>([\s\S]*?)</a>', row)
        if m:
            title = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
            if _title_ok(title, targets) and not re.search(r"(?i)programming|architect", title):
                picks.append((m.group(1), title))
    out = []
    for vid, title in picks[:max_details]:
        sleep(1.0)
        try:
            f = _nys_fields(get(NYS + f"vacancyDetailsView.cfm?id={vid}"))
        except Exception:
            continue
        text = " ".join(f.get(k, "") for k in ("Duties Description", "Additional Comments"))
        mode = ("remote" if re.search(r"(?i)\bfully remote\b|\b100% remote\b", text) else
                "hybrid" if (f.get("Telecommuting allowed?") or "").lower().startswith("y") else "onsite")
        sal = (None, None)
        m = re.search(r"\$\s?([\d,.]+)\s*to\s*\$\s?([\d,.]+)\s*(\w+)", f.get("Salary Range", ""))
        if m:
            per = "hour" if m.group(3).lower().startswith("hour") else "year"
            sal = (_annual(m.group(1), per), _annual(m.group(2), per))
        mdy = re.match(r"(\d\d)/(\d\d)/(\d\d)$", f.get("Date Posted", ""))
        desc = "\n\n".join(x for x in [
            f.get("Duties Description"), "Minimum qualifications: " + f.get("Minimum Qualifications", ""),
            f.get("Additional Comments"), "How to apply: " + f.get("Notes on Applying", ""),
            f"NY HELPS (no exam needed): {f.get('NY HELPS', '')}",
            "New York State government job (StateJobsNY)."] if x and not x.endswith(": "))
        url = NYS + f"vacancyDetailsView.cfm?id={vid}"
        out.append(job("nystate", vid, f.get("Title") or title, "NYS " + f.get("Agency", ""),
                       f"{f.get('City') or ''}, NY".lstrip(", "), url, url, desc,
                       parse_date(f"20{mdy.group(3)}-{mdy.group(1)}-{mdy.group(2)}") if mdy else None, sal, mode))
    return out

# ---------------------------------------------------------------------------------------------- all together


def tasks(profile, targets):
    """(name, function) pairs for the chosen state, for sources.fetch_all()."""
    code = (profile["search"].get("gov_state") or "").upper()
    out = []
    if code == "NY":
        lives_in_nyc = is_local(profile.get("city") or "", "New York", "NY")
        out += [("NYC Jobs", lambda: src_nycjobs(targets, lives_in_nyc)), ("StateJobsNY", lambda: src_nystate(targets))]
    elif code in STATE_WORKDAY:
        def state_workday(code=code):
            jobs = src_workday(STATE_WORKDAY[code], STATE_TERMS, targets)
            for j in jobs:
                j["id"] = "stategov:" + j["id"].split(":", 1)[1]
                j["source"] = "stategov"
                if code not in _state_of(j["location"]):
                    j["location"] = f"{j['location']}, {code}".lstrip(", ")
            return jobs
        out.append((STATE_WORKDAY[code]["name"], state_workday))
    return out


def state_name(code):
    return US_STATES.get((code or "").upper(), "")
