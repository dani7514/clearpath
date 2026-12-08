"""Record the AI results for one sample invoice into data/demo/results.json, so the public demo replays them.

Calls the configured AI once (extraction, then one classification per line), the same way the API does.
Progress is kept in data/demo/<file>.partial.json (git-ignored), so a run stopped by the free-tier limit continues
where it stopped.
Usage (from backend/):  python scripts/record_demo_results.py sample-proforma-security-cameras.pdf
"""

from __future__ import annotations

import hashlib
import json
import mimetypes
import sys

from clearpath.config import DEMO_RESULTS, SAMPLES_DIR
from clearpath.extraction import InvoiceExtraction
from clearpath.main import get_classifier, get_extractor


def record(filename: str) -> None:
    path = SAMPLES_DIR / filename
    sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    partial_path = DEMO_RESULTS.parent / f"{filename}.partial.json"
    partial = json.loads(partial_path.read_text(encoding="utf-8")) if partial_path.exists() else {}
    if partial.get("sha256") != sha256:
        partial = {"sha256": sha256, "classifications": []}

    def save_progress() -> None:
        partial_path.write_text(json.dumps(partial, ensure_ascii=False), encoding="utf-8")

    if "extraction" in partial:
        data = InvoiceExtraction.model_validate(partial["extraction"]["data"])
        print(f"reusing the saved reading: {len(data.line_items)} lines")
    else:
        extractor = get_extractor()
        data = extractor.extract(path, mimetypes.guess_type(path.name)[0] or "application/pdf")
        partial["extraction"] = {"model": getattr(extractor, "served_by", extractor.model),
                                 "data": data.model_dump(mode="json")}
        save_progress()
        print(f"read {len(data.line_items)} lines with {partial['extraction']['model']}")

    classifier = get_classifier()
    shared = {"country_of_origin": data.country_of_origin, "incoterm": data.incoterm}
    classifications = partial["classifications"]
    for index, item in enumerate(data.line_items):
        if index < len(classifications):
            continue
        context = {
            **shared,
            "country_of_origin": item.country_of_origin or data.country_of_origin,
            "quantity": f"{item.quantity:g} {item.unit or ''}".strip() if item.quantity is not None else None,
            "unit_price": f"{item.unit_price:g} {data.currency or ''}".strip() if item.unit_price is not None else None,
            "hs_code_printed_on_invoice": item.hs_code_on_document,
        }
        result = classifier.classify(item.description, context)
        print(f"  {index + 1:>2}. {item.description[:40]:<40} printed {item.hs_code_on_document}  AI {result.hs_code}")
        classifications.append({"item_index": index, "hs_code": result.hs_code, "model": result.model,
                                "data": result.model_dump(mode="json")})
        save_progress()

    saved = json.loads(DEMO_RESULTS.read_text(encoding="utf-8"))
    saved["samples"][sha256] = {
        "filename": filename,
        "extraction": partial["extraction"],
        "classifications": classifications,
    }
    DEMO_RESULTS.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    partial_path.unlink()
    print(f"saved under {sha256[:12]}… in {DEMO_RESULTS.name}")


if __name__ == "__main__":
    record(sys.argv[1])
