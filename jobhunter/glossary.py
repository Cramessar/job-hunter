"""Glossary: every term Job Hunter uses, explained on a labelled sample job card.

Opened from Help > Glossary at the top of every page. The sample card is made up; it only shows where each
thing appears.
"""
import html

esc = html.escape

# (term, where you see it, what it means). Grouped by section; the anchors let other pages link to one term.
SECTIONS = [
    ("On a job card", [
        ("New badge", "Before the job title",
         "Job Hunter found this job in the last 24 hours. The line at the top of the Jobs page links to just these jobs."),
        ("Workplace tag", "After the job title", "Remote, Hybrid or On-site."),
        ("Freshness tag", "After the workplace tag",
         "How recently the job was posted: Fresh (2 days or less), Recent (this week), Aging (1 to 2 weeks) or Old "
         "(over 2 weeks). It also says roughly when: hours for the first day (\"Posted 5h ago\"), then days "
         "(\"Posted 3 days ago\")."),
        ("Posted vs Found", "Inside the freshness tag",
         "\"Posted\" is the date the company put the job up. Some sites don't give one, so the tag says \"Found\" and "
         "counts from when Job Hunter first saw it instead."),
        ("Ghost risk", "After the freshness tag",
         "How likely the listing is a ghost job: one left up without anyone really hiring, or a scam. Low, Some, High "
         "or Very high, scored 0 to 100 from things like how long it has been up and how often it's reposted. "
         "Click the tag for details. It's an estimate, not proof."),
        ("Possible duplicate / Also on other sites", "After the ghost risk tag",
         "The same job is listed on more than one site (one card is shown), or another job here has the same company and "
         "a very similar title. Open the job to compare, apply once, and skip the extra copy."),
        ("Details line", "Under the title", "Company, location, pay if listed, and the site it came from."),
        ("Why line", "Under the details",
         "The reasons behind the Match score, such as a title that fits your target roles or pay that meets your minimum."),
        ("Missing", "Under the Why line",
         "Skills the listing asks for that aren't on your resume. Have one? Tick it in My skills checklist."),
        ("Match", "Score box on the right",
         "0 to 100: how well the job fits what you want, from title, skills, pay and location. Jobs under your minimum "
         "Match (40 unless you change it in My profile) aren't kept."),
        ("Fit", "Score box on the right",
         "0 to 100: the share of the listing's skills that are on your resume (Strong 75+, Good 55+, Fair 35+, "
         "otherwise Stretch)."),
        ("Apply now", "Score box, when sorting by Freshest or Apply now",
         "The average of Match and Freshness, so a good match posted yesterday comes before an equally good one from "
         "three weeks ago."),
    ]),
    ("Buttons", [
        ("Pre-fill application", "On New and Saved jobs",
         "Opens the application and fills in what it can from your profile, resume and saved answers. "
         "It never submits: you check everything and click Submit yourself."),
        ("Open listing", "On every job", "Opens the job posting on the company's site."),
        ("Mark applied", "On New and Saved jobs",
         "Click after you've submitted. The job moves to Applied and gets a follow-up reminder."),
        ("Save for later", "On New jobs", "Moves the job to Saved so you can come back to it."),
        ("Skip", "On New and Saved jobs", "Hides the job. It stays in the Skipped tab and won't come back as new."),
        ("Remove", "On jobs you added yourself", "Deletes a job you added by hand."),
        ("Contacts", "On jobs and the job page",
         "Recruiters, hiring managers, interviewers and referrals at that company, shared by all its jobs."),
        ("Next round / Back a round", "On Interview jobs",
         "Moves the interview stage forward or back (Interview 1, Interview 2 and so on). You can also type any round name."),
        ("I turned it down", "On Applied, Interview and Offer jobs",
         "For when you withdraw or say no to an offer. Different from Rejected, which means the company said no."),
    ]),
    ("Job status tabs", [
        ("New", "Job Status", "Found by a search and not reviewed yet."),
        ("Saved", "Job Status", "Jobs you saved for later."),
        ("Applied", "Job Status", "Jobs you've applied to and are waiting to hear about."),
        ("Interview", "Job Status", "Jobs where you have, or had, an interview. Shows the round and next date."),
        ("Offer", "Job Status", "You got an offer."),
        ("Rejected", "Job Status", "The company said no."),
        ("Turned down", "Job Status", "You withdrew or declined."),
        ("Ghosted", "Job Status",
         "No reply 30 days after you applied or followed up. Jobs move here by themselves. Not the same as Ghost risk, "
         "which is about the listing, not your application."),
        ("Skipped", "Job Status", "Jobs you hid."),
    ]),
    ("Filters and sorting", [
        ("Posted within", "New and Saved tabs",
         "Only show jobs posted in the last 24 hours, 3, 7, 14 or 30 days, or any time. Seven days is the default."),
        ("Workplace Setup", "Jobs page", "Show Remote, Hybrid or On-site jobs, or all of them."),
        ("Job Fit filter", "Jobs page", "Only show jobs at or above a Fit level: Fair+ (35), Good+ (55) or Strong (75+)."),
        ("Sort by", "Jobs page", "Match, Fit, Freshest (newest first) or Apply now."),
        ("Keywords", "Under Job Fit",
         "Only show jobs whose title, company or location contains one of your words. Separate words with commas, "
         "like help desk, IT support."),
        ("Saved Searches", "Jobs page",
         "Name the setup you're looking at (tab, filters, keywords, pay range and government-jobs state) and switch back "
         "to it in one click, like Remote IT or State government."),
        ("Pay range", "My profile",
         "Your minimum and maximum pay. Jobs whose top pay is under your minimum, or whose lowest pay is over your "
         "maximum, are left out. Jobs that don't list pay are kept."),
    ]),
    ("Tracking and other pages", [
        ("Progress", "Top menu",
         "How your applications are going: applied, heard back, interviews, offers, rejected and turned down, plus "
         "follow-ups and thank-you notes that are due."),
        ("Follow-up due", "Progress page and Applied jobs",
         "It's been a week since you applied and you haven't followed up. A short note to the recruiter often gets a reply."),
        ("Draft a check-in / thank-you note", "Job page",
         "A ready-to-edit email: a follow-up 7 to 10 days after you apply, or a thank-you after an interview. Copy it or "
         "open it as a draft in your email app. Job Hunter never sends anything."),
        ("Tailor your resume", "Job page",
         "Which of your skills this listing stresses most (move them near the top), where the posting uses a different "
         "word for something you've done, and what it asks for that isn't on your resume. Never add a skill you don't have."),
        ("Likely interview questions", "Job page",
         "Questions built from the listing's requirements and duties, plus common ones. Answer with a short story: "
         "situation, task, action, result."),
        ("Reposted after you applied", "Progress page",
         "A company you applied to put the same role up again. They may still be looking, so a check-in can help."),
        ("Response rates", "Progress page",
         "Out of your applications, how many got a reply and how many led to an interview, by resume, job board, job "
         "type and workplace setup."),
        ("Weekly summary", "Help menu, and the Jobs page on Mondays",
         "Last week's applications, interviews, rejections and offers, plus interviews and follow-ups coming up."),
        ("Backup and restore", "Help menu",
         "Download everything (jobs, notes, contacts, settings, answers, resumes, cover letters) as one .zip, or put a "
         "backup back. A safety copy is saved before any restore."),
        ("Company info", "Job page",
         "Size, industry, headquarters, recent news and the careers page for the company. Looked up only when you click "
         "the button, then kept for two weeks, so nothing is fetched for jobs you're not interested in."),
        ("Offer Evaluation", "Offers in the top menu",
         "Offers side by side: pay and benefits minus what the commute costs (gas at this week's price, wear and tear, "
         "tolls, parking, fares), plus the hours spent commuting."),
        ("Real hourly pay", "Offer Evaluation",
         "An offer's yearly value divided by your working hours plus commuting hours. A long commute shows up as a pay cut."),
        ("Morning digest", "Help menu",
         "After the morning search, the best new matches as a page you can open, a notification on Windows, and "
         "optionally an email to your own address. Never sent to anyone else."),
        ("Fit gain", "Skills heat map page",
         "Roughly how much your Fit would rise if you added a skill or earned a certification: on the jobs that ask for "
         "it, on average across all jobs, and how many more jobs would reach Good or Strong."),
        ("Company notes", "Job page, Applied and Interview jobs",
         "Your notes about a company, kept across all its jobs and interview rounds."),
        ("Weekly goal", "Top of the Jobs page", "How many applications you aim for each week (weeks start Monday)."),
        ("Skills heat map", "Skills menu",
         "Which skills your target roles ask for most that aren't on your resume yet, with a study plan."),
        ("My skills checklist", "Skills menu", "Tick the skills you have. They feed Match and Fit."),
        ("Answers", "Top menu",
         "Answers to application questions that Pre-fill reuses. Ones marked for review wait for your OK."),
        ("My profile", "Top menu", "Your resumes, job titles, workplace setup, location, pay range and contact details."),
        ("Show tips", "Top right", "Turns the hover explanations and the first-visit tours on or off."),
    ]),
]


def anchor(term):
    return "g-" + "".join(c if c.isalnum() else "-" for c in term.lower()).strip("-")


def _n(i):
    return f'<span class="gnum" aria-hidden="true">{i}</span>'


def sample_card():
    """A made-up job card, drawn with the real styles, with numbered markers matching the list below it."""
    return f"""<div class="card gsample" aria-label="Sample job card"><div class="row"><div>
<div class="t">{_n(1)}<span class="newbadge">New</span><a href="#g-match" onclick="return false">IT Support Specialist</a>
<span class="pill">Remote</span> {_n(2)}<span class="fresh f0">Fresh · Posted 5h ago</span>
{_n(3)}<span class="pill ghost gr0">Ghost risk: Low (8)</span> {_n(4)}<span class="pill dup">Also on 1 other site</span></div>
<div class="mute">{_n(5)}Example Company · United States · $65,000-$78,000 · greenhouse</div>
<div class="why">{_n(6)}title matches IT support; 6 of your skills; pay meets your minimum</div>
<div class="why">{_n(7)}Missing: Jamf, Intune</div></div>
<span class="score">{_n(8)}Match 82 · Fit 71</span></div>
<div class="btns">{_n(9)}<button class="p" type="button" disabled>Pre-fill application</button><a class="b">Open listing</a>
<button type="button" disabled>Mark applied</button><button type="button" disabled>Save for later</button>
<button type="button" disabled>Skip</button></div></div>
<ol class="gkey">
<li><a href="#g-new-badge">New badge</a></li><li><a href="#g-freshness-tag">Freshness tag</a> (<a href="#g-posted-vs-found">Posted vs Found</a>)</li>
<li><a href="#g-ghost-risk">Ghost risk</a></li><li><a href="#g-possible-duplicate---also-on-other-sites">Also on other sites</a></li>
<li><a href="#g-details-line">Details line</a></li><li><a href="#g-why-line">Why line</a></li><li><a href="#g-missing">Missing</a></li>
<li><a href="#g-match">Match</a> and <a href="#g-fit">Fit</a></li><li><a href="#g-buttons">Buttons</a></li></ol>"""


def body():
    toc = " · ".join(f'<a href="#{anchor(name)}">{esc(name)}</a>' for name, _ in SECTIONS)
    parts = []
    for name, terms in SECTIONS:
        rows = "".join(f'<div class="gterm" id="{anchor(t)}"><dt>{esc(t)} <span class="mute">· {esc(where)}</span></dt>'
                       f"<dd>{esc(meaning)}</dd></div>" for t, where, meaning in terms)
        parts.append(f'<h2 id="{anchor(name)}">{esc(name)}</h2><dl class="gloss">{rows}</dl>')
    return (f"<h2>Glossary</h2><p class='mute'>What every label, score and button in Job Hunter means. "
            f"The sample job below is made up; the numbers point to the matching terms.</p>{sample_card()}"
            f"<p class='gtoc'>{toc}</p>{''.join(parts)}"
            "<p class='mute'>More detail: <a href='/how'>How scoring works</a> · "
            "<a href='/ghost'>How the ghost job rating works</a></p>")


CSS = """.gsample{border-style:dashed}.gsample button[disabled]{opacity:1;cursor:default}
.gnum{display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px;margin:0 4px;border-radius:50%;
background:var(--acc);color:var(--card);font-size:11px;font-weight:700;vertical-align:middle}
ol.gkey{display:flex;flex-wrap:wrap;gap:4px 22px;margin:8px 0 0;padding-left:0;list-style-position:inside;font-size:14px}
.gtoc{font-size:14px}dl.gloss{margin:0}.gterm{padding:8px 0;border-bottom:1px solid var(--line);scroll-margin-top:12px}
.gterm dt{font-weight:600}.gterm dd{margin:2px 0 0}.gterm:target{background:var(--acc2);border-radius:6px;padding-left:8px}
"""
