import re
from typing import Any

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

# Articles, prepositions, conjunctions, pronouns, and common auxiliaries.
STOPWORDS = frozenset(
    {
        # Articles
        "a", "an", "the",
        # Prepositions
        "about", "above", "across", "after", "against", "along", "among",
        "around", "at", "before", "behind", "below", "beneath", "beside",
        "between", "beyond", "by", "during", "except", "for", "from", "in",
        "inside", "into", "like", "near", "of", "off", "on", "onto", "out",
        "outside", "over", "past", "since", "through", "throughout", "to",
        "toward", "towards", "under", "until", "up", "upon", "with", "within",
        "without",
        # Conjunctions
        "and", "as", "because", "but", "either", "if", "neither", "nor", "or",
        "so", "than", "that", "though", "unless", "when", "where", "whether",
        "while", "yet",
        # Pronouns
        "all", "another", "any", "both", "each", "few", "he", "her", "hers",
        "herself", "him", "himself", "his", "i", "it", "its", "itself", "many",
        "me", "mine", "more", "most", "my", "myself", "none", "nothing", "one",
        "other", "others", "our", "ours", "ourselves", "several", "she",
        "some", "someone", "something", "such", "their", "theirs", "them",
        "themselves", "these", "they", "this", "those", "us", "we", "what",
        "whatever", "which", "who", "whom", "whose", "you", "your", "yours",
        "yourself",
        # Common auxiliaries
        "am", "are", "be", "been", "being", "can", "could", "did", "do",
        "does", "doing", "done", "had", "has", "have", "having", "is", "may",
        "might", "must", "shall", "should", "was", "were", "will", "would",
    }
)

FITTING_VERBS = frozenset(
    {
        "developed",
        "built",
        "created",
        "designed",
        "implemented",
        "worked",
        "used",
        "using",
        "made",
        "managed",
        "assisted",
    }
)

SAFE_WORDS = frozenset(
    {
        *STOPWORDS,
        *FITTING_VERBS,
        "applied",
        "completed",
        "integrated",
        "seeking",
        "aiming",
        "looking",
        "interested",
        "pursuing",
        "studying",
        "learning",
    }
)

_CAREER_OBJECTIVE_EXTRA_WORDS = frozenset(
    {"seeking", "aiming", "looking", "interested", "pursuing", "studying", "learning"}
)

_NUMBER_PATTERN = re.compile(r"\d+(?:[.,]\d+)?")
_TOKEN_PATTERN = re.compile(
    r"[^\W\d_]+(?:\.[^\W\d_]+)*|\d+",
    re.UNICODE,
)
_YEAR_RANGE_PATTERN = re.compile(r"\d{4}\s*[-–—]\s*\d{4}")
_DECIMAL_PATTERN = re.compile(r"\d+[.,]\d+")
_URL_STRIP_PATTERN = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_EMAIL_STRIP_PATTERN = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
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
_BANNED_WORD_SET = frozenset(_BANNED_WORDS)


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


def _is_token_supported(
    token: str,
    input_words: list[str],
    input_tokens: set[str],
) -> bool:
    return (
        _token_key(token) in input_tokens
        or _is_typo_fix(token, input_words)
        or _is_word_family_match(token, input_words)
        or _is_abbreviation_expansion(token, input_tokens)
    )


def _match_typed_line(header_texts: list[str], typed_lines: list[str], index: int) -> str:
    if not typed_lines:
        return ""
    if len(typed_lines) == 1:
        return typed_lines[0]
    header_tokens = {
        _token_key(tok)
        for text in header_texts
        if text
        for tok in _tokens(text)
    }
    best_line = typed_lines[index] if index < len(typed_lines) else "\n".join(typed_lines)
    best_score = -1
    for line_idx, line in enumerate(typed_lines):
        line_words = _tokens(line)
        line_tokens = {_token_key(tok) for tok in line_words}
        score = sum(
            1
            for tok in header_tokens
            if tok in line_tokens or _is_word_family_match(tok, line_words)
        )
        if score > best_score or (score == best_score and line_idx == index):
            best_score = score
            best_line = line
    return best_line if best_score > 0 else "\n".join(typed_lines)


def _is_filler_description(
    description: str | None,
    name_texts: list[str],
    header_texts: list[str],
    typed_text: str,
) -> bool:
    if not description or not description.strip():
        return True

    name_words = [tok for text in name_texts if text for tok in _tokens(text)]
    name_tokens = {_token_key(tok) for tok in name_words}

    # Condition 1: typed input contains no words beyond its name/title (and tools).
    header_words = [tok for text in header_texts if text for tok in _tokens(text)]
    header_tokens = {_token_key(tok) for tok in header_words}
    typed_tokens = [
        tok
        for tok in _tokens(typed_text)
        if _token_key(tok) not in STOPWORDS
    ]
    if typed_tokens and all(
        _is_token_supported(tok, header_words, header_tokens)
        for tok in typed_tokens
    ):
        return True

    # Condition 2: every non-filler content word of description comes from the item's own name.
    desc_content = [
        tok
        for tok in _tokens(description)
        if tok.isalpha()
        and _token_key(tok) not in STOPWORDS
        and _token_key(tok) not in FITTING_VERBS
    ]
    if desc_content and all(
        _is_token_supported(tok, name_words, name_tokens)
        for tok in desc_content
    ):
        return True

    return False


def strip_filler_descriptions(
    polished: PolishedContent, form: dict
) -> PolishedContent:
    """Drop project/internship descriptions that add no facts beyond name/title/tools."""
    cleaned = polished.model_copy(deep=True)
    project_lines = [
        line.strip()
        for line in _section_text(form.get("projects", "")).splitlines()
        if line.strip()
    ]
    for idx, project in enumerate(cleaned.projects):
        typed_line = _match_typed_line(
            [project.name, *project.tools], project_lines, idx
        )
        if _is_filler_description(
            project.description,
            [project.name],
            [project.name, *project.tools],
            typed_line,
        ):
            project.description = None

    internship_lines = [
        line.strip()
        for line in _section_text(form.get("internships", "")).splitlines()
        if line.strip()
    ]
    for idx, internship in enumerate(cleaned.internships):
        title_parts = [
            part
            for part in (internship.role, internship.company, internship.duration)
            if part
        ]
        typed_line = _match_typed_line(title_parts, internship_lines, idx)
        if _is_filler_description(
            internship.description,
            title_parts,
            title_parts,
            typed_line,
        ):
            internship.description = None

    return cleaned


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


def _strip_urls_and_emails(text: str) -> str:
    text = _URL_STRIP_PATTERN.sub(" ", text)
    return _EMAIL_STRIP_PATTERN.sub(" ", text)


def _check_content_words(
    texts: list[str],
    input_words: list[str],
    input_tokens: set[str],
    *,
    extra_allowed: frozenset[str] = frozenset(),
) -> list[str]:
    problems = []
    for text in texts:
        cleaned_text = _strip_urls_and_emails(text)
        for token in _tokens(cleaned_text):
            if _needs_source_check(token):
                continue
            key = _token_key(token)
            if not key.isalpha() or len(key) < 4:
                continue
            if (
                key in STOPWORDS
                or key in FITTING_VERBS
                or key in _BANNED_WORD_SET
                or key in extra_allowed
            ):
                continue
            if _is_token_supported(token, input_words, input_tokens):
                continue
            problems.append(f"word: {token}")
    return problems


def _verify_strings_against_input(
    section: str,
    output_strings: list[str],
    input_text: str,
    *,
    content_word_texts: list[str] | None = None,
) -> list[str]:
    output_text = "\n".join(output_strings)
    if not output_text:
        return []
    if not input_text.strip():
        tokens = _tokens(output_text)
        offending = tokens[0] if tokens else output_text.strip()
        return [f"content without input: {offending}"]

    section_problems: list[str] = []
    input_numbers = set(_NUMBER_PATTERN.findall(input_text))
    for number in _NUMBER_PATTERN.findall(output_text):
        if number not in input_numbers:
            section_problems.append(f"number: {number}")

    for output_string in output_strings:
        for line in output_string.splitlines() or [output_string]:
            for unsupported in find_unsupported(
                line,
                {section: input_text},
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
            if index == first_word_index and _first_word_is_exempt(token):
                continue
            if not _needs_source_check(token):
                continue
            if _token_key(token) in SAFE_WORDS or _is_token_supported(
                token, input_words, input_tokens
            ):
                continue
            section_problems.append(f"token: {token}")

    if content_word_texts:
        extra = (
            _CAREER_OBJECTIVE_EXTRA_WORDS
            if section == "career_objective"
            else frozenset()
        )
        section_problems.extend(
            _check_content_words(
                content_word_texts,
                input_words,
                input_tokens,
                extra_allowed=extra,
            )
        )

    return list(dict.fromkeys(section_problems))


def _content_word_texts_for_section(section: str, value: Any) -> list[str]:
    if section == "projects":
        return [
            item["description"]
            for item in value
            if isinstance(item, dict) and item.get("description")
        ]
    if section == "internships":
        return [
            item["description"]
            for item in value
            if isinstance(item, dict) and item.get("description")
        ]
    if section == "certifications":
        return [
            item["details"]
            for item in value
            if isinstance(item, dict) and item.get("details")
        ]
    if section == "achievements":
        return [text for text in value if isinstance(text, str) and text]
    if section == "career_objective":
        return [value] if isinstance(value, str) and value else []
    return []


def verify_item(section: str, item: Any, input_text: str) -> list[str]:
    """Verify a single polished item (dict or str) against its typed input."""
    dumped = item.model_dump(mode="python", exclude_none=True) if hasattr(item, "model_dump") else item
    output_strings = _strings(dumped)
    if section in ("projects", "internships") and isinstance(dumped, dict):
        content_texts = [dumped["description"]] if dumped.get("description") else []
    elif section == "certifications" and isinstance(dumped, dict):
        content_texts = [dumped["details"]] if dumped.get("details") else []
    elif section == "achievements" and isinstance(dumped, str):
        content_texts = [dumped]
    else:
        content_texts = []
    return _verify_strings_against_input(
        section,
        output_strings,
        input_text,
        content_word_texts=content_texts,
    )


def verify_content(polished: PolishedContent, form: dict) -> dict[str, list[str]]:
    output = polished.model_dump(mode="python", exclude_none=True)
    problems: dict[str, list[str]] = {}

    for section in _SECTION_FIELDS:
        section_value = output.get(section, "")
        output_strings = _strings(section_value)
        if not "\n".join(output_strings):
            continue
        input_text = _section_text(form.get(section, ""))
        section_problems = _verify_strings_against_input(
            section,
            output_strings,
            input_text,
            content_word_texts=_content_word_texts_for_section(
                section, section_value
            ),
        )
        if section_problems:
            problems[section] = section_problems

    return problems
