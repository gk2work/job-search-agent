"""The CV reader. Every CV here is made up."""

from datetime import date

import pytest
from cv_files import W, docx, pdf, two_column_pdf

from vlsi_jobs.cv import dates
from vlsi_jobs.cv.profile import build_profile
from vlsi_jobs.cv.read import MAX_BYTES, UnreadableCV, read_cv
from vlsi_jobs.cv.sections import split

TODAY = date(2027, 1, 1)

CV = """Asha K
DFT Engineer, Bengaluru
Work Experience
DFT Engineer, Example Semi, Jan 2024 - Present
Inserted scan with Tessent and generated ATPG patterns for a networking chip
MBIST insertion and pattern simulation
Example Labs, Jan 2023 - Dec 2023
Intern
Wrote Python scripts for reports
Technical Skills
Verilog, Tcl, Innovus, UVM
Education
B.Tech ECE, Aug 2019 - May 2023
"""


@pytest.mark.parametrize("make", [pdf, two_column_pdf, docx])
def test_profile_from_a_file(make):
    profile = build_profile(read_cv(make(CV)), TODAY)
    assert (profile.status, profile.domains[0].id) == ("classified", "dft")
    assert profile.years == 3.0  # neither the internship nor the degree counts
    assert profile.cities == ["Bengaluru"]
    assert profile.degree == "Bachelor's"
    assert {"Tessent", "ATPG", "Tcl", "Innovus"} <= {s.name for s in profile.skills}


def test_every_domain_comes_with_a_line_from_the_cv():
    profile = build_profile(CV, TODAY)
    assert profile.domains[0].evidence
    assert all(e.quote in CV for d in profile.domains for e in d.evidence)


def test_a_listed_tool_does_not_outweigh_project_work():
    profile = build_profile(
        "Skills\nInnovus, ICC2, PrimeTime, Tessent, Virtuoso, Spectre, Calibre\n"
        "Projects\nWrote a UVM testbench with functional coverage and a scoreboard for an AXI slave",
        TODAY,
    )
    assert profile.domains[0].id == "design_verification"


def test_the_current_job_outweighs_an_earlier_one():
    profile = build_profile(
        "Experience\n"
        "Physical Design Engineer, B Semi, Jan 2024 - Present\nFloorplan, CTS and routing in Innovus\n"
        "Verification Engineer, A Semi, Jan 2021 - Dec 2023\nUVM testbench, functional coverage, scoreboard",
        TODAY,
    )
    assert profile.domains[0].id == "physical_design"


def test_other_professions_and_mixed_cvs_are_not_guessed():
    assert (
        build_profile("Experience\nJava Developer, Jan 2020 - Present\nSpring Boot APIs", TODAY).status
        == "not_vlsi"
    )
    mixed = build_profile(
        "Projects\nCongestion fixes and floorplan in Innovus\nATPG and scan insertion", TODAY
    )
    assert mixed.status == "unclear"
    assert {d.id for d in mixed.domains} >= {"physical_design", "dft"}


@pytest.mark.parametrize(
    ("line", "years"),
    [
        ("Jan 2024 - Dec 2024", 1.0),
        ("January 2024 – Present", 3.0),
        ("Jan'24 to till date", 3.0),
        ("01/2024 - 12/2025", 2.0),
        ("2020 - 2023", 3.0),
        ("Since Jan 2024", 3.0),
        ("Jan 2030 - Dec 2031", 0),
        ("Dec 2024 - Jan 2024", 0),
        ("13/2024 - 12/2025", 0),
        ("Phone 98765-43210", 0),
    ],
)
def test_date_ranges(line, years):
    assert dates.total_years(dates.ranges(line, TODAY)) == years


@pytest.mark.parametrize(
    "lines",
    [["Acme, Jan", "2024 - Present"], ["Acme, Jan 2024 -", "Present"], ["Acme, Jan 2024", "- Present"]],
)
def test_dates_wrapped_by_a_narrow_column(lines):
    profile = build_profile("\n".join(["Experience", *lines, "Wrote RTL"]), TODAY)
    assert profile.years == 3.0


def test_overlapping_jobs_count_once():
    periods = dates.ranges("Jan 2024 - Dec 2024", TODAY) + dates.ranges("Jul 2024 - Jun 2025", TODAY)
    assert dates.total_years(periods) == 1.5


def test_a_mismatch_with_the_stated_years_is_pointed_out():
    profile = build_profile(
        "Summary\n8 years of experience in RTL design\nExperience\nJan 2024 - Present", TODAY
    )
    assert profile.years == 3.0
    assert "8 years" in profile.notes[0]


def test_a_wrapped_word_is_not_a_heading():
    lines = split("Experience\nOwned PDK installation and\nqualification\nWrote flows")
    assert {line.section for line in lines} == {"work"}


def test_word_text_boxes_and_tables_are_read_once():
    mc = "http://schemas.openxmlformats.org/markup-compatibility/2006"
    p = "<w:p><w:r><w:t>{}</w:t></w:r></w:p>".format
    xml = (
        f'<w:document xmlns:w="{W}" xmlns:mc="{mc}"><w:body>'
        f"<w:tbl><w:tr><w:tc>{p('In a table ' + 'x' * 200)}</w:tc></w:tr></w:tbl>"
        f"<w:p><mc:AlternateContent><mc:Choice>{p('In a box')}</mc:Choice>"
        f"<mc:Fallback>{p('In a box')}</mc:Fallback></mc:AlternateContent></w:p></w:body></w:document>"
    )
    text = read_cv(docx("", xml))
    assert "In a table" in text
    assert text.count("In a box") == 1


BOMB = f'<!DOCTYPE d [<!ENTITY a "aaaa">]><w:document xmlns:w="{W}">&a;</w:document>'


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"hello", "PDF or a Word file"),
        (b"%PDF-1.7 broken", "could not be opened"),
        (b"PK\x03\x04 broken", "could not be opened"),
        (b"\xd0\xcf\x11\xe0 old word", "older Word file"),
        (b"%PDF" + b"0" * MAX_BYTES, "larger than 4 MB"),
        (pdf("Too short"), "almost no text"),
        (docx("", BOMB), "read safely"),
        (docx("", " " * (21 * 1024 * 1024)), "read safely"),
    ],
)
def test_unreadable_files_get_a_helpful_message(data, message):
    with pytest.raises(UnreadableCV, match=message):
        read_cv(data)
