import os
import re

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from vlsi_jobs import api
from vlsi_jobs.accounts import Accounts
from vlsi_jobs.classify import classify
from vlsi_jobs.db import connect
from vlsi_jobs.mail import Mailer, Settings
from vlsi_jobs.models import Posting
from vlsi_jobs.store import Store

# Set this to run the tests on an EMPTY Postgres database. Every table in it is deleted.
POSTGRES = os.environ.get("VLSI_TEST_DATABASE_URL")
on_sqlite = pytest.mark.skipif(bool(POSTGRES), reason="looks inside a SQLite file")

SETTINGS = Settings(contact="help@jobs.test")


class Outbox(Mailer):
    """Keeps emails instead of sending them."""

    def __init__(self):
        super().__init__(SETTINGS)
        self.sent = []

    def deliver(self, message):
        self.sent.append(message)

    def code(self):
        return re.search(r"code is ([\d ]+)", self.sent[-1].get_content())[1]


def add_job(store, external_id, title, location="Bangalore, India", years=(2, 5), text=None):
    text = text or title
    url = f"https://jobs.test/{external_id}"
    posting = Posting("arm", external_id, title, url, location, "IN", None, text)
    store.save(posting, classify(title, text), years)


@pytest.fixture
def db_url(tmp_path):
    """Makes the address of an empty database."""
    if POSTGRES:
        assert sa.make_url(POSTGRES).host in ("localhost", "127.0.0.1"), "only ever a local test database"
        engine = connect(POSTGRES)
        with engine.begin() as db:
            others = "FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()"
            db.execute(sa.text(f"SELECT pg_terminate_backend(pid) {others}"))  # left by the last test
            db.execute(sa.text("DROP TABLE IF EXISTS tracked_jobs, sessions, sign_in_codes, users, jobs"))
        engine.dispose()
    return lambda name: POSTGRES or f"sqlite:///{tmp_path}/{name}.db"


@pytest.fixture
def store(db_url):
    store = Store(db_url("jobs"))
    add_job(store, "0", "DFT Engineer")
    add_job(store, "1", "Senior DFT Engineer", "Hyderabad, India", (8, None))
    add_job(store, "2", "DFT Engineer II", "Pune, India", (None, None))
    add_job(store, "3", "RTL Design Engineer", "Bengaluru, India", (1, 3))
    return store


@pytest.fixture
def accounts(db_url):
    return Accounts(db_url("people"))


@pytest.fixture
def outbox():
    return Outbox()


@pytest.fixture
def app(store, accounts, outbox):
    return api.create_app(store, accounts, outbox, SETTINGS)


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client
