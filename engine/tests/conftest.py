import re

import pytest
from fastapi.testclient import TestClient

from vlsi_jobs import api
from vlsi_jobs.accounts import Accounts
from vlsi_jobs.classify import classify
from vlsi_jobs.mail import Mailer, Settings
from vlsi_jobs.models import Posting
from vlsi_jobs.store import Store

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
def store(tmp_path):
    store = Store(f"sqlite:///{tmp_path}/jobs.db")
    add_job(store, "0", "DFT Engineer")
    add_job(store, "1", "Senior DFT Engineer", "Hyderabad, India", (8, None))
    add_job(store, "2", "DFT Engineer II", "Pune, India", (None, None))
    add_job(store, "3", "RTL Design Engineer", "Bengaluru, India", (1, 3))
    return store


@pytest.fixture
def accounts(tmp_path):
    return Accounts(f"sqlite:///{tmp_path}/people.db")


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
