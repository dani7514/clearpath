"""Live shipment status from ShipsGo (https://api.shipsgo.com/docs/v2).

Registering a tracking number creates a ShipsGo shipment and costs one credit; reading it again later is free, so
ClearPath registers each number once and re-reads it when the shipping process is opened and the last read is stale.
ShipsGo's ocean and air shipments are turned into one small, provider-neutral LiveStatus.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

import httpx
from pydantic import BaseModel

BASE_URL = "https://api.shipsgo.com/v2"
PROVIDER = "ShipsGo"

# ClearPath carrier id -> ShipsGo SCAC (checked against GET /ocean/carriers: all ACTIVE).
OCEAN_SCAC = {"eslse": "ESLU", "maersk": "MAEU", "msc": "MSCU", "cma-cgm": "CMDU", "cosco": "COSU",
              "hapag-lloyd": "HLCU", "one": "ONEY", "evergreen": "EGLV", "oocl": "OOLU",
              # Checked against ShipsGo's carrier list (GET /ocean/carriers), all ACTIVE on 2026-12-15.
              "pil": "PCIU", "yang-ming": "YMLU", "zim": "ZIMU", "hmm": "HDMU", "gold-star": "GSLU", "wan-hai": "22AA"}

STATUS_LABELS = {
    "NEW": "Waiting for the first check", "INPROGRESS": "Waiting for the carrier's data",
    "BOOKED": "Booked", "LOADED": "Loaded", "SAILING": "At sea", "ARRIVED": "Arrived", "DISCHARGED": "Discharged",
    "EN_ROUTE": "In the air", "LANDED": "Landed", "DELIVERED": "Delivered",
    "UNTRACKED": "The carrier has no data for this number",
}
EVENT_LABELS = {
    # ocean
    "EMSH": "Empty container to shipper", "GTIN": "Gate in at the port", "LOAD": "Loaded on the vessel",
    "DEPA": "Vessel departed", "ARRV": "Vessel arrived", "DISC": "Discharged", "GTOT": "Gate out",
    "EMRT": "Empty container returned",
    # air
    "RCS": "Received from the shipper", "MAN": "Manifested", "DEP": "Flight departed", "ARR": "Flight arrived",
    "RCF": "Received from the flight", "DLV": "Delivered",
}


class LiveEvent(BaseModel):
    code: str
    label: str
    place: str | None = None
    country: str | None = None  # 2-letter code
    at: datetime | None = None
    actual: bool  # False: the carrier's estimate
    transport: str | None = None  # vessel and voyage, or flight


class LiveStatus(BaseModel):
    provider: str = PROVIDER
    status: str
    status_label: str
    origin: str | None = None
    destination: str | None = None
    eta: datetime | None = None
    events: list[LiveEvent] = []
    checked_at: datetime | None = None  # when ClearPath last read it
    error: str | None = None


class LiveTrackingError(Exception):
    def __init__(self, message: str, *, retry: bool = True):
        super().__init__(message)
        self.message, self.retry = message, retry


def _place(location: dict | None) -> tuple[str | None, str | None]:
    if not location:
        return None, None
    country = (location.get("country") or {})
    name = location.get("name")
    return (f"{name}, {country['name']}" if name and country.get("name") else name), country.get("code")


def _time(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value) if value else None
    except ValueError:
        return None


def parse_ocean(shipment: dict, number: str) -> LiveStatus:
    containers = shipment.get("containers") or []
    container = next((c for c in containers if c.get("number") == number), containers[0] if containers else None)
    events = []
    for move in (container or {}).get("movements") or []:
        place, country = _place(move.get("location"))
        vessel = (move.get("vessel") or {}).get("name")
        events.append(LiveEvent(
            code=move.get("event", ""), label=EVENT_LABELS.get(move.get("event", ""), move.get("event", "")),
            place=place, country=country, at=_time(move.get("timestamp")), actual=move.get("status") == "ACT",
            transport=" ".join(filter(None, [vessel, move.get("voyage")])) or None,
        ))
    route = shipment.get("route") or {}
    loading, discharge = route.get("port_of_loading") or {}, route.get("port_of_discharge") or {}
    status = shipment.get("status") or "NEW"
    return LiveStatus(
        status=status, status_label=STATUS_LABELS.get(status, status),
        origin=_place(loading.get("location"))[0], destination=_place(discharge.get("location"))[0],
        eta=_time(discharge.get("date_of_discharge_predicted") or discharge.get("date_of_discharge")),
        events=events,
    )


def parse_air(shipment: dict) -> LiveStatus:
    events = []
    for move in shipment.get("movements") or []:
        place, country = _place(move.get("location"))
        events.append(LiveEvent(
            code=move.get("event", ""), label=EVENT_LABELS.get(move.get("event", ""), move.get("event", "")),
            place=place, country=country, at=_time(move.get("timestamp")), actual=move.get("status") == "ACT",
            transport=move.get("flight"),
        ))
    route = shipment.get("route") or {}
    origin, destination = route.get("origin") or {}, route.get("destination") or {}
    status = shipment.get("status") or "NEW"
    return LiveStatus(
        status=status, status_label=STATUS_LABELS.get(status, status),
        origin=_place(origin.get("location"))[0], destination=_place(destination.get("location"))[0],
        eta=_time(destination.get("date_of_rcf")), events=events,
    )


Kind = Literal["awb", "container", "bill_of_lading"]


class ShipsGoClient:
    def __init__(self, token: str, *, http: httpx.Client | None = None, timeout: float = 20.0):
        self.http = http or httpx.Client(base_url=BASE_URL, timeout=timeout)
        self.headers = {"X-Shipsgo-User-Token": token, "Accept": "application/json"}

    def _call(self, method: str, path: str, **kwargs) -> tuple[int, dict]:
        try:
            response = self.http.request(method, path, headers=self.headers, **kwargs)
        except httpx.HTTPError as error:
            raise LiveTrackingError("ShipsGo could not be reached. Try again later.") from error
        try:
            body = response.json()
        except ValueError:
            body = {}
        code = response.status_code
        if code in (401, 403):
            raise LiveTrackingError("The ShipsGo API token is missing or invalid.", retry=False)
        if code == 402:
            raise LiveTrackingError("The ShipsGo account has no credits left.", retry=False)
        if code == 429:
            raise LiveTrackingError("ShipsGo is rate-limiting requests. Try again in a minute.")
        if code >= 500:
            raise LiveTrackingError("ShipsGo had a problem. Try again later.")
        return code, body

    def register(self, kind: Kind, number: str, carrier_id: str | None = None) -> str:
        """Create the ShipsGo shipment (1 credit) and return its id; an existing one is reused for free."""
        if kind == "awb":
            path, body = "/air/shipments", {"awb_number": number}
        else:
            path = "/ocean/shipments"
            body = {"container_number": number} if kind == "container" else {"booking_number": number}
            if carrier_id in OCEAN_SCAC:
                body["carrier"] = OCEAN_SCAC[carrier_id]
        code, data = self._call("POST", path, json=body)
        if code in (200, 201, 409) and (data.get("shipment") or {}).get("id") is not None:
            return str(data["shipment"]["id"])
        message = data.get("message") or f"HTTP {code}"
        raise LiveTrackingError(f"ShipsGo did not accept this number ({message}).", retry=False)

    def status(self, kind: Kind, shipment_id: str, number: str) -> LiveStatus:
        path = f"/{'air' if kind == 'awb' else 'ocean'}/shipments/{shipment_id}"
        code, data = self._call("GET", path)
        if code == 404:
            raise LiveTrackingError("ShipsGo no longer has this shipment.", retry=False)
        shipment = data.get("shipment")
        if code != 200 or not isinstance(shipment, dict):
            raise LiveTrackingError(f"Unexpected answer from ShipsGo (HTTP {code}).")
        return parse_air(shipment) if kind == "awb" else parse_ocean(shipment, number)


# --- what the events mean for ClearPath's shipping process --------------------------------------------------------


def stages_reached(kind: Kind, live: LiveStatus) -> dict[str, tuple[datetime, str]]:
    """Process stages the carrier's actual events show as done: stage id -> (when, note).

    Conservative on purpose: "dispatch" once the goods actually left; "arrival" once they actually reached Ethiopia
    (air: received at the destination airport in Ethiopia; sea: discharged or gated out at a place in Ethiopia, such
    as a dry port on a through bill of lading). Discharge at Djibouti alone does not finish the arrival stage.
    """
    reached: dict[str, tuple[datetime, str]] = {}
    actual = [e for e in live.events if e.actual and e.at is not None]
    departed = next((e for e in actual if e.code in ("DEPA", "DEP")), None)
    if departed:
        reached["dispatch"] = (departed.at, f"{departed.label} from {departed.place or 'origin'} ({PROVIDER})")
    in_ethiopia = [e for e in actual if e.country == "ET" and e.code in ("RCF", "DLV", "ARR", "DISC", "GTOT")]
    if in_ethiopia:
        event = in_ethiopia[0]
        reached["arrival"] = (event.at, f"{event.label} at {event.place or 'destination'} ({PROVIDER})")
    return reached
