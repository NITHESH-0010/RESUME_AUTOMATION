import re

from app.gemini_client import find_unsupported
from app.polish import ABBREVIATIONS as POLISH_ABBREVIATIONS, PolishedContent

ABBREVIATIONS = {
    **POLISH_ABBREVIATIONS,
    "ds": "Data Science, Data Structures",
    "aids": "Artificial Intelligence and Data Science",
    "aiml": "Artificial Intelligence and Machine Learning",
    "ece": "Electronics and Communication Engineering",
    "eee": "Electrical and Electronics Engineering",
    "bca": "Bachelor of Computer Applications",
    "mca": "Master of Computer Applications",
    "mba": "Master of Business Administration",
    "bsc": "Bachelor of Science",
    "msc": "Master of Science",
}

WORD_FAMILY_SUFFIXES = frozenset(
    {
        "ship",
        "ment",
        "ing",
        "ed",
        "er",
        "ers",
        "s",
        "es",
        "ion",
        "ation",
        "al",
        "ly",
        "ive",
        "or",
    }
)
MIN_WORD_FAMILY_ROOT_LEN = 4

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
        "seeking",
        "aiming",
        "looking",
        "interested",
        "pursuing",
        "studying",
        "learning",
        "the",
        "to",
        "using",
        "with",
        "worked",
    }
)

_NUMBER_PATTERN = re.compile(r"\d+(?:[.,]\d+)?")
_TOKEN_PATTERN = re.compile(
    r"[^\W\d_]+(?:\.[^\W\d_]+)*|\d+",
    re.UNICODE,
)
_YEAR_RANGE_PATTERN = re.compile(r"\d{4}\s*[-–—]\s*\d{4}")
_DECIMAL_PATTERN = re.compile(r"\d+[.,]\d+")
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


def _tokens(text: str) -> list[str]:
    return _TOKEN_PATTERN.findall(text)


def _token_key(token: str) -> str:
    return token.replace(".", "").casefold()


def _has_word(text: str, word: str) -> bool:
    pattern = rf"(?<!\w){re.escape(word)}(?!\w)"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _damerau_levenshtein(left: str, right: str) -> int:
    left_length = len(left)
    right_length = len(right)
    maximum_distance = left_length + right_length
    distances = [
        [0] * (right_length + 2)
        for _ in range(left_length + 2)
    ]
    distances[0][0] = maximum_distance

    for left_index in range(left_length + 1):
        distances[left_index + 1][0] = maximum_distance
        distances[left_index + 1][1] = left_index
    for right_index in range(right_length + 1):
        distances[0][right_index + 1] = maximum_distance
        distances[1][right_index + 1] = right_index

    last_seen = {}
    for left_index in range(1, left_length + 1):
        last_match_column = 0
        for right_index in range(1, right_length + 1):
            previous_row = last_seen.get(right[right_index - 1], 0)
            previous_column = last_match_column
            substitution_cost = 1
            if left[left_index - 1] == right[right_index - 1]:
                substitution_cost = 0
                last_match_column = right_index

            distances[left_index + 1][right_index + 1] = min(
                distances[left_index][right_index] + substitution_cost,
                distances[left_index + 1][right_index] + 1,
                distances[left_index][right_index + 1] + 1,
                distances[previous_row][previous_column]
                + (left_index - previous_row - 1)
                + 1
                + (right_index - previous_column - 1),
            )
        last_seen[left[left_index - 1]] = left_index

    return distances[left_length + 1][right_length + 1]


def _is_typo_fix(token: str, input_words: list[str]) -> bool:
    candidate = _token_key(token)
    if not candidate.isalpha():
        return False
    for input_word in input_words:
        source = _token_key(input_word)
        if not source.isalpha():
            continue
        shared_length = min(len(candidate), len(source))
        if shared_length >= 8:
            limit = 2
        elif shared_length >= 5:
            limit = 1
        else:
            continue
        if _damerau_levenshtein(candidate, source) <= limit:
            return True
    return False


def _is_word_family_match(token: str, input_words: list[str]) -> bool:
    candidate = _token_key(token)
    if not candidate.isalpha():
        return False
    for input_word in input_words:
        source = _token_key(input_word)
        if not source.isalpha() or candidate == source:
            continue
        shorter, longer = (
            (candidate, source)
            if len(candidate) <= len(source)
            else (source, candidate)
        )
        if len(shorter) < MIN_WORD_FAMILY_ROOT_LEN:
            continue
        if longer.startswith(shorter) and longer[len(shorter):] in WORD_FAMILY_SUFFIXES:
            return True
    return False


def _is_abbreviation_expansion(token: str, input_tokens: set[str]) -> bool:
    candidate = _token_key(token)
    for abbreviation, expansion in ABBREVIATIONS.items():
        if _token_key(abbreviation) not in input_tokens:
            continue
        expansion_tokens = {_token_key(word) for word in _tokens(expansion)}
        if candidate in expansion_tokens:
            return True
    return False


def _first_word_is_exempt(token: str) -> bool:
    word = _token_key(token)
    return word in SAFE_WORDS or word.endswith(("ing", "ed"))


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


def _skip_phone_candidate(candidate: str, input_numbers: set[str]) -> bool:
    candidate = candidate.strip()
    if _YEAR_RANGE_PATTERN.fullmatch(candidate) or _DECIMAL_PATTERN.fullmatch(
        candidate
    ):
        return True
    numbers = _NUMBER_PATTERN.findall(candidate)
    return bool(numbers) and all(number in input_numbers for number in numbers)


def verify_content(polished: PolishedContent, form: dict) -> dict[str, list[str]]:
    output = polished.model_dump(mode="python", exclude_none=True)
    problems: dict[str, list[str]] = {}

    for section in _SECTION_FIELDS:
        output_strings = _strings(output.get(section, ""))
        output_text = "\n".join(output_strings)
        if not output_text:
            continue
        input_text = _section_text(form.get(section, ""))
        section_problems = []
        if not input_text.strip():
            tokens = _tokens(output_text)
            offending = tokens[0] if tokens else output_text.strip()
            problems[section] = [f"content without input: {offending}"]
            continue

        input_numbers = set(_NUMBER_PATTERN.findall(input_text))
        for number in _NUMBER_PATTERN.findall(output_text):
            if number not in input_numbers:
                section_problems.append(f"number: {number}")

        input_value = form.get(section, "")
        for output_string in output_strings:
            for line in output_string.splitlines() or [output_string]:
                for unsupported in find_unsupported(
                    line,
                    {section: input_value},
                ):
                    if unsupported.startswith("phone:"):
                        candidate = unsupported.partition(":")[2].strip()
                        if _skip_phone_candidate(candidate, input_numbers):
                            continue
                    section_problems.append(unsupported)

        for banned_word in _BANNED_WORDS:
            if not _has_word(input_text, banned_word):
                for match in re.finditer(
                    rf"(?<!\w){re.escape(banned_word)}(?!\w)",
                    output_text,
                    re.IGNORECASE,
                ):
                    section_problems.append(f"banned word: {match.group()}")

        input_words = _tokens(input_text)
        input_tokens = {_token_key(token) for token in input_words}
        for output_string in output_strings:
            output_tokens = _tokens(output_string)
            first_word_index = next(
                (
                    index
                    for index, token in enumerate(output_tokens)
                    if any(character.isalpha() for character in token)
                ),
                None,
            )
            for index, token in enumerate(output_tokens):
                if (
                    index == first_word_index
                    and _first_word_is_exempt(token)
                ):
                    continue
                if not _needs_source_check(token):
                    continue
                if (
                    _token_key(token) in input_tokens
                    or _token_key(token) in SAFE_WORDS
                    or _is_typo_fix(token, input_words)
                    or _is_word_family_match(token, input_words)
                    or _is_abbreviation_expansion(token, input_tokens)
                ):
                    continue
                section_problems.append(f"token: {token}")

        if section_problems:
            problems[section] = list(dict.fromkeys(section_problems))

    return problems
