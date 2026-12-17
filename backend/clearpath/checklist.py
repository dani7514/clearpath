"""Document and permit checklist for an import into Ethiopia.

Deterministic, no AI. Two parts:
  * general documents every commercial import needs (from the Single Window's own form lists),
  * goods-specific permits, prohibitions and conformity checks, from data/reference/permit_rules.json
    matched against each line's HS code and description.

The documents to attach to each form come from the Single Window (data/reference/esw_forms.json).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "reference"

ESW_FORMS_URL = "https://esw.et/esw-trd/info/form/infoFormAttchDocList?menuId=T04060000"

Kind = Literal["document", "permit", "prohibited", "conformity", "note"]
Confidence = Literal["high", "medium", "low"]

# Incoterms whose price does not include the main freight.
FREIGHT_NOT_INCLUDED = {"EXW", "FCA", "FAS", "FOB"}

CHINA = {"china", "cn", "chn", "people's republic of china", "prc"}
COMESA = {
    "burundi", "comoros", "dr congo", "democratic republic of the congo", "djibouti", "egypt", "eritrea",
    "eswatini", "kenya", "libya", "madagascar", "malawi", "mauritius", "rwanda", "seychelles", "somalia",
    "sudan", "tunisia", "uganda", "zambia", "zimbabwe",
    "bi", "km", "cd", "dj", "eg", "er", "sz", "ke", "ly", "mg", "mw", "mu", "rw", "sc", "so", "sd", "tn", "ug",
    "zm", "zw",
}

DISCLAIMER = (
    "This checklist is a guide, not legal advice. Agency rules change: confirm permits with the agency or a "
    "licensed customs agent before shipping."
)


class Source(BaseModel):
    title: str
    url: str


class FormDocument(BaseModel):
    name: str
    required: bool


class FormInfo(BaseModel):
    form_code: str
    form_name: str
    documents: list[FormDocument]


class Requirement(BaseModel):
    id: str
    kind: Kind
    agency: str
    title: str
    requirements: list[str]
    note: str | None = None
    confidence: Confidence
    sources: list[Source]
    lines: list[int] = []  # line indexes this applies to (empty = whole shipment)
    forms: list[FormInfo] = []


class Checklist(BaseModel):
    general: list[Requirement]
    goods: list[Requirement]
    unclassified_lines: list[int]
    disclaimer: str = DISCLAIMER


@dataclass
class ChecklistLine:
    index: int
    description: str
    hs_code: str | None = None


@dataclass
class Rule:
    id: str
    kind: Kind
    agency_code: str
    agency: str
    title: str
    requirements: list[str]
    confidence: Confidence
    sources: list[dict]
    esw_forms: list[str] = field(default_factory=list)
    hs_prefixes: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    patterns: list[str] = field(default_factory=list)
    note: str | None = None

    def __post_init__(self) -> None:
        regexes = [rf"\b{re.escape(keyword)}\b" for keyword in self.keywords] + self.patterns
        self._regex = re.compile("|".join(regexes), re.IGNORECASE) if regexes else None

    def matches(self, line: ChecklistLine) -> bool:
        code = re.sub(r"\D", "", line.hs_code or "")
        if code and any(code.startswith(prefix) for prefix in self.hs_prefixes):
            return True
        return bool(self._regex and self._regex.search(line.description))


class ChecklistBuilder:
    def __init__(self, data_dir: Path = DEFAULT_DATA_DIR):
        rules = json.loads((data_dir / "permit_rules.json").read_text(encoding="utf-8"))["rules"]
        self.rules = [Rule(**rule) for rule in rules]
        forms_path = data_dir / "esw_forms.json"
        forms = json.loads(forms_path.read_text(encoding="utf-8"))["forms"] if forms_path.exists() else []
        self.forms = {(f["agency_code"], f["form_code"]): f for f in forms}

    def form_info(self, agency_code: str, form_code: str) -> FormInfo | None:
        form = self.forms.get((agency_code, form_code))
        if form is None:
            return None
        return FormInfo(
            form_code=form_code,
            form_name=form["form_name"],
            documents=[FormDocument(**d) for d in form["documents"] if d["name"].lower() != "other documents"],
        )

    def _forms(self, agency_code: str, form_codes: list[str]) -> list[FormInfo]:
        return [info for code in form_codes if (info := self.form_info(agency_code, code))]

    def general(self, origin: str | None, incoterm: str | None) -> list[Requirement]:
        esw = [Source(title="Single Window: forms and required documents", url=ESW_FORMS_URL)]
        origin_key = (origin or "").strip().lower()
        term = (incoterm or "").strip().upper()

        declaration_docs = ["Commercial invoice", "Packing list", "Bill of lading, air waybill or truck waybill"]
        if term in FREIGHT_NOT_INCLUDED:
            declaration_docs.append(f"Freight invoice ({term} prices exclude the main freight)")
        if origin_key in CHINA:
            declaration_docs.append("CIQ inspection certificate (goods of Chinese origin)")
        declaration_docs.append("Certificate of origin")

        items = [
            Requirement(
                id="bank-permit", kind="document", agency="Bank", title="Bank import permit",
                requirements=[
                    "Apply at your bank before shipment when paying the supplier in foreign currency "
                    "(letter of credit, cash against documents or advance payment)",
                    "Not needed for franco valuta imports (no foreign currency payment), which have their own rules",
                ],
                confidence="high", sources=esw, forms=self._forms("BANK", ["ED_REQ_BI"]),
            ),
            Requirement(
                id="marine-insurance", kind="document", agency="Insurance company",
                title="Cargo insurance certificate",
                requirements=["The bank import permit requires an insurance certificate: insure the cargo with an "
                              "insurer in Ethiopia and attach the certificate"],
                confidence="high", sources=esw, forms=self._forms("INSRNC", ["ED_REQ_MC"]),
            ),
            Requirement(
                id="goods-declaration", kind="document", agency="Ethiopian Customs Commission",
                title="Goods declaration", requirements=declaration_docs,
                note="Lodged through the Single Window, usually by a licensed customs agent. Agency permits for "
                     "the goods are attached as 'Regulatory Permit' or 'Regulatory Pre-Permit'.",
                confidence="high", sources=esw, forms=self._forms("MOR", ["ED_REQ_GD"]),
            ),
        ]
        if origin_key in COMESA:
            items.append(
                Requirement(
                    id="comesa-origin", kind="note", agency="Exporter's chamber of commerce",
                    title="COMESA certificate of origin",
                    requirements=["Goods from a COMESA member may qualify for preferential duty with a COMESA "
                                  "certificate of origin. The estimate uses the general rates: ask your agent."],
                    confidence="low", sources=esw,
                )
            )
        return items

    def world(self, destination: str, origin: str | None, incoterm: str | None) -> list[Requirement]:
        """Documents for an import into another country. Its own permits are not known here."""
        term = (incoterm or "").strip().upper()
        documents = ["Commercial invoice", "Packing list", "Bill of lading, air waybill or truck waybill"]
        if term in FREIGHT_NOT_INCLUDED:
            documents.append(f"Freight invoice ({term} prices exclude the main freight)")
        documents += ["Insurance certificate, if the cargo is insured", "Certificate of origin"]
        return [
            Requirement(
                id="goods-declaration", kind="document", agency=f"{destination} customs",
                title="Goods declaration", requirements=documents,
                note=f"Lodged with {destination}'s customs, usually by a licensed customs broker.",
                confidence="medium", sources=[],
            ),
            Requirement(
                id="world-permits", kind="note", agency=f"{destination} customs and regulators",
                title="Permits and standards for these goods",
                requirements=[
                    "Food, medicines, chemicals, radio and telecom equipment, vehicles and other regulated goods "
                    f"often need an import permit, registration or certificate of conformity in {destination}",
                    "Ask its customs or a licensed customs broker which apply, before the goods ship",
                ],
                note="ClearPath knows the permits for Ethiopia only.",
                confidence="low", sources=[],
            ),
            Requirement(
                id="origin-preference", kind="note", agency="Exporter's chamber of commerce",
                title="Lower duty under a trade agreement",
                requirements=[f"If {destination} has a trade agreement with the country of origin"
                              + (f" ({origin})" if origin else "")
                              + ", a certificate of origin can lower the duty. The estimate uses the general rate."],
                confidence="low", sources=[],
            ),
        ]

    def build(self, lines: list[ChecklistLine], origin: str | None = None, incoterm: str | None = None,
              destination: str | None = None) -> Checklist:
        """destination None: Ethiopia (full rules); otherwise the name of the importing country."""
        if destination is not None:
            return Checklist(general=self.world(destination, origin, incoterm), goods=[],
                             unclassified_lines=[line.index for line in lines if not line.hs_code],
                             disclaimer=DISCLAIMER)
        goods = []
        for rule in self.rules:
            matched = [line.index for line in lines if rule.matches(line)]
            if not matched:
                continue
            goods.append(
                Requirement(
                    id=rule.id, kind=rule.kind, agency=rule.agency, title=rule.title,
                    requirements=rule.requirements, note=rule.note, confidence=rule.confidence,
                    sources=[Source(**s) for s in rule.sources], lines=matched,
                    forms=self._forms(rule.agency_code, rule.esw_forms),
                )
            )
        order = {"prohibited": 0, "permit": 1, "conformity": 2, "note": 3, "document": 4}
        goods.sort(key=lambda r: (order[r.kind], min(r.lines)))
        return Checklist(
            general=self.general(origin, incoterm),
            goods=goods,
            unclassified_lines=[line.index for line in lines if not line.hs_code],
        )


@lru_cache
def get_checklist_builder(data_dir: Path = DEFAULT_DATA_DIR) -> ChecklistBuilder:
    return ChecklistBuilder(data_dir)
