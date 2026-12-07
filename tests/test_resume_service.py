import asyncio
import json

from app import gemini_client, resume_service
from app.models import Contact, InternshipItem, ProjectItem
from app.polish import PolishedContent
from app.renderer import render_resume_html


def _form():
    return {
        "full_name": "NITHESH p",
        "email": "nithesh@example.com",
        "phone": "+1 555 010 2020",
        "linkedin": "linkedin.com/in/nithesh",
        "github": "github.com/nithesh",
        "portfolio": "nithesh.example",
        "career_objective": "software role",
        "skills": "python, html",
        "projects": "Library app",
    }


def test_only_failing_section_is_replaced_and_contact_stays_from_form(
    monkeypatch, caplog
):
    caplog.set_level("INFO", logger="resume_automation.resume_service")

    async def polish(_form):
        return PolishedContent(
            career_objective="Software role",
            skills=["Python", "HTML"],
            projects=[
                ProjectItem(
                    name="Library app at Acme",
                    description="Built Acme product in 2030",
                )
            ],
        )

    monkeypatch.setattr(resume_service, "polish_content", polish)

    resume, info = asyncio.run(resume_service.build_resume(_form()))

    assert resume.contact == Contact(
        full_name="Nithesh P",
        email="nithesh@example.com",
        phone="+1 555 010 2020",
        linkedin="linkedin.com/in/nithesh",
        github="github.com/nithesh",
        portfolio="nithesh.example",
    )
    assert resume.career_objective == "Software role"
    assert resume.skills == ["Python", "HTML"]
    assert resume.projects[0].name == "Library app"
    assert resume.projects[0].description is None
    assert info["fallback"] is False
    assert info["sections_replaced"] == ["projects"]
    assert info["problems"]["projects"]
    assert "Verifier replaced section projects" in caplog.text
    assert "token: Acme" in caplog.text


def test_invalid_json_falls_back_to_format_mode(monkeypatch):
    async def invalid_json(_prompt):
        return "{"

    monkeypatch.setattr(gemini_client, "generate_json_text", invalid_json)

    resume, info = asyncio.run(resume_service.build_resume(_form()))

    assert resume.skills == ["Python", "HTML"]
    assert info["fallback"] is True
    assert "reason" in info


def test_gemini_exception_falls_back_to_format_mode(monkeypatch):
    async def fail(_prompt):
        raise gemini_client.GeminiError("Gemini unavailable")

    monkeypatch.setattr(gemini_client, "generate_json_text", fail)

    resume, info = asyncio.run(resume_service.build_resume(_form()))

    assert resume.contact.full_name == "Nithesh P"
    assert resume.skills == ["Python", "HTML"]
    assert info == {"fallback": True, "reason": "Gemini unavailable"}


def test_format_mode_does_not_call_gemini(monkeypatch):
    async def fail(_form):
        raise AssertionError("format mode must not call Gemini")

    monkeypatch.setattr(resume_service, "polish_content", fail)

    resume, info = asyncio.run(resume_service.build_resume(_form(), mode="format"))

    assert resume.contact.full_name == "Nithesh P"
    assert info == {"mode": "format", "fallback": False}


def test_gemini_contact_fields_are_rejected_and_form_contact_is_kept(monkeypatch):
    async def contact_injection(_prompt):
        return json.dumps(
            {
                "career_objective": "",
                "full_name": "Different Name",
                "email": "other@example.com",
                "phone": "999-999-9999",
            }
        )

    monkeypatch.setattr(gemini_client, "generate_json_text", contact_injection)

    resume, info = asyncio.run(resume_service.build_resume(_form()))

    assert resume.contact.full_name == "Nithesh P"
    assert resume.contact.email == "nithesh@example.com"
    assert resume.contact.phone == "+1 555 010 2020"
    assert info["fallback"] is True


def test_name_only_project_and_internship_render_without_description(monkeypatch):
    async def polish(_form):
        return PolishedContent(
            career_objective="",
            projects=[
                ProjectItem(
                    name="Resume Automation",
                    description="Developed resume automation.",
                ),
                ProjectItem(
                    name="Resume Maker",
                    tools=["FastAPI", "Gemini"],
                    description="Developed a resume maker using FastAPI to send resumes by email.",
                ),
            ],
            internships=[
                InternshipItem(
                    role="Web Development Intern",
                    description="Assisted in web development.",
                )
            ],
        )

    monkeypatch.setattr(resume_service, "polish_content", polish)
    form = {
        "full_name": "Nithesh P",
        "email": "demo@example.com",
        "projects": "resume automation\nresume maker - fastapi gemini",
        "internships": "web development internship",
    }

    resume, info = asyncio.run(resume_service.build_resume(form))
    html = render_resume_html(resume)

    assert resume.projects[0].description is None
    assert resume.projects[1].description is None
    assert resume.projects[1].tools == ["FastAPI", "Gemini"]
    assert resume.internships[0].description is None
    assert info["sections_replaced"] == []
    assert "Developed resume automation" not in html
    assert "send resumes by email" not in html
    assert "Assisted in web development" not in html
    assert "<strong>Resume Automation</strong>" in html
    assert "<strong>Web Development Intern</strong>" in html


def test_item_level_fallback_replaces_only_failing_project(monkeypatch):
    async def polish(_form):
        return PolishedContent(
            career_objective="",
            projects=[
                ProjectItem(
                    name="Resume Maker",
                    description="Developed a resume maker to send resumes by email.",
                ),
                ProjectItem(
                    name="Shop Website",
                    tools=["React"],
                    description="Built a website for a shop using React.",
                ),
            ],
        )

    monkeypatch.setattr(resume_service, "polish_content", polish)
    form = {
        "full_name": "Nithesh P",
        "email": "demo@example.com",
        "projects": (
            "resume maker - builds resume\n"
            "made a website for shop using react"
        ),
    }

    resume, info = asyncio.run(resume_service.build_resume(form))

    assert resume.projects[0].name == "Resume maker - builds resume"
    assert resume.projects[0].description is None
    assert resume.projects[1].name == "Shop Website"
    assert resume.projects[1].description == "Built a website for a shop using React."
    assert info["sections_replaced"] == ["projects"]
    assert "word: send" in info["problems"]["projects"]
    assert "word: email" in info["problems"]["projects"]
