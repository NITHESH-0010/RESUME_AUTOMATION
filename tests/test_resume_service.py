import asyncio
import json

from pydantic import ValidationError

from app import resume_service
from app.models import Contact, ProjectItem
from app.polish import PolishedContent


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


def test_only_failing_section_is_replaced_and_contact_stays_from_form(monkeypatch):
    async def polish(_form):
        return PolishedContent(
            career_objective="Software role",
            skills=["Python", "HTML"],
            projects=[
                ProjectItem(
                    name="Library app",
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


def test_invalid_json_falls_back_to_format_mode(monkeypatch):
    async def invalid_json(_form):
        return PolishedContent.model_validate_json("{")

    monkeypatch.setattr(resume_service, "polish_content", invalid_json)

    resume, info = asyncio.run(resume_service.build_resume(_form()))

    assert resume.skills == ["Python", "HTML"]
    assert info["fallback"] is True
    assert "reason" in info


def test_gemini_exception_falls_back_to_format_mode(monkeypatch):
    async def fail(_form):
        raise RuntimeError("Gemini unavailable")

    monkeypatch.setattr(resume_service, "polish_content", fail)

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


def test_polished_output_cannot_replace_contact_fields():
    payload = {
        "career_objective": "",
        "full_name": "Different Name",
        "email": "other@example.com",
    }

    try:
        PolishedContent.model_validate_json(json.dumps(payload))
    except ValidationError:
        pass
    else:
        raise AssertionError("Unexpected contact keys must be rejected")
