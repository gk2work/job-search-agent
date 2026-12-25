# VLSI job engine

Collects open jobs from chip companies' own career sites and sorts them into VLSI domains:
RTL, verification, physical design, STA, DFT, analog, layout and more.

It also reads a CV, drafts a profile from it and lists open jobs in the person's domains. Jobs are
not scored or ranked yet. The website is in `../web`; the older app in `../app` and `../backend`
is separate.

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

It has no accounts or limits on repeated uploads yet, so do not put it on the public internet.

## Reading a CV

1. **Read.** Text comes out of a PDF or .docx in memory. The file is never stored, logged or sent
   to another service. Scans are refused with an explanation, because there is no OCR.
2. **Find evidence.** The knowledge base's terms are looked up line by line. Work counts for more
   than projects, projects more than a skills list, and the current job more than earlier ones.
3. **Draft.** The profile has domains with the CV lines behind them, years of experience from the
   job dates, skills and city. If two domains tie, or there is no chip work, it says so.
4. **Confirm.** The person corrects the draft. The result is saved only in their browser.

`vlsi_jobs/data/skills.yaml` lists the skills it knows.

## How it works

1. **List.** On sites with a public sitemap, jobs in India are read; add `--worldwide` for the
   rest. Other sites are read worldwide. Boards above 400 jobs are searched by VLSI term, and
   the output says when a search was cut short.
2. **Skip.** Titles that are clearly another profession are dropped before their page is fetched.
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

## Teach it

Edit `vlsi_jobs/data/taxonomy.yaml` to add a tool, job title or domain, then run
`uv run vlsi-jobs reclassify`. Add a company in `vlsi_jobs/data/companies.yaml`.

## Rules for collecting

- Obey `robots.txt`, identify ourselves honestly, and slow down when asked.
- If a site refuses automated clients or shows a bot challenge, stop. Do not disguise the client
  or keep retrying. This rules out Workday sites (Intel, Broadcom, Cadence and others) unless the
  company gives permission; `vlsi-jobs companies` lists every gap.
- No LinkedIn or Naukri scraping: their terms prohibit it.

## Test it

```bash
uv run pytest
uv run ruff check .
uv run python eval/evaluate.py test         # accuracy on hand-labelled jobs
uv run python eval/evaluate_cvs.py test     # accuracy on made-up CVs
```

`eval/labels.csv` holds the labels. Job descriptions belong to the employers, so they stay in
local `snapshot-*.jsonl` files that git ignores.
