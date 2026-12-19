"""Live tracking through ShipsGo, against a fake ShipsGo (httpx.MockTransport): no real calls, no credits."""

import json

import httpx
import pytest

from clearpath.config import get_settings
from clearpath.live_tracking import BASE_URL, LiveTrackingError, ShipsGoClient, parse_air, parse_ocean, stages_reached


def place(code, name, country, country_name):
    return {"code": code, "name": name, "timezone": "UTC", "country": {"code": country, "name": country_name}}


SHANGHAI = place("CNSHA", "SHANGHAI", "CN", "China")
DJIBOUTI = place("DJJIB", "DJIBOUTI", "DJ", "Djibouti")
MODJO = place("ETMOJ", "MODJO", "ET", "Ethiopia")


def move(event, status, location, timestamp, vessel=None):
    return {"event": event, "status": status, "location": location, "timestamp": timestamp,
            "vessel": {"name": vessel, "imo": 1} if vessel else None, "voyage": "V1" if vessel else None}


OCEAN = {
    "id": 501, "container_number": "ESLU2046176", "carrier": {"scac": "ESLU", "name": "ETHIOPIAN SHIPPING LINE"},
    "status": "SAILING",
    "route": {
        "port_of_loading": {"location": SHANGHAI, "date_of_loading": "2026-11-20T10:00:00+08:00"},
        "port_of_discharge": {"location": DJIBOUTI, "date_of_discharge": "2026-12-12T08:00:00+03:00",
                              "date_of_discharge_predicted": "2026-12-14T08:00:00+03:00"},
    },
    "containers": [
        {"number": "OTHER0000000", "movements": []},
        {"number": "ESLU2046176", "movements": [
            move("GTIN", "ACT", SHANGHAI, "2026-11-18T09:00:00+08:00"),
            move("LOAD", "ACT", SHANGHAI, "2026-11-20T10:00:00+08:00", "ABAY WENZ"),
            move("DEPA", "ACT", SHANGHAI, "2026-11-21T06:00:00+08:00", "ABAY WENZ"),
            move("DISC", "EST", DJIBOUTI, "2026-12-14T08:00:00+03:00", "ABAY WENZ"),
            move("GTOT", "EST", MODJO, "2026-12-20T08:00:00+03:00"),
        ]},
    ],
}

BOLE = {"iata": "ADD", "name": "Addis Ababa Bole International Airport", "country": {"code": "ET", "name": "Ethiopia"}}
CANTON = {"iata": "CAN", "name": "Guangzhou Baiyun International Airport", "country": {"code": "CN", "name": "China"}}
AIR = {
    "id": 77, "awb_number": "071-40526183", "airline": {"iata": "ET", "name": "ETHIOPIAN AIRLINES"},
    "status": "LANDED",
    "route": {"origin": {"location": CANTON}, "destination": {"location": BOLE,
                                                             "date_of_rcf": "2026-12-03T07:00:00+03:00"}},
    "movements": [
        {"event": "RCS", "status": "ACT", "location": CANTON, "flight": None, "timestamp": "2026-12-01T18:00:00+08:00"},
        {"event": "DEP", "status": "ACT", "location": CANTON, "flight": "ET607", "timestamp": "2026-12-02T23:50:00+08:00"},
        {"event": "ARR", "status": "ACT", "location": BOLE, "flight": "ET607", "timestamp": "2026-12-03T05:40:00+03:00"},
        {"event": "RCF", "status": "ACT", "location": BOLE, "flight": "ET607", "timestamp": "2026-12-03T07:00:00+03:00"},
    ],
}


class FakeShipsGo:
    """Answers like the ShipsGo v2 API and records the calls (POSTs are the ones that cost credits)."""

    def __init__(self, *, credits=10, refuse=None):
        self.calls: list[tuple[str, str, dict | None]] = []
        self.credits, self.refuse = credits, refuse
        self.created: dict[str, int] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, request.url.path, body))
        if request.headers.get("X-Shipsgo-User-Token") != "test-token":
            return httpx.Response(401, json={"message": "TOKEN_INVALID"})
        path = request.url.path.removeprefix("/v2")
        if request.method == "POST":
            number = body.get("awb_number") or body.get("container_number") or body.get("booking_number")
            if self.refuse and number == self.refuse:
                return httpx.Response(422, json={"message": "INVALID_NUMBER"})
            if number in self.created:
                return httpx.Response(409, json={"message": "ALREADY_EXISTS", "shipment": {"id": self.created[number]}})
            if self.credits == 0:
                return httpx.Response(402, json={"message": "NOT_ENOUGH_CREDITS"})
            self.credits -= 1
            self.created[number] = 77 if path.startswith("/air") else 501
            return httpx.Response(200, json={"message": "SUCCESS", "shipment": {"id": self.created[number]}})
        if path == "/air/shipments/77":
            return httpx.Response(200, json={"message": "SUCCESS", "shipment": AIR})
        if path == "/ocean/shipments/501":
            return httpx.Response(200, json={"message": "SUCCESS", "shipment": OCEAN})
        return httpx.Response(404, json={"message": "NOT_FOUND"})

    def posts(self):
        return [call for call in self.calls if call[0] == "POST"]


def client_for(fake, token="test-token"):
    return ShipsGoClient(token, http=httpx.Client(base_url=BASE_URL, transport=httpx.MockTransport(fake)))


# --- parsing -----------------------------------------------------------------------------------------------------


def test_parse_ocean_reads_the_tracked_container_and_predicted_eta():
    live = parse_ocean(OCEAN, "ESLU2046176")
    assert (live.status, live.status_label) == ("SAILING", "At sea")
    assert (live.origin, live.destination) == ("SHANGHAI, China", "DJIBOUTI, Djibouti")
    assert live.eta.isoformat() == "2026-12-14T08:00:00+03:00"  # the prediction beats the schedule
    assert [(e.code, e.actual) for e in live.events] == [
        ("GTIN", True), ("LOAD", True), ("DEPA", True), ("DISC", False), ("GTOT", False)]
    assert live.events[2].label == "Vessel departed" and live.events[2].transport == "ABAY WENZ V1"


def test_parse_air():
    live = parse_air(AIR)
    assert (live.status_label, live.destination) == ("Landed", "Addis Ababa Bole International Airport, Ethiopia")
    assert [e.label for e in live.events][-1] == "Received from the flight"
    assert live.events[1].transport == "ET607"


def test_stages_reached_only_from_actual_events_and_arrival_only_in_ethiopia():
    ocean = stages_reached("container", parse_ocean(OCEAN, "ESLU2046176"))
    assert list(ocean) == ["dispatch"]  # departed; discharge at Djibouti and Modjo are only estimates
    assert "SHANGHAI" in ocean["dispatch"][1] and "ShipsGo" in ocean["dispatch"][1]

    air = stages_reached("awb", parse_air(AIR))
    assert set(air) == {"dispatch", "arrival"}
    assert str(air["arrival"][0].date()) == "2026-12-03"


# --- client ------------------------------------------------------------------------------------------------------


def test_register_sends_the_right_number_and_reuses_existing_shipments():
    fake = FakeShipsGo()
    client = client_for(fake)
    assert client.register("container", "ESLU2046176", "eslse") == "501"
    assert client.register("awb", "071-40526183") == "77"
    assert client.register("awb", "071-40526183") == "77"  # 409 ALREADY_EXISTS: no second credit
    assert [call[2] for call in fake.posts()] == [
        {"container_number": "ESLU2046176", "carrier": "ESLU"}, {"awb_number": "071-40526183"},
        {"awb_number": "071-40526183"}]
    assert fake.credits == 8


@pytest.mark.parametrize(("fake", "token", "message", "retry"), [
    (FakeShipsGo(credits=0), "test-token", "no credits", False),
    (FakeShipsGo(), "wrong", "token", False),
    (FakeShipsGo(refuse="071-40526183"), "test-token", "did not accept", False),
])
def test_register_errors(fake, token, message, retry):
    with pytest.raises(LiveTrackingError) as raised:
        client_for(fake, token).register("awb", "071-40526183")
    assert message in raised.value.message and raised.value.retry is retry


# --- API -----------------------------------------------------------------------------------------------------------


@pytest.fixture
def shipment(client):
    from clearpath.main import get_extractor
    from tests.test_extraction import StubExtractor, upload_invoice

    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor()
    shipment_id, document_id = upload_invoice(client)
    base = f"/shipments/{shipment_id}/documents/{document_id}"
    client.post(f"{base}/extract")
    return base


def live_on(client, fake, monkeypatch, limit=5):
    from clearpath.main import get_live_client

    monkeypatch.setenv("LIVE_TRACKING_DAILY_LIMIT", str(limit))
    get_settings.cache_clear()
    client.app.dependency_overrides[get_live_client] = lambda: client_for(fake)


def test_live_tracking_off_by_default_costs_nothing(client, shipment):
    process = client.post(f"{shipment}/process/tracking", json={"number": "071-40526183"}).json()
    assert process["tracking"][0]["live"] is None
    assert client.post(f"{shipment}/process/tracking/refresh").json()["tracking"][0]["live"] is None


def test_live_tracking_registers_reads_and_ticks_stages(client, shipment, monkeypatch):
    fake = FakeShipsGo()
    live_on(client, fake, monkeypatch)

    process = client.post(f"{shipment}/process/tracking", json={"number": "071 4052 6183"}).json()
    live = process["tracking"][0]["live"]
    assert (live["provider"], live["status_label"], live["error"]) == ("ShipsGo", "Landed", None)
    assert len(live["events"]) == 4 and live["checked_at"]
    stages = {s["id"]: s for s in process["stages"]}
    assert stages["arrival"]["status"] == "done" and stages["arrival"]["done_on"] == "2026-12-03"
    assert "Flight arrived at Addis Ababa" in stages["arrival"]["note"]  # the first actual event in Ethiopia

    # Fresh: refresh reads nothing; force reads again (free); nothing is registered twice.
    client.post(f"{shipment}/process/tracking/refresh")
    assert [m for m, *_ in fake.calls] == ["POST", "GET"]
    client.post(f"{shipment}/process/tracking/refresh?force=true")
    assert [m for m, *_ in fake.calls] == ["POST", "GET", "GET"]

    process = client.delete(f"{shipment}/process/tracking/071-40526183").json()
    assert process["tracking"] == []


def test_users_own_stage_is_never_overwritten(client, shipment, monkeypatch):
    live_on(client, FakeShipsGo(), monkeypatch)
    client.put(f"{shipment}/process/stages/dispatch", json={"done_on": "2026-11-30", "note": "my note"})
    process = client.post(f"{shipment}/process/tracking", json={"number": "ESLU2046176"}).json()
    dispatch = next(s for s in process["stages"] if s["id"] == "dispatch")
    assert (dispatch["done_on"], dispatch["note"]) == ("2026-11-30", "my note")


def test_bill_of_lading_waits_for_its_carrier_and_daily_limit_holds(client, shipment, monkeypatch):
    fake = FakeShipsGo()
    live_on(client, fake, monkeypatch, limit=1)

    process = client.post(f"{shipment}/process/tracking", json={"number": "ESL/ADD/2026/0042"}).json()
    assert process["tracking"][0]["live"] is None and fake.posts() == []  # no carrier: no credit spent

    client.post(f"{shipment}/process/tracking", json={"number": "ESLU2046176"})
    assert len(fake.posts()) == 1

    process = client.post(f"{shipment}/process/tracking", json={"number": "ESLADD20260042", "carrier": "eslse"}).json()
    assert len(fake.posts()) == 1  # the daily limit of 1 is used up
    held = next(t for t in process["tracking"] if t["number"] == "ESLADD20260042")
    assert "limit" in held["live"]["error"]


def test_tracking_without_an_invoice(client, monkeypatch):
    """The Track shipment page: a shipment with no documents, only tracking numbers."""
    fake = FakeShipsGo()
    shipment_id = client.post("/shipments", json={"reference": "Tracking"}).json()["id"]
    base = f"/shipments/{shipment_id}/tracking"
    assert client.get(base).json() == {"tracking": [], "live_tracking": False}
    assert client.post(base, json={"number": "071 4052 6183"}).json()["tracking"][0]["live"] is None

    live_on(client, fake, monkeypatch)
    listed = client.post(base, json={"number": "ESLU2046176"}).json()
    assert listed["live_tracking"] is True
    assert [t["number"] for t in listed["tracking"]] == ["071-40526183", "ESLU2046176"]
    container = listed["tracking"][1]
    assert (container["kind"], container["live"]["status_label"]) == ("container", "At sea")

    refreshed = client.post(f"{base}/refresh").json()  # registers the air waybill added while live was off
    assert refreshed["tracking"][0]["live"]["status_label"] == "Landed"

    assert client.post(base, json={"number": "not a number"}).status_code == 422
    assert [t["number"] for t in client.delete(f"{base}/ESLU2046176").json()["tracking"]] == ["071-40526183"]
    assert client.get("/shipments/no-such-shipment/tracking").status_code == 404
