"""Read-only tariff knowledge used by the HS classification agent.

Combines two sources:
  * tariff.json (Single Window, current, HS 2022): the authoritative 8-digit codes and rates.
  * tariff_book.json (Tariff Book 2021, HS 2017): legal notes and full heading texts for context.
"""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "reference"

STOPWORDS = {
    "a", "an", "and", "or", "of", "the", "for", "with", "in", "on", "to", "by", "other", "than", "not", "its",
    "whether", "be", "is", "are", "as", "at", "from", "kind", "used", "type", "pcs", "piece", "pieces", "set",
}


# Everyday words -> the tariff's wording, for the lookup page.
SYNONYMS = {
    "solar": "photovoltaic",
    "smartphone": "telephone cellular network",
    "mobile": "telephone cellular network",
    "phone": "telephone",
    "laptop": "portable automatic data processing machine",
    "notebook": "portable automatic data processing machine",
    "computer": "automatic data processing machine",
    "tv": "television reception apparatus",
    "fridge": "refrigerator",
    "car": "motor car vehicle",
    "cars": "motor car vehicle",
    "lipstick": "lip make-up",
    "tire": "tyre",
    "tires": "tyre",
    "jeans": "trouser denim",
    "sneakers": "footwear",
    "shoes": "footwear",
    "medicine": "medicament",
    "drone": "unmanned aircraft",
}


def expand_query(query: str) -> str:
    words = re.findall(r"[a-z0-9-]+", query.lower())
    return " ".join([query, *(SYNONYMS[w] for w in words if w in SYNONYMS)])


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    tokens = []
    for word in words:
        if word in STOPWORDS or len(word) < 2:
            continue
        # crude singularisation so "phones" matches "phone"
        if len(word) > 4 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        tokens.append(word)
    return tokens


@dataclass(frozen=True)
class TariffLine:
    hs_code: str
    description: str
    unit: str | None
    duty_rate: float
    excise_rate: float
    vat_rate: float
    surtax_rate: float
    withholding_rate: float

    def rates(self) -> str:
        return (
            f"duty {self.duty_rate:g}%, excise {self.excise_rate:g}%, VAT {self.vat_rate:g}%, "
            f"surtax {self.surtax_rate:g}%, withholding {self.withholding_rate:g}%"
        )


class TariffKnowledge:
    def __init__(self, data_dir: Path = DEFAULT_DATA_DIR):
        tariff = json.loads((data_dir / "tariff.json").read_text(encoding="utf-8"))["lines"]
        tree = json.loads((data_dir / "hs_tree.json").read_text(encoding="utf-8"))["chapters"]
        book_path = data_dir / "tariff_book.json"
        book = json.loads(book_path.read_text(encoding="utf-8")) if book_path.exists() else {}

        self.lines: dict[str, TariffLine] = {line["hs_code"]: TariffLine(**line) for line in tariff}
        self.chapter_titles = {c["code"]: c["title"] for c in tree}
        self.heading_titles = {h["code"]: h["title"] for c in tree for h in c["headings"]}
        self.book_chapters = {c["code"]: c for c in book.get("chapters", [])}
        self.book_sections = {s["number"]: s for s in book.get("sections", [])}
        self.book_headings: dict[str, str] = book.get("headings", {})

        self.lines_by_heading: dict[str, list[TariffLine]] = defaultdict(list)
        for line in sorted(self.lines.values(), key=lambda l: l.hs_code):
            self.lines_by_heading[line.hs_code[:4]].append(line)

        self._build_index()

    # --- search -----------------------------------------------------------

    def _build_index(self) -> None:
        headings = set(self.heading_titles) | set(self.book_headings) | set(self.lines_by_heading)
        self._docs: dict[str, set[str]] = {}
        for code in headings:
            text = " ".join(
                [
                    self.heading_titles.get(code, ""),
                    self.book_headings.get(code, ""),
                    " ".join(line.description for line in self.lines_by_heading.get(code, [])),
                ]
            )
            self._docs[code] = set(tokenize(text))
        document_frequency: dict[str, int] = defaultdict(int)
        for tokens in self._docs.values():
            for token in tokens:
                document_frequency[token] += 1
        total = len(self._docs)
        self._idf = {token: math.log(1 + total / count) for token, count in document_frequency.items()}

    def search_headings(self, query: str, limit: int = 10) -> list[tuple[str, float]]:
        terms = set(tokenize(query))
        scores = []
        for code, tokens in self._docs.items():
            score = sum(self._idf.get(term, 0) for term in terms if term in tokens)
            # partial credit for prefix matches ("photovoltaic" ~ "photovolt...")
            score += 0.3 * sum(
                self._idf.get(term, 1) for term in terms if term not in tokens and len(term) > 5
                and any(token.startswith(term[:6]) for token in tokens)
            )
            if score > 0:
                scores.append((code, score))
        scores.sort(key=lambda item: (-item[1], item[0]))
        return scores[:limit]

    def search_lines(self, query: str, limit: int = 20) -> list[str]:
        """8-digit codes for a free-text query, best first.

        Headings are ranked on their full text (titles, Tariff Book text, line descriptions); each line in
        the top headings then gains for every query word in its own description (whole words only).
        """
        # Hyphenated words ("t-shirts", "make-up") count extra where the line has them as written.
        compounds = [re.compile(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", re.IGNORECASE)
                     for word in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)+", query.lower())]
        query = expand_query(query)
        terms = set(tokenize(query))
        scored = []
        for heading, heading_score in self.search_headings(query, limit=12):
            for line in self.lines_by_heading.get(heading, []):
                # "not roasted" must not match "roasted"
                own = set(tokenize(re.sub(r"\bnot\s+\w+", " ", line.description, flags=re.IGNORECASE)))
                line_score = sum(self._idf.get(term, 1) for term in terms if term in own)
                line_score += sum(4 for compound in compounds if compound.search(line.description))
                scored.append((heading_score + 2 * line_score, line.hs_code))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [code for _, code in scored[:limit]]

    # --- views for the agent ----------------------------------------------

    def heading_title(self, code: str) -> str:
        if code in self.heading_titles:
            return self.heading_titles[code]
        text = self.book_headings.get(code, "")
        first = " ".join(text.split("\n")[:2])
        return re.sub(r"^\s*\d{2}\.\d{2}\s*", "", first)[:160]

    def describe_search(self, query: str, limit: int = 10) -> str:
        results = self.search_headings(query, limit)
        if not results:
            return f"No headings matched {query!r}. Try other words (tariff wording is formal, e.g. 'telephone sets' not 'mobile')."
        rows = [f"Headings matching {query!r} (best first):"]
        for code, score in results:
            rows.append(f"- {code[:2]}.{code[2:]} (chapter {code[:2]}): {self.heading_title(code)}")
        rows.append("Call get_heading on the most likely headings to see their subheadings and current codes.")
        return "\n".join(rows)

    def describe_chapters(self) -> str:
        return "\n".join(f"{code}: {title}" for code, title in sorted(self.chapter_titles.items()))

    def describe_chapter(self, chapter: str) -> str:
        chapter = chapter.strip().zfill(2)[:2]
        if chapter not in self.chapter_titles and chapter not in self.book_chapters:
            return f"Chapter {chapter} does not exist."
        book_chapter = self.book_chapters.get(chapter, {})
        parts = [f"CHAPTER {chapter}: {self.chapter_titles.get(chapter) or book_chapter.get('title', '')}"]
        section = self.book_sections.get(book_chapter.get("section", ""))
        if section:
            parts.append(f"\nSECTION {section['number']}: {section['title']}")
            if section["notes"]:
                parts.append(f"Section notes:\n{section['notes']}")
        if book_chapter.get("notes"):
            parts.append(f"\nChapter notes:\n{book_chapter['notes']}")
        headings = sorted(code for code in set(self.heading_titles) | set(self.book_headings) if code.startswith(chapter))
        parts.append("\nHeadings:")
        parts.extend(f"- {code[:2]}.{code[2:]}: {self.heading_title(code)}" for code in headings)
        return "\n".join(parts)

    def describe_heading(self, heading: str) -> str:
        heading = re.sub(r"\D", "", heading)[:4]
        lines = self.lines_by_heading.get(heading, [])
        book_text = self.book_headings.get(heading)
        if not lines and not book_text:
            return f"Heading {heading} does not exist in the current tariff."
        parts = [f"HEADING {heading[:2]}.{heading[2:]}: {self.heading_title(heading)}"]
        if book_text:
            parts.append(
                "\nTariff Book 2021 text (HS 2017; shows the hierarchy of subheadings; its codes and rates "
                f"may be outdated):\n{book_text}"
            )
        else:
            parts.append("\n(Not in the 2021 Tariff Book: this heading is new or changed in HS 2022.)")
        if lines:
            parts.append("\nCURRENT OFFICIAL TARIFF LINES (HS 2022; only these codes are valid):")
            parts.extend(f"- {line.hs_code}: {line.description} [{line.rates()}]" for line in lines)
        else:
            parts.append("\nThis heading has no current tariff lines; it was deleted or renumbered in HS 2022.")
        return "\n".join(parts)

    def describe_line(self, hs_code: str) -> str:
        line = self.lines.get(re.sub(r"\D", "", hs_code))
        if line is None:
            return f"{hs_code} is not a valid current tariff code."
        return f"{line.hs_code}: {line.description} [{line.rates()}] (heading {line.hs_code[:4]}: {self.heading_title(line.hs_code[:4])})"


@lru_cache
def get_knowledge(data_dir: Path = DEFAULT_DATA_DIR) -> TariffKnowledge:
    return TariffKnowledge(data_dir)
