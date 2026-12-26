from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys

from .accounts import Accounts
from .alerts import send_alerts
from .classify import classify
from .experience import parse_experience
from .mail import BadSettings, Mailer, Settings
from .pipeline import Report, refresh
from .store import Store
from .taxonomy import load_companies, load_taxonomy


def _show(report: Report) -> None:
    if report.error:
        print(f"{report.company:24} FAILED  {report.error}", flush=True)
        return
    failed = f", {report.failed} could not be read" if report.failed else ""
    print(
        f"{report.company:24} {report.listed} listed, {report.added} added, {report.closed} closed{failed}",
        flush=True,
    )
    for warning in report.warnings:
        print(f"{'':24} note: {warning}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vlsi-jobs")
    hosted = os.environ.get("VLSI_DATABASE_URL", "").strip()  # one database for both
    parser.add_argument("--db", default=hosted or "sqlite:///jobs.db", help="database URL")
    parser.add_argument(
        "--people-db",
        default=hosted or "sqlite:///people.db",
        help="database URL for accounts and tracked jobs",
    )
    parser.add_argument(
        "-v", "--verbose", action="count", default=0, help="show waits; -vv shows every request"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("refresh", help="collect jobs from company career sites")
    p.add_argument("--company", action="append", help="company id; repeat for several (default: all)")
    p.add_argument(
        "--worldwide", action="store_true", help="also search large sites outside India (much slower)"
    )
    p = commands.add_parser("search", help="list open jobs")
    p.add_argument("--domain", choices=list(load_taxonomy().domains))
    p.add_argument("--country", help="two-letter code, such as IN")
    p.add_argument("--years", type=int, help="your years of experience")
    p.add_argument("--limit", type=int, default=20)
    p = commands.add_parser("serve", help="run the website on this computer")
    p.add_argument("--port", type=int, default=8000)
    commands.add_parser("alerts", help="email people the new jobs that fit them; run after refresh")
    commands.add_parser("stats", help="count open jobs by domain")
    commands.add_parser("companies", help="show covered companies and known gaps")
    commands.add_parser("reclassify", help="re-sort stored jobs after editing the knowledge base")
    args = parser.parse_args(argv)
    logging.basicConfig(format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("vlsi_jobs").setLevel(
        [logging.WARNING, logging.INFO, logging.DEBUG][min(args.verbose, 2)]
    )

    companies, unavailable = load_companies()
    if args.command == "companies":
        for c in companies:
            print(f"{c.id:20} {c.name:24} {c.platform}")
        print("\nNot covered:")
        for gap in unavailable:
            print(f"  {gap['name']:18} {gap['reason']}")
        return 0

    store = Store(args.db)
    if args.command == "refresh":
        unknown = set(args.company or []) - {c.id for c in companies}
        if unknown:
            parser.error(f"unknown company: {', '.join(sorted(unknown))}")
        chosen = [c for c in companies if not args.company or c.id in args.company]
        reports = asyncio.run(refresh(store, chosen, india_only=not args.worldwide, on_done=_show))
        return 1 if any(r.error for r in reports) else 0
    if args.command == "reclassify":
        print(f"re-sorted {store.reclassify(classify, parse_experience)} jobs")
    elif args.command == "stats":
        names = {k: d.name for k, d in load_taxonomy().domains.items()}
        for row in store.counts():
            print(f"{names.get(row.domain, row.status):38} {row.total:5}   India {row.india}")
    elif args.command in ("serve", "alerts"):
        try:
            settings = Settings.from_env(port=getattr(args, "port", 8000))
        except BadSettings as exc:
            parser.error(str(exc))
        accounts, mailer = Accounts(args.people_db), Mailer(settings)
        if args.command == "alerts":
            if hosted and not settings.secure:
                # Emails would be printed instead of sent, perhaps into a public log.
                parser.error("set VLSI_SITE_URL and the mail settings before emailing people")
            if not settings.accounts:
                print("no mail server is set, so no emails were sent")
                return 0
            done = send_alerts(store, accounts, mailer, settings)
            print(f"{done.sent} sent, {done.nothing_new} had nothing new, {done.failed} failed")
            return 1 if done.failed else 0
        import uvicorn

        from .api import create_app

        # No access log: it would record who visited and when.
        app = create_app(store, accounts, mailer, settings)
        uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
    else:
        domains = [args.domain] if args.domain else None
        found = store.search(domains=domains, country=args.country, years=args.years, limit=args.limit)
        for row in found:
            low, high = row.experience_min, row.experience_max
            years = "years not stated" if low is None else f"{low}-{high} yrs" if high else f"{low}+ yrs"
            print(f"{row.title}\n  {row.company_id} | {row.location} | {years} | {row.posted_on}")
            print(f"  why: {'; '.join(row.reasons)}\n  {row.url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
