"""Reads dates and amounts out of text with plain code, and checks AI text against its source.

The AI only copies wording from an enquiry. Turning that wording into a date or number happens here.
"""

import re
from collections.abc import Iterable
from datetime import date

from app.rules_config import rules

RECENT_DAYS = 60

_MONTHS = {
    m: i
    for i, names in enumerate(
        (
            ("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"), ("may",), ("june", "jun"),  # noqa: E501
            ("july", "jul"), ("august", "aug"), ("september", "sept", "sep"), ("october", "oct"),
            ("november", "nov"), ("december", "dec"),
        ),
        start=1,
    )
    for m in names
}  # fmt: skip
_M = "|".join(sorted(_MONTHS, key=len, reverse=True))
_YEAR = r"(?:,?\s+(?P<y>\d{4}))?"
_DAY = r"\d{1,2}(?:st|nd|rd|th)?"
_DATE_PATTERNS = [
    re.compile(r"\b(?P<y>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})\b"),
    re.compile(r"\b(?P<m>\d{1,2})/(?P<d>\d{1,2})(?:/(?P<y>\d{4}|\d{2}))?\b", re.I),
    re.compile(rf"\b(?P<m>{_M})\.?\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\b{_YEAR}", re.I),
    re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m>{_M})\b\.?{_YEAR}", re.I),
]
_APPROXIMATE = re.compile(
    r"\b(about|around|approximately|roughly|early|mid|late|sometime|maybe|possibly|or so|week (?:of|ending)"
    r"|after|between|earlier than|sooner than|not before|(?<!no )(?<!not )later than|(?<!this )past"
    r"|(?:days?|weeks?|months?) (?:before|from|following|prior))\b|~",
    re.I,
)
# "January 20-22", "January 20 or 21" and "20 to 22 January" name more than one day.
_TO = r"\s*(?:-|\u2013|\u2014|/|&|to|or|and|through|thru|until)\s*"
_DAY_RANGE = re.compile(
    rf"\b(?:{_M})\.?\s+{_DAY}{_TO}{_DAY}\b|\b{_DAY}{_TO}{_DAY}\s+(?:of\s+)?(?:{_M})\b"
    r"|\b\d{1,2}/\d{1,2}\s*(?:-|\u2013|to|or)\s*\d{1,2}\b(?!/)",
    re.I,
)
# Number pairs without a year are often not dates: "1/2 acre", "5/1 ARM", "a 3/2 house", "1/3 interest".
_MEASURE = re.compile(
    r"\.\d|\s*%|[\s-]*(?:an?\s+)?(?:acres?|undivided|interest|shares?|stake|ownership|miles?|baths?|inch(?:es)?"
    r"|percent|arm|adjustable|of(?! (?:this|next) year))\b",
    re.I,
)
_LOOSE_MEASURE = re.compile(
    r"[\s-]*(?:owners?|owned|down|section|house|home|bungalow|townhouse|townhome|condo|duplex|single|family"
    r"|rental|split|majority|partner|loan|beds?|bedroom|tenan\w+)\b",
    re.I,
)
_STRONG_CUE = re.compile(r"\b(?:on|by|until|till|before|clos\w*|settl\w*|record\w*)\W*$", re.I)
_DATE_CUE = re.compile(
    r"\b(?:on|by|until|till|before|after|from|through|or|and|is|was|for|due|dated?|clos\w*|settl\w*|record\w*)\W*$",
    re.I,
)
_AMOUNT = re.compile(
    r"(?P<cur>\$|\busd\s*)?\s*(?P<n>\d[\d,]*(?:\.\d+)?)\s*(?P<unit>mm|mil(?!e|it)[a-z]*|m|thousand|k|bn|billion|dollars?|usd)?\b",
    re.I,
)


def _build(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _resolve(m: re.Match, reference: date, past: bool) -> date | None:
    raw_month = m["m"].lower()
    month, day = _MONTHS.get(raw_month) or int(raw_month), int(m["d"])
    if m["y"]:
        year = int(m["y"])
        return _build(year + 2000 if year < 100 else year, month, day)
    # No year given: the next such date, or the latest one if the event already happened. A date that passed
    # in the last two months is far more likely to be that one than the same day next year.
    if not past:
        for year in (reference.year, reference.year - 1):
            recent = _build(year, month, day)
            if recent and 0 < (reference - recent).days <= RECENT_DAYS:
                return recent
    for year in (reference.year, reference.year - 1) if past else (reference.year, reference.year + 1):
        found = _build(year, month, day)
        if found and (found <= reference if past else found >= reference):
            return found
    return None


def _is_date(m: re.Match, text: str, closing: bool = False) -> bool:
    """False for fractions, loan types and the verb "may", which look like dates without a year.

    `closing` means the text is already known to be about a closing, so "1/4" alone is a date.
    """
    if m["y"]:
        return True
    before, after = text[: m.start()], text[m.end() :]
    if m["m"] == "may" and m.start("d") < m.start("m"):
        # "Units 11 and 12 may be sold" is not May 12. "Closing 12 may." is.
        return " of " in m[0] or not re.match(r"\s+\w", after)
    if "/" not in m[0]:
        return True
    if _MEASURE.match(after):
        return False
    month, day = int(m["m"]), int(m["d"])
    if day <= 8 and _LOOSE_MEASURE.match(after) and not _STRONG_CUE.search(before):
        return False
    return closing or not (day in (2, 3, 4, 8) and month < day and not _DATE_CUE.search(before))


def _date_matches(text: str, closing: bool = False) -> list[re.Match]:
    return [m for p in _DATE_PATTERNS for m in p.finditer(text) if _is_date(m, text, closing)]


def find_dates(text: str, reference: date, past: bool = False) -> list[date]:
    return [d for m in _date_matches(text) if (d := _resolve(m, reference, past))]


def exact_date(text: str, reference: date, past: bool = False) -> date | None:
    """The date in a closing phrase, or None if the phrase is approximate or names no single day."""
    if _APPROXIMATE.search(text) or _DAY_RANGE.search(text):
        return None
    found = {_resolve(m, reference, past) for m in _date_matches(text, closing=True)} - {None}
    return found.pop() if len(found) == 1 else None


def find_amounts(text: str) -> list[int]:
    """Money amounts: anything with a currency sign or a size word such as 'million'."""
    amounts = []
    for m in _AMOUNT.finditer(text):
        unit = (m["unit"] or "").lower()
        if not m["cur"] and not unit:
            continue
        factor = 1
        if unit in ("k", "thousand"):
            factor = 1_000
        elif unit in ("bn", "billion"):
            factor = 1_000_000_000
        elif unit and unit not in ("dollar", "dollars", "usd"):
            factor = 1_000_000
        amounts.append(round(float(m["n"].replace(",", "")) * factor))
    return amounts


def amount(text: str) -> int | None:
    found = find_amounts(text) or [
        int(n.replace(",", "")) for n in re.findall(r"\b\d{1,3}(?:,\d{3})+\b|\b\d{5,}\b", text)
    ]
    return found[0] if len(set(found)) == 1 else None


def _normal(text: str) -> str:
    text = text.translate(str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"'}))
    return re.sub(r"\s+", " ", text).strip(" .,;:\"'").lower()


def quoted_in(quote: str, source: str) -> bool:
    needle = _normal(quote)
    return bool(needle) and needle in _normal(source)


def unsupported(
    text: str,
    reference: date,
    dates: Iterable[date],
    amounts: Iterable[int],
    day_counts: Iterable[int] | None = None,
) -> list[str]:
    """Dates, amounts and day counts in AI text that are not in the facts it was given."""
    known_dates, known_amounts = set(dates), set(amounts)
    month_days = {(d.month, d.day) for d in known_dates}
    problems = []
    for m in _date_matches(text):
        found = _resolve(m, reference, past=False)
        known = found in known_dates or (found and not m["y"] and (found.month, found.day) in month_days)
        if not known:
            problems.append(f"date: {m[0].strip()}")
    problems += [f"amount: {n}" for n in find_amounts(text) if n not in known_amounts]
    if day_counts is not None:
        allowed = set(day_counts)
        problems += [f"day count: {n}" for n in find_day_counts(text) if n not in allowed]
    return problems


def find_day_counts(text: str) -> list[int]:
    return [int(n) for n in re.findall(r"\b(\d+)[ -](?:calendar[ -])?days?\b", text, re.I)]


# "Confirm whether the property qualifies" asks a question; it promises nothing.
_ASKS = re.compile(r"\b(?:whether|what|which)\s+(?:(?!and\b|but\b|because\b)[\w'\u2019-]+\s+){0,8}$", re.I)


def blocked_phrases(text: str) -> list[str]:
    """Promises and decisions the AI must not make. Questions are allowed."""
    found = []
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", text):
        if sentence.rstrip().endswith("?"):
            continue
        for pattern in rules()["blocked_phrases"]:
            found += [
                m[0] for m in re.finditer(pattern, sentence, re.I) if not _ASKS.search(sentence[: m.start()])
            ]
    return found
