"""Tracking numbers from the carrier: recognise what a number is and which carrier issued it.

ClearPath does not fetch live status (ESLSE has no public tracking service; live status would need a paid tracking
provider). It checks the number, names the carrier and links to the carrier's own tracking page.

- Air waybill: 3-digit airline prefix + 8-digit serial whose last digit is the first 7 digits modulo 7 (IATA).
- Container: 4 letters (owner code + U/J/Z) + 6 digits + ISO 6346 check digit. The owner code names the line,
  unless the container is leased.
- Anything else is taken as a bill of lading (or booking) number: its carrier comes from a SCAC prefix (MEDU…)
  or the user's choice.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Kind = Literal["awb", "container", "bill_of_lading"]
KIND_LABELS: dict[str, str] = {"awb": "Air waybill", "container": "Container", "bill_of_lading": "Bill of lading"}


@dataclass(frozen=True)
class Carrier:
    id: str
    name: str
    mode: Literal["sea", "air"]
    url: str  # the carrier's own tracking page, or its home page (which has a tracking box)


CARRIERS: dict[str, Carrier] = {c.id: c for c in [
    Carrier("eslse", "Ethiopian Shipping & Logistics (ESL)", "sea", "https://www.eslse.et/"),
    Carrier("maersk", "Maersk", "sea", "https://www.maersk.com/"),
    Carrier("msc", "MSC", "sea", "https://www.msc.com/"),
    Carrier("cma-cgm", "CMA CGM", "sea", "https://www.cma-cgm.com/"),
    Carrier("cosco", "COSCO Shipping", "sea", "https://elines.coscoshipping.com/ebusiness/cargoTracking"),
    Carrier("hapag-lloyd", "Hapag-Lloyd", "sea", "https://www.hapag-lloyd.com/"),
    Carrier("one", "Ocean Network Express (ONE)", "sea", "https://www.one-line.com/"),
    Carrier("evergreen", "Evergreen", "sea", "https://www.evergreen-line.com/"),
    Carrier("oocl", "OOCL", "sea", "https://www.oocl.com/"),
    Carrier("pil", "PIL (Pacific International Lines)", "sea", "https://www.pilship.com/"),
    Carrier("yang-ming", "Yang Ming", "sea", "https://www.yangming.com/"),
    Carrier("zim", "ZIM", "sea", "https://www.zim.com/"),
    Carrier("hmm", "HMM", "sea", "https://www.hmm21.com/"),
    Carrier("gold-star", "Gold Star Line", "sea", "https://www.goldstarline.com/"),
    Carrier("wan-hai", "Wan Hai Lines", "sea", "https://www.wanhai.com/"),
    Carrier("ethiopian", "Ethiopian Airlines Cargo", "air", "https://cargo.ethiopianairlines.com/"),
    Carrier("emirates", "Emirates SkyCargo", "air", "https://www.skycargo.com/"),
    Carrier("qatar", "Qatar Airways Cargo", "air", "https://www.qrcargo.com/"),
    Carrier("turkish", "Turkish Cargo", "air", "https://www.turkishcargo.com/en/online-services/shipment-tracking"),
    Carrier("lufthansa", "Lufthansa Cargo", "air", "https://www.lufthansa-cargo.com/"),
    Carrier("kenya", "Kenya Airways Cargo", "air", "https://www.kenya-airways.com/"),
    Carrier("egyptair", "EgyptAir Cargo", "air", "https://www.egyptair.com/"),
    Carrier("saudia", "Saudia Cargo", "air", "https://www.saudiacargo.com/"),
    Carrier("air-china", "Air China Cargo", "air", "https://www.airchinacargo.com/"),
    Carrier("china-southern", "China Southern Cargo", "air", "https://www.csair.com/"),
]}

# IATA airline prefixes on air waybills.
AWB_PREFIXES = {"071": "ethiopian", "176": "emirates", "157": "qatar", "235": "turkish", "020": "lufthansa",
                "706": "kenya", "077": "egyptair", "065": "saudia", "999": "air-china", "784": "china-southern"}

# Container owner codes of the shipping lines (leased containers carry the leasing company's code instead).
CONTAINER_OWNERS = {
    "ESLU": "eslse",
    "MAEU": "maersk", "MSKU": "maersk", "MRKU": "maersk", "MRSU": "maersk",
    "MSCU": "msc", "MEDU": "msc", "MSDU": "msc",
    "CMAU": "cma-cgm", "CGMU": "cma-cgm", "APZU": "cma-cgm",
    "COSU": "cosco", "CBHU": "cosco", "CSNU": "cosco", "CCLU": "cosco",
    "HLXU": "hapag-lloyd", "HLBU": "hapag-lloyd", "HAMU": "hapag-lloyd",
    "ONEU": "one",
    "EGLV": "evergreen", "EMCU": "evergreen", "EISU": "evergreen",
    "OOLU": "oocl", "OOCU": "oocl",
    "PCIU": "pil",
    "YMLU": "yang-ming", "YMMU": "yang-ming",
    "ZIMU": "zim", "ZCSU": "zim",
    "HDMU": "hmm", "HMMU": "hmm",
    "GSLU": "gold-star",
    "WHLU": "wan-hai", "WHSU": "wan-hai",
}

# Bills of lading of the big lines usually start with the line's SCAC code.
BL_PREFIXES = {"MAEU": "maersk", "MEDU": "msc", "CMDU": "cma-cgm", "COSU": "cosco", "HLCU": "hapag-lloyd",
               "ONEY": "one", "EGLV": "evergreen", "OOLU": "oocl", "PCIU": "pil", "YMLU": "yang-ming",
               "ZIMU": "zim", "HDMU": "hmm", "GSLU": "gold-star"}


class TrackingError(ValueError):
    """The number cannot be a tracking number, or its check digit is wrong."""


@dataclass(frozen=True)
class TrackingNumber:
    number: str  # normalised: AWB as 071-12345675, others upper case without spaces
    kind: Kind
    carrier: Carrier | None


def container_check_digit(code: str) -> int:
    """ISO 6346 check digit for the first 10 characters (4 letters, 6 digits)."""
    values, value = {}, 10
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if value % 11 == 0:  # multiples of 11 are skipped
            value += 1
        values[letter] = value
        value += 1
    total = sum((values[ch] if ch.isalpha() else int(ch)) * 2 ** i for i, ch in enumerate(code[:10]))
    return total % 11 % 10


def identify(raw: str, carrier_id: str | None = None) -> TrackingNumber:
    """Recognise a tracking number. `carrier_id` is the user's choice and wins over the one recognised."""
    text = re.sub(r"[\s\-./]", "", raw or "").upper()
    if carrier_id is not None and carrier_id not in CARRIERS:
        raise TrackingError("Unknown carrier")
    chosen = CARRIERS.get(carrier_id) if carrier_id else None

    if re.fullmatch(r"\d{11}", text):
        prefix, serial = text[:3], text[3:]
        if int(serial[:7]) % 7 != int(serial[7]):
            raise TrackingError(f"{raw.strip()} looks like an air waybill, but its last digit does not check out. "
                                "Check the number on the air waybill.")
        carrier = chosen or CARRIERS.get(AWB_PREFIXES.get(prefix, ""))
        return TrackingNumber(f"{prefix}-{serial}", "awb", carrier)

    if re.fullmatch(r"[A-Z]{3}[UJZ]\d{7}", text):
        if container_check_digit(text) != int(text[10]):
            raise TrackingError(f"{raw.strip()} looks like a container number, but its check digit (the last digit) "
                                "does not match. Check the number on the container or the bill of lading.")
        carrier = chosen or CARRIERS.get(CONTAINER_OWNERS.get(text[:4], ""))
        return TrackingNumber(text, "container", carrier)

    if re.fullmatch(r"[A-Z0-9]{6,25}", text) and any(ch.isdigit() for ch in text):
        return TrackingNumber(text, "bill_of_lading", chosen or CARRIERS.get(BL_PREFIXES.get(text[:4], "")))
    raise TrackingError("Enter the air waybill, container or bill of lading number from the carrier "
                        "(6 to 25 letters and digits).")
