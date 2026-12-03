"""How much your Fit would rise if you added a skill or earned a certification.

Fit is the share of a listing's skills that are on your resume (minus 10 for each red flag, like years asked for),
so adding a skill raises Fit only on the jobs that ask for it. For each missing skill, and for each certification
in the study plan (counting every skill it covers), this works out across the same jobs as the heat map:
  - the average Fit gain on the jobs it helps, and across all jobs
  - how many more jobs would reach Good (55+) and Strong (75+)
It's rough: it assumes you'd add the skill to your resume using the same words the listings use.
"""
import html

GOOD, STRONG = 55, 75


def _fit(matched, asked, flags):
    return max(0, min(100, round(100 * matched / asked) - 10 * flags)) if asked else None


def effect(gaps, skills):
    """What adding all of `skills` would do. gaps: gap_analysis results."""
    skills = set(skills)
    helped, gain, good, strong, old_sum, new_sum, n = 0, 0, 0, 0, 0, 0, 0
    for g in gaps:
        asked = len(g["matched"]) + len(g["missing"])
        old = g["fit"]
        add = len(skills & set(g["missing"]))
        new = _fit(len(g["matched"]) + add, asked, len(g["flags"])) if add else old
        n += 1
        old_sum += old
        new_sum += new
        if new > old:
            helped += 1
            gain += new - old
            good += old < GOOD <= new
            strong += old < STRONG <= new
    return {"helped": helped, "avg_gain": gain / helped if helped else 0, "avg_all": (new_sum - old_sum) / n if n else 0,
            "new_good": good, "new_strong": strong, "avg_before": old_sum / n if n else 0, "avg_after": new_sum / n if n else 0}


def skill_table(gaps, limit=15):
    missing = {s for g in gaps for s in g["missing"]}
    rows = [(s, effect(gaps, [s])) for s in missing]
    rows = [r for r in rows if r[1]["helped"]]
    return sorted(rows, key=lambda r: (-r[1]["avg_all"], -r[1]["new_good"], r[0]))[:limit]


def cert_table(gaps, learn, limit=10):
    covers = {}
    for skill, (keys, _) in learn.SKILLS.items():
        for k in keys:
            if k in learn.R and learn.R[k][0] == "cert":
                covers.setdefault(k, set()).add(skill)
    rows = []
    for k, sk in covers.items():
        e = effect(gaps, sk)
        if e["helped"]:
            hit = sorted({s for g in gaps for s in g["missing"] if s in sk})
            rows.append((k, hit, e))
    return sorted(rows, key=lambda r: (-r[2]["avg_all"], -r[2]["new_good"], learn.R[r[0]][1]))[:limit]


def _pts(x):
    return f"+{x:.1f}" if x < 9.95 else f"+{x:.0f}"


def section(gaps, learn, pretty, job_link):
    """The 'How much would it raise my Fit?' section for the skills page."""
    esc = html.escape
    if not gaps:
        return ""
    base = effect(gaps, [])
    now_good = sum(1 for g in gaps if g["fit"] >= GOOD)
    now_strong = sum(1 for g in gaps if g["fit"] >= STRONG)

    def cells(e):
        return (f"<td>{e['helped']}</td><td><b>{_pts(e['avg_gain'])}</b></td><td>{_pts(e['avg_all'])}</td>"
                f"<td>{('+' + str(e['new_good'])) if e['new_good'] else '<span class=mute>0</span>'}</td>"
                f"<td>{('+' + str(e['new_strong'])) if e['new_strong'] else '<span class=mute>0</span>'}</td>")

    head = ("<th>Jobs it helps</th><th>Fit gain on those jobs</th><th>Average Fit gain, all jobs</th>"
            "<th>More jobs at Good (55+)</th><th>More jobs at Strong (75+)</th>")
    srows = "".join(f"<tr><th><a href='{esc(job_link(s))}'>{esc(pretty(s))}</a></th>{cells(e)}</tr>"
                    for s, e in skill_table(gaps))
    crows = "".join(f"<tr><th><a href='{esc(learn.R[k][2])}' target='_blank' rel='noopener'>{esc(learn.R[k][1])}</a>"
                    f"<small>covers {esc(', '.join(pretty(s) for s in hit))} · {esc(learn.R[k][3])}</small></th>{cells(e)}</tr>"
                    for k, hit, e in cert_table(gaps, learn))
    return f"""<h2 id="impact">How much would it raise my Fit?</h2>
<p class="mute">Roughly what adding each skill or certification to your resume would do across these {len(gaps)} jobs.
Right now your average Fit is <b>{base['avg_before']:.0f}</b>, with {now_good} jobs at Good or better and {now_strong} at Strong.
Only add a skill once you really have it.</p>
<div class="card scroll"><b>Skills</b><table class="impact"><tr><th>Skill</th>{head}</tr>{srows}</table></div>
{'<div class="card scroll"><b>Certifications</b> <span class="mute">(counting every skill each one covers)</span><table class="impact"><tr><th>Certification</th>' + head + '</tr>' + crows + '</table></div>' if crows else ''}
<p class="mute">Fit gain is in points out of 100. A skill can help a lot on a few jobs or a little on many; the table is
sorted by the average gain across all jobs, which balances both.</p>"""


CSS = """table.impact{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}table.impact th,table.impact td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:right;vertical-align:top}
table.impact th:first-child{text-align:left;font-weight:600}table.impact tr:first-child th{font-weight:600;font-size:13px;vertical-align:bottom}
table.impact small{display:block;font-weight:400;color:var(--mute);font-size:12px}
"""
