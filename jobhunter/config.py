"""Where Job Hunter keeps its files, and the default settings for a new profile.

Everything personal (your resume, profile, job database, cover letters) lives in one data
folder, `my-data/` next to the app by default. That folder is listed in .gitignore, so it is
never committed or shared. Set JOBHUNTER_HOME (or pass --home) to keep it somewhere else,
for example one folder per person when several people share a computer.
"""
import json
import os

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(APP_DIR, "data")          # shipped defaults (company boards, skills)
UA = "JobHunter/2.0 (open-source personal job search tool)"

_home = None

# Set inside the Docker image (see Dockerfile). There, data lives in a Docker volume, not in my-data/,
# and pre-fill can't open a browser window.
IN_CONTAINER = os.environ.get("JOBHUNTER_CONTAINER") == "1"


def data_place():
    """Where your files are kept, for page text (HTML): "on this computer, in the my-data folder"."""
    if IN_CONTAINER:
        return "on this computer, in Job Hunter's Docker volume (<code>jobhunter-data</code>)"
    return "on this computer, in the <code>my-data</code> folder"


def home():
    """The personal data folder. Created on first use."""
    global _home
    if _home is None:
        set_home(os.environ.get("JOBHUNTER_HOME") or os.path.join(APP_DIR, "my-data"))
    return _home


def set_home(path):
    global _home
    _home = os.path.abspath(os.path.expanduser(path))
    os.makedirs(os.path.join(_home, "resumes"), exist_ok=True)
    os.makedirs(os.path.join(_home, "letters"), exist_ok=True)


def path(*parts):
    return os.path.join(home(), *parts)


DEFAULT_PROFILE = {
    "first_name": "", "last_name": "", "email": "", "phone": "",
    "city": "", "state": "", "country": "United States", "postal_code": "",
    "linkedin": "", "github": "", "website": "", "current_company": "", "current_title": "",
    "years_experience": 0,
    "work_authorized": "",        # "yes" / "no" / "" (leave the question for you to answer)
    "needs_sponsorship": "",      # "yes" / "no" / ""
    "notice_period": "",
    "timezone": "",
    "resumes": [],                # [{"label": "Nursing", "file": "resumes/x.docx", "titles": ["Registered Nurse"]}]
                                  # "titles": the job titles this resume is used for (optional)
    "target_titles": [],          # plain job titles, e.g. "IT Support Specialist"
    "skills": [],                 # skills found on (or added to) your resume
    "achievements": [],           # resume lines with numbers, used by template cover letters
    "show_tips": True,            # hover tips and page tours (the "Show tips" box at the top of the app)
    "tour_seen": [],              # pages whose tour you've finished or skipped
    "setup": "done",              # "started" while a new user is going through the setup walkthrough
    "setup_step": 1,              # the walkthrough step to come back to if you leave part way
    "search": {
        "keywords": [],           # what to search job boards for (built from your titles)
        "workplace": ["remote", "hybrid", "onsite"],
        "location": "",           # e.g. "New York, NY" (used for hybrid and on-site jobs)
        "radius_miles": 30,       # used by Adzuna; other sources match your metro area
        "remote_country": "US",   # remote jobs must be open to people in this country
        "min_salary": 0,          # pay range from the slider, $0 to $300,000 a year (0 = any pay)
        "max_salary": 0,          # top of the pay range (0 = no maximum)
        "exclude_words": ["intern", "internship"],
        "max_age_days": 30,
        "min_match": 40,
        "gov_state": "",          # state for government jobs (state/city boards + federal jobs there), e.g. "NY"
    },
    "api_keys": {                 # optional extra job sources (free keys)
        "adzuna_app_id": "", "adzuna_app_key": "",
        "usajobs_email": "", "usajobs_key": "",
        "usajobs_enabled": False,   # USAJOBS search is off until you set it up (My profile > Set up USAJOBS)
        "themuse_key": "",
    },
}


PAY_MAX = 300000      # top of the pay range slider (USD a year)
PAY_STEP = 5000


def pay_target(p):
    """Your yearly pay target in USD, as set with the slider in My profile (0 = any pay).

    This is the one place the app reads your pay from: the search filter, the Match score and the
    salary that pre-fill types into applications all use it."""
    try:
        v = int(float((p or {}).get("search", {}).get("min_salary") or 0))
    except (TypeError, ValueError):
        return 0
    return max(0, min(PAY_MAX, v))


def pay_cap(p):
    """The top of your pay range in USD (0 = no maximum). Jobs whose lowest listed pay is above it are hidden."""
    try:
        v = int(float((p or {}).get("search", {}).get("max_salary") or 0))
    except (TypeError, ValueError):
        return 0
    return 0 if v <= 0 or v >= PAY_MAX else v


def salary_answer(p):
    """What pre-fill types when an application asks for your desired salary."""
    lo, hi = pay_target(p), pay_cap(p)
    if lo and hi:
        return f"${lo:,} - ${hi:,} (flexible)"
    if lo:
        return f"${lo:,}+ (flexible)"
    return f"Up to ${hi:,} (flexible)" if hi else ""


def _merge(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            out[k] = _merge(base[k], v)
        else:
            out[k] = v
    return out


def load_profile():
    p = path("profile.json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        stored = json.load(f)
    keys = stored.get("api_keys") or {}
    if keys.get("usajobs_key") and "usajobs_enabled" not in keys:
        keys["usajobs_enabled"] = True      # set up before the on/off switch existed: keep it on
    return _merge(DEFAULT_PROFILE, stored)


def save_profile(profile):
    with open(path("profile.json"), "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, ensure_ascii=False)


def load_companies():
    """Company job boards to check: the shipped list plus my-data/companies.json if present."""
    with open(os.path.join(DATA_DIR, "companies.json"), encoding="utf-8") as f:
        comps = json.load(f)
    extra = path("companies.json")
    if os.path.exists(extra):
        with open(extra, encoding="utf-8") as f:
            for k, v in json.load(f).items():
                if isinstance(v, list) and k == "workday":
                    known = {w.get("url") for w in comps.get(k, []) if isinstance(w, dict)}
                    comps[k] = comps.get(k, []) + [w for w in v if isinstance(w, dict) and w.get("url") not in known]
                elif isinstance(v, list):
                    comps[k] = sorted(set(comps.get(k, [])) | set(v))
    return comps
