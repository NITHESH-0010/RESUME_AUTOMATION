import re

from app.models import CertificationItem, Contact, ResumeData
from app.renderer import render_resume_html
from app.resume_builder import build_resume_from_form


def test_empty_sections_are_omitted_and_html_is_single_column():
    html = render_resume_html(
        ResumeData(
            contact=Contact(full_name="Casey Example", email="casey@example.com")
        )
    )

    assert "<h1>Casey Example</h1>" in html
    assert "<h2>" not in html
    assert "<table" not in html.lower()
    assert "display:flex" not in html.lower()
    assert "display:grid" not in html.lower()


def test_renderer_escapes_user_content():
    html = render_resume_html(
        ResumeData(
            contact=Contact(full_name="<script>alert(1)</script>", email="a@example.com"),
            career_objective="<script>run()</script>",
        )
    )

    assert "&lt;script&gt;" in html
    assert "<script>" not in html


def test_contact_links_use_short_labels_and_add_https_when_missing():
    html = render_resume_html(
        ResumeData(
            contact=Contact(
                full_name="Casey Example",
                email="casey@example.com",
                linkedin="https://linkedin.com/in/casey",
                github="github.com/casey",
                portfolio="casey.example",
            )
        )
    )

    assert 'href="https://linkedin.com/in/casey"' in html
    assert 'href="https://github.com/casey"' in html
    assert 'href="https://casey.example"' in html
    assert re.search(r">LinkedIn</a> \| <a[^>]+>GitHub</a> \| <a[^>]+>Portfolio</a>", html)
    assert "linkedin.com/in/casey</a>" not in html


def test_languages_render_as_one_line_and_contact_labels_are_blue():
    html = render_resume_html(
        ResumeData(
            contact=Contact(
                full_name="Casey Example",
                email="casey@example.com",
                linkedin="linkedin.com/in/casey",
            ),
            languages=["English", "Spanish"],
        )
    )

    assert "<p>English, Spanish</p>" in html
    assert "<li>English</li>" not in html
    assert "color: #2563EB;" in html


def test_certification_details_render_after_name_and_issuer():
    html = render_resume_html(
        ResumeData(
            contact=Contact(full_name="Casey Example", email="casey@example.com"),
            certifications=[
                CertificationItem(
                    name="Cloud Computing",
                    issuer="NPTEL",
                    details="12-week course",
                )
            ],
        )
    )

    assert "Cloud Computing</strong> | NPTEL | 12-week course" in html


def test_builder_preserves_unstructured_lines_without_guessing_fields():
    resume = build_resume_from_form(
        {
            "full_name": "NITHESH p",
            "email": "nithesh@example.com",
            "education": "B.Tech, Example Institute, 2020-2024",
            "projects": "Python Tool\nSecond Project",
            "internships": "Developer at Example Co",
            "certifications": "Python Basics; SQL Basics",
            "achievements": "Built an app\nWon a prize",
        }
    )

    assert resume.contact.full_name == "Nithesh P"
    assert resume.education[0].degree == "B.Tech, Example Institute, 2020-2024"
    assert resume.education[0].institution is None
    assert [item.name for item in resume.projects] == ["Python Tool", "Second Project"]
    assert resume.internships[0].role == "Developer at Example Co"
    assert resume.internships[0].company is None
    assert [item.name for item in resume.certifications] == [
        "Python Basics",
        "SQL Basics",
    ]
    assert resume.achievements == ["Built an app", "Won a prize"]
