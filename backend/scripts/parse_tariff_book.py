"""Parse the Ethiopian Customs Tariff Book (English, 30 July 2021) into structured JSON.

Output: data/reference/tariff_book.json with
  * sections: HS sections with their legal notes
  * chapters: chapter titles and legal notes
  * headings: the full text of each 4-digit heading (description, sub-headings and tariff items),
    which gives context that the bare tariff lines ("--- Other") lack.

Codes and rates stay authoritative in tariff.json (from the Single Window, HS 2022); the book is
HS 2017-based, so it is used for notes and descriptions only.

Usage (from backend/):
    pip install pypdf
    python scripts/parse_tariff_book.py "../data/raw/tariff-book/Tariff Book English Version July 30-2021.pdf"
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader

OUT = Path(__file__).resolve().parents[2] / "data" / "reference" / "tariff_book.json"

# Standard HS section ranges (chapter 77 is reserved and unused).
SECTIONS = [
    ("I", 1, 5), ("II", 6, 14), ("III", 15, 15), ("IV", 16, 24), ("V", 25, 27), ("VI", 28, 38),
    ("VII", 39, 40), ("VIII", 41, 43), ("IX", 44, 46), ("X", 47, 49), ("XI", 50, 63), ("XII", 64, 67),
    ("XIII", 68, 70), ("XIV", 71, 71), ("XV", 72, 83), ("XVI", 84, 85), ("XVII", 86, 89),
    ("XVIII", 90, 92), ("XIX", 93, 93), ("XX", 94, 96), ("XXI", 97, 97),
]

TABLE_HEADER = {
    "heading", "no", "(1)", "h.s", "code", "h.s code", "(2)", "tariff item", "no.", "(3)", "description",
    "(4)", "standard", "unit of", "quantity", "(5)", "duty rate", "(6)",
}

CHAPTER_RE = re.compile(r"^\s*Chapter\s+(\d{1,2}|I)\s*$")  # Chapter 1 is printed as "Chapter I"
SECTION_RE = re.compile(r"^\s*SECTION\s+[IVXL]+\s*$", re.IGNORECASE)
HEADING_RE = re.compile(r"^\s*(\d{2})\.(\d{2})(\s|$)")
TARIFF_LINE_RE = re.compile(r"\d{4}\.\d{2,4}|\d+\s*%\s*$|\bFree\s*$")


def section_of(chapter: int) -> str:
    for number, first, last in SECTIONS:
        if first <= chapter <= last:
            return number
    raise ValueError(chapter)


def clean(lines: list[str]) -> str:
    kept = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.isdigit() or stripped.lower() in TABLE_HEADER:
            continue
        kept.append(" ".join(line.split()) if not line.startswith(" ") else " " + " ".join(line.split()))
    return "\n".join(kept).strip()


def split_title_and_notes(lines: list[str]) -> tuple[str, str]:
    """Title lines come first; notes start at a line beginning with 'Note'."""
    title_lines, rest = [], []
    for index, line in enumerate(lines):
        if re.match(r"^\s*Notes?\b", line, re.IGNORECASE):
            rest = lines[index:]
            break
        title_lines.append(line)
    title = " ".join(clean(title_lines).split())
    return title, clean(rest)


def parse(pdf_path: Path) -> dict:
    text = "\n".join(page.extract_text() or "" for page in PdfReader(str(pdf_path)).pages)
    lines = text.splitlines()

    chapter_starts = [
        (i, 1 if m.group(1) == "I" else int(m.group(1)))
        for i, line in enumerate(lines)
        if (m := CHAPTER_RE.match(line))
    ]
    chapters, headings, sections = [], {}, {}

    for position, (start, number) in enumerate(chapter_starts):
        end = chapter_starts[position + 1][0] if position + 1 < len(chapter_starts) else len(lines)
        block = lines[start + 1 : end]

        # The chapter's own part ends where the next section's title/notes begin (if any).
        next_section = section_of(chapter_starts[position + 1][1]) if position + 1 < len(chapter_starts) else None
        if next_section and next_section != section_of(number):
            last_tariff = max((i for i, line in enumerate(block) if TARIFF_LINE_RE.search(line)), default=len(block) - 1)
            section_text = [line for line in block[last_tariff + 1 :] if not SECTION_RE.match(line)]
            title, notes = split_title_and_notes(section_text)
            sections[next_section] = {"number": next_section, "title": title, "notes": notes}
            block = block[: last_tariff + 1]

        first_heading = next((i for i, line in enumerate(block) if HEADING_RE.match(line)), len(block))
        intro = [line for line in block[:first_heading] if line.strip().lower() not in TABLE_HEADER]
        title, notes = split_title_and_notes(intro)
        code = f"{number:02d}"
        chapters.append({"code": code, "section": section_of(number), "title": title, "notes": notes})

        heading_starts = [i for i in range(first_heading, len(block)) if HEADING_RE.match(block[i])]
        for h_index, h_start in enumerate(heading_starts):
            h_end = heading_starts[h_index + 1] if h_index + 1 < len(heading_starts) else len(block)
            match = HEADING_RE.match(block[h_start])
            heading_code = match.group(1) + match.group(2)
            if not heading_code.startswith(code):
                continue  # a stray reference, not a heading of this chapter
            body = clean(block[h_start:h_end])
            headings[heading_code] = headings.get(heading_code, "") + ("\n" if heading_code in headings else "") + body

    # Section I's notes sit before Chapter 1.
    if chapter_starts:
        intro = [line for line in lines[: chapter_starts[0][0]] if not SECTION_RE.match(line)]
        title, notes = split_title_and_notes(intro)
        sections["I"] = {"number": "I", "title": title, "notes": notes}

    ordered_sections = [sections.get(n, {"number": n, "title": "", "notes": ""}) for n, _, _ in SECTIONS]
    return {
        "source": "Ethiopian Customs Commission, Customs Tariff Book (English), 30 July 2021 (HS 2017-based)",
        "sections": ordered_sections,
        "chapters": chapters,
        "headings": dict(sorted(headings.items())),
    }


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    book = parse(Path(sys.argv[1]))
    OUT.write_text(json.dumps(book, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  sections: {sum(1 for s in book['sections'] if s['notes'])} with notes")
    print(f"  chapters: {len(book['chapters'])} ({sum(1 for c in book['chapters'] if c['notes'])} with notes)")
    print(f"  headings: {len(book['headings'])}")
    print(f"  wrote {OUT}")


if __name__ == "__main__":
    main()
