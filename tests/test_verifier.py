from app.models import EducationItem, ProjectItem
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


def test_verifier_accepts_dotted_abbreviations_and_numeric_education_details():
    polished = PolishedContent(
        career_objective="",
        education=[
            EducationItem(
                degree=(
                    "B.Tech in Artificial Intelligence and Data Science, "
                    "Velammal Engineering College, 2024-2028, CGPA 8.02"
                )
            )
        ],
    )

    assert verify_content(
        polished,
        {
            "education": (
                "btech ai and ds velammal engineering college "
                "2024-2028 cgpa 8.02"
            )
        },
    ) == {}


def test_verifier_accepts_digit_letter_splits_and_adjacent_typo_swaps():
    polished = PolishedContent(
        career_objective="",
        skills=["Python", "6 AM", "6 PM"],
    )

    assert verify_content(
        polished,
        {"skills": "pyhton 6am 6pm"},
    ) == {}


def test_verifier_accepts_safe_career_objective_openers():
    for opener in ("Seeking", "Aiming"):
        polished = PolishedContent(
            career_objective=f"{opener} software role",
        )

        assert verify_content(
            polished,
            {"career_objective": "software role"},
        ) == {}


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


def test_verifier_still_flags_invented_email_phone_company_tool_and_hype():
    polished = PolishedContent(
        career_objective="",
        projects=[
            ProjectItem(
                name="Sample project",
                description=(
                    "Contact outsider@example.com at +1 (555) 010-9999. "
                    "Worked at Stanford using Docker for a scalable design."
                ),
            )
        ],
    )

    problems = verify_content(polished, {"projects": "Sample project"})

    assert "projects" in problems
    details = " ".join(problems["projects"])
    assert "email: outsider@example.com" in details
    assert "phone: +1 (555) 010-9999" in details
    assert "token: Stanford" in details
    assert "token: Docker" in details
    assert "banned word: scalable" in details


def test_verifier_rejects_output_for_an_empty_input_section():
    polished = PolishedContent(
        career_objective="",
        achievements=["Completed a project"],
    )

    assert verify_content(polished, {}) == {
        "achievements": ["content without input: Completed"]
    }
