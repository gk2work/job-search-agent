import pytest
from cv_files import docx, pdf
from fastapi.testclient import TestClient

from vlsi_jobs import api
from vlsi_jobs.classify import classify
from vlsi_jobs.cv.read import MAX_BYTES
from vlsi_jobs.models import Posting
from vlsi_jobs.store import Store

CV = "DFT Engineer\nExperience\nDFT Engineer, Example Semi, Jan 2024 - Present\n" + (
    "Inserted scan with Tessent, generated ATPG patterns and simulated MBIST for a networking chip. " * 3
)


@pytest.fixture
def store(tmp_path):
    store = Store(f"sqlite:///{tmp_path}/jobs.db")
    for i, (title, location, years) in enumerate(
        [
            ("DFT Engineer", "Bangalore, India", (2, 5)),
            ("Senior DFT Engineer", "Hyderabad, India", (8, None)),
            ("DFT Engineer II", "Pune, India", (None, None)),
            ("RTL Design Engineer", "Bengaluru, India", (1, 3)),
        ]
    ):
        posting = Posting("arm", str(i), title, f"https://jobs.test/{i}", location, "IN", None, title)
        store.save(posting, classify(title), years)
    return store


@pytest.fixture
def client(store):
    with TestClient(api.create_app(store)) as client:
        yield client


@pytest.mark.parametrize("make", [pdf, docx])
def test_upload_returns_a_draft_profile(client, make):
    response = client.post("/api/cv", content=make(CV))
    assert response.status_code == 200
    assert response.json()["domains"][0]["id"] == "dft"
    assert response.headers["cache-control"] == "no-store"


def test_upload_errors_are_explained(client):
    for body, status, words in [
        (b"not a cv", 422, "PDF or a Word file"),
        (b"", 422, "No file was received"),
        (b"%PDF" + b"0" * MAX_BYTES, 413, "larger than 5 MB"),
    ]:
        response = client.post("/api/cv", content=body)
        assert response.status_code == status
        assert words in response.json()["detail"]


def test_a_file_that_hangs_the_reader_is_given_up_on(client, monkeypatch):
    monkeypatch.setattr(api, "READ_SECONDS", 0)
    assert client.post("/api/cv", content=pdf(CV)).status_code == 422
    monkeypatch.undo()
    assert client.post("/api/cv", content=pdf(CV)).status_code == 200


def test_jobs_follow_the_confirmed_profile(client):
    def titles(**search):
        return {j["title"] for j in client.post("/api/jobs", json=search).json()["jobs"]}

    assert titles(domains=["dft"], years=3) == {"DFT Engineer", "DFT Engineer II"}
    assert titles(domains=["dft"], years=9) >= {"Senior DFT Engineer"}
    assert titles(domains=["dft", "rtl_design"], years=3, cities=["Bengaluru"]) == {
        "DFT Engineer",
        "RTL Design Engineer",
    }


def test_jobs_come_ranked_with_reasons(client, store):
    text = "Insert scan and run ATPG with Tessent."
    for i, url in [("a", "https://jobs.test/a"), ("b", "https://jobs.test/b"), ("c", "javascript:alert(1)")]:
        posting = Posting("arm", i, "DFT Engineer, Scan", url, f"Pune {i}, India", "IN", None, text + i)
        store.save(posting, classify("DFT Engineer", text), (2, 5))
    found = client.post("/api/jobs", json={"domains": ["dft"], "years": 3, "skills": ["Tessent"]}).json()
    scores = [j["score"] for j in found["jobs"]]
    assert scores == sorted(scores, reverse=True)
    assert found["left_out"] == 1  # the 8+ years job
    [scan] = [j for j in found["jobs"] if j["title"] == "DFT Engineer, Scan"]
    assert "Tessent" in scan["has"] and "ATPG" in scan["missing"]
    links = [scan["url"], *scan["more"]]
    assert len([link for link in links if link]) == 2
    assert not any(link and link.startswith("javascript") for link in links)


@pytest.mark.parametrize(
    "search",
    [
        {"domains": [], "years": 1},
        {"domains": ["plumbing"], "years": 1},
        {"domains": ["dft"], "years": -1},
        {"domains": ["dft"], "years": 1, "cities": ["Atlantis"]},
        {"domains": ["dft"], "years": 1, "skills": ["juggling"]},
    ],
)
def test_bad_searches_are_refused(client, search):
    assert client.post("/api/jobs", json=search).status_code == 422
