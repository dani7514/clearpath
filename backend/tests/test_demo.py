"""Public demo mode: only the sample invoices, and AI results reused for repeat uploads."""

import pytest

from clearpath.config import get_settings


@pytest.fixture
def demo(client, tmp_path, monkeypatch, knowledge_for_api):
    from clearpath.main import get_classifier, get_extractor, sample_fingerprints
    from tests.test_classification import StubClassifier
    from tests.test_extraction import StubExtractor

    samples = tmp_path / "samples"
    samples.mkdir()
    (samples / "sample.pdf").write_bytes(b"%PDF-1.4 sample")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("SAMPLES_DIR", str(samples))
    get_settings.cache_clear()
    sample_fingerprints.cache_clear()

    extractor, classifier = CountingExtractor(StubExtractor()), StubClassifier(knowledge_for_api)
    client.app.dependency_overrides[get_extractor] = lambda: extractor
    client.app.dependency_overrides[get_classifier] = lambda: classifier
    yield client, extractor, classifier
    sample_fingerprints.cache_clear()


class CountingExtractor:
    def __init__(self, inner):
        self.inner, self.model, self.calls = inner, inner.model, 0

    def extract(self, path, content_type):
        self.calls += 1
        return self.inner.extract(path, content_type)


def upload(client, content: bytes):
    shipment = client.post("/shipments", json={}).json()
    return shipment["id"], client.post(
        f"/shipments/{shipment['id']}/documents", files={"file": ("x.pdf", content, "application/pdf")}
    )


def test_demo_accepts_only_the_sample_files(demo):
    client, _, _ = demo
    assert client.get("/health").json()["demo_mode"] is True
    _, response = upload(client, b"%PDF-1.4 a real invoice")
    assert response.status_code == 403 and "sample invoices" in response.json()["detail"]
    _, response = upload(client, b"%PDF-1.4 sample")
    assert response.status_code == 201


def test_demo_reuses_ai_results_for_the_same_sample(demo):
    client, extractor, classifier = demo
    results = []
    for _ in range(2):
        shipment_id, response = upload(client, b"%PDF-1.4 sample")
        base = f"/shipments/{shipment_id}/documents/{response.json()['id']}"
        assert client.post(f"{base}/extract").status_code == 200
        classified = client.post(f"{base}/classify")
        assert classified.status_code == 200
        results.append(classified.json())
        assert client.post(f"{base}/estimate").status_code == 200

    assert extractor.calls == 1  # the second upload reused the first reading
    lines = len(results[0])
    assert len(classifier.seen) == lines  # and its classifications
    assert [r["result"]["hs_code"] for r in results[1]] == [r["result"]["hs_code"] for r in results[0]]


def test_without_demo_mode_every_upload_calls_the_model(client, knowledge_for_api):
    from clearpath.main import get_extractor
    from tests.test_extraction import StubExtractor

    extractor = CountingExtractor(StubExtractor())
    client.app.dependency_overrides[get_extractor] = lambda: extractor
    for _ in range(2):
        shipment_id, response = upload(client, b"%PDF-1.4 sample")
        client.post(f"/shipments/{shipment_id}/documents/{response.json()['id']}/extract")
    assert extractor.calls == 2


def test_without_demo_mode_a_real_invoice_is_read(client, knowledge_for_api):
    from clearpath.main import get_extractor
    from tests.test_extraction import StubExtractor

    extractor = CountingExtractor(StubExtractor())
    client.app.dependency_overrides[get_extractor] = lambda: extractor
    shipment_id, response = upload(client, b"%PDF-1.4 a real invoice")
    assert response.status_code == 201
    assert client.post(f"/shipments/{shipment_id}/documents/{response.json()['id']}/extract").status_code == 200
    assert extractor.calls == 1


def test_fresh_database_gets_reference_data(session_factory):
    from clearpath.reference import load_if_empty

    with session_factory() as session:
        assert load_if_empty(session) is None  # already loaded by the fixture


def test_empty_database_is_loaded_once():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from clearpath.db import init_db
    from clearpath.reference import load_if_empty
    from tests.conftest import FIXTURES

    engine = create_engine("sqlite://")
    init_db(engine)
    with Session(engine) as session:
        counts = load_if_empty(session, FIXTURES)
        assert counts and counts["tariff_lines"] > 0
        assert load_if_empty(session, FIXTURES) is None


@pytest.mark.parametrize("given", ["postgres://u:p@h:5432/d", "postgresql://u:p@h:5432/d",
                                   "postgresql+psycopg://u:p@h:5432/d"])
def test_database_url_from_hosts_gets_the_driver(monkeypatch, given):
    from clearpath.config import Settings

    monkeypatch.setenv("DATABASE_URL", given)
    assert Settings().database_url == "postgresql+psycopg://u:p@h:5432/d"


@pytest.mark.parametrize("demo_mode", ["true", "false"])
def test_demo_replays_the_saved_results_for_the_real_samples(client, monkeypatch, knowledge_for_api, demo_mode):
    """The shipped data/demo/results.json answers every sample without calling the AI."""
    from pathlib import Path

    from clearpath.config import DEMO_RESULTS, SAMPLES_DIR
    from clearpath.main import get_classifier, get_extractor, sample_fingerprints, saved_demo_results

    class NoAI:
        model = "none"

        def extract(self, *args):
            raise AssertionError("the AI was called")

        classify = extract

    monkeypatch.setenv("DEMO_MODE", demo_mode)  # the samples never use the AI quota, demo or not
    get_settings.cache_clear()
    sample_fingerprints.cache_clear()
    saved_demo_results.cache_clear()
    client.app.dependency_overrides[get_extractor] = lambda: NoAI()
    client.app.dependency_overrides[get_classifier] = lambda: NoAI()

    saved = saved_demo_results(DEMO_RESULTS)
    for path in sorted(Path(SAMPLES_DIR).glob("*.pdf")):
        shipment_id, response = upload(client, path.read_bytes())
        base = f"/shipments/{shipment_id}/documents/{response.json()['id']}"
        extraction = client.post(f"{base}/extract").json()
        classified = client.post(f"{base}/classify").json()
        assert len(classified) == len(extraction["data"]["line_items"]) > 0
        assert all(line["result"] for line in classified), path.name
        expected = next(entry for entry in saved.values() if entry["filename"] == path.name)
        assert [line["result"]["hs_code"] for line in classified] == [
            c["hs_code"] for c in expected["classifications"]]
    assert len(saved) == len(list(Path(SAMPLES_DIR).glob("*.pdf")))  # one saved result per sample, no strays
