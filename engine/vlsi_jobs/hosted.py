"""The website as one app for a host that starts it on demand, such as Vercel. See ../HOSTING.md."""

from __future__ import annotations

import os
from dataclasses import replace

from fastapi import FastAPI

from .accounts import Accounts
from .api import create_app
from .mail import BadSettings, Mailer, Settings
from .store import Store

# Jobs are collected once a day. Reading them all for every search would use up a free database.
KEEP_JOBS_SECONDS = 3600


def hosted_app() -> FastAPI:
    url = os.environ.get("VLSI_DATABASE_URL", "").strip()
    if not url:
        raise BadSettings("VLSI_DATABASE_URL is not set")
    env = dict(os.environ)
    if not env.get("VLSI_SITE_URL") and (address := env.get("VERCEL_PROJECT_PRODUCTION_URL")):
        env["VLSI_SITE_URL"] = f"https://{address}"
    settings = replace(Settings.from_env(env), hosted=True)
    if not settings.secure:
        raise BadSettings("VLSI_SITE_URL is not set")  # sign-in codes would be printed in the log
    return create_app(Store(url, keep_seconds=KEEP_JOBS_SECONDS), Accounts(url), Mailer(settings), settings)
