"""The shipping and clearance process for one import into Ethiopia, stage by stage.

Deterministic, no AI. The stages depend on the transport mode (sea through Djibouti, air to Bole, or road
across a land border), the Incoterm (who books the main freight), and the shipment's checklist (agency
permits) and estimate (taxes to pay). The user ticks stages off as the shipment moves; that progress is
stored per shipment.

Typical durations are indicative only: they vary with the cargo, the season and the documents.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from clearpath.checklist import FREIGHT_NOT_INCLUDED, Checklist
from clearpath.live_tracking import LiveStatus

Mode = Literal["sea", "air", "road"]
Phase = Literal["Before shipping", "In transit", "Clearance", "Delivery"]
Status = Literal["done", "current", "todo"]

MODES: dict[Mode, str] = {
    "sea": "Sea, through Djibouti",
    "air": "Air, to Addis Ababa Bole",
    "road": "Road, across a land border",
}

TRANSPORT_DOCUMENT: dict[Mode, str] = {
    "sea": "Bill of lading (a multimodal or through bill of lading when the carrier delivers inland)",
    "air": "Air waybill, with you as consignee",
    "road": "Truck waybill (CMR)",
}

DISCLAIMER = (
    "A guide to the usual sequence, not legal advice. Times are indicative and depend on the cargo, the "
    "documents and the season; your customs agent and carrier know the current practice."
)


class ProcessSource(BaseModel):
    title: str
    url: str


SOURCES = [
    ProcessSource(title="U.S. Commercial Service: Ethiopia customs regulations",
                  url="https://www.trade.gov/country-commercial-guides/ethiopia-customs-regulations"),
    ProcessSource(title="U.S. Commercial Service: Ethiopia import requirements and documentation",
                  url="https://www.trade.gov/country-commercial-guides/ethiopia-import-requirements-and-documentation"),
    ProcessSource(title="World Bank (2026): Building Ethiopia's logistics future",
                  url="https://www.worldbank.org/en/news/feature/2026/05/28/building-ethiopia-s-logistics-future-from-bottlenecks-to-flow"),
    ProcessSource(title="WCO: Ethiopian Customs Commission risk management",
                  url="https://www.wcoomd.org/en/media/newsroom/2024/october/the-wco-assists-the-ecc-in-further-consolidating-its-risk-management-capability.aspx"),
    ProcessSource(title="Single Window: forms and required documents",
                  url="https://esw.et/esw-trd/info/form/infoFormAttchDocList?menuId=T04060000"),
]


class Stage(BaseModel):
    id: str
    phase: Phase
    title: str
    who: str
    summary: str
    actions: list[str]
    documents: list[str] = []
    typical: str | None = None
    warning: str | None = None
    status: Status = "todo"
    done_on: date | None = None
    note: str | None = None


class TrackedNumber(BaseModel):
    number: str
    kind: str  # awb | container | bill_of_lading
    kind_label: str
    carrier_id: str | None = None
    carrier_name: str | None = None
    carrier_mode: str | None = None  # sea | air
    carrier_url: str | None = None  # the carrier's own tracking page
    live: LiveStatus | None = None  # status from the live tracking provider, when it is on


class Process(BaseModel):
    mode: Mode
    mode_label: str
    modes: dict[str, str]
    stages: list[Stage]
    done: int
    total: int
    current: str | None  # id of the first stage not done
    blockers: list[str]  # prohibited goods: the process cannot go ahead for these
    sources: list[ProcessSource]
    tracking: list[TrackedNumber] = []
    live_tracking: bool = False  # whether ClearPath reads live status from the tracking provider
    disclaimer: str = DISCLAIMER


def _etb(value: Decimal) -> str:
    return f"{value:,.2f} ETB"


def build_process(
    mode: Mode,
    *,
    incoterm: str | None,
    checklist: Checklist | None,
    total_to_pay: Decimal | None,
    progress: dict[str, tuple[date | None, str | None]] | None = None,
) -> Process:
    """All stages for the shipment, with the user's progress applied.

    progress maps a stage id to (date done, note) for the stages ticked off.
    """
    term = (incoterm or "").strip().upper()
    goods = checklist.goods if checklist else []
    permits = [r for r in goods if r.kind in ("permit", "conformity")]
    blockers = [r.title for r in goods if r.kind == "prohibited"]

    stages: list[Stage] = [
        Stage(
            id="deal", phase="Before shipping", title="Agree the deal with the supplier", who="You and the supplier",
            summary="Fix what is bought, at what price, on which Incoterm, and how it is paid.",
            actions=[
                "Get a pro forma invoice with full product descriptions, quantities, unit prices and the Incoterm",
                "Agree the payment method: letter of credit, cash against documents or advance payment",
                "Check the HS codes, taxes and permits here before you commit",
            ],
            documents=["Pro forma invoice"],
            warning=("Some goods on this invoice cannot be imported: " + "; ".join(blockers)) if blockers else None,
        ),
    ]

    if permits:
        stages.append(
            Stage(
                id="permits", phase="Before shipping", title="Get the agency permits", who="The agencies listed",
                summary="Regulated goods need the agency's approval before they ship; customs will not release "
                        "them without it.",
                actions=[f"{r.title}: {r.agency}" for r in permits],
                documents=["Regulatory pre-permit or permit, attached to the declaration"],
                typical="Days to weeks, longer if the product must first be registered",
            )
        )

    stages += [
        Stage(
            id="insurance", phase="Before shipping", title="Insure the cargo", who="An insurer in Ethiopia",
            summary="The bank import permit needs a cargo insurance certificate from an Ethiopian insurer.",
            actions=["Get a quote on the pro forma value", "Get the insurance certificate"],
            documents=["Cargo insurance certificate"],
            typical="1 to 2 days",
        ),
        Stage(
            id="bank-permit", phase="Before shipping", title="Get the bank import permit and pay the supplier",
            who="Your bank",
            summary="Apply through your bank and the Single Window, then pay or open the letter of credit.",
            actions=[
                "Apply with the pro forma invoice, insurance certificate, trade licence and TIN",
                "Open the letter of credit, or arrange cash against documents or the advance payment",
                "Allow time for the bank to allocate foreign currency",
                "No bank permit is needed for franco valuta imports (no foreign currency payment), which have "
                "their own rules",
            ],
            documents=["Bank import permit", "Letter of credit or payment confirmation"],
            typical="Days to weeks, depending on the bank",
        ),
        _freight_stage(mode, term),
        Stage(
            id="dispatch", phase="In transit", title="The supplier ships and sends the documents",
            who="The supplier",
            summary="The goods leave; the original documents come to you directly, or through the banks under "
                    "a letter of credit.",
            actions=[
                "Get the shipping details: vessel or flight, container or tracking numbers, expected arrival",
                "Check every document against the pro forma: names, quantities, values and HS-ready descriptions",
                "Send copies to your customs agent straight away",
            ],
            documents=_shipping_documents(mode, term, checklist),
            typical={"sea": "3 to 6 weeks at sea from Asia", "air": "1 to 5 days", "road": "Days, by distance"}[mode],
        ),
        Stage(
            id="declaration", phase="In transit", title="Lodge the goods declaration",
            who="Your licensed customs agent",
            summary="The agent lodges the declaration through the Single Window, ideally before the goods arrive.",
            actions=[
                "Give the agent the documents and the HS codes you confirmed here",
                "Attach the agency permits as 'Regulatory Permit' or 'Regulatory Pre-Permit'",
                "Check the declared values, HS codes and origin before the agent submits",
            ],
            documents=["Goods declaration", "All the shipping documents and permits"],
            typical="1 to 2 days with complete documents",
        ),
        _arrival_stage(mode),
        Stage(
            id="inspection", phase="Clearance", title="Customs checks the declaration",
            who="Ethiopian Customs Commission",
            summary="Customs scores each declaration for risk: some are released on the documents, others get a "
                    "document check or a physical inspection.",
            actions=[
                "Be ready to answer questions on values and product specifications",
                "If selected for inspection, the agent attends while the goods are examined",
                "Agencies such as EFDA or the standards body may inspect or take samples",
            ],
            typical="A few days with complete documents; about two weeks on average",
        ),
        Stage(
            id="payment", phase="Clearance", title="Pay the duties and taxes", who="You, through your agent",
            summary=(f"About {_etb(total_to_pay)} by this estimate; customs assesses the final amount."
                     if total_to_pay is not None else
                     "Customs assesses the amount; the estimate here appears once every line has an HS code."),
            actions=[
                "Pay the assessed amount through the bank",
                "Keep the receipt: the withholding tax is creditable against your income tax",
            ],
            documents=["Customs assessment and payment receipt"],
            typical="Same day",
        ),
        _release_stage(mode),
    ]

    progress = progress or {}
    current = None
    for stage in stages:
        if stage.id in progress:
            stage.status = "done"
            stage.done_on, stage.note = progress[stage.id]
        elif current is None:
            current = stage.id
            stage.status = "current"
    done = sum(stage.status == "done" for stage in stages)
    return Process(
        mode=mode, mode_label=MODES[mode], modes=dict(MODES), stages=stages, done=done, total=len(stages),
        current=current, blockers=blockers, sources=SOURCES,
    )


def _freight_stage(mode: Mode, term: str) -> Stage:
    supplier_books = term and term not in FREIGHT_NOT_INCLUDED
    who = "The supplier" if supplier_books else "You, or your freight forwarder"
    route = {
        "sea": "Most sea cargo for Ethiopia comes through Djibouti on a multimodal (through) bill of lading, "
               "with ESL or another licensed multimodal operator carrying the container on to an inland dry "
               "port such as Modjo, where it is cleared.",
        "air": "Air cargo lands at Addis Ababa Bole and is cleared at the airport cargo terminal.",
        "road": "Trucks cross at a border post such as Galafi (Djibouti) or Moyale (Kenya) and travel under "
                "customs control to the customs station.",
    }[mode]
    if supplier_books:
        summary = f"On {term} the supplier books the main freight. {route}"
        actions = [
            "Ask the supplier which carrier and routing they booked",
            "Make sure the transport document names you as consignee and Ethiopia as final destination",
        ]
    else:
        summary = (f"On {term} you" if term else "Unless the supplier delivers, you") + f" book the main freight. {route}"
        actions = [
            {"sea": "Book with ESL or a licensed multimodal operator, through to the dry port",
             "air": "Book with an air carrier or forwarder to Addis Ababa Bole",
             "road": "Book a trucking company for the whole trip to the customs station"}[mode],
            "Tell the supplier the carrier and the pickup or loading details",
            "Keep the freight invoice: freight is part of the customs value",
        ]
    return Stage(id="freight", phase="Before shipping", title="Book the transport", who=who, summary=summary,
                 actions=actions, documents=["Freight invoice" if not supplier_books else "Booking confirmation"])


def _shipping_documents(mode: Mode, term: str, checklist: Checklist | None) -> list[str]:
    documents = ["Commercial invoice", "Packing list", TRANSPORT_DOCUMENT[mode]]
    declaration = next((r for r in checklist.general if r.id == "goods-declaration"), None) if checklist else None
    if declaration:
        documents += [d for d in declaration.requirements if d.split(" (")[0] not in
                      ("Commercial invoice", "Packing list", "Bill of lading, air waybill or truck waybill",
                       "Freight invoice")]
    else:
        documents.append("Certificate of origin")
    return documents


def _arrival_stage(mode: Mode) -> Stage:
    if mode == "sea":
        return Stage(
            id="arrival", phase="In transit", title="Arrival at Djibouti and transit to the dry port",
            who="The multimodal operator",
            summary="The vessel discharges at Djibouti; the container goes on by rail or truck to the dry port.",
            actions=[
                "Follow the container from Djibouti to the dry port",
                "Make sure the agent has the arrival notice",
            ],
            typical="Usually a few days from Djibouti to Modjo; longer at busy times",
        )
    if mode == "air":
        return Stage(
            id="arrival", phase="In transit", title="Arrival at Bole cargo terminal", who="The airline",
            summary="The cargo is unloaded into the airport cargo warehouse under customs control.",
            actions=["Get the arrival notice from the airline or forwarder",
                     "Move quickly: storage charges start after the free period"],
            typical="Same day",
        )
    return Stage(
        id="arrival", phase="In transit", title="Border crossing", who="The trucking company",
        summary="At the border the truck is checked in and travels sealed, under customs control, to the "
                "customs station.",
        actions=["Track the truck through the border post", "Make sure the agent has the transit documents"],
        typical="1 to 3 days at the border",
    )


def _release_stage(mode: Mode) -> Stage:
    actions = ["Get the release note from customs", "Pay the port, warehouse and handling charges"]
    if mode == "sea":
        actions += ["Collect the goods from the dry port",
                    "Return the empty container on time to avoid demurrage charges"]
    elif mode == "air":
        actions += ["Collect the goods from the cargo terminal"]
    else:
        actions += ["Unload and release the truck"]
    return Stage(
        id="release", phase="Delivery", title="Release and collection", who="You and your agent",
        summary="With the duties paid and any inspection done, customs releases the goods.",
        actions=actions, documents=["Release note", "Receipts for port and storage charges"],
        typical="1 to 2 days",
    )
