from app.models import ProjectItem
from app.polish import PolishedContent
from app.verifier import verify_content


def test_verifier_flags_invented_numbers_urls_companies_and_banned_words():
    polished = PolishedContent(
        career_objective="",
        projects=[
            ProjectItem(
                name="Sample project",
                description=(
                    "Built Acme Corp software in 2026. "
                    "https://acme.com Efficiently."
                ),
            )
        ],
    )

    problems = verify_content(polished, {"projects": "Sample project"})

    assert "projects" in problems
    details = " ".join(problems["projects"])
    assert "number: 2026" in details
    assert "url: https://acme.com" in details
    assert "token: Acme" in details
    assert "token: Corp" in details
    assert "banned word: Efficiently" in details


def test_verifier_accepts_spelling_fix_and_abbreviation_expansion():
    polished = PolishedContent(
        career_objective="",
        certifications=[
            {"name": "NPTEL – Python and Data Structures and Algorithms"}
        ],
    )

    problems = verify_content(
        polished,
        {"certifications": "cloud computing and pythin in dsa in nptel"},
    )

    assert problems == {}


def test_verifier_reports_problems_by_section():
    polished = PolishedContent(
        career_objective="",
        skills=["Python", "Kubernetes"],
        languages=["English"],
    )

    problems = verify_content(
        polished,
        {
            "skills": "python",
            "languages": "English",
        },
    )

    assert problems == {"skills": ["token: Kubernetes"]}


def test_verifier_rejects_output_for_an_empty_input_section():
    polished = PolishedContent(
        career_objective="",
        achievements=["Completed a project"],
    )

    assert verify_content(polished, {}) == {
        "achievements": ["content without input: Completed"]
    }
