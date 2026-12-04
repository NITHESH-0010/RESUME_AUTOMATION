import re


TECH_TERMS = {
    "python": "Python",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "java": "Java",
    "sql": "SQL",
    "mysql": "MySQL",
    "mongodb": "MongoDB",
    "html": "HTML",
    "css": "CSS",
    "flask": "Flask",
    "fastapi": "FastAPI",
    "django": "Django",
    "react": "React",
    "git": "Git",
    "github": "GitHub",
    "vs code": "VS Code",
    "n8n": "n8n",
    "nptel": "NPTEL",
    "b.tech": "B.Tech",
    "m.tech": "M.Tech",
    "btech": "B.Tech",
    "mtech": "M.Tech",
    "cgpa": "CGPA",
    "api": "API",
    "ai": "AI",
    "ml": "ML",
    "dsa": "DSA",
    "nlp": "NLP",
    "oop": "OOP",
    "dbms": "DBMS",
    "cse": "CSE",
    "gemini api": "Gemini API",
    "google sheets": "Google Sheets",
    "telegram": "Telegram",
    "gmail": "Gmail",
    "tensorflow": "TensorFlow",
    "pytorch": "PyTorch",
    "opencv": "OpenCV",
    "numpy": "NumPy",
    "pandas": "pandas",
    "scikit-learn": "scikit-learn",
}

_TECH_TERM_PATTERN = re.compile(
    r"(?<!\w)(?:"
    + "|".join(
        re.escape(term)
        for term in sorted(TECH_TERMS, key=len, reverse=True)
    )
    + r")(?!\w)",
    re.IGNORECASE,
)

_PROTECTED_PATTERN = re.compile(
    r"(?P<url>(?:https?://|www\.)[^\s<>]+)"
    r"|(?P<email>[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?"
    r"(?:\.[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?)+)"
    r"|(?P<domain>(?<![\w@])"
    r"(?:[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?\.)+[A-Z]{2,}"
    r"(?:[/?#][^\s<>]*)?)"
    r"|(?P<phone>(?<!\w)\+?\d[\d(). -]{4,}\d(?!\w))",
    re.IGNORECASE,
)

_BULLET_CHARACTERS = re.compile(r"[•●▪◦‣⁃∙]")
_WHITESPACE = re.compile(r"\s+")
_PLACEHOLDERS = frozenset({"n/a", "na", "none", "null", "-", "nil"})


def normalize_name(s: str) -> str:
    words = s.split()
    normalized = []
    for word in words:
        if len(word) == 1:
            normalized.append(word.upper())
        elif word.islower() or word.isupper():
            normalized.append(word.title())
        else:
            normalized.append(word)
    return " ".join(normalized)


def fix_tech_terms(s: str) -> str:
    return _TECH_TERM_PATTERN.sub(lambda match: TECH_TERMS[match.group().lower()], s)


def normalize_text(s: str) -> str:
    protected_values = []

    def protect(match: re.Match) -> str:
        value = match.group()
        if match.lastgroup == "phone" and sum(char.isdigit() for char in value) < 6:
            return value
        token = f"\ue000{len(protected_values)}\ue001"
        protected_values.append((token, value))
        return token

    text = _PROTECTED_PATTERN.sub(protect, s)
    text = _BULLET_CHARACTERS.sub("", text)
    text = _WHITESPACE.sub(" ", text).strip()

    first_letter = re.search(r"[A-Za-z]", text)
    if first_letter:
        index = first_letter.start()
        text = text[:index] + text[index].upper() + text[index + 1 :]

    text = fix_tech_terms(text)
    for token, value in protected_values:
        text = text.replace(token, value)
    return text


def split_list(s: str) -> list[str]:
    items = re.split(r",|;|\r?\n| \| ", s)
    return [
        item
        for raw_item in items
        if (item := raw_item.strip()) and item.casefold() not in _PLACEHOLDERS
    ]
