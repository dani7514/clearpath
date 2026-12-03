"""Client for the public reference data on the Ethiopian Electronic Single Window (esw.et).

The endpoints below are the same ones the public pages use; none need a login:
  * Tariff list:     /refdata/trf/searchTrfPage
  * Chapter tree:    /refdata/trf/searchTrf2Tree
  * Heading tree:    /refdata/trf/searchTrf4Tree?key=<2-digit chapter>
  * Exchange rates:  /refdata/fxrt/searchFxrtList?searchDt=dd/mm/yyyy
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date

BASE_URL = "https://esw.et/esw-trd"
USER_AGENT = "Mozilla/5.0 (compatible; ClearPath reference-data fetcher)"


@dataclass(frozen=True)
class TariffLine:
    hs_code: str  # 8-digit national tariff code
    description: str
    unit: str | None
    duty_rate: float  # customs duty, %
    excise_rate: float  # %
    vat_rate: float  # %
    surtax_rate: float  # %
    withholding_rate: float  # %


@dataclass(frozen=True)
class TreeNode:
    code: str  # 2-digit chapter or 4-digit heading
    title: str


@dataclass(frozen=True)
class ExchangeRate:
    currency: str
    name: str
    rate_etb: float  # birr per `per_units` units of the currency
    per_units: float


@dataclass(frozen=True)
class RequiredDocument:
    name: str
    required: bool


@dataclass(frozen=True)
class PermitForm:
    """An application form an agency handles in the Single Window, with the documents to attach."""

    agency_code: str
    agency_name: str
    form_code: str
    form_name: str
    business_type: str  # CB customs border, CC customs clearance, BI bank/insurance, PM payment
    documents: tuple[RequiredDocument, ...] = ()


def to_dict(item: TariffLine | TreeNode | ExchangeRate | PermitForm) -> dict:
    return asdict(item)


class EswClient:
    def __init__(self, base_url: str = BASE_URL, delay_seconds: float = 0.5, timeout: float = 60):
        self.base_url = base_url.rstrip("/")
        self.delay_seconds = delay_seconds  # be gentle with the government server
        self.timeout = timeout

    def _get_json(self, path: str, params: dict | None = None, retries: int = 3):
        url = f"{self.base_url}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT, "X-Requested-With": "XMLHttpRequest"},
        )
        for attempt in range(1, retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.load(response)
                time.sleep(self.delay_seconds)
                return data
            except (OSError, json.JSONDecodeError):
                if attempt == retries:
                    raise
                time.sleep(self.delay_seconds * 4 * attempt)

    def fetch_tariff(self, page_size: int = 1000) -> list[TariffLine]:
        lines: list[TariffLine] = []
        page = 1
        while True:
            data = self._get_json(
                "/refdata/trf/searchTrfPage",
                {
                    "cmdtHsCd": "",
                    "cmdtHsDesc": "",
                    "searchTpCd": "S",
                    "pageNo": page,
                    "pageSize": page_size,
                },
            )
            rows = data.get("contents") or []
            lines.extend(parse_tariff_row(row) for row in rows)
            if not rows or len(lines) >= data.get("totalCount", 0):
                break
            page += 1
        return lines

    def fetch_chapters(self) -> list[TreeNode]:
        data = self._get_json("/refdata/trf/searchTrf2Tree")
        children = data[0]["children"] if data and "children" in data[0] else data
        return [parse_tree_node(node) for node in children]

    def fetch_headings(self, chapter: str) -> list[TreeNode]:
        data = self._get_json("/refdata/trf/searchTrf4Tree", {"key": chapter})
        return [parse_tree_node(node) for node in data]

    def fetch_exchange_rates(self, on: date) -> list[ExchangeRate]:
        data = self._get_json("/refdata/fxrt/searchFxrtList", {"searchDt": on.strftime("%d/%m/%Y")})
        return [parse_exchange_rate(row) for row in data]


    def fetch_permit_forms(self) -> list[PermitForm]:
        """Request forms (permits, certificates, declarations) with their required attachments."""
        params = {"cbraCd": "", "formNm": "", "formTpCd": "REQ", "bizTpCd": "", "pageNo": 1, "pageSize": 1000}
        forms = self._get_json("/info/form/searchInfoFormPage", params)["contents"]
        attachments = self._get_json("/info/form/searchInfoFormAttchDocPage", {"pageNo": 1, "pageSize": 1000})["contents"]
        return merge_forms_and_attachments(forms, attachments)


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())


def parse_tariff_row(row: dict) -> TariffLine:
    return TariffLine(
        hs_code=row["cmdtHsCd"].strip(),
        description=_clean(row.get("cmdtHsDesc")),
        unit=row.get("qtyCd"),
        duty_rate=float(row.get("dutyTaxRt") or 0),
        excise_rate=float(row.get("etaxRt") or 0),
        vat_rate=float(row.get("vatRt") or 0),
        surtax_rate=float(row.get("surTaxRt") or 0),
        withholding_rate=float(row.get("whtxRt") or 0),
    )


def parse_tree_node(node: dict) -> TreeNode:
    code = node["key"]
    title = _clean(node.get("title"))
    # Titles look like "8517-Telephone sets, ...": drop the leading code.
    prefix = f"{code}-"
    if title.startswith(prefix):
        title = title[len(prefix):].strip()
    return TreeNode(code=code, title=title.rstrip("."))


def parse_exchange_rate(row: dict) -> ExchangeRate:
    return ExchangeRate(
        currency=row["currCd"],
        name=_clean(row.get("currNm")),
        rate_etb=float(row["fxrt"]),
        per_units=float(row.get("basisUnitAmt") or 1),
    )


_NUMBERED = re.compile(r"\[(\d+)\]\s*")


def parse_numbered_list(text: str | None) -> dict[str, str]:
    """Parse "[1] Commercial Invoice,[2] Packing List" into {"1": "Commercial Invoice", ...}."""
    parts = _NUMBERED.split(text or "")
    # parts = ["", "1", "Commercial Invoice,", "2", "Packing List"]
    return {parts[i]: _clean(parts[i + 1]).rstrip(",").strip() for i in range(1, len(parts) - 1, 2)}


def parse_attachments(row: dict) -> tuple[RequiredDocument, ...]:
    names = parse_numbered_list(row.get("attchDocGroup1"))
    required = parse_numbered_list(row.get("attchDocGroup2"))
    return tuple(RequiredDocument(name=name, required=required.get(key) == "Y") for key, name in names.items())


def merge_forms_and_attachments(forms: list[dict], attachments: list[dict]) -> list[PermitForm]:
    documents = {(a["cbraCd"], a["formCd"]): parse_attachments(a) for a in attachments}
    result = []
    for form in forms:
        if form.get("formTpCd") != "REQ" or form.get("useYn") == "N":
            continue
        result.append(
            PermitForm(
                agency_code=form["cbraCd"],
                agency_name=_clean(form.get("cbraNm")),
                form_code=form["formCd"],
                form_name=_clean(form.get("formNm")),
                business_type=form.get("bizTpCd") or "",
                documents=documents.get((form["cbraCd"], form["formCd"]), ()),
            )
        )
    return result
