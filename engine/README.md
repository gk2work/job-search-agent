# VLSI Job: the engine

Collects open jobs from chip companies' own career sites and sorts them into VLSI domains:
RTL, verification, physical design, STA, DFT, analog, layout and more.

It also reads a CV, drafts a profile from it and ranks open jobs against that profile, with the
reasons. People can track applications and get new matches by email. The website is in `../web`.

## Run it

Needs [uv](https://docs.astral.sh/uv/).

```bash
cd engine
uv sync
uv run vlsi-jobs refresh                                # collect jobs
uv run vlsi-jobs stats                                  # open jobs per domain
uv run vlsi-jobs search --domain dft --country IN --years 3
uv run vlsi-jobs companies                              # what is covered, and what is not
```

The first `refresh` reads every job once, at most two pages a second per site, so allow about
half an hour. Later runs read only new jobs. Add `-v` before the command (`vlsi-jobs -v refresh`)
to see when a site asks us to wait.
To try it quickly, use `refresh --company tenstorrent`.

## Run the website

Needs Node.js 20.19 or later. After `refresh` has collected some jobs:

```bash
(cd ../web && npm install && npm run build)
uv run vlsi-jobs serve      # then open http://127.0.0.1:8000
```

While changing the website, run `npm run dev` in `../web` beside `vlsi-jobs serve`.

Sign-in codes and job alerts are printed in this terminal until a mail server is set (see below).

## Accounts, tracker and alerts

The site works without an account. Signing in, with a code sent by email instead of a password, adds
a tracker for applications and new matches by email.

People's data is in `people.db`, apart from the jobs in `jobs.db` (when hosted, both are in one Postgres
database, set with `VLSI_DATABASE_URL`): email address, confirmed profile,
tracked jobs and alert choice. CVs are never kept. Sign-in codes and sessions are stored only as
hashes. In their account a person can download everything or delete it, which removes every row about
them. The website's privacy page says the same; **change it whenever what is stored changes.**

Send alerts after collecting jobs, once a day:

```bash
uv run vlsi-jobs refresh; uv run --env-file .env vlsi-jobs alerts
```

An alert lists up to 10 strong or good matches found since the last one, and is not sent when there
are none. People choose daily or weekly; it is off until they ask for it. Nothing here runs by
itself, so schedule that line with cron or your host's scheduler. It also clears expired codes.

To send real email, copy `.env.example` to `.env` and fill it in. A public site without a mail server
has no accounts.

### Before making it public

- Set everything in `.env.example`. The server refuses to start on a public address without https, a
  mail server and a contact address.
- For free hosting on Vercel, follow [HOSTING.md](../HOSTING.md). On your own server, put a web server
  that handles https (such as Caddy) in front, on the same machine, and run one server process: limits on
  uploads and sign-ins are counted in its memory. The privacy page names Vercel and Neon, so change it if
  you host elsewhere.
- Turn off or shorten that web server's access log, or mention it on the privacy page.
- Back up `people.db`, delete old backups on a schedule, and say on the privacy page how long they last.
- Have someone check the privacy page against the law that applies, such as India's Digital Personal
  Data Protection Act, and have someone other than its author review the security.

## Reading a CV

1. **Read.** Text comes out of a PDF or .docx in memory. The file is never stored, logged or sent
   to another service. Scans are refused with an explanation, because there is no OCR.
2. **Find evidence.** The knowledge base's terms are looked up line by line. Work counts for more
   than projects, projects more than a skills list, and the current job more than earlier ones.
3. **Draft.** The profile has domains with the CV lines behind them, years of experience from the
   job dates, skills and city. If two domains tie, or there is no chip work, it says so.
4. **Confirm.** The person corrects the draft. The result is saved only in their browser, or in their
   account if they have one.

`vlsi_jobs/data/skills.yaml` lists the skills it knows.

## Ranking jobs

`vlsi_jobs/match.py` scores each job out of 100 with plain arithmetic:

| Part | Points | Meaning |
| --- | --- | --- |
| Domain | 40 | the job is mainly in a chosen domain; 24 if that is only its second domain |
| Skills | 35 | share of the skills named in the advert that the person has; a similar tool counts 0.7 |
| Experience | 20 | how close their years are to what the job asks |
| Freshness | 5 | newer adverts first |

A gap in experience also caps the total, so matching skills cannot push a job that is far too senior
to the top. Jobs with a very large gap are left out, and the page says how many. If an advert states
no years, the level in its title is used ("Senior", "Staff"); if there is no level either, the job is
never called a strong match. 80 and over is strong, 65 and over is good, the rest partial.

## Preparing an application

From any job, "Prepare application" shows each skill the advert names next to the sentence that asks for
it. If the person chooses their CV, `vlsi_jobs/apply.py` picks up to six of their own lines about work
and projects that answer the advert, and points out skills the CV leaves out.

The browser then drafts a short cover letter from those facts and the lines they tick. It is a plain
template, not AI writing, so it cannot invent experience, but it needs a personal touch. The letter and
the "usual answers" (notice period, salary and so on) never reach the server. The person applies on the
employer's own page: **nothing is ever submitted for them.**

## How it works

1. **List.** On sites with a public sitemap, jobs in India are read; add `--worldwide` for the
   rest. Other sites are read worldwide. Boards above 400 jobs are searched by VLSI term, and
   the output says when a search was cut short.
2. **Skip.** Titles that are clearly another profession are dropped before their page is fetched.
   A few large employers, such as Wipro and HCLTech, are marked `mixed` in `companies.yaml`: most of
   their jobs are IT. There, only titles that point to chip work are opened, and the advert must use a
   word found only in chip work (`chip_proof` in `taxonomy.yaml`).
3. **Classify.** A title that names a domain settles it. Otherwise the tools and tasks in the
   description decide. If neither is convincing, the job is marked `unclear`, not guessed.
4. **Store.** Jobs that have disappeared are closed. If a site is down, nothing is closed.

## Accuracy

On 200 jobs not used for tuning, 184 (92.0%) were sorted correctly in December 2026. With this
sample size the true figure is probably between 87% and 95%. An answer counts as correct if it
matches the main label or another domain noted as fair for a mixed role; on the main label alone
it is 79.5%. The labels were made by Claude, which also wrote the rules, and have not yet been
checked by a VLSI engineer. If you tune the rules on this set, draw a new one before quoting a
figure.

On 31 made-up CVs held back from tuning, each saved in three file layouts, the main domain was
right every time. Two of the 93 files had the wrong years of experience at first; the cause was
then fixed, so those CVs are no longer an untouched test for years. Claude wrote the CVs, and they
are tidier than real ones, so expect lower accuracy until real CVs have been tried.

The ranking was marked blind: each made-up profile's top 10 was shuffled with the 10 newest jobs in
the same domains and experience range, then every job marked "apply", "maybe" or "no".

| | Ranking: apply | Apply or maybe | Newest first: apply | Apply or maybe |
| --- | --- | --- | --- | --- |
| Round 1, 8 profiles | 55% of 80 | 86% | 29% of 79 | 54% |
| Round 2, 8 other profiles | 37% of 67 | 72% | 32% of 53 | 64% |

Mistakes seen in round 1 were fixed before round 2, and a few more after it, so the current version
has not been measured. In round 2, "apply" was marked on 64% of strong matches, 46% of good and 10%
of partial ones. Two freshers got nothing worth applying to from either list, because few openings
at these companies suit freshers. **Claude did the marking, not engineers.** The marks are in
`eval/reviews`.

To have an engineer check it with their own CV:

```bash
uv run python eval/review.py make --cv their-cv.pdf --name asha
# they fill in the mark column of eval/reviews/asha.csv: 2 apply, 1 maybe, 0 no
uv run python eval/review.py score
```

These sheets stay out of git, because the key beside each one lists the person's skills and years.

## Teach it

Edit `vlsi_jobs/data/taxonomy.yaml` to add a tool, job title or domain, or `skills.yaml` to add a
skill, then run `uv run vlsi-jobs reclassify` (about half a minute). Add a company in `vlsi_jobs/data/companies.yaml`.

## Rules for collecting

- Obey `robots.txt`, including any delay it asks for and the rules of a page we are redirected to.
  Identify ourselves honestly, and slow down when asked.
- If a site refuses automated clients or shows a bot challenge, stop. Do not disguise the client
  or keep retrying. This rules out Workday sites (Intel, Broadcom, Cadence and others) unless the
  company gives permission; `vlsi-jobs companies` lists every gap.
- No LinkedIn or Naukri scraping: their terms prohibit it.

## Test it

```bash
uv run pytest                               # add VLSI_TEST_DATABASE_URL to test on an empty local Postgres
uv run ruff check .
uv run python eval/evaluate.py test         # accuracy on hand-labelled jobs
uv run python eval/evaluate_cvs.py test     # accuracy on made-up CVs
(cd ../web && npm test)                     # cover letter wording and job filters
```

`eval/labels.csv` holds the labels. Job descriptions belong to the employers, so they stay in
local `snapshot-*.jsonl` files that git ignores.
