"""How jobs are scored against a profile."""

from datetime import date
from types import SimpleNamespace

import pytest
import sqlalchemy as sa

from vlsi_jobs.classify import classify
from vlsi_jobs.experience import parse_experience
from vlsi_jobs.match import expected_years, job_skills, merge_repeats, rank, skills_fit
from vlsi_jobs.models import Posting
from vlsi_jobs.store import Store, jobs
from vlsi_jobs.taxonomy import load_skills

TODAY = date(2026, 12, 25)


def job(title="DFT Engineer", years=(3, 5), skills=("ATPG", "MBIST"), **more):
    values = {
        "id": 1,
        "company_id": "arm",
        "domain": "dft",
        "secondary_domains": [],
        "posted_on": TODAY,
        "description": "",
    }
    return SimpleNamespace(
        **values | {"title": title, "skills": list(skills)} | more,
        experience_min=years[0],
        experience_max=years[1],
    )


def ranked(*rows, skills=("ATPG", "MBIST"), years=3.0, domains=("dft",)):
    return rank(rows, domains=set(domains), skills=set(skills), years=years, today=TODAY)


def score(row, **profile):
    pairs, _ = ranked(row, **profile)
    return pairs[0][0].score if pairs else None


def test_a_job_that_fits_in_every_way_is_a_strong_match():
    [(match, _)], left_out = ranked(job())
    assert match.band == "strong" and match.score >= 90
    assert match.has == ["ATPG", "MBIST"] and not match.missing
    assert match.experience == "Asks for 3–5 years, you have 3"
    assert left_out == 0


def test_skills_never_lift_a_job_past_its_experience_gap():
    assert score(job(years=(4, 6))) == 75
    assert score(job(years=(5, 8))) == 55
    assert score(job(years=(6, None))) is None
    assert score(job(years=(0, 1))) <= 75


def test_jobs_out_of_reach_are_counted():
    pairs, left_out = ranked(job(), job(years=(12, None)), job(years=(0, 1)), years=9.0)
    assert left_out == 1 and len(pairs) == 2


@pytest.mark.parametrize(
    "title, low, level",
    [
        ("DFT Engineer", None, None),
        ("Senior DFT Engineer", 4, "senior"),
        ("Sr. Staff Engineer, DFT", 8, "senior staff"),
        ("Senior Principal Engineer", 12, "senior principal"),
        ("DFT Lead", 5, "staff or lead"),
        ("Director, Silicon Test", 15, "director or fellow"),
        ("Graduate Engineer - DFT", 0, "graduate"),
        ("DFT Intern", 0, "intern"),
    ],
)
def test_level_in_the_title_stands_in_for_unstated_years(title, low, level):
    found = expected_years(title, None, None)
    assert (found[0], found[2]) == (low, level)


def test_stated_years_beat_the_level_in_the_title():
    assert expected_years("Principal Engineer", 3, 6) == (3, 6, None)


def test_unstated_experience_is_never_a_strong_match():
    [(match, _)], _ = ranked(job(years=(None, None)))
    assert match.band == "good"
    assert score(job(years=(None, None)), years=14.0) < match.score


def test_an_equivalent_tool_counts_but_less_than_the_same_tool():
    same, similar, missing = (
        skills_fit(["Innovus", "PrimeTime"], {tool, "PrimeTime"}) for tool in ("Innovus", "ICC2", "Verilog")
    )
    assert same[0] > similar[0] > missing[0]
    assert similar[2] == ["Innovus (you know ICC2)"]
    assert missing[3] == ["Innovus"]


def test_alternative_tools_are_one_need():
    _, has, similar, missing = skills_fit(["Innovus", "ICC2"], {"ICC2"})
    assert (has, similar, missing) == (["ICC2"], [], [])
    assert skills_fit(["Innovus", "ICC2"], set())[3] == ["Innovus or ICC2"]


def test_a_job_mainly_in_another_domain_ranks_lower():
    mixed = job(domain="rtl_design", secondary_domains=["dft"])
    assert score(mixed) < score(job())
    assert score(job(domain="rtl_design")) is None


def test_newer_adverts_win_ties_and_no_skills_still_ranks():
    old = job(id=2, posted_on=date(2026, 6, 1))
    undated = job(id=3, posted_on=None)
    assert [r.id for _, r in ranked(old, undated, job())[0]] == [1, 3, 2]
    [(match, _)], _ = ranked(job(), skills=())
    assert not match.missing and match.score > 0


def test_repeat_adverts_become_one_entry():
    pairs, _ = ranked(
        job(id=1, title="DFT Engineer - 101"), job(id=2, title="DFT Engineer 102"), job("Other")
    )
    assert [len(rows) for _, rows in merge_repeats(pairs)] == [2, 1]


def test_skill_names_are_not_found_in_ordinary_words():
    assert job_skills("Strong communication SKILLS and skill in analysis.") == ()
    assert "SKILL" in job_skills("Automate layout with SKILL and Python.")


def test_the_quick_word_check_never_hides_a_skill():
    text = "Used Fusion Compiler, static timing analysis, JTAG and place-and-route on an N5 SoC"
    for skill in load_skills():
        for term in skill.terms:
            assert term.found_in(text, text.lower()) == bool(term.pattern.search(text))


def test_years_in_the_title_win():
    assert parse_experience("DFT Engineer, 4 to 8 yrs", "Requires 2+ years of experience") == (4, 8)


def test_a_database_from_before_skills_were_stored_is_upgraded(tmp_path):
    url = f"sqlite:///{tmp_path}/jobs.db"
    store = Store(url)
    text = "Insert scan and run ATPG with Tessent."
    posting = Posting("arm", "1", "DFT Engineer", "https://jobs.test/1", "Pune, India", "IN", None, text)
    store.save(posting, classify("DFT Engineer", text), (None, None))
    with store.engine.begin() as db:
        db.execute(sa.text("ALTER TABLE jobs DROP COLUMN skills"))

    store = Store(url)
    [row] = store.search(country="IN")
    assert row.skills is None
    pairs, _ = ranked(row, skills=("Tessent",))
    assert "Tessent" in pairs[0][0].has  # still ranked properly before reclassify

    store.reclassify(classify, parse_experience)
    with store.engine.connect() as db:
        assert "Tessent" in db.execute(sa.select(jobs.c.skills)).scalar_one()
