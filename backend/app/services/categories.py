import re

CANONICAL_CATEGORIES: tuple[str, ...] = (
    "Technology",
    "Conference",
    "Workshop",
    "Music & Arts",
    "Business",
    "Community",
)

_TITLE_RULES: tuple[tuple[str, str], ...] = (
    ("Music & Arts", r"\b(concert|festival|synthwave|electronic|music|jazz|band|dj)\b"),
    ("Workshop", r"\b(workshop|bootcamp|hands-on|lab|training)\b"),
    ("Business", r"\b(founders|roundtable|business|startup|finance|leadership)\b"),
    ("Community", r"\b(meetup|lightning talks|community|open source)\b"),
    ("Conference", r"\b(expo|conference|symposium|forum|fintech)\b"),
    (
        "Technology",
        r"\b(tech|ai|cloud|software|code|dev|cyber|data|api|hackathon|engineering|kubernetes|postgresql|typescript|summit)\b",
    ),
)

_FULL_RULES: tuple[tuple[str, str], ...] = (
    ("Music & Arts", r"\b(concert|festival|music|jazz|band|dj)\b"),
    ("Workshop", r"\b(workshop|bootcamp|hands-on|lab|training)\b"),
    ("Business", r"\b(founders|roundtable|business|startup|finance|leadership)\b"),
    ("Community", r"\b(meetup|community|open source|lightning talks)\b"),
    ("Conference", r"\b(conference|expo|symposium|keynote|forum|summit)\b"),
    (
        "Technology",
        r"\b(tech|technology|ai|cloud|software|developer|cyber|data|hackathon|engineering)\b",
    ),
)


def infer_event_category(
    title: str,
    description: str = "",
    venue: str = "",
) -> str:
    """Infer a canonical SeatSure event category using word-boundary title-first rules."""
    title_lower = title.lower()
    for category, pattern in _TITLE_RULES:
        if re.search(pattern, title_lower):
            return category

    full_lower = f"{title} {description} {venue}".lower()
    for category, pattern in _FULL_RULES:
        if re.search(pattern, full_lower):
            return category

    return "Community"


def normalize_category(
    category: str | None,
    *,
    title: str,
    description: str = "",
    venue: str = "",
) -> str:
    """Return a trimmed explicit category or infer one cleanly from event text."""
    if category is not None and category.strip():
        return category.strip()
    return infer_event_category(title, description, venue)
