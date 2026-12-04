"""
Input validation, normalization, and pruning for resume submissions.
"""
import re
import uuid
from datetime import datetime, timezone

EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
REQUIRED_FIELDS = ("full_name", "email")
PLACEHOLDER_VALUES = frozenset({"", "n/a", "na", "none", "null", "-", "nil"})
_EMPTY = object()


class ValidationError(ValueError):
    pass


def _clean(value) -> str:
    return str(value or "").strip()


def _prune_value(value):
    if value is None:
        return _EMPTY
    if isinstance(value, str):
        cleaned = value.strip()
        if cleaned.lower() in PLACEHOLDER_VALUES:
            return _EMPTY
        return cleaned
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            pruned_item = _prune_value(item)
            if pruned_item is not _EMPTY:
                result[key] = pruned_item
        return result if result else _EMPTY
    if isinstance(value, (list, tuple, set)):
        result = []
        for item in value:
            pruned_item = _prune_value(item)
            if pruned_item is not _EMPTY:
                result.append(pruned_item)
        return result if result else _EMPTY
    return value


def prune(data: dict) -> dict:
    """Recursively remove empty values and placeholder strings from data."""
    pruned = _prune_value(data)
    return {} if pruned is _EMPTY or not isinstance(pruned, dict) else pruned


def validate_and_normalize(body: dict) -> dict:
    missing = [f for f in REQUIRED_FIELDS if not _clean(body.get(f))]
    if missing:
        raise ValidationError(f"Missing required field(s): {', '.join(missing)}")

    email = _clean(body.get("email"))
    if not EMAIL_PATTERN.match(email):
        raise ValidationError("Invalid email address format.")

    mode = _clean(body.get("mode"))
    if mode not in {"format", "polish"}:
        mode = "polish"

    return {
        "mode": mode,
        "full_name": _clean(body.get("full_name")),
        "email": email,
        "phone": _clean(body.get("phone")),
        "linkedin": _clean(body.get("linkedin")),
        "github": _clean(body.get("github")),
        "portfolio": _clean(body.get("portfolio")),
        "career_objective": _clean(body.get("career_objective")),
        "education": _clean(body.get("education")),
        "skills": _clean(body.get("skills")),
        "projects": _clean(body.get("projects")),
        "certifications": _clean(body.get("certifications")),
        "internships": _clean(body.get("internships")),
        "achievements": _clean(body.get("achievements")),
        "languages": _clean(body.get("languages")),
        "submission_id": str(uuid.uuid4()),
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }
