"""Plans paid by Telebirr transfer: reading the public receipt, the checks, once-only use, and admin review."""

from datetime import datetime, timedelta

import pytest

from clearpath.config import get_settings
from clearpath.telebirr import EAT, ReceiptNotFound, ReceiptUnavailable, get_receipt_fetcher, parse_receipt


def receipt_page(receipt_no="CHQ0FJ403O", to_number="2519****5678", to_name="Daniel Example", status="Completed",
                 amount="1,000.00", when=None, status_in_label_cell=False):
    when = when or datetime.now(EAT) - timedelta(hours=1)
    day = when.strftime("%d-%m-%Y %H:%M:%S")
    status_row = (f"<tr><td>የክፍያው ሁኔታ/transaction status {status}</td></tr>" if status_in_label_cell
                  else f"<tr><td>የክፍያው ሁኔታ/transaction status</td><td>{status}</td></tr>")
    return f"""<html><body><table>
<tr><td class="receipttableTd">የከፋይ ስም/Payer Name</td><td class="receipttableTd">Amina Bekele</td></tr>
<tr><td>የከፋይ ቴሌብር ቁ./Payer telebirr no.</td><td>2519****1111</td></tr>
<tr><td>የገንዘብ ተቀባይ ስም/Credited Party name</td><td>{to_name}</td></tr>
<tr><td>የገንዘብ ተቀባይ ቴሌብር ቁ./Credited party account no</td><td>{to_number}</td></tr>
{status_row}
</table><table>
<tr><td colspan="3">የክፍያ ዝርዝር/ Invoice details</td></tr>
<tr><td>የክፍያ ቁጥር/Invoice No.</td><td>የክፍያ ቀን/Payment date</td><td>የተከፈለው መጠን/Settled Amount</td></tr>
<tr><td class="receipttableTd receipttableTd2">{receipt_no}</td><td class="receipttableTd receipttableTd2">{day}</td>
<td class="receipttableTd receipttableTd2">{amount} Birr</td></tr>
<tr><td>ጠቅላላ የተከፈለ/Total Paid Amount</td><td>{amount} Birr</td></tr>
</table></body></html>"""


class FakeSite:
    def __init__(self):
        self.pages: dict[str, str] = {}
        self.down = False

    def __call__(self, receipt_no):
        if self.down:
            raise ReceiptUnavailable("the receipt site answered 403")
        return parse_receipt(self.pages.get(receipt_no, "<p>This request is not correct</p>"))


@pytest.fixture
def site(client, monkeypatch):
    monkeypatch.setenv("TELEBIRR_NUMBER", "0912345678")
    monkeypatch.setenv("TELEBIRR_NAME", "Daniel Example")
    monkeypatch.setenv("ADMIN_EMAILS", '["boss@example.com"]')
    get_settings.cache_clear()
    fake = FakeSite()
    client.app.dependency_overrides[get_receipt_fetcher] = lambda: fake
    yield fake
    client.app.dependency_overrides.pop(get_receipt_fetcher, None)


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def sign_up(client, email="amina@example.com"):
    return client.post("/auth/signup", json={"email": email, "password": "correct horse 1"}).json()


def pay(client, token, receipt_no="CHQ0FJ403O", plan="monthly"):
    return client.post("/billing/telebirr", json={"plan": plan, "receipt_no": receipt_no}, headers=auth(token))


def test_parse_receipt():
    r = parse_receipt(receipt_page())
    assert r.receipt_no == "CHQ0FJ403O" and r.payer_name == "Amina Bekele"
    assert r.credited_name == "Daniel Example" and r.credited_number == "2519****5678"
    assert r.status == "Completed" and str(r.settled) == "1000.00" and str(r.total) == "1000.00"
    assert r.paid_at is not None
    with pytest.raises(ReceiptNotFound):
        parse_receipt("<html>This request is not correct</html>")


def test_status_in_the_same_cell_as_its_label():
    """The real receipt puts "transaction status Completed" in one cell, followed by the invoice table."""
    r = parse_receipt(receipt_page(status_in_label_cell=True))
    assert r.status == "Completed" and str(r.settled) == "1000.00"


def test_fetch_retries_when_the_site_is_slow(monkeypatch):
    import httpx

    from clearpath import telebirr

    calls = []

    def flaky_get(url, headers, timeout):
        calls.append(url)
        if len(calls) < 3:
            raise httpx.ReadTimeout("slow")
        return httpx.Response(200, text=receipt_page())

    monkeypatch.setattr(telebirr.httpx, "get", flaky_get)
    assert telebirr.fetch_receipt("CHQ0FJ403O").status == "Completed" and len(calls) == 3

    monkeypatch.setattr(telebirr.httpx, "get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectTimeout("down")))
    with pytest.raises(ReceiptUnavailable, match="ConnectTimeout"):
        telebirr.fetch_receipt("CHQ0FJ403O")


def test_off_without_a_number(client):
    assert client.get("/billing/plans").json()["telebirr"] is None
    token = sign_up(client)["token"]
    assert pay(client, token).status_code == 503


def test_a_good_receipt_extends_the_plan_once(client, site):
    plans = client.get("/billing/plans").json()
    assert plans["telebirr"] == {"number": "0912345678", "name": "Daniel Example"}
    account = sign_up(client)
    trial_end = datetime.fromisoformat(account["user"]["trial_ends_at"])
    site.pages["CHQ0FJ403O"] = receipt_page()
    done = pay(client, account["token"], receipt_no=" chq0fj403o ")
    assert done.status_code == 201, done.text
    body = done.json()
    assert body["status"] == "paid" and body["user"]["plan"] == "paid"
    assert abs(datetime.fromisoformat(body["user"]["paid_until"]) - trial_end - timedelta(days=30)) < timedelta(seconds=5)
    assert body["payer_name"] == "Amina Bekele"

    again = pay(client, account["token"])
    assert again.status_code == 409
    other = sign_up(client, email="other@example.com")["token"]
    assert pay(client, other).status_code == 409  # a receipt counts for one account only


@pytest.mark.parametrize("change, message", [
    ({"to_number": "2519****9999"}, "different Telebirr number"),
    ({"amount": "500.00"}, "500.00 Birr was paid"),
    ({"status": "Failed"}, "not completed"),
])
def test_bad_receipts_are_refused(client, site, change, message):
    token = sign_up(client)["token"]
    site.pages["CHQ0FJ403O"] = receipt_page(**change)
    refused = pay(client, token)
    assert refused.status_code == 422 and message in refused.json()["detail"]
    assert client.get("/auth/me", headers=auth(token)).json()["plan"] == "trial"


def test_unknown_or_malformed_numbers(client, site):
    token = sign_up(client)["token"]
    assert pay(client, token, receipt_no="ZZZ9999999").status_code == 422
    assert "doesn't look like" in pay(client, token, receipt_no="abc-12").json()["detail"]


@pytest.mark.parametrize("change", [{"when": datetime.now(EAT) - timedelta(days=10)}, {"to_name": "Someone Else"}])
def test_doubtful_receipts_wait_for_an_admin(client, site, change):
    token = sign_up(client)["token"]
    site.pages["CHQ0FJ403O"] = receipt_page(**change)
    body = pay(client, token).json()
    assert body["status"] == "review" and body["user"]["plan"] == "trial"


def test_admin_approves_when_the_site_is_unreachable(client, site):
    site.down = True
    token = sign_up(client)["token"]
    body = pay(client, token, plan="yearly").json()
    assert body["status"] == "review" and "403" in body["note"]
    assert [p["status"] for p in client.get("/billing/telebirr", headers=auth(token)).json()] == ["review"]

    assert client.get("/admin/telebirr", headers=auth(token)).status_code == 403
    admin = sign_up(client, email="Boss@example.com")
    assert admin["user"]["is_admin"] is True
    queue = client.get("/admin/telebirr", headers=auth(admin["token"])).json()
    assert [(p["email"], p["status"], p["plan"]) for p in queue] == [("amina@example.com", "review", "yearly")]

    approved = client.post(f"/admin/telebirr/{queue[0]['id']}", json={"approve": True}, headers=auth(admin["token"]))
    assert approved.json()["status"] == "paid"
    me = client.get("/auth/me", headers=auth(token)).json()
    assert me["plan"] == "paid" and me["days_left"] >= 365
    assert client.post(f"/admin/telebirr/{queue[0]['id']}", json={"approve": False},
                       headers=auth(admin["token"])).status_code == 409


def test_admin_rejects(client, site):
    site.down = True
    token = sign_up(client)["token"]
    pid = pay(client, token).json()["id"]
    admin = sign_up(client, email="boss@example.com")["token"]
    assert client.post(f"/admin/telebirr/{pid}", json={"approve": False}, headers=auth(admin)).json()["status"] == "rejected"
    assert client.get("/auth/me", headers=auth(token)).json()["plan"] == "trial"


@pytest.mark.parametrize("value", ["boss@example.com", " Boss@Example.com ", '["boss@example.com"]',
                                   "other@example.com, boss@example.com", "'boss@example.com'"])
def test_admin_emails_accepts_plain_and_json(monkeypatch, value):
    monkeypatch.setenv("ADMIN_EMAILS", value)
    get_settings.cache_clear()
    assert "boss@example.com" in get_settings().admin_email_set()


def test_entering_a_waiting_number_again_checks_it_again(client, site):
    site.down = True
    token = sign_up(client)["token"]
    assert pay(client, token).json()["status"] == "review"

    still = pay(client, token)  # site still down: same answer, nothing new stored
    assert still.status_code == 201 and still.json()["status"] == "review"

    site.down = False
    site.pages["CHQ0FJ403O"] = receipt_page()
    done = pay(client, token)
    assert done.json()["status"] == "paid" and done.json()["user"]["plan"] == "paid"
    assert "checked again" in done.json()["note"]
    paid_until = done.json()["user"]["paid_until"]

    again = pay(client, token)
    assert again.status_code == 409 and "already confirmed" in again.json()["detail"]
    assert client.get("/auth/me", headers=auth(token)).json()["paid_until"] == paid_until

    other = sign_up(client, email="other@example.com")["token"]
    assert "already been used" in pay(client, other).json()["detail"]


def test_a_waiting_number_from_someone_else_is_not_rechecked(client, site):
    site.down = True
    token = sign_up(client)["token"]
    pay(client, token)
    site.down = False
    site.pages["CHQ0FJ403O"] = receipt_page()
    other = sign_up(client, email="other@example.com")["token"]
    assert pay(client, other).status_code == 409
    assert client.get("/auth/me", headers=auth(other)).json()["plan"] == "trial"
