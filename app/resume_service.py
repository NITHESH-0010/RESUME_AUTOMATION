import logging

from app.models import ResumeData
from app.normalizer import normalize_name
from app.polish import PolishedContent, polish_content
from app.resume_builder import build_resume_from_form
from app.verifier import (
    _section_text,
    strip_filler_descriptions,
    verify_content,
    verify_item,
)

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

_ITEM_FALLBACK_SECTIONS = frozenset(
    {"education", "projects", "internships", "certifications", "achievements"}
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

    polished = strip_filler_descriptions(polished, form)
    resume = format_resume.model_copy(deep=True)
    problems: dict[str, list[str]] = {}
    sections_replaced: list[str] = []

    section_problems_all = verify_content(polished, form)

    for section in _CONTENT_SECTIONS:
        polished_val = getattr(polished, section)
        format_val = getattr(format_resume, section)
        input_text = _section_text(form.get(section, ""))

        if (
            section in _ITEM_FALLBACK_SECTIONS
            and isinstance(polished_val, list)
            and isinstance(format_val, list)
            and len(polished_val) == len(format_val)
            and len(polished_val) > 0
            and input_text.strip()
        ):
            merged_items = []
            item_problems: list[str] = []
            for idx, (p_item, f_item) in enumerate(zip(polished_val, format_val)):
                errs = verify_item(section, p_item, input_text)
                if errs:
                    item_problems.extend(errs)
                    merged_items.append(f_item)
                else:
                    merged_items.append(p_item)

            if item_problems:
                deduped = list(dict.fromkeys(item_problems))
                problems[section] = deduped
                sections_replaced.append(section)
                logger.info(
                    "Verifier replaced section %s item(s) with raw input; flagged: %s",
                    section,
                    ", ".join(deduped),
                )
            setattr(resume, section, merged_items)
        elif section in section_problems_all:
            problems[section] = section_problems_all[section]
            sections_replaced.append(section)
            logger.info(
                "Verifier replaced section %s with raw input; flagged: %s",
                section,
                ", ".join(section_problems_all[section]),
            )
        else:
            setattr(resume, section, polished_val)

    return resume, {
        "mode": "polish",
        "fallback": False,
        "sections_replaced": sections_replaced,
        "problems": problems,
    }
