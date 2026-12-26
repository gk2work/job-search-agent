# Put VLSI Job online for free

| Part | Runs on | Free limits that matter |
| --- | --- | --- |
| Website and server | Vercel Hobby | personal or non-commercial use only; 4 hours of computing a month |
| Jobs and accounts | Neon Free | 1 GB of storage, 5 GB of transfer a month (the jobs take about 25 MB) |
| Daily job collection and alerts | GitHub Actions | free for public repositories |
| Sign-in codes and alerts (optional) | a Gmail account | a daily sending limit |

If VLSI Job starts earning money, or shows adverts, Vercel's free plan no longer covers it.

## Before you start

Have someone other than its author review the security, and have the [privacy page](web/src/Privacy.jsx)
checked against the law that applies. The site reads people's CVs and, with email set up, holds their
email addresses and profiles.

## 1. Database

1. Create a free account at [neon.com](https://neon.com) and a project in **AWS Asia Pacific (Singapore)**.
2. Press **Connect**, keep **Connection pooling** on, and copy the address that starts with `postgresql://`.

This address is a password to everyone's data. Put it only in the places below, never in a file here.

## 2. Email (optional)

Without email the site has no accounts: people can upload a CV, see their matches and prepare an
application, but there is no sign-in, tracker or job emails. You can add email later.

Use a new Gmail account made for the site, because its address is shown to everyone who signs in.

1. Turn on 2-Step Verification for that account.
2. Create an [app password](https://myaccount.google.com/apppasswords) and copy it.

Mail from a new Gmail account can land in spam. If you buy a domain later, a mail service such as Resend
or Amazon SES is more reliable.

## 3. Settings

`VLSI_DATABASE_URL`, the address from Neon, goes in both places below. With email, add these to both too:

| Name | Value |
| --- | --- |
| `VLSI_SITE_URL` | `https://vlsi-job.vercel.app` |
| `VLSI_CONTACT` | an address for questions and complaints, shown on the privacy page |
| `VLSI_MAIL_FROM` | `VLSI Job <the-new-account@gmail.com>` |
| `VLSI_SMTP_HOST` | `smtp.gmail.com` |
| `VLSI_SMTP_USER` | the new Gmail address |
| `VLSI_SMTP_PASSWORD` | the app password |

- **GitHub:** Settings → Secrets and variables → Actions → **Secrets**. Then, under **Variables**, add
  `VLSI_DAILY` with the value `on`.
- **Vercel:** the project's Settings → Environment Variables. Choose **Production** only, so that test
  versions of the site cannot reach people's data.

## 4. Collect the first jobs

On GitHub, open **Actions → Daily jobs → Run workflow**. The first run can take an hour or more. After that
it runs every morning at about 6:00 in India.

A red cross can mean that a single company's site was down; open the run to see which. Some companies may
refuse GitHub's computers even though they accept yours. If many do, collect from your own computer instead:

```bash
cd engine
uv run --env-file .env vlsi-jobs refresh      # with VLSI_DATABASE_URL in .env
```

## 5. Publish

1. In Vercel, import this repository, or open its existing project. Leave **Root Directory** empty;
   `vercel.json` sets the rest.
2. Deploy. Every push to `main` publishes again.
3. Try it: upload a CV, sign in, save a job, then delete the account.

If the page opens but says something went wrong, look at the project's **Logs** in Vercel. The server
refuses to start when a setting is missing, and says which one.

## Good to know

- The first visit after a quiet spell takes a few seconds, while the server and database wake up.
- New jobs can take up to an hour to appear after a collection.
- GitHub stops the daily run when a public repository has had no activity for 60 days. It can be turned on
  again under **Actions**.
- Limits on repeated requests are counted by each running server, so they are looser than on one machine.
  Limits on sign-in codes are in the database and stay exact.
- After changing Python packages, update the list Vercel uses:
  `cd engine && uv export -q --no-dev --no-emit-project --no-hashes -o ../requirements.txt`
