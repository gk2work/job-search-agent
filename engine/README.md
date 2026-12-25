# VLSI job engine

Collects open jobs from chip companies' own career sites and sorts them into VLSI domains:
RTL, verification, physical design, STA, DFT, analog, layout and more.

This is phase 1 of the multi-user redesign. It does not read CVs or score matches yet, and it
does not touch the existing app in `../app` and `../backend`.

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
uv run python eval/evaluate.py test    # accuracy on hand-labelled jobs
```

`eval/labels.csv` holds the labels. Job descriptions belong to the employers, so they stay in
local `snapshot-*.jsonl` files that git ignores.
