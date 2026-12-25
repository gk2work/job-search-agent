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
    ],
)
def test_descriptions(text, expected):
    assert parse_experience("Engineer", text) == expected


def test_new_graduate_title_without_stated_years():
    assert parse_experience("Design Engineer - New College Grad 2027", "") == (0, 1)
    assert parse_experience("Internal Tools Engineer", "") == (None, None)
