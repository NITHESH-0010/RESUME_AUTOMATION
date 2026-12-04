import re

from app.models import (
    CertificationItem,
    Contact,
    EducationItem,
    InternshipItem,
    ProjectItem,
    ResumeData,
)
from app.normalizer import normalize_name, normalize_text, split_list


def _form_text(data: dict, key: str) -> str:
    value = data.get(key, "")
    return value.strip() if isinstance(value, str) else ""


def _nonempty_lines(value: str) -> list[str]:
    return [line.strip() for line in value.splitlines() if line.strip()]


def _line_or_semicolon_items(value: str) -> list[str]:
    return [
        item.strip()
        for item in re.split(r";|\r?\n", value)
        if item.strip()
    ]


def build_resume_from_form(data: dict) -> ResumeData:
    contact = Contact(
        full_name=normalize_name(_form_text(data, "full_name")),
        email=normalize_text(_form_text(data, "email")),
        phone=normalize_text(_form_text(data, "phone")),
        linkedin=normalize_text(_form_text(data, "linkedin")),
        github=normalize_text(_form_text(data, "github")),
        portfolio=normalize_text(_form_text(data, "portfolio")),
    )

    return ResumeData(
        contact=contact,
        career_objective=normalize_text(_form_text(data, "career_objective")),
        education=[
            EducationItem(degree=normalize_text(line))
            for line in _nonempty_lines(_form_text(data, "education"))
        ],
        skills=[
            normalize_text(item)
            for item in split_list(_form_text(data, "skills"))
        ],
        projects=[
            ProjectItem(name=normalize_text(line))
            for line in _nonempty_lines(_form_text(data, "projects"))
        ],
        internships=[
            InternshipItem(role=normalize_text(line))
            for line in _nonempty_lines(_form_text(data, "internships"))
        ],
        certifications=[
            CertificationItem(name=normalize_text(item))
            for item in _line_or_semicolon_items(
                _form_text(data, "certifications")
            )
        ],
        achievements=[
            normalize_text(item)
            for item in _line_or_semicolon_items(
                _form_text(data, "achievements")
            )
        ],
        languages=[
            normalize_text(item)
            for item in split_list(_form_text(data, "languages"))
        ],
    )
