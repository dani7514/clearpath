"""Use the HS codes printed on an invoice as the Ethiopian tariff code, where that is unambiguous.

Sellers print their own country's code: China, for example, uses 10 digits (8525831000). Only the first 6 digits
are the international HS code; the digits after that are national. So a printed code is used when
- its first 8 digits are an Ethiopian tariff line, or
- its 6-digit subheading has exactly one Ethiopian tariff line.
Otherwise the user picks among the subheading's lines (or the AI suggests one). Nothing is guessed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

NOTE = "printed on the invoice"


@dataclass(frozen=True)
class PrintedCode:
    printed: str  # digits as printed
    subheading: str  # first 6 digits
    hs_code: str | None  # the Ethiopian line, when only one fits


def digits_of(code: str | None) -> str:
    return "".join(ch for ch in code or "" if ch.isdigit())


def match_printed_code(printed: str | None, lines_under: Callable[[str], list[str]]) -> PrintedCode | None:
    """`lines_under(prefix)` lists the tariff codes that start with prefix. None when nothing usable is printed."""
    digits = digits_of(printed)
    if len(digits) < 6:
        return None
    subheading = digits[:6]
    candidates = lines_under(subheading)
    if len(digits) >= 8 and digits[:8] in candidates:
        return PrintedCode(digits, subheading, digits[:8])
    return PrintedCode(digits, subheading, candidates[0] if len(candidates) == 1 else None)
