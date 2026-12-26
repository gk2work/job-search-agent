import sys

import pytest
from conftest import add_job
from cv_files import docx, pdf

from vlsi_jobs import api
from vlsi_jobs.classify import classify
from vlsi_jobs.cv.read import MAX_BYTES
from vlsi_jobs.models import Posting

CV = "DFT Engineer\nExperience\nDFT Engineer, Example Semi, Jan 2024 - Present\n" + (
    "Inserted scan with Tessent, generated ATPG patterns and simulated MBIST for a networking chip. " * 3
)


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
        (b"%PDF" + b"0" * MAX_BYTES, 413, "larger than 4 MB"),
    ]:
        response = client.post("/api/cv", content=body)
        assert response.status_code == status
        assert words in response.json()["detail"]


def test_a_file_that_hangs_the_reader_is_given_up_on(client, monkeypatch):
    monkeypatch.setattr(api, "READ_SECONDS", 0)
    assert client.post("/api/cv", content=pdf(CV)).status_code == 422
    monkeypatch.undo()
    assert client.post("/api/cv", content=pdf(CV)).status_code == 200


def test_reading_a_cv_never_runs_the_main_program_again(client, monkeypatch, tmp_path):
    launcher = tmp_path / "launcher.py"  # Vercel's starts a server, so running it twice never ends
    launcher.write_text("import time; time.sleep(60)")
    monkeypatch.setattr(sys.modules["__main__"], "__file__", str(launcher))
    monkeypatch.setattr(api, "READ_SECONDS", 10)
    assert client.post("/api/cv", content=pdf(CV)).status_code == 200


def test_a_file_that_crashes_the_reader_is_refused(client, monkeypatch):
    monkeypatch.setattr(sys, "executable", "false")
    assert client.post("/api/cv", content=b"x").status_code == 422


def test_jobs_follow_the_confirmed_profile(client):
    def titles(**search):
        return {j["title"] for j in client.post("/api/jobs", json=search).json()["jobs"]}

    assert titles(domains=["dft"], years=3) == {"DFT Engineer", "DFT Engineer II"}
    assert titles(domains=["dft"], years=9) >= {"Senior DFT Engineer"}
    assert titles(domains=["dft", "rtl_design"], years=3, cities=["Bengaluru"]) == {
        "DFT Engineer",
        "RTL Design Engineer",
    }


def test_the_same_advert_in_two_cities_is_found_in_both(client, store):
    for i, city in enumerate(["Noida", "Chennai"]):
        add_job(store, f"twin{i}", "DFT Engineer, Twin", f"{city}, India")
    for city in ["Noida / Delhi NCR", "Chennai"]:
        search = {"domains": ["dft"], "years": 3, "cities": [city]}
        assert [j["title"] for j in client.post("/api/jobs", json=search).json()["jobs"]] == [
            "DFT Engineer, Twin"
        ]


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


def test_a_bad_search_is_explained_in_words(client):
    response = client.post("/api/jobs", json={"domains": ["plumbing"], "years": 1})
    assert response.json()["detail"] == "Unknown choice: plumbing"


def test_repeated_uploads_are_limited(client, monkeypatch):
    monkeypatch.setattr(api, "CVS_PER_HOUR", 2)
    assert [client.post("/api/cv", content=b"x").status_code for _ in range(3)] == [422, 422, 429]


def test_oversized_and_foreign_requests_are_refused(client):
    assert client.post("/api/jobs", content=b" " * (api.MAX_JSON + 1)).status_code == 413
    assert client.post("/api/jobs", content=iter([b"{}"])).status_code == 413  # size not stated
    for site, status in [("cross-site", 403), ("same-site", 403), ("same-origin", 200)]:
        headers = {"Sec-Fetch-Site": site}
        search = {"domains": ["dft"], "years": 3}
        assert client.post("/api/jobs", json=search, headers=headers).status_code == status


def test_every_domain_has_a_title_to_search_for_elsewhere(client):
    titles = {d["id"]: d["search"] for d in client.get("/api/options").json()["domains"]}
    assert titles["dft"] == "DFT engineer" and all(titles.values())


def test_the_front_page_figures_are_real(client, store):
    add_job(store, "twin", "DFT Engineer", "Pune, India")  # the same advert again is not another job
    coverage = client.get("/api/options").json()["coverage"]
    assert (coverage["jobs"], coverage["companies"]) == (4, ["Arm"])
    assert len(coverage["updated"]) == 10
