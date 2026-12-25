import pytest

from vlsi_jobs.experience import parse_experience


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("5+ years of experience in physical design", (5, None)),
        ("3-5 years of relevant experience", (3, 5)),
        ("8 to 12 yrs experience in DFT", (8, 12)),
        ("Minimum of four years in verification", (4, None)),
        ("Bachelor's degree with 6+ years, or Master's with 4+ years", (6, None)),
        ("At least 10 (ten) years of industry experience", (10, None)),
        ("For over 50 years our experience has shaped the industry", (None, None)),
        ("Our 3 year plan is ambitious", (None, None)),
        ("You bring 8+ years in CPU verification", (8, None)),
        ("6-10 years", (6, 10)),
        ("Get 2 years of paid leave", (None, None)),
        ("In your first year with us", (None, None)),
        ("", (None, None)),
        ("5 to 8-year experience in custom layout", (5, 8)),
        ("Requires a 4-year degree in electronics", (None, None)),
        ("Years of experience: 5-10", (5, 10)),
        ("Years of experience : 3 to 7 years", (3, 7)),
        ("Years of experience : 2 – 5years", (2, 5)),
    ],
)
def test_descriptions(text, expected):
    assert parse_experience("Engineer", text) == expected


STANDARD = "Bachelor's degree in Engineering and 4+ years of Hardware Engineering or related work experience."


@pytest.mark.parametrize(
    ("own", "expected"),
    [
        ("7+ years of experience in STA/Timing", (7, None)),
        ("3 to 15 years of experience in RTL design", (4, 15)),
        ("2+ years of experience with Python", (4, None)),
        ("Strong timing skills", (4, None)),
    ],
)
def test_a_standard_minimum_gives_way_to_the_jobs_own_figure(own, expected):
    assert parse_experience("Engineer", f"{STANDARD}\n{own}") == expected


def test_new_graduate_title_without_stated_years():
    assert parse_experience("Design Engineer - New College Grad 2027", "") == (0, 1)
    assert parse_experience("Internal Tools Engineer", "") == (None, None)
