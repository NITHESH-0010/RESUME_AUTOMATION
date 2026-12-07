from app.models import EducationItem, InternshipItem, ProjectItem
from app.polish import PolishedContent
from app.verifier import (
    ABBREVIATIONS,
    strip_filler_descriptions,
    verify_content,
)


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


def test_verifier_accepts_intern_stem_and_whitelisted_word_families():
    polished = PolishedContent(
        career_objective="",
        internships=[InternshipItem(role="Web Development Intern")],
        projects=[
            ProjectItem(
                name="Builder",
                description="Development and Building of tool",
            )
        ],
    )

    assert (
        verify_content(
            polished,
            {
                "internships": "web development internship",
                "projects": "Builder develop build tool",
            },
        )
        == {}
    )


def test_verifier_rejects_javascript_from_java_and_short_roots():
    polished = PolishedContent(
        career_objective="",
        skills=["JavaScript", "React", "Native"],
        projects=[ProjectItem(name="Action")],
    )

    problems = verify_content(
        polished,
        {
            "skills": "java, react",
            "projects": "act",
        },
    )

    assert problems["skills"] == ["token: JavaScript", "token: Native"]
    assert problems["projects"] == ["token: Action"]


def test_verifier_rejects_new_number_after_typed_skill():
    polished = PolishedContent(career_objective="", skills=["Python 3"])

    assert verify_content(polished, {"skills": "python"}) == {
        "skills": ["number: 3"]
    }


def test_verifier_accepts_ai_and_ds_abbreviation_variants():
    polished = PolishedContent(
        career_objective="",
        education=[
            EducationItem(
                degree=(
                    "Bachelor of Technology in Artificial Intelligence "
                    "and Data Science"
                )
            )
        ],
    )

    for typed in (
        "btech ai & ds",
        "btech ai&ds",
        "btech aids",
        "btech ai/ds",
        "btech ai-ds",
        "B.Tech AI and DS",
    ):
        assert verify_content(polished, {"education": typed}) == {}

    assert (
        verify_content(
            PolishedContent(career_objective="", skills=["Data Structures"]),
            {"skills": "ds"},
        )
        == {}
    )


def test_verifier_flags_untyped_college_tool_and_banned_word():
    polished = PolishedContent(
        career_objective="",
        education=[
            EducationItem(
                degree="B.Tech in Artificial Intelligence and Data Science",
                institution="Stanford University",
            )
        ],
        skills=["Python", "TensorFlow"],
        projects=[
            ProjectItem(name="App", description="Built scalable pipeline")
        ],
    )

    problems = verify_content(
        polished,
        {
            "education": "btech ai & ds",
            "skills": "python",
            "projects": "Built App pipeline",
        },
    )

    assert "token: Stanford" in problems["education"]
    assert "token: University" in problems["education"]
    assert problems["skills"] == ["token: TensorFlow"]
    assert problems["projects"] == ["banned word: scalable"]


def test_abbreviations_include_expected_keys_without_ambiguous_words():
    expected = {
        "ai",
        "ml",
        "ds",
        "aids",
        "aiml",
        "cse",
        "ece",
        "eee",
        "bca",
        "mca",
        "mba",
        "bsc",
        "msc",
        "btech",
        "mtech",
        "dsa",
        "oop",
        "dbms",
    }
    assert expected.issubset(set(ABBREVIATIONS))
    assert "be" not in ABBREVIATIONS
    assert "it" not in ABBREVIATIONS


def test_strip_filler_drops_name_only_and_restated_project_descriptions():
    polished = PolishedContent(
        career_objective="",
        projects=[
            ProjectItem(
                name="Resume Automation",
                description="Developed resume automation.",
            ),
            ProjectItem(
                name="Resume Maker",
                tools=["FastAPI", "Gemini", "Google Sheets", "Telegram"],
                description="Developed a resume maker using FastAPI to send resumes by email.",
            ),
        ],
        internships=[
            InternshipItem(
                role="Web Development Intern",
                description="Worked as a web development intern.",
            )
        ],
    )
    form = {
        "projects": (
            "resume automation\n"
            "resume maker - fastapi gemini google sheets telegram"
        ),
        "internships": "web development internship",
    }

    cleaned = strip_filler_descriptions(polished, form)

    assert cleaned.projects[0].description is None
    assert cleaned.projects[1].description is None
    assert cleaned.projects[1].tools == ["FastAPI", "Gemini", "Google Sheets", "Telegram"]
    assert cleaned.internships[0].description is None


def test_verifier_flags_invented_lowercase_content_words():
    polished = PolishedContent(
        career_objective="",
        projects=[
            ProjectItem(
                name="Resume Maker",
                tools=["FastAPI", "Gemini", "Google Sheets", "Telegram"],
                description="Developed a resume maker using FastAPI to send resumes by email",
            )
        ],
    )

    problems = verify_content(
        polished,
        {"projects": "resume maker - fastapi gemini google sheets telegram"},
    )

    assert "projects" in problems
    assert "word: send" in problems["projects"]
    assert "word: email" in problems["projects"]


def test_verifier_allows_tidy_rewording_of_typed_description():
    polished = PolishedContent(
        career_objective="",
        projects=[
            ProjectItem(
                name="Shop Website",
                tools=["React"],
                description="Built a website for a shop using React.",
            )
        ],
    )
    form = {"projects": "made a website for shop using react"}

    cleaned = strip_filler_descriptions(polished, form)
    assert cleaned.projects[0].description == "Built a website for a shop using React."
    assert verify_content(cleaned, form) == {}


def test_verifier_accepts_lowercase_word_only_when_typed():
    polished = PolishedContent(
        career_objective="",
        projects=[
            ProjectItem(
                name="College App",
                description="Built attendance tracker",
            )
        ],
    )

    missing_problems = verify_content(
        polished,
        {"projects": "College App - built tracker"},
    )
    assert "word: attendance" in missing_problems["projects"]

    assert (
        verify_content(
            polished,
            {"projects": "College App - built attendance tracker"},
        )
        == {}
    )
