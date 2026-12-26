# VLSI Job

Upload your CV and see open chip design jobs in India, ranked by how well they fit you, with the
reasons for each match.

VLSI Job reads openings from more than 40 chip and technology companies' own career sites and sorts
them into 18 domains, including RTL design, verification, physical design, STA, DFT, analog and layout.

## What it does

- **Reads your CV.** It suggests your domains, years of experience and skills, and shows the CV lines
  behind each domain. You correct the profile before it is used.
- **Ranks jobs.** Each job gets a score out of 100 from its domain, skills, experience and how new the
  advert is. You can filter by match, city, company and date.
- **Helps you apply.** It compares a job with your CV and drafts a short cover letter. You apply
  yourself on the company's own page; nothing is ever submitted for you.
- **Searches elsewhere.** Links open a ready-made search for your domain on LinkedIn, Google, Naukri,
  Indeed, Foundit, Hirist and Instahyre. Their jobs are not read or ranked.
- **Tracks applications.** With an account, you can keep notes on each application and get new matches
  by email.

## Your data

- Your CV is read in memory and never stored.
- Without an account, your profile stays in your browser. It is sent to the server to find jobs, but
  not kept there.
- With an account, you can download or delete everything held about you at any time.

## Run it on your computer

You need [uv](https://docs.astral.sh/uv/) and Node.js 20.19 or later.

```bash
git clone https://github.com/gk2work/job-search-agent.git
cd job-search-agent/web
npm install
npm run build

cd ../engine
uv sync
uv run vlsi-jobs refresh --company renesas   # one company, about 30 seconds
uv run vlsi-jobs serve
```

Then open http://127.0.0.1:8000. Sign-in codes are printed in the terminal until you set up a mail
server.

To collect jobs from every company, run `uv run vlsi-jobs refresh`. The first run takes about half an
hour, because it reads each site slowly on purpose.

## Put it online for free

[HOSTING.md](HOSTING.md) explains how to run VLSI Job on the free plans of Vercel, Neon and GitHub.

## What to expect

- It doesn't cover every company. Some career sites don't allow automated reading, and LinkedIn and
  Naukri are left out because their terms prohibit it. `uv run vlsi-jobs companies` lists what is
  covered and what is missing.
- Sorting and ranking make mistakes, and VLSI engineers have not reviewed them yet. The
  [engine guide](engine/README.md#accuracy) gives the test results and their limits.

## What's in this repository

| Folder | Contents |
| --- | --- |
| [`engine`](engine) | Collects, sorts and ranks jobs, reads CVs and runs the server (Python) |
| [`web`](web) | The website (React) |

`api`, `vercel.json` and `requirements.txt` at the top level are for hosting on Vercel.

The [engine guide](engine/README.md) covers how matching works, adding companies and skills, running the
tests, and what to do before putting the site on the internet.
