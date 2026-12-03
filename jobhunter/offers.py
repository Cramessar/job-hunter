"""Offer Evaluation: compare job offers side by side, including what the commute really costs.

For each offer you enter pay and benefits, how many days a week you'd be in the office, and the commute. Job
Hunter works out, per year:
  - gas: miles driven / your car's MPG x the current gas price (looked up from the U.S. Energy Information
    Administration's weekly survey when you click Update, or typed in)
  - wear and tear: miles driven x a per-mile rate for maintenance, tires and depreciation (not counting gas)
  - tolls, parking, transit fares and any other commute costs
  - commute time, counted as unpaid hours, which lowers your real hourly pay
and from that the yearly value of each offer and its effective hourly pay. Everything stays in my-data/offers.json on
this computer. Distance lookups (OpenStreetMap) only run when you click "Look up distance".
"""
import datetime as dt
import html
import json
import os
import re
import urllib.parse
import urllib.request
import uuid

from . import config

UA = config.UA
FILE = "offers.json"
GAS_URL = "https://www.eia.gov/petroleum/gasdiesel/"
# Areas in EIA's weekly retail gasoline table, in the order the table lists them.
GAS_AREAS = ["U.S.", "East Coast", "New England", "Central Atlantic", "Lower Atlantic", "Midwest", "Gulf Coast",
             "Rocky Mountain", "West Coast", "California", "Colorado", "Florida", "Massachusetts", "Minnesota",
             "New York", "Ohio", "Texas", "Washington", "Boston", "Chicago", "Cleveland", "Denver", "Houston",
             "Los Angeles", "Miami", "New York City", "San Francisco", "Seattle"]
DEFAULTS = {"home": "", "gas_area": "U.S.", "gas_price": 3.10, "gas_date": "", "gas_source": "typed", "mpg": 28.0,
            "wear": 0.25, "holidays": 10}
NUM_FIELDS = {  # field: (label, default, unit hint)
    "base": ("Base salary", 0, "$ per year"),
    "bonus": ("Expected bonus", 0, "$ per year"),
    "signing": ("Signing bonus", 0, "$ one time"),
    "match": ("Retirement match", 0, "% of salary"),
    "health": ("Your health insurance cost", 0, "$ per month"),
    "perks": ("Other benefits", 0, "$ per year: stipends, commuter or tuition benefit"),
    "pto": ("Paid time off", 15, "days per year"),
    "hours": ("Hours", 40, "per week"),
    "office_days": ("Days in the office", 0, "per week, 0 to 5"),
    "miles": ("Driving distance", 0, "miles one way"),
    "minutes": ("Commute time", 0, "minutes one way, door to door"),
    "tolls": ("Tolls", 0, "$ per office day, round trip"),
    "parking": ("Parking", 0, "$ per office day"),
    "transit": ("Transit fares", 0, "$ per office day, round trip"),
    "other": ("Other commute costs", 0, "$ per month: extra car insurance, meals out"),
}


# --------------------------------------------------------------------------- storage

def load(home):
    try:
        with open(os.path.join(home, FILE), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    s = dict(DEFAULTS, **(d.get("settings") or {}))
    offers = [o for o in d.get("offers") or [] if isinstance(o, dict) and o.get("id")]
    return {"settings": s, "offers": offers}


def save(home, data):
    p = os.path.join(home, FILE)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(p + ".tmp", p)


def num(text, default=0.0, lo=0.0, hi=10_000_000.0):
    t = re.sub(r"[$,\s]", "", str(text or "")).lower()
    mult = 1000 if t.endswith("k") else 1
    t = t.rstrip("k%")
    try:
        v = float(t) * mult
    except ValueError:
        return default
    return max(lo, min(hi, v))


def offer_from_form(form, old=None):
    o = dict(old or {})
    o["id"] = (old or {}).get("id") or "o" + uuid.uuid4().hex[:16]     # unique even for offers added in the same instant
    o["company"] = (form.get("company") or "").strip()[:80] or "Offer"
    o["title"] = (form.get("title") or "").strip()[:120]
    o["job_id"] = (form.get("job_id") or "").strip()[:200]
    o["location"] = (form.get("location") or "").strip()[:160]
    for k, (_, d, _) in NUM_FIELDS.items():
        hi = 5 if k == "office_days" else 100 if k == "match" else 80 if k == "hours" else 365 if k == "pto" else 10_000_000
        o[k] = num(form.get(k), d, 0, hi)
    if not o["hours"]:
        o["hours"] = 40
    return o


# --------------------------------------------------------------------------- the maths

def evaluate(o, s):
    """Yearly numbers for one offer."""
    workdays = max(0.0, 260 - o.get("pto", 0) - s.get("holidays", 10))
    odays = workdays * min(5, o.get("office_days", 0)) / 5
    miles_year = 2 * o.get("miles", 0) * odays
    gas = miles_year / max(1.0, s.get("mpg", 28)) * s.get("gas_price", 0)
    wear = miles_year * s.get("wear", 0)
    tolls = o.get("tolls", 0) * odays
    parking = o.get("parking", 0) * odays
    transit = o.get("transit", 0) * odays
    other = o.get("other", 0) * 12 if odays else 0
    commute = gas + wear + tolls + parking + transit + other
    commute_hours = 2 * o.get("minutes", 0) / 60 * odays
    work_hours = o.get("hours", 40) * workdays / 5
    base = o.get("base", 0)
    pay = base + o.get("bonus", 0) + base * o.get("match", 0) / 100 + o.get("perks", 0) - 12 * o.get("health", 0)
    value = pay - commute
    eff = value / (work_hours + commute_hours) if work_hours + commute_hours else 0
    paid_hourly = (base + o.get("bonus", 0)) / work_hours if work_hours else 0
    return {"workdays": workdays, "office_days": odays, "miles_year": miles_year, "gas": gas, "wear": wear,
            "tolls": tolls, "parking": parking, "transit": transit, "other": other, "commute": commute,
            "commute_hours": commute_hours, "commute_workdays": commute_hours / (o.get("hours", 40) / 5 or 8),
            "work_hours": work_hours, "pay": pay, "value": value, "year1": value + o.get("signing", 0),
            "eff_hourly": eff, "paid_hourly": paid_hourly,
            "commute_share": commute / pay if pay > 0 else 0, "pto_value": paid_hourly * o.get("pto", 0) * o.get("hours", 40) / 5}


# --------------------------------------------------------------------------- lookups (only when clicked)

def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def parse_gas(page, area):
    """The latest regular-gasoline price for an area from EIA's weekly table. Returns (price, week) or None."""
    page = re.sub(r"(?is)<(script|style).*?</\1>", " ", page)
    week = ""
    for row in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", page):
        cells = [html.unescape(re.sub(r"(?s)<[^>]+>", " ", c)).strip()
                 for c in re.findall(r"(?is)<t[hd][^>]*>(.*?)</t[hd]>", row)]
        cells = [re.sub(r"\s+", " ", c) for c in cells]
        if not cells:
            continue
        dates = [c for c in cells if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{2}", c)]
        if len(dates) >= 2 and not week:
            week = dates[-1]
        if cells[0].rstrip(" *") == area:
            prices = [float(c) for c in cells[1:] if re.fullmatch(r"\d\.\d{2,3}", c)]
            if prices:
                # The table lists three weeks oldest to newest, then the changes (which can be negative).
                latest = prices[2] if len(prices) >= 3 else prices[-1]
                return latest, week
    return None


def fetch_gas(area):
    got = parse_gas(_get(GAS_URL), area)
    if not got:
        raise ValueError(f"couldn't find {area} in EIA's table")
    return got


def _geocode(q):
    d = json.loads(_get("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": q, "format": "json", "limit": 1, "countrycodes": "us"})))
    if not d:
        raise ValueError(f"couldn't find “{q}” on the map")
    return float(d[0]["lon"]), float(d[0]["lat"])


def drive(home, place):
    """(miles, minutes) by car between two places, from OpenStreetMap."""
    a, b = _geocode(home), _geocode(place)
    d = json.loads(_get(f"https://router.project-osrm.org/route/v1/driving/{a[0]},{a[1]};{b[0]},{b[1]}?overview=false"))
    r = (d.get("routes") or [None])[0]
    if not r:
        raise ValueError("no driving route found")
    return round(r["distance"] / 1609.344, 1), round(r["duration"] / 60)


# --------------------------------------------------------------------------- page

def money(v):
    return ("-$" if v < 0 else "$") + f"{abs(v):,.0f}"


def _opt(v, cur):
    return f"<option{' selected' if v == cur else ''}>{html.escape(v)}</option>"


def _field(k, val):
    label, _, hint = NUM_FIELDS[k]
    v = "" if val in (None, "") else (f"{val:g}" if isinstance(val, float) else str(val))
    return (f"<label class='ofld'><span>{html.escape(label)} <small class='mute'>{html.escape(hint)}</small></span>"
            f"<input class='in' type='text' name='{k}' inputmode='decimal' value='{html.escape(v)}'></label>")


def offer_form(o, jobs, back):
    esc = html.escape
    o = o or {}
    pick = ""
    if not o.get("id") and jobs:
        pick = ("<label class='ofld'><span>Start from a job <small class='mute'>fills in company, title, place and pay</small></span>"
                "<select class='in' name='from_job'><option value=''>(type it in instead)</option>"
                + "".join(f"<option value='{esc(j['id'])}'>{esc(j['company'] or '')}: {esc(j['title'] or '')}"
                          f" ({esc(j['status'])})</option>" for j in jobs) + "</select></label>")
    groups = [("Pay and benefits", ["base", "bonus", "signing", "match", "health", "perks", "pto", "hours"]),
              ("Commute", ["office_days", "miles", "minutes", "tolls", "parking", "transit", "other"])]
    fields = "".join(f"<fieldset><legend>{g}</legend><div class='ogrid'>{''.join(_field(k, o.get(k, NUM_FIELDS[k][1])) for k in ks)}</div></fieldset>"
                     for g, ks in groups)
    return f"""<form method="post" action="/offers/save" class="oform"><input type="hidden" name="oid" value="{esc(o.get('id', ''))}">
<input type="hidden" name="back" value="{esc(back)}">{pick}<div class="ogrid">
<label class='ofld'><span>Company</span><input class='in' type='text' name='company' value='{esc(o.get('company', ''))}'></label>
<label class='ofld'><span>Job title</span><input class='in' type='text' name='title' value='{esc(o.get('title', ''))}'></label>
<label class='ofld'><span>Office address or town <small class='mute'>for the distance lookup</small></span>
<input class='in' type='text' name='location' value='{esc(o.get('location', ''))}'></label></div>
<input type="hidden" name="job_id" value="{esc(o.get('job_id', ''))}">{fields}
<div class="btns"><button class="p">{'Save changes' if o.get('id') else 'Add offer'}</button></div></form>"""


def page(data, jobs, flash=""):
    esc = html.escape
    s, offers = data["settings"], data["offers"]
    results = [(o, evaluate(o, s)) for o in offers]
    flash_html = f'<p class="flash">{esc(flash)}</p>' if flash else ""
    gas_when = (f"EIA weekly average for {esc(s['gas_area'])}, week of {esc(s['gas_date'])}" if s.get("gas_source") == "eia"
                else "typed in")
    settings = f"""<details class="card" id="osettings"{' open' if not s.get('home') else ''}><summary><b>Your commute settings</b>
<span class="mute"> · gas ${s['gas_price']:.2f}/gal ({gas_when}) · {s['mpg']:g} MPG · wear ${s['wear']:.2f}/mile</span></summary>
<form method="post" action="/offers/settings" class="oform"><div class="ogrid">
<label class='ofld'><span>Home town or ZIP <small class='mute'>where you'd commute from; stays on this computer</small></span>
<input class='in' type='text' name='home' value='{esc(s.get('home', ''))}' placeholder='e.g. a ZIP code or Springfield, IL'></label>
<label class='ofld'><span>Gas price <small class='mute'>$ per gallon, regular</small></span>
<input class='in' type='text' name='gas_price' inputmode='decimal' value='{s['gas_price']:.2f}'></label>
<label class='ofld'><span>Gas price area <small class='mute'>for Update gas price</small></span>
<select class='in' name='gas_area'>{''.join(_opt(a, s['gas_area']) for a in GAS_AREAS)}</select></label>
<label class='ofld'><span>Your car's MPG <small class='mute'>combined</small></span>
<input class='in' type='text' name='mpg' inputmode='decimal' value='{s['mpg']:g}'></label>
<label class='ofld'><span>Wear and tear <small class='mute'>$ per mile: maintenance, tires, depreciation (not gas)</small></span>
<input class='in' type='text' name='wear' inputmode='decimal' value='{s['wear']:.2f}'></label>
<label class='ofld'><span>Paid holidays <small class='mute'>days per year</small></span>
<input class='in' type='text' name='holidays' inputmode='decimal' value='{s['holidays']:g}'></label></div>
<div class="btns"><button class="p">Save settings</button></div></form>
<form method="post" action="/offers/gas" style="margin-top:6px"><button>Update gas price now</button>
<span class="mute"> Gets this week's average for the area above from the U.S. Energy Information Administration.</span></form>
<p class="mute" style="margin:8px 0 0">Wear and tear: about $0.20 to $0.35 a mile for most cars. For comparison, the IRS mileage
rate (about $0.70) covers everything, gas included, so don't use it here or gas gets counted twice.</p></details>"""
    if not offers:
        table = "<p class='mute'>No offers yet. Add one below; you can also add a job you're still interviewing for to see what it would be worth.</p>"
    else:
        best = max(results, key=lambda x: x[1]["eff_hourly"])[0]["id"]
        heads = "".join(f"<th>{esc(o['company'])}<small>{esc(o.get('title', ''))}</small>"
                        f"{'<span class=obest>Best per hour</span>' if o['id'] == best and len(offers) > 1 else ''}</th>" for o, _ in results)

        def row(label, f, cls=""):
            return f"<tr class='{cls}'><th>{label}</th>" + "".join(f"<td>{f(o, r)}</td>" for o, r in results) + "</tr>"

        def money_or_dash(k):
            return lambda o, r: money(r[k]) if r[k] else "<span class=mute>-</span>"

        rows = [
            row("Base salary", lambda o, r: money(o.get("base", 0))),
            row("Bonus", lambda o, r: money(o.get("bonus", 0))),
            row("Retirement match", lambda o, r: f"{money(o.get('base', 0) * o.get('match', 0) / 100)} <span class=mute>({o.get('match', 0):g}%)</span>"),
            row("Other benefits", lambda o, r: money(o.get("perks", 0))),
            row("Health insurance you pay", lambda o, r: money(-12 * o.get("health", 0))),
            row("Pay and benefits", lambda o, r: f"<b>{money(r['pay'])}</b>", "osub"),
            row("Office days", lambda o, r: f"{o.get('office_days', 0):g} a week <span class=mute>({r['office_days']:.0f} a year)</span>"),
            row("Miles driven", lambda o, r: f"{r['miles_year']:,.0f}" if r["miles_year"] else "<span class=mute>-</span>"),
            row("Gas", money_or_dash("gas")),
            row("Wear and tear", money_or_dash("wear")),
            row("Tolls", money_or_dash("tolls")),
            row("Parking", money_or_dash("parking")),
            row("Transit fares", money_or_dash("transit")),
            row("Other commute costs", money_or_dash("other")),
            row("Commute cost", lambda o, r: f"<b>{money(-r['commute'])}</b>"
                + (f" <span class=mute>({100 * r['commute_share']:.0f}% of pay)</span>" if r["commute"] else ""), "osub"),
            row("Time commuting", lambda o, r: (f"{r['commute_hours']:,.0f} hours <span class=mute>(about "
                                                 f"{r['commute_workdays']:.0f} workdays)</span>") if r["commute_hours"] else "<span class=mute>none</span>"),
            row("Paid time off", lambda o, r: f"{o.get('pto', 0):g} days <span class=mute>(worth {money(r['pto_value'])})</span>"),
            row("Yearly value", lambda o, r: f"<b>{money(r['value'])}</b>"
                + (f" <span class=mute>({money(r['year1'])} in year 1 with signing bonus)</span>" if o.get("signing") else ""), "ototal"),
            row("Real hourly pay", lambda o, r: f"<b>${r['eff_hourly']:,.2f}</b> <span class=mute>vs ${r['paid_hourly']:,.2f} on paper</span>", "ototal"),
        ]
        gap = ""
        if len(results) > 1:
            top = max(results, key=lambda x: x[1]["value"])
            gap = "<ul class='ogap'>" + "".join(
                f"<li>{esc(o['company'])} would need about <b>{money(top[1]['value'] - r['value'])}</b> more a year to match "
                f"{esc(top[0]['company'])}.</li>" for o, r in results if o["id"] != top[0]["id"] and top[1]["value"] > r["value"]) + "</ul>"
        table = (f"<div class='card scroll'><table class='otable'><tr><th></th>{heads}</tr>{''.join(rows)}</table></div>{gap}"
                 "<p class='mute'>Yearly value = pay and benefits minus commute costs. Real hourly pay divides that by your "
                 "working hours plus commuting hours, so a long commute shows up as a pay cut. Taxes aren't included.</p>")
    edit_parts = []
    for o in offers:
        ready = bool(s.get("home") and o.get("location"))
        dis = "" if ready else ' disabled title="Add your home town in settings and the office address above first"'
        edit_parts.append(
            f"<details class='card'><summary><b>Edit {esc(o['company'])}</b> <span class='mute'>{esc(o.get('title', ''))}</span></summary>"
            f"{offer_form(o, [], '/offers')}<div class='btns'>"
            f"<form method='post' action='/offers/distance'><input type='hidden' name='oid' value='{esc(o['id'])}'>"
            f"<button{dis}>Look up distance</button></form>"
            f"<form method='post' action='/offers/delete' onsubmit=\"return confirm('Delete this offer?')\">"
            f"<input type='hidden' name='oid' value='{esc(o['id'])}'><button>Delete</button></form></div>"
            f"<p class='mute' style='margin:6px 0 0'>Look up distance fills in driving miles and minutes from your home to the "
            f"office address, using OpenStreetMap. Add traffic time yourself if you'd drive at rush hour.</p></details>")
    edits = "".join(edit_parts)
    add = f"<details class='card'{' open' if not offers else ''}><summary><b>Add an offer</b></summary>{offer_form(None, jobs, '/offers')}</details>"
    intro = ("<h2>Offer Evaluation</h2><p class='mute'>Compare offers by what they're really worth once the commute is "
             "counted: gas at today's price, wear and tear on your car, tolls, parking, fares and the hours spent getting there.</p>")
    return flash_html + intro + settings + table + add + edits


CSS = """.oform{display:block;margin-top:8px}.ogrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px 14px}
.ofld{display:flex;flex-direction:column;gap:3px;font-size:14px}.ofld .in{width:100%;box-sizing:border-box}.ofld small{font-size:12px}
.oform fieldset{border:1px solid var(--line);border-radius:8px;margin:10px 0 0;padding:8px 10px}.oform legend{font-weight:600;font-size:14px}
table.otable{border-collapse:collapse;font-size:14px;min-width:100%}table.otable th,table.otable td{padding:5px 10px;border-bottom:1px solid var(--line);text-align:right;vertical-align:top}
table.otable th:first-child{text-align:left;font-weight:600;white-space:nowrap}table.otable tr:first-child th{vertical-align:bottom}
table.otable small{display:block;font-weight:400;color:var(--mute);font-size:12px}table.otable tr.osub td,table.otable tr.osub th{background:var(--acc2)}
table.otable tr.ototal td,table.otable tr.ototal th{font-size:15px}.obest{display:inline-block;margin-top:3px;padding:1px 8px;border-radius:999px;background:var(--acc);color:var(--card);font-size:11px}
ul.ogap{margin:6px 0}#osettings summary{cursor:pointer}
"""
