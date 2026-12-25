import pytest

from vlsi_jobs.classify import CLASSIFIED, NOT_VLSI, UNCLEAR, classify, is_plausible_title
from vlsi_jobs.taxonomy import load_companies, load_taxonomy


@pytest.mark.parametrize(
    ("title", "domain"),
    [
        ("Senior RTL Design Engineer", "rtl_design"),
        ("FPGA Design Engineer", "fpga"),
        ("ASIC Design Verification Engineer", "design_verification"),
        ("Formal Verification Engineer", "formal_verification"),
        ("Analog Mixed-Signal Verification Engineer", "ams_verification"),
        ("Emulation Engineer", "emulation"),
        ("CPU Physical Design Engineer", "physical_design"),
        ("SoC Static Timing Analysis Engineer", "sta"),
        ("Physical Verification Engineer", "physical_verification"),
        ("DFT Design Engineer", "dft"),
        ("DFT Verification Engineer", "dft"),
        ("Post-Silicon Validation Engineer", "post_silicon"),
        ("Analog IC Design Engineer", "analog_design"),
        ("Analog Layout Engineer", "analog_layout"),
        ("SRAM Design Engineer", "library_memory"),
        ("CAD Engineer", "cad_eda"),
    ],
)
def test_clear_titles(title, domain):
    result = classify(title)
    assert (result.status, result.domain) == (CLASSIFIED, domain)


@pytest.mark.parametrize(
    ("description", "domain"),
    [
        ("Own block floorplanning and clock tree synthesis in Innovus, and close timing.", "physical_design"),
        ("Insert scan chains and MBIST with Tessent, generate ATPG patterns, support ATE.", "dft"),
        ("Build UVM testbench components and drive functional coverage closure.", "design_verification"),
        ("Design bandgap, LDO and PLL circuits; simulate in Spectre.", "analog_design"),
    ],
)
def test_vague_title_is_settled_by_description(description, domain):
    result = classify("Lead Design Engineer", description)
    assert (result.status, result.domain) == (CLASSIFIED, domain)
    assert result.reasons


def test_weak_or_balanced_evidence_is_not_guessed():
    assert classify("Lead Design Engineer", "Knowledge of Verilog is a plus.").status == UNCLEAR


@pytest.mark.parametrize(
    "title",
    ["Sales Director, ASIC Design", "Software Engineer", "HR Partner", "Process Engineer", "Accountant"],
)
def test_other_professions_are_excluded(title):
    assert classify(title, "We design chips using Innovus, UVM and Tessent.").status == NOT_VLSI
    assert not is_plausible_title(title)


def test_associate_is_not_mistaken_for_soc():
    # The old app matched "soc" inside "Associate".
    assert "SoC" not in " ".join(classify("Associate Verification Engineer").reasons)
    assert classify("Associate Engineer").status == NOT_VLSI


def test_related_domain_is_reported_as_secondary():
    text = "Run PrimeTime static timing analysis, write SDC timing constraints. Use Innovus for place and route, CTS."
    result = classify("Physical Design Engineer", text)
    assert result.domain == "physical_design"
    assert "sta" in result.secondary


def test_every_domain_name_classifies_as_itself():
    skip = {"architecture"}  # "Architecture & Modelling" is a heading, not a job title
    for domain in load_taxonomy().domains.values():
        if domain.id not in skip:
            title = domain.search[0]
            assert classify(title).domain == domain.id, title


def test_company_entries_are_complete():
    companies, unavailable = load_companies()
    needed = {
        "workday": {"host", "tenant", "site"},
        "oracle": {"host", "site"},
        "greenhouse": {"board"},
        "ashby": {"board"},
        "lever": {"board"},
        "sitemap": {"sitemap", "job_url"},
    }
    assert len({c.id for c in companies}) == len(companies)
    for company in companies:
        assert company.options.keys() - {"city_in_url"} == needed[company.platform], company.id
    assert all(gap["reason"] for gap in unavailable)


def test_mixed_employers_must_show_it_is_chip_work():
    generic = "Writes test cases and tracks test coverage for a banking client."
    assert classify("Test Engineer L3", generic).domain
    assert classify("Test Engineer L3", generic, mixed_employer=True).status == "not_vlsi"
    assert classify("PD Engineer", "", mixed_employer=True).domain == "physical_design"
    assert classify("Test Engineer", "Debug ATPG patterns on the tester.", mixed_employer=True).domain


def test_software_testing_is_not_chip_verification():
    assert classify("Software Verification Engineer", "Regressions and coverage").status == "not_vlsi"
    assert classify("Hardware Verification Engineer", "UVM").domain == "design_verification"
