import logging

from app.models import ResumeData
from app.normalizer import normalize_name
from app.polish import PolishedContent, polish_content
from app.resume_builder import build_resume_from_form
from app.verifier import verify_content

logger = logging.getLogger("resume_automation.resume_service")

_CONTENT_SECTIONS = (
    "career_objective",
    "education",
    "skills",
    "projects",
    "internships",
    "certifications",
    "achievements",
    "languages",
)


async def build_resume(
    form: dict, mode: str = "polish"
) -> tuple[ResumeData, dict]:
    format_resume = build_resume_from_form(form)
    format_resume.contact.full_name = normalize_name(
        format_resume.contact.full_name
    )

    if mode == "format":
        return format_resume, {"mode": "format", "fallback": False}

    try:
        polished: PolishedContent = await polish_content(form)
    except Exception as exc:
        reason = str(exc) or type(exc).__name__
        logger.exception("Gemini polish failed; using format-mode resume.")
        return format_resume, {"fallback": True, "reason": reason}

    problems = verify_content(polished, form)
    resume = format_resume.model_copy(deep=True)
    sections_replaced = []
    for section in _CONTENT_SECTIONS:
        if section in problems:
            logger.info(
                "Verifier replaced section %s with raw input; flagged: %s",
                section,
                ", ".join(problems[section]),
            )
            sections_replaced.append(section)
        else:
            setattr(resume, section, getattr(polished, section))

    return resume, {
        "mode": "polish",
        "fallback": False,
        "sections_replaced": sections_replaced,
        "problems": problems,
    }
