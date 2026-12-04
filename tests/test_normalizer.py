from app.normalizer import (
    fix_tech_terms,
    normalize_name,
    normalize_text,
    split_list,
)
from app.resume_builder import build_resume_from_form


def test_normalize_name_title_cases_uniform_words_only():
    assert normalize_name("NITHESH p") == "Nithesh P"
    assert normalize_name("  McDonald   van   BUREN ") == "McDonald Van Buren"


def test_fix_tech_terms_uses_canonical_casing_without_partial_matches():
    assert fix_tech_terms("python JAVASCRIPT mysql GitHub") == (
        "Python JavaScript MySQL GitHub"
    )
    assert fix_tech_terms("pythonic sqlmodel") == "pythonic sqlmodel"
    assert fix_tech_terms("btech mtech ai ml dsa nlp oop dbms cse") == (
        "B.Tech M.Tech AI ML DSA NLP OOP DBMS CSE"
    )


def test_normalize_text_preserves_identifiers_and_collapses_other_whitespace():
    text = (
        "  • python3   https://example.com/python "
        "User+Tag@example.com   +1 (555) 123-4567  "
    )

    assert normalize_text(text) == (
        "Python3 https://example.com/python "
        "User+Tag@example.com +1 (555) 123-4567"
    )


def test_normalize_text_preserves_bare_urls_with_query_parameters():
    assert normalize_text("visit example.com?tool=python for python") == (
        "Visit example.com?tool=python for Python"
    )


def test_split_list_drops_empty_and_placeholder_items():
    assert split_list("Python, n/a;  ;SQL\nnone | Flask | - | NIL") == [
        "Python",
        "SQL",
        "Flask",
    ]


def test_format_builder_normalizes_typed_section_lines_without_expanding_abbreviations():
    resume = build_resume_from_form(
        {
            "full_name": "Casey Example",
            "email": "casey@example.com",
            "education": "btech ai and ds 2024-2028",
            "projects": "resume maker - fastapi gemini google sheets telegram",
            "internships": "fastapi intern at nptel",
            "certifications": "nptel dsa course 12-week",
            "achievements": "completed 2 projects",
        }
    )

    assert resume.education[0].degree == "B.Tech AI and ds 2024-2028"
    assert resume.projects[0].name == (
        "Resume maker - FastAPI gemini Google Sheets Telegram"
    )
    assert resume.internships[0].role == "FastAPI intern at NPTEL"
    assert resume.certifications[0].name == "NPTEL DSA course 12-week"
    assert resume.achievements == ["Completed 2 projects"]
