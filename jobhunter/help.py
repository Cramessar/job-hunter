"""Built-in help: short tips when you hover over a button, and a step-by-step tour of each page.

Both are on for new users. The "Show tips" box at the top of every page turns them off (or back on),
and Help > "Take the tour" replays the current page's tour at any time. Help also has the Glossary,
the weekly summary and backup and restore.
"""
import html
import json
import re

# What each button and tab does, shown when you hover over it (or tab to it with the keyboard).
TIPS = {
    # top navigation
    "Jobs": "Your matched jobs, sorted by how well they fit.",
    "Progress": "How your applications are going, and which ones need a follow-up.",
    "Skills": "Two pages: the skills heat map, and your skills checklist.",
    "Answers": "Your saved answers to the extra questions application forms ask.",
    "My profile": "Your resume, the jobs you're looking for, and the details used to fill in applications.",
    "Search for new jobs": "Checks the job boards for new listings that fit your profile. Takes 1 to 3 minutes; "
                           "you can keep using the app meanwhile.",
    # job status tabs
    "New": "Jobs found by the search that you haven't looked at yet.",
    "Saved": "Jobs you saved to look at later.",
    "Applied": "Jobs you've applied to. You'll get a follow-up reminder after a week.",
    "Interview": "Jobs where you got an interview.",
    "Offer": "Jobs that made you an offer.",
    "Rejected": "Jobs that turned you down.",
    "Ghosted": "Jobs with no reply 30 days after you applied or followed up.",
    "Skipped": "Jobs you decided not to apply to.",
    # filters
    "All": "Show every job in this tab.",
    "Remote": "Only fully remote jobs.",
    "Hybrid": "Only hybrid jobs in your area.",
    "On-site": "Only on-site jobs in your area.",
    "Any": "Don't filter by Fit.",
    "Fair+": "Jobs where your resume covers at least 35% of the skills listed.",
    "Good+": "Jobs where your resume covers at least 55% of the skills listed.",
    "Strong": "Jobs where your resume covers at least 75% of the skills listed.",
    "Match": "Sort by Match: how well the job fits what you're looking for.",
    "Fit": "Sort by Fit: how much of the listing's skill list your resume covers.",
    # job actions
    "Pre-fill application": "Opens the job's application form in a new browser window with your details, resume, "
                            "cover letter and saved answers filled in. You check it and click Submit yourself.",
    "Open listing": "Opens the job posting on the company's site in a new tab.",
    "Mark applied": "Moves the job to Applied once you've submitted the application.",
    "Save for later": "Moves the job to Saved so you can come back to it.",
    "Skip": "Hides the job. You can find it again under Skipped.",
    "Remove": "Deletes a job you added yourself. Asks first, and can't be undone.",
    "Got an interview": "Moves the job to Interview.",
    "They replied: interview": "Moves the job to Interview.",
    "I followed up": "Notes that you sent a follow-up, so the reminder goes away.",
    "Got an offer": "Moves the job to Offer.",
    "Mark rejected": "Moves the job to your Rejected list (Progress page and the Rejected tab).",
    "I turned it down": "For when you withdraw or say no to an offer. Moves the job to Turned down (a tab and a list on the Progress page).",
    "Undo": "Moves the job back to Applied.",
    "Undo: back to Applied": "Moves the job back to Applied.",
    "Move back to New": "Puts the job back in New.",
    "Rewrite cover letter": "Throws away this cover letter and writes a fresh one.",
    "Save letter": "Saves your edits. Pre-fill uses this text.",
    "Add job": "Adds the job from the link. The title, company and description are read from the posting.",
    # answers, profile
    "Save all answers": "Saves every answer on this page at once. Pre-fill fills them in whenever a form asks "
                        "those questions.",
    "Delete": "Removes this question and its answer.",
    "Add": "Adds the question to your answer bank.",
    "Save profile": "Saves your profile and re-checks your current matches against it.",
    "Upload and analyze": "Reads the resume and fills in your profile from it.",
    "Upload new version": "Replaces this resume with an updated file. The old file stays in my-data/resumes, and "
                          "jobs waiting for review are scored again against the new version.",
    "Resumes": "Your resumes. Upload a new version whenever you update yours.",
    "Remove": "Removes this resume from your profile. The file stays in my-data/resumes.",
    "Take the tour": "Walks you through this page step by step.",
    "Save skills": "Saves the ticked skills as your skills list and scores your new jobs again.",
    "How scoring works": "What goes into the Match and Fit scores, and which resume is used for each job.",
    "how scoring works": "What goes into the Match and Fit scores, and which resume is used for each job.",
    "choose from the skills checklist": "Tick your skills from a list instead of typing them.",
}

# The tour for each page: (where to point, heading, what it does). Steps whose target isn't on the page are skipped.
TOURS = {
    "jobs": [
        (None, "Welcome to Job Hunter",
         "This short tour shows what each part of the page does. It takes about a minute. "
         "You can leave at any time, and replay it later from Help, \"Take the tour\", at the top."),
        ('[data-tour="nav"]', "Pages",
         "Jobs is your list of matches. Progress tracks your applications, Offers compares job offers with commute costs, Skills opens a menu with the skills heat map (what to learn next) and your skills checklist, "
         "Answers keeps your answers to form questions, and My profile holds your resume and preferences."),
        ('[data-tour="search"]', "Search for new jobs",
         "Click this once a day. It checks the job boards for new listings that fit your profile. "
         "It takes 1 to 3 minutes, and the list updates by itself."),
        ('[data-tour="tabs"]', "Job Status",
         "Every job sits in one tab: New, Saved, Applied, Interview, Offer, Rejected, Turned down, Ghosted or Skipped. "
         "The buttons on a job move it between tabs."),
        ('[data-tour="filters"]', "Workplace Setup and Job Fit",
         "Workplace Setup shows only remote, hybrid or on-site jobs. Job Fit hides jobs whose skill list your "
         "resume doesn't cover well, and sorts by Match or Fit."),
        ('[data-tour="card"]', "A job",
         "Click the title to read the listing and its cover letter. Match is how well the job fits what you "
         "want; Fit is how much of its skill list your resume covers. \"Missing\" lists skills it asks for "
         "that your resume doesn't show."),
        ('[data-tour="card-actions"]', "Apply",
         "Pre-fill application opens the form with everything filled in. Check it, answer anything blank, "
         "click Submit on the company's site, then come back and click Mark applied."),
        ('[data-tour="add"]', "Found a job yourself?",
         "Paste its link here and Job Hunter adds it, with a cover letter."),
        ('[data-tour="help"]', "Help",
         "Help has this tour, a Glossary that explains every score, tag and button on a sample job, "
         "your weekly summary, the morning digest, and backup and restore."),
        ('[data-tour="tips"]', "Tips on or off",
         "Hover over any button to see what it does. Untick this box to turn tips and tours off; "
         "tick it to bring them back."),
    ],
    "job": [
        ('[data-tour="job-actions"]', "Apply for this job",
         "Pre-fill opens the application with your details filled in; you check it and submit it yourself. "
         "Mark applied once you have."),
        ('[data-tour="scores"]', "Why it matched",
         "Match is how well the job fits what you want. Fit is how much of its skill list your resume covers. "
         "\"Missing\" is what to brush up on or mention if you have it."),
        ('[data-tour="interviews"]', "Interviews",
         "Type or pick the round you're on (any name works, like Interview 4 or Panel), add the date of "
         "your next interview and keep notes. Setting a round moves the job to Interview."),
        ('[data-tour="company-notes"]', "Company notes",
         "What you've learned about this company: research, people you met, what each round covered. Notes "
         "stay with the company, so you see them in every round and on every job there."),
        ('[data-tour="letter"]', "Cover letter",
         "Edit it here and click Save letter. Pre-fill pastes this text into the form."),
    ],
    "progress": [
        ('[data-tour="funnel"]', "How it's going",
         "How many applications got a reply, an interview, an offer or a rejection."),
        ('[data-tour="followups"]', "Follow-ups",
         "Applications from a week or more ago that you haven't followed up on. Send a short note to the "
         "recruiter, then click I followed up."),
        ('[data-tour="interviewing"]', "Interviewing",
         "Jobs you're interviewing for, soonest interview first. Click Next round after each interview, Back a "
         "round to undo, or type a round in the box and click Set round."),
        ('[data-tour="waiting"]', "Waiting to hear back",
         "Every application still waiting for a reply. When a company turns you down, click Mark rejected."),
        ('[data-tour="rejected"]', "Rejected",
         "Jobs that turned you down, kept here for your records. Undo moves one back to Applied."),
        ('[data-tour="declined"]', "Turned down",
         "Jobs you withdrew from or said no to. Add why in Company notes. Undo moves one back to Applied."),
    ],
    "skills": [
        ('[data-tour="heat"]', "Skills to learn next",
         "Rows are the kinds of jobs you want; columns are skills you're missing. Darker cells mean more of "
         "those jobs ask for that skill. Click a skill to see the jobs."),
        ('[data-tour="skill-filters"]', "Which jobs to count",
         "Count every job, only good matches, or only recent ones."),
    ],
    "pick": [
        (None, "My skills checklist",
         "Tick the skills you have. They decide part of each job's Match score and count toward Fit."),
        ('[data-tour="pick-resume"]', "Step 1: from your resume",
         "The resume reader found these. Untick anything it got wrong."),
        ('[data-tour="pick-asked"]', "Step 2: what your jobs ask for",
         "Skills your matches list that aren't in your profile. Tick the ones you have."),
        ('[data-tour="pick-find"]', "Find and save",
         "Type to find a skill in any field, then click Save skills. Your new matches are scored again."),
    ],
    "answers": [
        (None, "Your answer bank",
         "Application forms often ask extra questions like \"Why do you want to work here?\". "
         "Pre-fill lists them here, most common first."),
        ('[data-tour="answer"]', "Answer once, reuse",
         "Type an answer and click Save all answers at the bottom. Pre-fill fills it in on every form that asks the same or a "
         "similar question. {company} and {title} are replaced with each job's company and title."),
        ('[data-tour="add-question"]', "Add your own",
         "Add a question you expect to see, with your answer."),
    ],
    "settings": [
        ('[data-tour="resumes"]', "Your resumes",
         "Upload one or more versions. For each job, Job Hunter uses the one that covers the most of what "
         "it asks for."),
        ('[data-tour="looking-for"]', "What you're looking for",
         "Job titles, remote, hybrid or on-site, and your area. The search uses these."),
        ('[data-tour="pay"]', "Your pay range",
         "Drag the two handles to the yearly pay range you want, from $0 to $300,000, or type an amount in Minimum "
         "or Maximum and the slider jumps to it. Jobs outside the range are hidden, it counts toward Match, and "
         "pre-fill uses it for desired-salary questions. Leave Maximum blank for no maximum."),
        ('[data-tour="details"]', "Your details",
         "Used to fill in application forms. Check they're right before you pre-fill."),
    ],
}

CSS = """
[data-tip]{position:relative}
body.tips [data-tip]:hover::after,body.tips [data-tip]:focus-visible::after{content:attr(data-tip);position:absolute;left:0;top:calc(100% + 6px);
width:max-content;max-width:260px;white-space:normal;background:var(--ink);color:var(--bg);font:400 12.5px/1.4 system-ui,sans-serif;
padding:6px 9px;border-radius:6px;z-index:50;pointer-events:none;text-align:left;box-shadow:0 2px 8px rgba(0,0,0,.2)}
header nav [data-tip]:hover::after,header nav [data-tip]:focus-visible::after,.tip-r:hover::after{left:auto;right:0}
.tipsbar{display:flex;gap:12px;align-items:center;justify-content:flex-end;font-size:13px;color:var(--mute);margin:6px 0 0}
.tipsbar label{display:inline-flex;gap:5px;align-items:center;margin:0;color:var(--mute);font-size:13px;cursor:pointer}
.tipsbar button{font-size:13px;padding:3px 10px}
.tipsbar details.navmenu summary{font-size:13px;padding:3px 10px}.tipsbar details.navmenu .menu{left:auto;right:0;text-align:left}
/* The tour dims the whole page except the part it's explaining: a see-through box over that part,
   with a huge dark shadow around it. It's a separate fixed layer, so it works wherever the part sits. */
#tourhole{position:fixed;z-index:56;border-radius:10px;pointer-events:none;box-shadow:0 0 0 200vmax rgba(0,0,0,.6);
outline:3px solid var(--acc);outline-offset:0;transition:left .2s ease,top .2s ease,width .2s ease,height .2s ease}
#tourhole.full{left:50%!important;top:50%!important;width:0!important;height:0!important;outline:none}
@media (prefers-reduced-motion:reduce){#tourhole{transition:none}}
#tourcard{position:fixed;z-index:70;max-width:360px;width:calc(100vw - 32px);background:var(--card);color:var(--ink);border:1px solid var(--line);
border-radius:12px;padding:14px 16px;box-shadow:0 8px 30px rgba(0,0,0,.3)}
#tourcard h3{margin:0 0 6px;font-size:16px}#tourcard p{margin:0 0 10px;font-size:14px}
#tourcard .foot{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
#tourcard .n{font-size:12px;color:var(--mute)}#tourcard label{display:inline-flex;gap:5px;align-items:center;margin:8px 0 0;font-size:12.5px}
"""

TOUR_JS = r"""<script>(function(){
var steps=%(steps)s, page=%(page)s, auto=%(auto)s, i=0, card=null, hole=null, hi=null, off=false;
function post(path,data){try{var b=new URLSearchParams(data);return fetch(path,{method:'POST',body:b,headers:{'Content-Type':'application/x-www-form-urlencoded'}});}catch(e){}}
function place(){if(!hole)return;if(!hi){hole.className='full';return;}hole.className='';
  var r=hi.getBoundingClientRect(),p=8;hole.style.left=(r.left-p)+'px';hole.style.top=(r.top-p)+'px';
  hole.style.width=(r.width+2*p)+'px';hole.style.height=(r.height+2*p)+'px';}
function clear(){hi=null;}
function end(){clear();if(hole){hole.remove();hole=null;}removeEventListener('scroll',place,true);removeEventListener('resize',place);
  if(card){card.remove();card=null;var p=post('/tour/seen',{page:page});
  if(off){Promise.resolve(p).then(function(){return post('/tips',{on:''});}).then(function(){location.reload();});}}}
function show(k){
  var live=steps.filter(function(s){return !s[0]||document.querySelector(s[0]);});
  if(!live.length)return; steps=live; i=Math.max(0,Math.min(k,steps.length-1)); clear();
  var s=steps[i], el=s[0]?document.querySelector(s[0]):null;
  if(el){el.scrollIntoView({block:'center',behavior:'instant'});hi=el;}
  if(!hole){hole=document.createElement('div');hole.id='tourhole';document.body.appendChild(hole);
    addEventListener('scroll',place,true);addEventListener('resize',place);}
  place();
  if(!card){card=document.createElement('div');card.id='tourcard';card.setAttribute('role','dialog');document.body.appendChild(card);}
  var last=i==steps.length-1;
  card.innerHTML='<h3></h3><p></p><div class="foot"><span class="n">'+(i+1)+' of '+steps.length+'</span><span class="btns" style="margin:0">'
    +(i?'<button type="button" id="tour-back">Back</button>':'')+'<button type="button" id="tour-skip">'+(last?'Close':'Skip tour')+'</button>'
    +'<button type="button" class="p" id="tour-next">'+(last?'Done':'Next')+'</button></span></div>'
    +'<label><input type="checkbox" id="tour-off"'+(off?' checked':'')+'> Don\'t show tips and tours again</label>';
  card.querySelector('h3').textContent=s[1]; card.querySelector('p').textContent=s[2];
  card.querySelector('#tour-next').onclick=function(){last?end():show(i+1);};
  card.querySelector('#tour-skip').onclick=end;
  card.querySelector('#tour-off').onchange=function(){off=this.checked;};
  var b=card.querySelector('#tour-back'); if(b)b.onclick=function(){show(i-1);};
  var r=el?el.getBoundingClientRect():null, ch=card.offsetHeight, vh=innerHeight, cw=card.offsetWidth;
  var top=!r?(vh-ch)/2:(r.bottom+12+ch<vh?r.bottom+12:(r.top-12-ch>0?r.top-12-ch:vh-ch-12));
  var left=!r?(innerWidth-cw)/2:Math.min(Math.max(12,r.left),innerWidth-cw-12);
  card.style.top=top+'px'; card.style.left=left+'px'; card.querySelector('#tour-next').focus();
}
document.addEventListener('keydown',function(e){if(card&&e.key==='Escape')end();});
window.JHTour=function(){show(0);};
if(auto||/[?&]tour=1(&|$)/.test(location.search))window.addEventListener('load',function(){setTimeout(function(){show(0);},300);});
})();</script>"""

PAGE_FOR_TITLE = {"Job Hunter": "jobs", "My profile": "settings", "Skills heat map": "skills", "Progress": "progress",
                  "Answers": "answers"}

_TAG = re.compile(r'<(button|a)\b([^>]*)>([^<]{1,60})</\1>')


def label_key(text):
    return re.sub(r"\s*\(\d+\)$", "", html.unescape(text).strip())


def add_tips(page_html):
    """Give every button and link whose label has a tip a data-tip attribute."""
    def sub(m):
        tag, attrs, text = m.groups()
        tip = TIPS.get(label_key(text))
        if not tip or "data-tip" in attrs:
            return m.group(0)
        return f'<{tag}{attrs} data-tip="{html.escape(tip)}">{text}</{tag}>'
    return _TAG.sub(sub, page_html)


# Help menu next to "Show tips". Take the tour plays this page's tour, or the Jobs page tour on pages without one.
HELP_MENU = ('<details class="navmenu" data-tour="help"><summary>Help</summary><div class="menu">'
             '<a href="/?tour=1" onclick="if(window.JHTour){event.preventDefault();this.closest(\'details\').open=false;JHTour();}">'
             '<b>Take the tour</b><small>A quick walk through this page</small></a>'
             '<a href="/glossary"><b>Glossary</b><small>What every score, tag and button means, on a sample job</small></a>'
             '<a href="/summary"><b>Weekly summary</b><small>Last week\'s applications and replies, and what\'s coming up</small></a>'
             '<a href="/digest"><b>Morning digest</b><small>The best new matches after the morning search, as a notification or email to you</small></a>'
             '<a href="/backup"><b>Backup and restore</b><small>Save all your jobs and settings to one file, or put a backup back</small></a>'
             '</div></details>')


def tips_bar(show_tips):
    return (f'<div class="tipsbar" data-tour="tips"><form method="post" action="/tips" class="inline">'
            f'<input type="hidden" name="on" value="{"" if show_tips else "1"}">'
            f'<label><input type="checkbox"{" checked" if show_tips else ""} onchange="this.form.submit()">'
            f' Show tips</label><noscript><button>Save</button></noscript></form>{HELP_MENU}</div>')


def tour_script(page, auto):
    steps = TOURS.get(page) or []
    if not steps:
        return ""
    return TOUR_JS % {"steps": json.dumps(steps), "page": json.dumps(page), "auto": "true" if auto else "false"}
