"""The part of the API that knows who someone is: sign-in, account, tracked jobs and alerts."""

import smtplib
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Literal

import sqlalchemy as sa
from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field, field_validator

from .accounts import (
    CODE_LIFE,
    CODES_PER_HOUR,
    MAX_TRACKED,
    SESSION_LIFE,
    Accounts,
    TooManyCodes,
    TooManyJobs,
    as_utc,
    clean_email,
)
from .db import storable
from .mail import Mailer, Settings
from .search import Search, safe_link
from .store import Store

MAX_ID = 2**31 - 1  # the largest a database id can be
EntryId = Annotated[int, Path(ge=1, le=MAX_ID)]

CODE_EMAIL = """\
Your sign-in code is {code}

Type it into the VLSI Job page you left open. It works once, for {minutes} minutes.

If you didn't ask for this, ignore it. Nobody can sign in without the code, so don't share it.
"""


class SignIn(BaseModel):
    email: str = Field(max_length=300)


class Code(BaseModel):
    ticket: str = Field(max_length=100)
    code: str = Field(max_length=20)


class AlertChoice(BaseModel):
    alerts: Literal["off", "daily", "weekly"]


class NewTracked(BaseModel):
    """Either a job from the list, or one the person found elsewhere."""

    job: int | None = Field(default=None, ge=1, le=MAX_ID)
    title: str = Field(default="", max_length=200)
    company: str = Field(default="", max_length=200)
    url: str = Field(default="", max_length=2000)

    @field_validator("title", "company", "url")
    @classmethod
    def _tidy(cls, value: str) -> str:
        return " ".join(storable(value).split())


class TrackedChange(BaseModel):
    status: Literal["saved", "applied", "interviewing", "offer", "ended"] | None = None
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("note")
    @classmethod
    def _storable(cls, value: str | None) -> str | None:
        return value and storable(value)


def _iso(when: datetime | None) -> str | None:
    return when and as_utc(when).isoformat(timespec="seconds")


def people_router(
    store: Store,
    accounts: Accounts,
    mailer: Mailer,
    settings: Settings,
    limit: Callable[[Request, str, int, int], None],
    company_names: dict[str, str],
) -> tuple[APIRouter, Callable[[Request], sa.Row | None]]:
    """The routes, and a function that says who is asking."""
    router = APIRouter(prefix="/api")
    # The __Host- prefix makes browsers refuse the cookie from other subdomains or plain http.
    cookie = "__Host-session" if settings.secure else "session"

    def visitor(request: Request) -> sa.Row | None:
        return accounts.user(request.cookies.get(cookie))

    def signed_in(request: Request) -> sa.Row:
        user = visitor(request)
        if not user:
            raise HTTPException(401, "Please sign in again.")
        return user

    User = Annotated[Any, Depends(signed_in)]

    def forget_cookie(response: Response) -> None:
        response.delete_cookie(cookie, path="/", secure=settings.secure, httponly=True, samesite="lax")

    def about(user: sa.Row) -> dict:
        return {"email": user.email, "profile": user.profile, "alerts": user.alerts}

    @router.get("/me")
    def me(request: Request) -> dict:
        user = visitor(request)
        return {
            "user": about(user) if user else None,
            "contact": settings.contact,
            "accounts": settings.accounts,
        }

    @router.post("/sign-in")
    def sign_in(body: SignIn, request: Request) -> dict:
        if not settings.accounts:
            raise HTTPException(404, "This site works without accounts.")
        limit(request, "sign-in", 10, 3600)
        email = clean_email(body.email)
        if not email:
            raise HTTPException(422, "Enter an email address like name@example.com.")
        try:
            ticket, code = accounts.start_sign_in(email)
        except TooManyCodes:
            raise HTTPException(
                429, f"We send at most {CODES_PER_HOUR} codes an hour to one address. Please try again later."
            ) from None
        text = CODE_EMAIL.format(code=f"{code[:4]} {code[4:]}", minutes=int(CODE_LIFE.total_seconds() // 60))
        try:
            mailer.send(email, "Your VLSI Job sign-in code", text)
        except (OSError, smtplib.SMTPException):
            raise HTTPException(
                502, "We could not send the email. Check the address and try again."
            ) from None
        return {"ticket": ticket}

    @router.post("/sign-in/code")
    def sign_in_code(body: Code, request: Request, response: Response) -> dict:
        limit(request, "code", 30, 3600)
        code = "".join(c for c in body.code if c in "0123456789")
        token = accounts.finish_sign_in(body.ticket, code)
        if not token:
            raise HTTPException(422, "That code is wrong or has expired. Check it, or ask for a new one.")
        response.set_cookie(
            cookie,
            token,
            max_age=int(SESSION_LIFE.total_seconds()),
            path="/",
            secure=settings.secure,
            httponly=True,
            samesite="lax",
        )
        return about(accounts.user(token))

    @router.post("/sign-out", status_code=204)
    def sign_out(request: Request, response: Response) -> None:
        if token := request.cookies.get(cookie):
            accounts.sign_out(token)
        forget_cookie(response)

    @router.put("/me/profile", status_code=204)
    def save_profile(search: Search, user: User) -> None:
        accounts.save_profile(user.id, search.model_dump())

    @router.delete("/me/profile", status_code=204)
    def delete_profile(user: User) -> None:
        accounts.save_profile(user.id, None)

    @router.put("/me/alerts", status_code=204)
    def set_alerts(body: AlertChoice, user: User) -> None:
        if not accounts.set_alerts(user.id, body.alerts):
            raise HTTPException(409, "Add a profile first, so we know which jobs to send.")

    @router.get("/me/export")
    def export(user: User) -> JSONResponse:
        data = {
            "email": user.email,
            "joined": _iso(user.created_at),
            "profile": user.profile,
            "alerts": user.alerts,
            "tracked_jobs": [
                {k: v for k, v in show(t).items() if k != "id"} for t in accounts.tracked(user.id)
            ],
        }
        return JSONResponse(
            data, headers={"Content-Disposition": 'attachment; filename="vlsi-job-my-data.json"'}
        )

    @router.delete("/me", status_code=204)
    def delete_account(user: User, response: Response) -> None:
        accounts.delete(user.id)
        forget_cookie(response)

    def show(entry: sa.Row, open_adverts: dict | None = None) -> dict:
        advert = (entry.company_id, entry.external_id)
        gone = open_adverts is not None and entry.company_id is not None and advert not in open_adverts
        return {
            "id": entry.id,
            "title": entry.title,
            "company": entry.company,
            "url": entry.url,
            "status": entry.status,
            "note": entry.note,
            "added_at": _iso(entry.added_at),
            "applied_at": _iso(entry.applied_at),
            **({} if open_adverts is None else {"gone": gone, "job": open_adverts.get(advert)}),
        }

    @router.get("/tracked")
    def list_tracked(user: User) -> list[dict]:
        entries = accounts.tracked(user.id)
        adverts = [(e.company_id, e.external_id) for e in entries if e.company_id]
        still_open = store.still_open(adverts)
        return [show(e, still_open) for e in entries]

    @router.post("/tracked")
    def track(body: NewTracked, user: User) -> dict:
        if body.job is not None:
            job = store.job(body.job)
            if not job:
                raise HTTPException(404, "This job is no longer in our list.")
            details = {
                "title": job.title,
                "company": company_names.get(job.company_id, job.company_id),
                "url": safe_link(job.url),
                "advert": (job.company_id, job.external_id),
            }
        else:
            if not body.title or not body.company:
                raise HTTPException(422, "Enter the job title and the company.")
            if body.url and not safe_link(body.url):
                raise HTTPException(422, "The link must start with https://")
            details = {"title": body.title, "company": body.company, "url": body.url or None}
        try:
            return show(accounts.track(user.id, **details))
        except TooManyJobs:
            raise HTTPException(409, f"You can track up to {MAX_TRACKED} jobs. Remove some first.") from None

    @router.patch("/tracked/{entry}", status_code=204)
    def change_tracked(entry: EntryId, body: TrackedChange, user: User) -> None:
        if not accounts.change_tracked(user.id, entry, status=body.status, note=body.note):
            raise HTTPException(404, "This job is no longer in your tracker.")

    @router.delete("/tracked/{entry}", status_code=204)
    def untrack(entry: EntryId, user: User) -> None:
        accounts.untrack(user.id, entry)

    # Mail programs may open links by themselves, so opening one only leads to a page with a button.
    @router.get("/stop-alerts/{token}")
    def stop_alerts_page(token: str) -> RedirectResponse:
        safe = "".join(c for c in token if c.isalnum() or c in "-_")
        return RedirectResponse(f"/#/stop-alerts/{safe}", 303)

    @router.post("/stop-alerts/{token}", status_code=204)
    def stop_alerts(token: str, request: Request) -> None:
        limit(request, "stop-alerts", 60, 3600)
        if not accounts.stop_alerts(storable(token)):
            raise HTTPException(404, "This link no longer works. Sign in to change your alerts.")

    return router, visitor
