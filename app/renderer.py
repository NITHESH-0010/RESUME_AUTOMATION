import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.models import ResumeData

_TEMPLATE_DIRECTORY = Path(__file__).parent / "templates"
_ENVIRONMENT = Environment(
    loader=FileSystemLoader(_TEMPLATE_DIRECTORY),
    autoescape=select_autoescape(("html", "xml")),
)


def _contact_items(resume: ResumeData) -> list[dict[str, str | None]]:
    items = []
    for value in (resume.contact.email, resume.contact.phone):
        if value and value.strip():
            items.append({"label": value.strip(), "url": None})

    for label, value in (
        ("LinkedIn", resume.contact.linkedin),
        ("GitHub", resume.contact.github),
        ("Portfolio", resume.contact.portfolio),
    ):
        if value and value.strip():
            url = value.strip()
            if not re.match(r"^https?://", url, re.IGNORECASE):
                url = f"https://{url}"
            items.append({"label": label, "url": url})
    return items


def render_resume_html(resume: ResumeData) -> str:
    template = _ENVIRONMENT.get_template("resume_classic.html")
    return template.render(resume=resume, contact_items=_contact_items(resume))
