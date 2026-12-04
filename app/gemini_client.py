"""
Builds the same prompt the n8n "Build Gemini Prompt" node built, sends it to
Gemini, and extracts/validates the returned HTML — same logic as the
"Extract & Validate Resume HTML" Code node.
"""
import html as html_lib
import json
import logging
import re

import httpx
from tenacity import retry, stop_after_attempt, wait_fixed, retry_if_exception_type

from app.config import settings
from app.validators import prune

logger = logging.getLogger("resume_automation.gemini")

GEMINI_URL_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)

_METADATA_KEYS = frozenset({"submission_id", "submitted_at"})
_FIELD_LABELS = {
    "full_name": "Name",
    "email": "Email",
    "phone": "Phone",
    "linkedin": "LinkedIn",
    "github": "GitHub",
    "portfolio": "Portfolio",
    "career_objective": "Career Objective",
    "education": "Education",
    "skills": "Skills",
    "projects": "Projects",
    "certifications": "Certifications",
    "internships": "Internships",
    "achievements": "Achievements",
    "languages": "Languages",
}

_STYLE_SCRIPT_RE = re.compile(
    r"<(style|script)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL
)
_TAG_RE = re.compile(r"<[^>]+>")
_HREF_RE = re.compile(r"""href\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_URL_RE = re.compile(
    r"""(?ix)
    (?:
        https?://[^\s<>"')]+
        | \bwww\.[^\s<>"')]+
        | (?<![@\w.-])(?:linkedin\.com|github\.com|gitlab\.com|bitbucket\.org|
             behance\.net|dribbble\.com|medium\.com|kaggle\.com|leetcode\.com|
             hackerrank\.com|codeforces\.com)/[^\s<>"')]+
        | (?<![@\w.-])(?:[a-z0-9-]+\.)+net/[^\s<>"')]*
        | (?<![@\w.-])(?:[a-z0-9-]+\.)+(?:com|org|io|dev|edu|gov|in|uk|xyz)\b(?:/[^\s<>"')]*)?
    )
    """
)
_PERCENT_RE = re.compile(r"\b\d+(?:\.\d+)?\s*%")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d|\(\d{2,5}\))[\d\s().-]{5,18}\d(?!\d)")
_YEAR_RANGE_RE = re.compile(r"^\d{4}\s*[-–—]\s*\d{4}$")
_DATE_RE = re.compile(r"^(?:\d{4}-\d{2}-\d{2}|\d{2}-\d{2}-\d{4})$")


class GeminiError(RuntimeError):
    pass


def _format_candidate_data(data: dict) -> str:
    pruned = prune(data)
    candidate = {k: v for k, v in pruned.items() if k not in _METADATA_KEYS}
    ordered_keys = [k for k in _FIELD_LABELS if k in candidate] + [
        k for k in candidate if k not in _FIELD_LABELS
    ]
    lines = []
    for key in ordered_keys:
        label = _FIELD_LABELS.get(key, key.replace("_", " ").title())
        value = candidate[key]
        formatted = (
            json.dumps(value, ensure_ascii=False)
            if isinstance(value, (dict, list))
            else str(value)
        )
        lines.append(f"{label}: {formatted}")
    return "\n".join(lines)


def build_prompt(data: dict, correction_note: str | None = None) -> str:
    candidate_block = _format_candidate_data(data)
    correction_block = f"\n\n{correction_note.strip()}" if correction_note else ""

    return f"""You are a strict resume formatter and HTML/CSS typesetter, NOT a writer.

Your task is to format ONLY the user-supplied candidate facts below into a clean HTML resume.

STRICT GROUNDING RULES:
1. Use ONLY facts explicitly present in Candidate Information below. NEVER invent, infer, embellish, or extrapolate companies, colleges, projects, certifications, dates, grades/CGPA, skills, metrics, awards, or links.
2. Omit any section with no data in the input, including its heading. NEVER output placeholders (such as "N/A", "None", "Available upon request", etc.).
3. For skills, list them ONLY in the user's own words. Do NOT add related tools, libraries, frameworks, or extra keywords.
4. For a summary, include a Summary section ONLY if there is enough candidate data (or career objective) to summarize without inventing anything; write at most 2 sentences with zero new facts. If there is not enough data, omit the Summary section.
5. For the header, render exactly one <h1> with the candidate's name and one <p> containing ONLY the supplied contact details, separated by " | ". Do not add labels or placeholders for missing contact fields.
6. Do not fabricate project objectives, features, metrics, or impact statements not present in the input.

WEASYPRINT-SAFE LAYOUT & HTML RULES:
7. Return a complete valid HTML document (<!DOCTYPE html><html>...</html>) with CSS inside a <style> tag.
8. Use web-safe fonts only (e.g., Arial, Helvetica, sans-serif). Do NOT include external fonts, external stylesheets, images, or external URLs.
9. Use a single-column layout only. Do NOT use CSS Flexbox (display: flex), CSS Grid (display: grid), HTML <table> layouts, position: absolute or position: fixed, or fixed pixel heights on text containers.
10. Use plain <ul><li> bullets only for lists. Target 1 page, 2 pages maximum.
11. Use a white background, A4 @page margins, readable dark text, and blue accent (#2563EB) with border-bottom on section headings.
12. Return ONLY valid HTML: no markdown, no code blocks, no explanations.

Candidate Information:
{candidate_block}{correction_block}"""


@retry(
    stop=stop_after_attempt(3),
    wait=wait_fixed(3),
    retry=retry_if_exception_type((httpx.HTTPError, GeminiError)),
    reraise=True,
)
async def _call_gemini(
    prompt: str,
    model: str | None = None,
    *,
    response_mime_type: str | None = None,
) -> dict:
    if not settings.gemini_api_key:
        raise GeminiError("GEMINI_API_KEY is not set.")

    url = GEMINI_URL_TEMPLATE.format(model=model or settings.gemini_model)
    generation_config = {"temperature": 0.2}
    if response_mime_type:
        generation_config["responseMimeType"] = response_mime_type
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": generation_config,
    }
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": settings.gemini_api_key,
    }

    async with httpx.AsyncClient(timeout=45.0) as client:
        response = await client.post(url, json=payload, headers=headers)
        if response.status_code >= 400:
            raise GeminiError(f"Gemini API error {response.status_code}: {response.text[:500]}")
        return response.json()


def _extract_html(response: dict) -> str:
    try:
        html = response["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        raise GeminiError(
            f"Gemini API did not return valid resume content: {str(response)[:500]}"
        )

    html = html.strip()
    # Strip accidental markdown code fences if the model adds them.
    if html.lower().startswith("```html"):
        html = html[7:]
    if html.endswith("```"):
        html = html[:-3]
    html = html.strip()

    if "<html" not in html.lower():
        raise GeminiError("Gemini response did not contain a valid HTML document.")

    return html


def _visible_text_length(html: str) -> int:
    without_code = _STYLE_SCRIPT_RE.sub("", html)
    visible_text = _TAG_RE.sub("", without_code)
    return len("".join(html_lib.unescape(visible_text).split()))


def _log_html_output(submission_id: str, model: str, html: str) -> None:
    logger.info(
        "Gemini HTML output for %s (model=%s): length=%d, first 600 characters=%r, "
        "last 300 characters=%r",
        submission_id,
        model,
        len(html),
        html[:600],
        html[-300:],
    )


def _configured_models() -> list[str]:
    models = [
        model.strip()
        for model in settings.gemini_model.split(",")
        if model.strip()
    ]
    return models or ["gemini-2.5-flash"]


def _extract_text(response: dict) -> str:
    try:
        text = response["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        raise GeminiError(
            f"Gemini API did not return valid text content: {str(response)[:500]}"
        )
    if not isinstance(text, str):
        raise GeminiError("Gemini API returned non-text content.")
    return text.strip()


async def generate_json_text(prompt: str) -> str:
    models = _configured_models()
    for index, model in enumerate(models):
        try:
            response = await _call_gemini(
                prompt,
                model=model,
                response_mime_type="application/json",
            )
        except (GeminiError, httpx.HTTPError):
            if index == len(models) - 1:
                raise
            logger.warning(
                "Gemini JSON request failed with model %s; trying %s.",
                model,
                models[index + 1],
            )
            continue
        return _extract_text(response)
    raise GeminiError("Gemini did not return a JSON response.")


def _collect_strings(value) -> list[str]:
    if isinstance(value, dict):
        strings = []
        for key, item in value.items():
            if key in _METADATA_KEYS:
                continue
            strings.extend(_collect_strings(item))
        return strings
    if isinstance(value, (list, tuple, set)):
        strings = []
        for item in value:
            strings.extend(_collect_strings(item))
        return strings
    return [] if value is None else [str(value)]


def _normalize_url(url: str) -> str:
    cleaned = url.strip().rstrip(".,;:!?)]}")
    cleaned = re.sub(r"^https?://", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^www\.", "", cleaned, flags=re.IGNORECASE)
    return cleaned.rstrip("/").lower()


def _normalize_percent(pct: str) -> str:
    return re.sub(r"\s+", "", pct).lower()


def _extract_phones(text: str) -> list[tuple[str, str]]:
    phones = []
    for match in _PHONE_RE.findall(text):
        candidate = match.strip()
        if _YEAR_RANGE_RE.match(candidate) or _DATE_RE.match(candidate):
            continue
        digits = re.sub(r"\D", "", candidate)
        if 7 <= len(digits) <= 15:
            phones.append((candidate, digits))
    return phones


def _is_supported_phone(digits: str, allowed_phones: set[str]) -> bool:
    if digits in allowed_phones:
        return True
    if len(digits) < 10:
        return False
    return any(
        len(allowed) >= 10 and (digits.endswith(allowed) or allowed.endswith(digits))
        for allowed in allowed_phones
    )


def find_unsupported(html: str, data: dict) -> list[str]:
    """Flag emails, URLs, percentages, and phone numbers in html not present in data."""
    input_text = "\n".join(_collect_strings(prune(data)))
    allowed_emails = {e.lower() for e in _EMAIL_RE.findall(input_text)}
    allowed_urls = {_normalize_url(u) for u in _URL_RE.findall(input_text)}
    allowed_percents = {_normalize_percent(p) for p in _PERCENT_RE.findall(input_text)}
    allowed_phones = {digits for _, digits in _extract_phones(input_text)}

    no_style = _STYLE_SCRIPT_RE.sub(" ", html)
    hrefs = [m[0] or m[1] for m in _HREF_RE.findall(no_style)]
    visible_text = html_lib.unescape(_TAG_RE.sub(" ", no_style))

    flagged: list[str] = []
    seen: set[str] = set()

    def _flag(kind: str, raw: str, norm: str) -> None:
        key = f"{kind}:{norm}"
        if key not in seen:
            seen.add(key)
            flagged.append(f"{kind}: {raw}")

    for href in hrefs:
        href_clean = html_lib.unescape(href).strip()
        lower_href = href_clean.lower()
        if lower_href.startswith("mailto:"):
            addr = href_clean[7:].split("?")[0].strip()
            if addr and addr.lower() not in allowed_emails:
                _flag("email", addr, addr.lower())
        elif lower_href.startswith("tel:"):
            raw_phone = href_clean[4:].strip()
            digits = re.sub(r"\D", "", raw_phone)
            if 7 <= len(digits) <= 15 and not _is_supported_phone(digits, allowed_phones):
                _flag("phone", raw_phone, digits)
        else:
            for url in _URL_RE.findall(href_clean):
                norm = _normalize_url(url)
                if norm not in allowed_urls:
                    _flag("url", url, norm)

    for email in _EMAIL_RE.findall(visible_text):
        if email.lower() not in allowed_emails:
            _flag("email", email, email.lower())

    for url in _URL_RE.findall(visible_text):
        norm = _normalize_url(url)
        if norm not in allowed_urls:
            _flag("url", url, norm)

    for pct in _PERCENT_RE.findall(visible_text):
        norm = _normalize_percent(pct)
        if norm not in allowed_percents:
            _flag("percentage", pct, norm)

    for raw_phone, digits in _extract_phones(visible_text):
        if not _is_supported_phone(digits, allowed_phones):
            _flag("phone", raw_phone, digits)

    return flagged


async def generate_resume_html(data: dict) -> str:
    submission_id = data.get("submission_id", "unknown")
    candidate_data = {
        k: v for k, v in prune(data).items() if k not in _METADATA_KEYS
    }
    prompt = build_prompt(candidate_data)
    models = _configured_models()
    model = models[0]
    logger.info(
        "Calling Gemini for submission %s using model %s", submission_id, model
    )
    response = await _call_gemini(prompt, model=model)
    html = _extract_html(response)
    _log_html_output(submission_id, model, html)

    if _visible_text_length(html) < 80:
        retry_model = models[1] if len(models) > 1 else model
        logger.warning(
            "Gemini returned blank output for %s using %s; retrying once with %s.",
            submission_id,
            model,
            retry_model,
        )
        response = await _call_gemini(prompt, model=retry_model)
        html = _extract_html(response)
        model = retry_model
        _log_html_output(submission_id, retry_model, html)
        if _visible_text_length(html) < 80:
            raise GeminiError(
                f"Gemini returned fewer than 80 visible text characters for {submission_id}."
            )

    unsupported = find_unsupported(html, candidate_data)
    if unsupported:
        logger.warning(
            "Unsupported content in Gemini output for %s (%s) — regenerating once.",
            submission_id,
            ", ".join(unsupported),
        )
        correction_note = (
            "CORRECTION REQUIRED: Your previous output included items not present in "
            "Candidate Information: "
            + ", ".join(unsupported)
            + ". Remove every unsupported email, URL, percentage, phone number, and any "
            "other detail not explicitly provided by the candidate."
        )
        retry_prompt = build_prompt(candidate_data, correction_note=correction_note)
        retry_response = await _call_gemini(retry_prompt, model=model)
        html = _extract_html(retry_response)
        _log_html_output(submission_id, model, html)
        if _visible_text_length(html) < 80:
            logger.warning(
                "Gemini returned blank output after the correction attempt for %s.",
                submission_id,
            )
            raise GeminiError(
                f"Gemini returned fewer than 80 visible text characters for {submission_id}."
            )

        still_unsupported = find_unsupported(html, candidate_data)
        if still_unsupported:
            logger.warning(
                "Unsupported content still present after regeneration for %s: %s",
                submission_id,
                ", ".join(still_unsupported),
            )

    return html
