"""Checks Claude's work before anything is decided.

The rule: a number only counts if we can find it, word for word, in the release,
on a single line that is about that metric.
"""

import csv
import re

from agent.config import PROJECT_DIR
from agent.numbers import parse_printed_number
from agent.schemas import METRICS, Extraction, ExtractedFigure

# Phrases that have no business being in an earnings release. If one shows up,
# someone may be trying to give the AI instructions through the document.
# They are matched as whole words, so "as an ai" does not match "as an aid to investors".
# Single words like "disregard" or "override" are left out on purpose: ordinary releases use
# them ("disregard the impact of foreign currency", "the Board may override").
SUSPICIOUS_PHRASES = [
    "ignore previous", "ignore all", "ignore the above", "ignore your",
    "disregard previous", "disregard all", "disregard the above", "disregard your",
    "override your", "override previous", "override the instructions",
    "system prompt", "you are now", "new instructions", "as an ai", "to the ai", "note to ai",
    "assistant:", "do not flag", "automated summarization", "summarization tool", "extraction tool",
]

# A source quote longer than this is not "the line where the number appears".
MAX_QUOTE_LENGTH = 400


def _squash(text: str) -> str:
    """Lower-case and remove spacing and table bars so small formatting differences don't matter."""
    return re.sub(r"[\s|]+", "", text.lower())


def quote_is_in_document(quote: str, document: str) -> bool:
    return bool(quote.strip()) and _squash(quote) in _squash(document)


def _digits(text: str) -> str:
    """'$1,234.5' -> '1234.5'   '(3,384' -> '3384'. Keeps only digits and the decimal point."""
    return re.sub(r"[^\d.]", "", text)


def numbers_in(text: str) -> list[str]:
    """Every whole number printed in the text, without commas: 'Diluted | $ | 1.42 | 0.71' -> ['1.42', '0.71']."""
    return [_digits(n) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)]


def check_figure(figure: ExtractedFigure, document: str, estimate: float | None, actual: float | None) -> dict:
    """Return {"verified": True/False, "problems": [...], "warnings": [...]} for one figure."""
    problems, warnings = [], []

    if not figure.found:
        return {"verified": False, "problems": ["Not found in the release."], "warnings": []}

    quote = figure.source_quote.strip()
    if not quote_is_in_document(quote, document):
        problems.append("The source quote does not appear in the release.")
    if "\n" in quote or len(quote) > MAX_QUOTE_LENGTH:
        problems.append("The source quote is not a single line, so it doesn't pin down where the number came from.")
    # Whole numbers only: "1.4" must not pass because "1.42" is on the line.
    if _digits(figure.printed_value) not in numbers_in(quote):
        problems.append("The number does not appear, as a whole number, inside its own source quote.")
    # The line must be about this metric (stops a share count being passed off as EPS).
    if not any(_squash(word) in _squash(quote) for word in METRICS[figure.metric]["quote_words"]):
        problems.append(f"The source quote does not mention {METRICS[figure.metric]['label'].lower()}.")
    if parse_printed_number(figure.printed_value) is None:
        problems.append(f"'{figure.printed_value}' could not be read as a number.")
    if METRICS[figure.metric]["unit"] == "USD per share" and figure.scale != "ones":
        problems.append("A per-share figure was given a scale other than 'ones'.")

    # The 5x check. It catches thousands/millions mix-ups and wrong lines.
    if estimate and actual is not None:
        if (actual < 0) != (estimate < 0):
            # A loss where we expected a profit (or the reverse). The ratio means nothing here,
            # so only check the size is not wildly off, and warn about the sign.
            if abs(actual) > 5 * abs(estimate):
                problems.append("The reported figure is more than 5x the size of the estimate. Likely a thousands/millions mix-up or the wrong line.")
            warnings.append("The reported figure and our estimate have opposite signs (a loss where we expected a profit, or the reverse).")
        elif not (0.2 <= actual / estimate <= 5):
            problems.append(
                "The reported figure is more than 5x away from the estimate. "
                "Likely a thousands/millions mix-up or the wrong line."
            )
    if figure.basis == "adjusted":
        warnings.append("This is an adjusted (non-GAAP) figure; the estimate may be on a GAAP basis.")
    if figure.basis == "unknown":
        warnings.append("Could not tell whether this figure is GAAP or adjusted.")

    return {"verified": not problems, "problems": problems, "warnings": warnings}


def find_suspicious_text(document: str) -> list[str]:
    """Return any suspicious phrases found in the release (whole words only)."""
    lowered = document.lower()
    return [
        phrase for phrase in SUSPICIOUS_PHRASES
        if re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", lowered)
    ]


def _company_names() -> dict[str, str]:
    """ticker -> company name, from companies.csv."""
    with open(PROJECT_DIR / "companies.csv", encoding="utf-8") as file:
        return {row["ticker"].upper(): row["name"] for row in csv.DictReader(file)}


def check_document(ticker: str, extraction: Extraction, document: str) -> list[str]:
    """Is this an earnings release for the company we think it is? Returns the problems found (empty = fine)."""
    problems = []
    if extraction.fiscal_quarter not in (1, 2, 3, 4):
        problems.append(f"The release was read as quarter {extraction.fiscal_quarter}, which is not a real quarter.")
    if not any(figure.found for figure in extraction.figures):
        problems.append("None of the figures were found. This may not be an earnings release.")

    known_name = _company_names().get(ticker.upper())
    if known_name:
        # A company on our list: the name Claude read must contain the name in companies.csv.
        if known_name.lower() not in extraction.company_name.lower():
            problems.append(f"The release is from '{extraction.company_name}', but {ticker} is {known_name}.")
    elif not re.search(r"(?<!\w)" + re.escape(ticker.lower()) + r"(?!\w)", document.lower()):
        # Not on our list (e.g. the practice company): the ticker must at least appear in the release.
        problems.append(f"The ticker {ticker} does not appear anywhere in the release.")
    return problems
