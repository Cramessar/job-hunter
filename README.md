# Job Hunter

Upload your resume, and Job Hunter finds remote, hybrid and on-site jobs that fit it, writes a cover letter for each one, and fills in the application on the company's own website. You check the form and click Submit yourself.

It runs on your own computer. Your resume and everything else it learns about you stays in a local folder and is never uploaded anywhere.

## What it does

1. **Reads your resume** (Word, PDF or text). It finds your name and contact details, city, recent job titles, years of experience, skills and achievements. A short setup walkthrough shows what it found so you can fix anything it got wrong, name each of your resumes, and choose the jobs you want.
2. **Searches for jobs** using your job titles as keywords. You choose **Remote**, **Hybrid**, **On-site** or any mix, plus your area (for example "New York, NY"). Hybrid and on-site jobs are only kept if they're in your metro area. Remote jobs are only kept if they're open to people in your country.
3. **Scores every job two ways:**
   - **Match** (0 to 100): how well the job fits what you're looking for, based on title, skills, pay, location and level.
   - **Fit** (0 to 100): the share of the skills the listing asks for that are on your resume. The skills you're missing are listed, which is useful for deciding what to learn next.
   - See [How scoring works](#how-scoring-works) for the exact points, or open **How scoring works** in the app.
4. **Writes a cover letter** for each match, using only experience that's on your resume. With an Anthropic API key, Claude writes it. Without one, a template fills in your own achievements.
5. **Pre-fills the application** on the company's site: name, email, phone, links, location, resume file, cover letter, the work-authorization answers you set, and your saved answers to custom questions. It works best on Greenhouse, Lever and Ashby forms, which many companies use. It never clicks Submit.
6. **Remembers your answers to custom questions.** The **Answers** page lists the questions application forms ask most often ("Why do you want to work at ...?", "Are you willing to relocate?", "Years of ... experience?"), with a box to answer each. Answers you type into a pre-filled form are saved there too when you close the window. Similar questions share one answer, and `{company}` and `{title}` in an answer are replaced for each job. An answer that names a specific company is held for you to check before it's used on another company's form.
7. **Shows which skills to learn next.** The **Skills heat map** (top menu, under **Skills**) is a heat map of the skills listings ask for that aren't on your resume, by the kind of role you're looking for. Click a skill to see the jobs that want it.
8. **Lets you pick your skills from a checklist.** The **My skills checklist** page (in the top menu under **Skills**, and linked from My profile and every job) shows the skills found on your resume, the skills your matches keep asking for, and about 350 common skills grouped by field (IT, healthcare, finance, sales, trades and more). Tick what you have, type in anything that's missing, and save. See [Choosing your skills](#choosing-your-skills).
9. **Tracks your applications.** After you apply, mark jobs as interview, offer or rejected. For interviews, the job page has an **Interviews** card for the round you're on (Phone screen through Final round), the date of your next interview and notes; **Next round** moves a job along after each interview (it keeps counting past Interview 3), **Back a round** undoes it, and you can type any round (for example Interview 4 or Panel) on the job page or in the **Set round** box on your lists. The round and date show on your lists. Each job page also has a **What you've learned about [Company]** section for notes on the company (research, people you met, what each round covered). Notes are saved with their date and round, belong to the company rather than one job, so they carry across rounds and across jobs at the same company, and the Applied and Interview cards link to them with **Company notes (N)**. The **Progress** page shows how many applications got replies, interviews, offers and rejections, lists follow-ups that are due a week after you apply, lists the jobs you're interviewing for (soonest interview first), keeps a list of applications still waiting to hear back (with **Mark rejected**), a Rejected list (with **Undo**), and a Turned down list for jobs you withdrew from or said no to (click **I turned it down** on the job), and moves jobs with no news after 30 days to Ghosted.

## How scoring works

Every job gets two scores from 0 to 100. They answer different questions, so they often differ: a job can be exactly the role you want (high Match) and still list tools you don't have (lower Fit). The same explanation, with your own settings filled in, is on the **How scoring works** page in the app.

**Match: is this the kind of job you want?** Points are added up, capped at 100. Jobs under your minimum Match (40 by default, set in My profile) aren't kept.

| What | Points | How |
|---|---|---|
| Job title | up to 50 | 50 when one of your job titles appears in the job's title. Otherwise points for the words they share (at least one must be a real word like "support" or "nurse", not just "manager" or "senior"), plus 6 when the role word matches. Under 15 and the job is dropped. |
| Your skills | up to 30 | 3 points for each skill in your list that the listing mentions. |
| Location | +5 | Hybrid or on-site jobs in your area. Remote jobs must be open to people in your country. |
| Pay | +10 or +5 | +10 when the lowest listed pay meets your minimum, +5 when only the top of the range does. Jobs whose top pay is under your minimum are dropped. |
| Level | +5 to −15 | Senior titles: +5 with 7+ years, −15 with under 4. Junior titles: −5 with 8+ years. −10 when the listing asks for more than 2 years beyond yours. |
| Easy to apply | +5 | Greenhouse, Lever and Ashby jobs, where pre-fill works best. |

**Fit: how much of the listing does your resume cover?** Job Hunter finds the skills the listing asks for (from the list in `jobhunter/skills.py`, plus your own), then checks which ones are on your resume or in your skills list. Common other wordings count too ("Office 365" for "Microsoft 365"). Fit is the share you have, minus 10 for each warning (the listing asks for more years than you have, or says a degree is required). A listing that names no skills gets 50. 75+ is **Strong**, 55+ **Good**, 35+ **Fair**, and below that **Stretch**.

**Which resume is used.** With more than one resume, each job uses the one that covers the most of the skills the listing asks for (the first one wins a tie). Fit is measured against that resume, the cover letter draws on it, and pre-fill attaches it.

## Choosing your skills

Your skills list drives both scores, so it's worth two minutes to get right. Open **Skills > My skills checklist** in the top menu (it's also linked from My profile and every job page):

1. **Found on your resume**: what the resume reader picked up, already ticked. Untick anything wrong.
2. **Do you have any of these?**: the skills your job matches ask for most that aren't in your profile, with how many jobs ask. Tick the ones you have; the rest are what to learn next.
3. **Browse by field**: about 350 common skills grouped by field. Type in the search box to find one fast.
4. **Your own skills**: anything not in the built-in list. Type more, comma separated.

Click **Save skills**. Jobs waiting for review are scored again straight away. Only tick skills you could talk about in an interview, and add them to your resume too, because employers only see the resume.

## Where the jobs come from

Job Hunter only uses official public APIs and companies' own public job boards. It does not log in to or scrape LinkedIn, Indeed or Glassdoor, whose terms forbid it.

| Source | Covers | Key needed |
|---|---|---|
| Company career sites on Greenhouse, Lever and Ashby (list in `data/companies.json`) | Remote, hybrid and on-site jobs at about 100 companies. You apply directly on the company's site. | No |
| Bank, credit union, insurance and utility career sites on Workday (also in `data/companies.json`) | Jobs at banks such as PNC, Capital One, U.S. Bank and Truist, credit unions such as BECU and SECU, banking-software companies such as Fiserv, FIS, Q2 and Alkami, insurers such as Nationwide, Allstate, Travelers, USAA and GEICO, and utilities such as Duke Energy, Xcel Energy and Central Hudson. Only jobs whose title is close to one of your target titles are kept. Workday limits how fast its sites can be read, so they're searched a few at a time, and a job whose full posting wouldn't load still shows, marked "full posting not loaded". To add another bank or credit union, copy the address of its careers page (it looks like `https://<company>.wd5.myworkdayjobs.com/<site>`) into the `workday` list. | No |
| The Muse | Jobs in your city, plus remote jobs | No |
| Remotive, RemoteOK, Himalayas, Jobicy | Remote jobs | No |
| [Adzuna](https://developer.adzuna.com/) | Jobs at local employers in any US city, within a distance you choose. The best source for on-site and hybrid work. | Free |
| [USAJOBS](https://developer.usajobs.gov/) | US federal government jobs open to the public: remote jobs nationwide, plus hybrid and on-site jobs within your distance. Telework-eligible jobs count as hybrid. If you pick a state under **Government jobs** in Settings, federal jobs anywhere in that state are searched too. You apply on USAJOBS, which signs you in with Login.gov. **Off until you set it up** with your own free key: see [Setting up USAJOBS](#setting-up-usajobs-federal-jobs). | Free, needs setup |
| State and city government boards: StateJobsNY and NYC Jobs (New York), and the Workday career sites of Maine, Nebraska, North Carolina, Oklahoma and Oregon | Government jobs in the state you pick from the **Government jobs** menu in Settings. These show even outside your usual area. NYC Jobs leaves out postings open only to City employees or exam lists, and (unless you live in New York City) ones that require NYC residency. Most other states post on GovernmentJobs.com, whose terms forbid automated searching, so only federal jobs show for them. | No |

To add a single job you found yourself, paste its link into **Add a job you found yourself** on the Jobs page. Job Hunter reads the title, company, location, pay and description from the posting (Greenhouse, Lever, Ashby and Workday links always work, and most other career sites do too). If a job you added turns out to be a poor fit, click **Remove** on it to delete it.

To add a company, find the board name in its careers link (`boards.greenhouse.io/<name>`, `jobs.lever.co/<name>` or `jobs.ashbyhq.com/<name>`) and add it to `data/companies.json`, or to `my-data/companies.json` to keep your list private.

## Install

You need **Python 3.10 or newer**.

- **Windows:** install Python from [python.org](https://www.python.org/downloads/) and tick **"Add python.exe to PATH"** during setup.
- **Mac:** open Terminal and run `python3 --version`. If it isn't installed, macOS offers to install it.
- **Linux:** Python 3 is usually already installed.

Then download this project (green **Code** button, then **Download ZIP**, then unzip it), or `git clone` it. Open a terminal in the project folder and install the optional extras:

```
pip install -r requirements.txt
python -m playwright install chromium
```

On a Mac, use `pip3` and `python3`. The extras are optional: without them the app still finds and scores jobs, but it can't read PDF resumes, pre-fill forms, or use Claude for cover letters.

## Run it in Docker (optional)

If you'd rather not install Python, you can run Job Hunter in a container with [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, Mac) or Docker Engine (Linux). In the project folder, run:

```
docker compose up -d
```

Then open <http://localhost:8765>. The first start builds the image, which takes a minute or two.

- **Stop it:** `docker compose down`. Your data stays in a Docker volume called `jobhunter-data`, so the next `docker compose up -d` picks up where you left off. `docker compose down -v` deletes that volume and everything in it.
- **Update it:** after pulling or downloading a new version, run `docker compose up -d --build`.
- **Only your computer can reach it.** The port is published on `127.0.0.1` only, so other computers on your network can't open the app.
- **Claude cover letters and email digest:** put your keys in a file called `.env` next to `docker-compose.yml` (it is never committed), then run `docker compose up -d` again:
  ```
  ANTHROPIC_API_KEY=sk-ant-...
  JOBHUNTER_SMTP_PASSWORD=your-app-password
  TZ=America/New_York
  ```
  `TZ` sets your time zone, so "posted today" and "new since yesterday" match your clock. Without it the container uses UTC.
- **A different port:** add `JOBHUNTER_PORT=8800` to `.env` and open <http://localhost:8800>.
- **Run a command:** `docker compose exec job-hunter python main.py find` (or `export`, `rescore`, `morning`). A file you export is saved in the data volume; copy it out with `docker compose cp job-hunter:/data/applications.csv .`
- **Morning search:** the container can't set up a scheduled task on your computer. Schedule `docker compose exec -T job-hunter python main.py morning` with Task Scheduler (Windows) or `crontab -e` (Mac, Linux) instead. Run it from the project folder, or add `-f /path/to/docker-compose.yml`.
- **Pre-fill doesn't work in Docker.** It opens a browser window, and a container has no screen to show one on. Everything else works: searching, scoring, cover letters, tracking and backups. To use pre-fill, install Job Hunter the usual way. You can carry your data over with **Backup and restore** in the app.

## First run

Double-click **`start-windows.bat`** (Windows) or **`start-mac.command`** (Mac), or run:

```
python main.py
```

Your browser opens the app at `http://127.0.0.1:8765`.

1. **Follow the setup walkthrough.** The first time you open the app, five short steps walk you through it. You can skip any step, or skip the whole thing, and run it again any time from **My profile** (**Run setup again**).
   - **Your resumes.** Upload one or more and give each one your own name, such as *Nursing*, *Marketing* or *IT Support*.
   - **Jobs you want.** Tick the job titles found on your resumes and type any others. These titles (plus any extra search words) are what Job Hunter searches for. Add words to skip (for example *intern* or *night shift*), tick **Remote**, **Hybrid** and/or **On-site**, and enter your area.
   - **Which resume for which job.** If you have more than one resume, choose the one to send for each job title. A job uses the resume chosen for the title it's closest to; for titles left on **Let Job Hunter pick**, it uses the resume that covers the most of the skills the listing asks for.
   - **Your skills.** Tick the skills you have (see [Choosing your skills](#choosing-your-skills)).
   - **Finish.** Check the summary, then start your first search or check your contact details in My profile.

   When you update a resume later, click **Resumes** at the top of the app and use **Upload new version**. The old file is kept, its name and the jobs it's used for stay the same, and jobs waiting for review are scored again.
2. **Check your profile.** Fix your contact details if needed (they fill in applications), and set your **Pay range**: drag the two handles ($0 to $300k a year), or type an exact amount like `72500` or `72.5k` in Minimum or Maximum and the slider jumps to it. Leave Maximum blank for no maximum. Save. The range is the one place Job Hunter takes your pay from: it hides jobs that pay below your minimum or start above your maximum, counts toward Match, and is the desired salary that pre-fill types into applications.
3. **Click "Search for new jobs".** The button is at the top of every page. The first search takes a minute or two, and you can keep using the app while it runs.
4. **Review your matches.** Filter by Remote / Hybrid / On-site and by Fit. Open a job to read and edit its cover letter.
5. **Click "Pre-fill application".** A browser window opens with the form filled in. Answer anything left blank, check everything, and click Submit. Then click **Mark applied**.

Click **Search for new jobs** once a day to pick up new listings.

## Help inside the app

The first time you open each page, a short tour points out what each part does. Hover over any button (or tab to it with the keyboard) for a one-line explanation. Untick **Show tips** at the top of any page to turn tips and tours off, tick it to bring them back, and choose **Help > Take the tour** to replay a page's tour at any time. **Help > Glossary** (`/glossary`) explains every score, tag, button and tab, with a labelled sample job card. The setting is saved in your profile, so each person using the app chooses for themselves.

**Dark mode.** The app follows your computer's light or dark setting. To pick one yourself, use the **Theme** menu at the top right of any page (Auto, Light or Dark). Your choice is remembered in that browser.

## Setting up USAJOBS (federal jobs)

USAJOBS search is optional and **off until you set it up**, because it needs your own free API key. Each person requests their own key; don't share yours. It's saved only in your `my-data` folder, which `.gitignore` keeps out of Git, so it never ends up on GitHub.

The same steps are in the app: **My profile → Optional: more job sources → Set up USAJOBS**.

1. **Request a key** at [developer.usajobs.gov/apirequest](https://developer.usajobs.gov/apirequest/). Fill in your name and email and submit. It's free.
2. **Check your email.** The key usually arrives within minutes (check spam).
3. **Enter it** on the Set up USAJOBS page with **the same email you requested it with**. USAJOBS checks that the two match.
4. **Tick Turn on USAJOBS search** and click **Save**.
5. **Click Test my key.** Job Hunter runs one small search and tells you whether USAJOBS accepted the key.
6. **Search for new jobs** from the Jobs page. Federal matches show "usajobs" next to the agency. You apply on USAJOBS itself, which signs you in with Login.gov.

To stop searching USAJOBS, untick the box and save; your key stays saved for later. Pick a state under **Government jobs** in My profile to also get federal jobs located in that state.

## Claude-written cover letters (optional)

Create an API key at [console.anthropic.com](https://console.anthropic.com/), then set it before starting the app:

- Windows (Command Prompt): `set ANTHROPIC_API_KEY=sk-ant-...`
- Mac / Linux: `export ANTHROPIC_API_KEY=sk-ant-...`

Each letter costs a few cents. Without a key, you get template letters, which cost nothing.

## Several people on one computer

Each person's data lives in its own folder. By default it's `my-data/` inside the app folder. To keep separate profiles, start the app with a different folder for each person:

```
python main.py --home "C:\Users\alex\JobHunter"
```

or set the `JOBHUNTER_HOME` environment variable.

## Staying on track

- **Posted within and freshness.** The New and Saved tabs show jobs posted in the last 7 days by default; the **Posted within** buttons switch to 24 hours, 3, 14 or 30 days, or any time (set `"posted_within_days"` in profile.json to change the default). Each job has a freshness tag (Fresh, Recent, Aging, Old, with roughly when it was posted: hours in the first day, like "Posted 5h ago", then days, like "Posted 3 days ago"; it says "Found" when the site gives no date). **Sort by: Freshest** puts the newest first, and **Apply now** sorts by the average of Match and Freshness, so the best recent matches come first.
- **New since yesterday.** Jobs found in the last 24 hours have a **New** tag, and the top of the Jobs page says how many there are (click it to see only those).
- **Morning search.** On Windows, the **Morning search** box on the Jobs page sets up a scheduled task that runs `python main.py morning` every day at the time you pick. It searches quietly in the background, even when the app is closed, and logs to `my-data/morning.log`. If the computer is off at that time, it runs when you next log in. On a Mac or Linux the box shows a `crontab` line to add instead. It only searches and scores; it never applies.
- **Weekly goal.** The Jobs and Progress pages show this week's applications against your goal (a bar with a dashed goal line) and the last 8 weeks as columns with the goal line across them.
- **Add to calendar.** Give an interview a date, time and length on the job page, save, then click **Add to calendar** (a `.ics` file for Outlook or Apple Calendar) or **Google Calendar**.
- **Contacts.** Each job has a list of people at that company (recruiters, hiring managers, interviewers, referrals), shared by every job there. After an interview, the Progress page lists the thank-you notes to send.
- **Ghost job risk.** Every job gets a 0 to 100 rating of how likely it's a listing nobody is really hiring for: how long it has been up, reposts, "talent pool" wording, scam patterns, where it was found, a thin description and missing pay. Click any rating for the page that explains the scale and each sign. It uses only what Job Hunter has already saved.
- **Drafts and prep on the job page.** Applied jobs get a follow-up check-in draft (best sent 7 to 10 days after applying), and interviews get a thank-you note draft, addressed to the contacts you saved. Copy the text or open it as a draft in your own email app; Job Hunter never sends anything. Each job also gets resume tailoring hints (skills to move up, posting words to mirror, only for skills you really have) and likely interview questions built from the listing.
- **Progress extras.** Response rates by resume, job board, job type and workplace setup; a list of jobs reposted after you applied; and a **Weekly summary** (Help > Weekly summary, also linked on the Jobs page every Monday).
- **Duplicates.** A job seen on several boards shows "Also on N other sites", and two listings that look like the same job show "Possible duplicate". Listings with different requisition numbers, or two openings on the same site, are kept apart.
- **Keywords and saved searches.** Filter the Jobs page by keywords (comma-separated), then save the whole setup (tab, filters, keywords, pay range, government-jobs state) under a name and switch back in one click. Stored in `my-data/saved_searches.json`.
- **Backup and restore** (Help > Backup and restore): download one .zip of your jobs database, settings, answers, saved searches, resumes and cover letters, or restore one. A safety copy of what's there now goes in `my-data/backups/` first. The .zip holds personal details, so keep it private.
- **Company info on demand.** The **Company info** box on a job page looks up the company's size, industry, headquarters, founding year, recent news (last 90 days) and careers page only when you click **Look up company info**, using Wikidata, Wikipedia and Google News. Results are saved for two weeks; **Refresh** looks again. Nothing is fetched for jobs you don't open.
- **Offer Evaluation** (**Offers** in the top menu). Enter each offer's pay, benefits and commute and compare them side by side: gas (miles / MPG x this week's price from the U.S. Energy Information Administration, or one you type), wear and tear per mile, tolls, parking, transit fares and other costs, plus commute hours. It shows each offer's yearly value and its real hourly pay with commuting hours counted. **Look up distance** gets driving miles and minutes from OpenStreetMap, only when you click it. Stored in `my-data/offers.json`.
- **Fit gain.** The Skills page shows roughly how much your Fit would rise if you added each missing skill or earned each certification in the study plan: the gain on the jobs that ask for it, the average across all jobs, and how many more jobs would reach Good or Strong.
- **Morning digest** (Help > Morning digest). After the morning search, the best new matches go to `my-data/digest.html`, a notification on Windows, and optionally an email to the address in My profile (only that one). The email needs an app password in `my-data/digest_password.txt` (never backed up, restored or committed); the page has the steps.
- **Study plan.** Under the skills heat map, each missing skill gets free courses and the certification that proves it, with rough cost and time, plus the certifications that cover the most of your jobs. **Done: I have it now** ticks the skill in your checklist. The catalog is in `jobhunter/learn.py`; pull requests that add resources for more fields are welcome.

## Commands

| Command | What it does |
|---|---|
| `python main.py` | Open the app (the everyday command) |
| `python main.py setup resume.docx` | Read a resume from the command line instead of the setup page |
| `python main.py find` | Search for new jobs without opening the app |
| `python main.py run` | Search, then open the app |
| `python main.py morning` | Search quietly and log to `my-data/morning.log` (what Morning search runs each day) |
| `python main.py rescore` | Re-check unreviewed jobs after editing `profile.json` by hand |
| `python main.py export` | Save all jobs, with Match, Fit and missing skills, to a CSV for Excel or Google Sheets |

## Why it doesn't click Submit for you

Job sites ban accounts that submit applications automatically, many forms have CAPTCHAs, and some questions only you should answer. Submitting applications you haven't read can also hurt your chances. So Job Hunter does everything up to the Submit button, and you take the last step. That usually takes under a minute per job.

## Why it doesn't rewrite your resume for each job

Some job tools rewrite your resume for every listing. Job Hunter doesn't, on purpose:

- Doing it well takes an AI model. Without one, a program can only reorder bullets or stuff in the listing's keywords, which reads as robotic to recruiters and can trip keyword-stuffing checks.
- Even with an AI model, rewrites can overstate or invent experience, and you'd have to check every copy line by line.
- You know which of your experience matters most for a role. A few minutes tailoring your own resume, using the **Missing** skills on each job page and the **Skills heat map** as a guide, works better.

What it does instead: you can upload more than one version of your resume (for example a technical one and a general one), and for each job the app picks the version that covers the most of the skills the listing asks for.

## Your privacy

- Everything personal is stored in `my-data/`: your resume, `profile.json`, the job database, cover letters, your saved answers (`answers.json`) and the pre-fill browser profile. Answers to questions about passwords, Social Security numbers, dates of birth or bank details are never saved. That folder is in `.gitignore`, so it is never committed if you fork this project.
- The app talks only to the job sources listed above and, if you add a key, the Anthropic API (which receives your resume text and the job description to write a letter).
- The local web page only accepts connections from your own computer.

## Limits

- The resume reader is rule-based. Unusual layouts (tables, columns, text inside images) may need more fixing on the setup page. A scanned PDF can't be read; use a Word copy.
- "Near you" is based on a table of US metro areas in `jobhunter/locations.py`. If your town isn't in a listed metro, jobs in your state count as local. Adzuna searches by distance, so add a free Adzuna key for the best local results.
- Pre-fill recognizes common form fields and questions you've saved answers for. Other questions are left for you, and radio buttons and checkboxes are always left for you.

## Contributing

Pull requests are welcome, especially more skills for other fields (`jobhunter/skills.py`), more metro areas (`jobhunter/locations.py`), more company boards (`data/companies.json`) and more official job APIs. Run the tests before sending one:

```
python -m unittest discover tests
```

The tests use a made-up sample resume in `examples/` and never touch the network. Please don't commit real resumes or personal details.

## License

MIT. See [LICENSE](LICENSE).
