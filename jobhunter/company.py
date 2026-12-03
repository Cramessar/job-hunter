"""Company info for a job, looked up only when you click "Look up company info" on that job.

Nothing is fetched ahead of time. A lookup asks three free public sources, then keeps the result for 14 days so
opening the job again costs nothing:
  - Wikidata: size (employees), industry, founded, headquarters, website
  - Wikipedia: a short description
  - Google News (RSS search): the latest headlines that mention the company
The careers page comes from the job's own listing (Greenhouse, Lever, Ashby, Workday boards) or the company website.
"""
import datetime as dt
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from . import config

UA = config.UA
KEEP_DAYS = 14
# Words in a Wikidata description that mean the entry is a business, not a word, place or person.
_BIZ = re.compile(r"\b(company|companies|corporation|business|enterprise|firm|bank|startup|software|"
                  r"technology|platform|provider|maker|manufacturer|retailer|insurer|agency|department|"
                  r"organi[sz]ation|nonprofit|non-profit|institution|group|conglomerate|fintech|service|"
                  r"subsidiary|brand|developer|publisher|university|hospital|health system|employer)\b", re.I)
_SUFFIX = re.compile(r",?\s+(inc\.?|llc|ltd\.?|corp\.?|corporation|co\.?|l\.p\.|plc|gmbh)$", re.I)


def setup(con):
    con.execute("CREATE TABLE IF NOT EXISTS company_info (company_key TEXT PRIMARY KEY, company TEXT, fetched TEXT, data TEXT)")


def _get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, application/rss+xml, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _json(url):
    return json.loads(_get(url).decode("utf-8", "replace"))


def clean_name(name):
    return _SUFFIX.sub("", (name or "").strip())


# --------------------------------------------------------------------------- Wikidata / Wikipedia

def _claim_values(ent, prop):
    out = []
    for c in ent.get("claims", {}).get(prop, []):
        v = c.get("mainsnak", {}).get("datavalue", {}).get("value")
        if v is not None:
            out.append(v)
    return out


def pick_entity(results, name):
    """The search hit that is a business with this name, or None. Wrong matches are worse than none."""
    want = re.sub(r"[^a-z0-9]", "", clean_name(name).lower())
    for hit in results:
        label = re.sub(r"[^a-z0-9]", "", (hit.get("label") or "").lower())
        alias = [re.sub(r"[^a-z0-9]", "", a.lower()) for a in (hit.get("aliases") or [])]
        m = hit.get("match") or {}
        named = want and (label == want or want in alias or re.sub(r"[^a-z0-9]", "", (m.get("text") or "").lower()) == want
                          or label.startswith(want) and len(label) - len(want) <= 12
                          or len(label) >= 4 and want.startswith(label) and len(want) - len(label) <= 12)
        if named and _BIZ.search(hit.get("description") or ""):
            return hit
    return None


def _labels(ids):
    if not ids:
        return {}
    d = _json("https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "wbgetentities", "ids": "|".join(ids[:20]), "props": "labels", "languages": "en", "format": "json"}))
    return {k: v.get("labels", {}).get("en", {}).get("value", "") for k, v in d.get("entities", {}).items()}


def facts_from_entity(ent, labels):
    def latest_amount(prop):
        best = None
        for c in ent.get("claims", {}).get(prop, []):
            v = c.get("mainsnak", {}).get("datavalue", {}).get("value") or {}
            when = ""
            for q in c.get("qualifiers", {}).get("P585", []):
                when = q.get("datavalue", {}).get("value", {}).get("time", "")
            try:
                n = int(float(str(v.get("amount", "")).lstrip("+")))
            except ValueError:
                continue
            if best is None or when > best[1]:
                best = (n, when)
        return best

    f = {}
    emp = latest_amount("P1128")
    if emp:
        f["employees"] = emp[0]
        f["employees_year"] = emp[1][1:5] if emp[1] else ""
    inds = [labels.get(v.get("id"), "") for v in _claim_values(ent, "P452") if isinstance(v, dict)]
    f["industry"] = ", ".join(x for x in inds if x)[:120]
    hq = [labels.get(v.get("id"), "") for v in _claim_values(ent, "P159") if isinstance(v, dict)]
    f["headquarters"] = next((x for x in hq if x), "")
    inc = [v.get("time", "") for v in _claim_values(ent, "P571") if isinstance(v, dict)]
    f["founded"] = inc[0][1:5] if inc and inc[0][1:5].isdigit() else ""
    sites = [v for v in _claim_values(ent, "P856") if isinstance(v, str)]
    f["website"] = sites[0] if sites else ""
    owners = [labels.get(v.get("id"), "") for v in _claim_values(ent, "P749") if isinstance(v, dict)]
    f["parent"] = next((x for x in owners if x), "")
    f["wiki_title"] = ent.get("sitelinks", {}).get("enwiki", {}).get("title", "")
    return f


def wikidata(name):
    res = _json("https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "wbsearchentities", "search": clean_name(name), "language": "en", "type": "item", "limit": 10,
         "format": "json"})).get("search", [])
    hit = pick_entity(res, name)
    if not hit:
        return {}
    d = _json("https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "wbgetentities", "ids": hit["id"], "props": "claims|sitelinks|descriptions", "languages": "en",
         "sitefilter": "enwiki", "format": "json"}))
    ent = d.get("entities", {}).get(hit["id"], {})
    ids = [v.get("id") for p in ("P452", "P159", "P749") for v in _claim_values(ent, p) if isinstance(v, dict)]
    f = facts_from_entity(ent, _labels([i for i in ids if i]))
    f["described_as"] = hit.get("description", "")
    f["wikidata"] = "https://www.wikidata.org/wiki/" + hit["id"]
    return f


def wikipedia_summary(title):
    if not title:
        return {}
    d = _json("https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_")))
    return {"summary": (d.get("extract") or "")[:700],
            "wikipedia": d.get("content_urls", {}).get("desktop", {}).get("page", "")}


# --------------------------------------------------------------------------- news

def parse_news(xml_bytes, limit=6):
    items = []
    root = ET.fromstring(xml_bytes)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        src = (it.findtext("source") or "").strip()
        if src and title.endswith(" - " + src):
            title = title[: -len(src) - 3]
        when = it.findtext("pubDate") or ""
        try:
            day = dt.datetime.strptime(when[:16], "%a, %d %b %Y").date().isoformat()
        except ValueError:
            day = ""
        link = (it.findtext("link") or "").strip()
        if title and link.startswith("http"):
            items.append({"title": title, "source": src, "date": day, "url": link})
    items.sort(key=lambda x: x["date"], reverse=True)
    return items[:limit]


def news(name):
    q = f'"{clean_name(name)}" when:90d'
    return parse_news(_get("https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"})))


# --------------------------------------------------------------------------- careers page

def careers_url(job_url, website=""):
    u = urllib.parse.urlparse(job_url or "")
    host, parts = u.netloc.lower(), [p for p in u.path.split("/") if p]
    if host.endswith("greenhouse.io") and parts:
        board = parts[0] if parts[0] not in ("embed",) else (urllib.parse.parse_qs(u.query).get("for", [""])[0])
        if board:
            return f"https://job-boards.greenhouse.io/{board}"
    if host == "jobs.lever.co" and parts:
        return f"https://jobs.lever.co/{parts[0]}"
    if host == "jobs.ashbyhq.com" and parts:
        return f"https://jobs.ashbyhq.com/{parts[0]}"
    if "myworkdayjobs.com" in host:
        keep = [p for p in parts[:2] if p != "job"]
        if keep and re.fullmatch(r"[a-z]{2}-[A-Z]{2}", keep[0]):
            keep = keep[1:2] if len(keep) > 1 else []
        return f"{u.scheme}://{u.netloc}/" + "/".join(keep[:1])
    if website:
        return website.rstrip("/") + "/careers"
    return ""


# --------------------------------------------------------------------------- lookup + cache

def cached(con, key):
    r = con.execute("SELECT * FROM company_info WHERE company_key=?", (key,)).fetchone()
    if not r:
        return None
    try:
        return {"fetched": r["fetched"], **json.loads(r["data"])}
    except ValueError:
        return None


def lookup(con, key, name, job_url=""):
    """Ask the public sources now, save the result, and return it. Each source can fail on its own."""
    data, errors = {"name": name}, []
    try:
        data.update(wikidata(name))
    except Exception as e:
        errors.append(f"Wikidata: {str(e)[:80]}")
    try:
        data.update(wikipedia_summary(data.get("wiki_title", "")))
    except Exception as e:
        errors.append(f"Wikipedia: {str(e)[:80]}")
    try:
        data["news"] = news(name)
        cn = clean_name(name)
        if not data.get("wikidata") or len(cn) <= 4:
            # No profile matched, or the name is short (like "PAR"): the search also returns stories that just use
            # the word, so keep only headlines with the name written exactly as the company writes it.
            exact = re.compile(r"(?<![A-Za-z0-9])" + re.escape(cn) + r"(?![A-Za-z0-9])")
            data["news"] = [n for n in data["news"] if exact.search(n["title"])]
            data["news_loose"] = True
    except Exception as e:
        data["news"] = []
        errors.append(f"News: {str(e)[:80]}")
    data["careers"] = careers_url(job_url, data.get("website", ""))
    data["errors"] = errors
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    con.execute("INSERT OR REPLACE INTO company_info VALUES (?,?,?,?)", (key, name, now, json.dumps(data)))
    con.commit()
    return {"fetched": now, **data}


def is_stale(info):
    try:
        t = dt.datetime.fromisoformat(info["fetched"])
        return dt.datetime.now(dt.timezone.utc) - t > dt.timedelta(days=KEEP_DAYS)
    except (KeyError, ValueError, TypeError):
        return True


def size_band(n):
    for cut, lab in ((10, "1-10"), (50, "11-50"), (200, "51-200"), (500, "201-500"), (1000, "501-1,000"),
                     (5000, "1,001-5,000"), (10000, "5,001-10,000")):
        if n <= cut:
            return lab
    return "10,000+"


def _a(url, text):
    esc = html.escape
    return f'<a href="{esc(url)}" target="_blank" rel="noopener">{esc(text)}</a>' if url else ""


def body(info, company, search_q):
    """The inside of the Company info card for a lookup result."""
    esc = html.escape
    rows = []
    if info.get("employees"):
        yr = f" ({info['employees_year']})" if info.get("employees_year") else ""
        rows.append(("Size", f"about {info['employees']:,} employees{yr} · {size_band(info['employees'])}"))
    for k, lab in (("industry", "Industry"), ("founded", "Founded"), ("headquarters", "Headquarters"), ("parent", "Part of")):
        if info.get(k):
            rows.append((lab, esc(str(info[k]))))
    if info.get("website"):
        rows.append(("Website", _a(info["website"], re.sub(r"^https?://(www\.)?", "", info["website"]).rstrip("/"))))
    if info.get("careers"):
        rows.append(("Careers page", _a(info["careers"], "Open careers page")))
    facts = "".join(f"<tr><th>{lab}</th><td>{val}</td></tr>" for lab, val in rows)
    found = bool(info.get("employees") or info.get("industry") or info.get("summary"))
    about = (f"<p style='margin:8px 0'>{esc(info['summary'])}</p>" if info.get("summary") else "")
    if not found:
        about = ("<p class='mute' style='margin:8px 0'>No public company profile matched this name, so size and industry "
                 "aren't shown. That's common for small or private companies; the links below still work.</p>")
    items = info.get("news") or []
    loose = ("<p class='mute' style='margin:2px 0'>Other companies share this name, so some of these headlines may "
             "not be about this one.</p>" if info.get("news_loose") and items else "")
    newsl = ("<p style='margin:10px 0 2px'><b>Recent news</b> <span class='mute'>(last 90 days)</span></p>" + loose + "<ul class='cnews'>"
             + "".join(f"<li>{_a(n['url'], n['title'])} <span class='mute'>· {esc(n.get('source', ''))}"
                       f"{' · ' + esc(n['date']) if n.get('date') else ''}</span></li>" for n in items) + "</ul>"
             if items else "<p class='mute' style='margin:10px 0 2px'>No news headlines in the last 90 days.</p>")
    more = " · ".join(x for x in (
        _a(info.get("wikipedia", ""), "Wikipedia"),
        _a("https://www.glassdoor.com/Search/results.htm?keyword=" + urllib.parse.quote(search_q), "Glassdoor reviews"),
        _a("https://www.linkedin.com/search/results/companies/?keywords=" + urllib.parse.quote(search_q), "LinkedIn"),
        _a("https://news.google.com/search?q=" + urllib.parse.quote(f'"{search_q}"'), "More news")) if x)
    check = (f"<p class='mute' style='margin:6px 0 0'>Matched to “{esc(info.get('described_as', ''))}”. "
             "If that's a different company with the same name, ignore the facts above.</p>" if info.get("described_as") else "")
    errs = (f"<p class='mute' style='margin:6px 0 0'>Couldn't reach: {esc('; '.join(info['errors']))}</p>"
            if info.get("errors") else "")
    when = (info.get("fetched") or "")[:10]
    return (f"{about}{'<table class=cfacts>' + facts + '</table>' if facts else ''}{check}{newsl}"
            f"<p style='margin:8px 0 0'>{more}</p>{errs}"
            f"<p class='mute' style='margin:6px 0 0'>Looked up {esc(when)}.</p>")


def card(con, key, company, job_id):
    """Company info card on a job page. Shows a saved lookup if there is one; otherwise only a button."""
    esc = html.escape
    info = cached(con, key)
    inner = body(info, company, clean_name(company)) if info else (
        "<p class='mute' style='margin:6px 0'>Size, industry, recent news and the careers page. Looked up only when you "
        "click, so nothing is fetched for jobs you aren't interested in.</p>")
    label = "Refresh" if info else "Look up company info"
    stale = " <span class='mute'>(over two weeks old)</span>" if info and is_stale(info) else ""
    return (f"<div class='card' id='company'><b>Company info: {esc(company or '')}</b>{stale}"
            f"<div id='cinfo'>{inner}</div><div class='btns'><button type='button' id='cbtn' "
            f"data-id='{esc(job_id)}'>{label}</button></div></div>" + JS)


JS = """<script>(function(){var b=document.getElementById('cbtn');if(!b)return;
b.addEventListener('click',function(){var box=document.getElementById('cinfo');b.disabled=true;var t=b.textContent;
b.textContent='Looking up...';fetch('/company/lookup',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},
body:'id='+encodeURIComponent(b.dataset.id)}).then(function(r){if(!r.ok)throw new Error(r.status);return r.text();})
.then(function(h){box.innerHTML=h;b.textContent='Refresh';}).catch(function(){b.textContent=t;
box.insertAdjacentHTML('beforeend',"<p class='mute'>The lookup didn't work. Check your internet connection and try again.</p>");})
.finally(function(){b.disabled=false;});});})();</script>"""

CSS = """table.cfacts{border-collapse:collapse;margin:6px 0;font-size:14px}table.cfacts th{text-align:left;font-weight:600;
padding:3px 14px 3px 0;vertical-align:top;white-space:nowrap}table.cfacts td{padding:3px 0;overflow-wrap:anywhere}
ul.cnews{margin:0;padding-left:20px}ul.cnews li{margin:3px 0}
"""
