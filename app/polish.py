import json
import re

from pydantic import BaseModel, ConfigDict, Field

from app import gemini_client
from app.models import (
    CertificationItem,
    EducationItem,
    InternshipItem,
    ProjectItem,
)
from app.validators import prune

ABBREVIATIONS = {
    "dsa": "Data Structures and Algorithms",
    "ds": "Data Science",
    "ml": "Machine Learning",
    "ai": "Artificial Intelligence",
    "dl": "Deep Learning",
    "nlp": "Natural Language Processing",
    "oop": "Object-Oriented Programming",
    "dbms": "Database Management Systems",
    "api": "Application Programming Interface",
    "btech": "Bachelor of Technology",
    "mtech": "Master of Technology",
    "cse": "Computer Science and Engineering",
}

_CONTENT_FIELDS = (
    "career_objective",
    "education",
    "skills",
    "projects",
    "internships",
    "certifications",
    "achievements",
    "languages",
)

_JSON_FENCE = re.compile(
    r"^\s*```[a-zA-Z0-9_-]*\s*\n?(.*?)\s*```\s*$",
    re.DOTALL,
)


class PolishedContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    career_objective: str
    education: list[EducationItem] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    internships: list[InternshipItem] = Field(default_factory=list)
    certifications: list[CertificationItem] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)


def _content_from_form(form: dict) -> dict:
    pruned = prune(form)
    return {
        field: pruned[field]
        for field in _CONTENT_FIELDS
        if field in pruned
    }


def _build_prompt(content: dict) -> str:
    abbreviation_lines = "\n".join(
        f"- {short}: {expanded}"
        for short, expanded in ABBREVIATIONS.items()
    )
    input_json = json.dumps(content, ensure_ascii=False, indent=2)
    return f"""You are a formatter, NOT a writer. Return JSON only, matching this shape:
{{
  "career_objective": "string",
  "education": [{{"degree": "string or null", "institution": "string or null", "years": "string or null", "cgpa": "string or null"}}],
  "skills": ["string"],
  "projects": [{{"name": "string", "description": "string or null", "tools": ["string"]}}],
  "internships": [{{"role": "string or null", "company": "string or null", "duration": "string or null", "description": "string or null"}}],
  "certifications": [{{"name": "string", "issuer": "string or null", "year": "string or null", "details": "string or null"}}],
  "achievements": ["string"],
  "languages": ["string"]
}}

FORMAT RULES:
- Use only facts present in the input. Fix spelling and casing. Expand only standard abbreviations listed above. Understand short hint-style input and rewrite it cleanly without adding new facts.
- Expand only these standard abbreviations:
{abbreviation_lines}
- A certification hint such as "cloud computing and pythin in dsa in nptel" may become two items: "NPTEL – Cloud Computing" and "NPTEL – Python and Data Structures and Algorithms". Only use those details when supported by the input.
- Split one input line into several items only when the text supports that split.
- Keep each user's skills as their own items; add no skills.
- Keep every fact the user typed (durations, years, grades, places) in a suitable field; never drop them and never add new ones.
- Merge a project's supplied name, description, and tools into one or two short bullet-worthy, action-verb-led lines. Retain the supplied project name and use only supplied tools.
- Descriptions (for projects and internships) must describe ONLY what the typed words say. If only a name/title (plus optional tools) is typed with no description, return null or "" for description; NEVER restate the name/title as a sentence (such as "Developed <name>.").
- NEVER add purpose or outcome clauses ("to ...", "that ...", "for ...", "which ...") unless those exact facts were typed.
- Write a one- or two-sentence career objective only from the entered objective.
- If a section has no input, return it empty (empty string for career_objective; empty array for lists).
- Do not output contact fields or any other keys.

FORBIDDEN:
- Inventing any number, percentage, metric, date, grade, link, company, college, tool, award, official course title, result, impact claim, leadership claim, or team claim.
- Banned claims/terms unless they are present in the input: scalable, robust, efficient, efficiently, optimized, seamless, seamlessly, high-performance, cutting-edge, innovative, state-of-the-art, successfully, improved, increased, reduced, led, managed, spearheaded, team, collaborated, leadership.
- Placeholders.

INPUT CONTENT:
{input_json}
"""


async def polish_content(form: dict) -> PolishedContent:
    prompt = _build_prompt(_content_from_form(form))
    text = await gemini_client.generate_json_text(prompt)
    match = _JSON_FENCE.fullmatch(text)
    if match:
        text = match.group(1).strip()
    return PolishedContent.model_validate_json(text)
