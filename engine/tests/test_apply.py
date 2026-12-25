import pytest
from conftest import add_job
from cv_files import docx, pdf

ADVERT = """About us
We build networking chips. Insert scan and compression with Tessent; run ATPG and MBIST.
Simulate patterns with VCS or Questa.
Experience with SpyGlass is a plus."""

CV = """Asha Rao
asha@example.com, 98765 43210
Summary
DFT engineer who likes Tessent and ATPG and long summaries of both
Experience
DFT Engineer, Example Semi, Jan 2024 - Present
Inserted scan and compression with Tessent on a 12-million-gate networking chip
Raised ATPG stuck-at coverage from 96 to 99 per cent
Organised the team's yearly trip to the hills
Projects
Simulated MBIST patterns with Questa for a college processor
Skills
Tessent, ATPG, Python
"""


@pytest.fixture
def job(store):
    add_job(store, "scan", "DFT Engineer, Scan", text=ADVERT)
    return 5


def ask(client, job, skills):
    profile = {"domains": ["dft"], "years": 3, "skills": skills}
    return client.post(f"/api/jobs/{job}/help", json=profile)


def test_each_skill_comes_with_the_line_that_asks_for_it(client, job):
    found = ask(client, job, ["Tessent", "Xcelium"]).json()
    assert (found["title"], found["company"], found["closed"]) == ("DFT Engineer, Scan", "Arm", False)
    assert found["has"][0] == {
        "skill": "Tessent",
        "line": "Insert scan and compression with Tessent; run ATPG and MBIST.",
    }
    assert {"ATPG", "SpyGlass"} <= {m["skill"] for m in found["missing"]}
    assert {s["knows"] for s in found["similar"]} == {"Xcelium"}


def test_one_of_several_tools_is_enough(client, job):
    found = ask(client, job, ["Questa"]).json()
    named = [s["skill"] for s in found["similar"] + found["missing"]]
    assert "VCS" not in named


def test_a_closed_job_says_so(client, store, job):
    store.close("arm", ["scan"])
    assert ask(client, job, []).json()["closed"] is True
    assert ask(client, 999, []).status_code == 404


@pytest.mark.parametrize("make", [pdf, docx])
def test_only_the_persons_own_relevant_lines_are_offered(client, job, make):
    found = client.post(f"/api/jobs/{job}/cv", content=make(CV)).json()
    texts = [line["text"] for line in found["lines"]]
    assert all(text in CV for text in texts)
    assert texts[0].startswith("Inserted scan") and any("Questa" in t for t in texts)
    assert not any(word in " ".join(texts) for word in ("hills", "98765", "asha@", "Jan 2024", "summaries"))
    assert "Tessent" in found["named"] and "SpyGlass" not in found["named"]


def test_uploads_for_a_job_have_the_same_rules(client, job):
    assert client.post(f"/api/jobs/{job}/cv", content=b"not a cv").status_code == 422
    assert client.post("/api/jobs/999/cv", content=pdf(CV)).status_code == 404
    big = client.post(f"/api/jobs/{job}/cv", content=b"%PDF" + b"0" * (5 * 1024 * 1024))
    assert big.status_code == 413 and "5 MB" in big.json()["detail"]


def test_leftover_tags_are_not_shown(client, store):
    add_job(store, "tags", "DFT Engineer, Tags", text="<p>Use <b>Tessent</b> daily</p><ul><li>ATPG</li></ul>")
    found = ask(client, 5, ["Tessent"]).json()
    assert found["has"][0]["line"] == "Use Tessent daily"


def test_the_tracker_links_to_help_while_the_job_is_open(client, outbox, store, job):
    from test_people import sign_in

    sign_in(client, outbox)
    client.post("/api/tracked", json={"job": job})
    assert client.get("/api/tracked").json()[0]["job"] == job
    store.close("arm", ["scan"])
    assert client.get("/api/tracked").json()[0]["job"] is None


def test_a_short_advert_still_finds_lines_about_its_domain(client, store):
    add_job(store, "short", "DFT Engineer, Short", text="Join our growing DFT team in Bengaluru.")
    found = client.post("/api/jobs/5/cv", content=pdf(CV)).json()
    assert found["lines"][0]["text"].startswith(("Inserted scan", "Raised ATPG"))
    assert not any("hills" in line["text"] for line in found["lines"])
