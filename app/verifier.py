import re

from app.gemini_client import find_unsupported
from app.polish import ABBREVIATIONS, PolishedContent

SAFE_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "applied",
        "built",
        "completed",
        "created",
        "designed",
        "developed",
        "for",
        "from",
        "implemented",
        "in",
        "integrated",
        "on",
        "the",
        "to",
        "using",
        "with",
        "worked",
    }
)

_NUMBER_PATTERN = re.compile(r"\d+(?:[.,]\d+)?")
_WORD_PATTERN = re.compile(r"[^\W_]+(?:[-'][^\W_]+)*", re.UNICODE)
_SECTION_FIELDS = (
    "career_objective",
    "education",
    "skills",
    "projects",
    "internships",
    "certifications",
    "achievements",
    "languages",
)
_BANNED_WORDS = (
    "scalable",
    "robust",
    "efficient",
    "efficiently",
    "optimized",
    "seamless",
    "seamlessly",
    "high-performance",
    "cutting-edge",
    "innovative",
    "state-of-the-art",
    "successfully",
    "improved",
    "increased",
    "reduced",
    "led",
    "managed",
    "spearheaded",
    "team",
    "collaborated",
    "leadership",
)


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [
            text
            for child in value.values()
            for text in _strings(child)
        ]
    if isinstance(value, (list, tuple, set)):
        return [
            text
            for child in value
            for text in _strings(child)
        ]
    return [] if value is None else [str(value)]


def _section_text(value) -> str:
    return "\n".join(_strings(value))


def _has_word(text: str, word: str) -> bool:
    pattern = rf"(?<!\w){re.escape(word)}(?!\w)"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _edit_distance_at_most(left: str, right: str, limit: int) -> bool:
    if abs(len(left) - len(right)) > limit:
        return False
    previous = list(range(len(right) + 1))
    for left_index, left_char in enumerate(left, start=1):
        current = [left_index]
        for right_index, right_char in enumerate(right, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[right_index] + 1,
                    previous[right_index - 1] + (left_char != right_char),
                )
            )
        if min(current) > limit:
            return False
        previous = current
    return previous[-1] <= limit


def _is_typo_fix(token: str, input_words: list[str]) -> bool:
    candidate = token.casefold()
    if not candidate.isalpha():
        return False
    for input_word in input_words:
        source = input_word.casefold()
        if not source.isalpha():
            continue
        shared_length = min(len(candidate), len(source))
        if shared_length >= 8:
            limit = 2
        elif shared_length >= 5:
            limit = 1
        else:
            continue
        if _edit_distance_at_most(candidate, source, limit):
            return True
    return False


def _is_abbreviation_expansion(token: str, input_text: str) -> bool:
    candidate = token.casefold()
    for abbreviation, expansion in ABBREVIATIONS.items():
        if _has_word(input_text, abbreviation):
            if candidate in {word.casefold() for word in _WORD_PATTERN.findall(expansion)}:
                return True
    return False


def _needs_source_check(token: str) -> bool:
    letters = [character for character in token if character.isalpha()]
    has_digits = any(character.isdigit() for character in token)
    if has_digits:
        return bool(letters)
    if not letters:
        return False
    return (
        token[0].isupper()
        or (any(character.isupper() for character in letters)
            and any(character.islower() for character in letters))
        or (len(letters) > 1 and all(character.isupper() for character in letters))
    )


def verify_content(polished: PolishedContent, form: dict) -> dict[str, list[str]]:
    output = polished.model_dump(mode="python", exclude_none=True)
    problems: dict[str, list[str]] = {}

    for section in _SECTION_FIELDS:
        output_text = _section_text(output.get(section, ""))
        if not output_text:
            continue
        input_text = _section_text(form.get(section, ""))
        section_problems = []
        if not input_text.strip():
            first_token = _WORD_PATTERN.search(output_text)
            offending = first_token.group() if first_token else output_text.strip()
            problems[section] = [f"content without input: {offending}"]
            continue

        input_numbers = set(_NUMBER_PATTERN.findall(input_text))
        for number in _NUMBER_PATTERN.findall(output_text):
            if number not in input_numbers:
                section_problems.append(f"number: {number}")

        for unsupported in find_unsupported(
            output_text,
            {section: form.get(section, "")},
        ):
            section_problems.append(unsupported)

        for banned_word in _BANNED_WORDS:
            if not _has_word(input_text, banned_word):
                for match in re.finditer(
                    rf"(?<!\w){re.escape(banned_word)}(?!\w)",
                    output_text,
                    re.IGNORECASE,
                ):
                    section_problems.append(f"banned word: {match.group()}")

        input_words = _WORD_PATTERN.findall(input_text)
        for token in _WORD_PATTERN.findall(output_text):
            if not _needs_source_check(token):
                continue
            if (
                _has_word(input_text, token)
                or token.casefold() in SAFE_WORDS
                or _is_typo_fix(token, input_words)
                or _is_abbreviation_expansion(token, input_text)
            ):
                continue
            section_problems.append(f"token: {token}")

        if section_problems:
            problems[section] = list(dict.fromkeys(section_problems))

    return problems
