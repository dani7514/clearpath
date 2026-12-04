from types import SimpleNamespace

import pytest
from google.genai import types as genai_types

from clearpath.classification import (
    AgentRun,
    ClassificationError,
    ClaudeClassifier,
    GeminiClassifier,
    build_prompt,
)
from clearpath.knowledge import TariffKnowledge, tokenize

from tests.conftest import FIXTURES


@pytest.fixture(scope="module")
def knowledge() -> TariffKnowledge:
    return TariffKnowledge(FIXTURES)


SUBMISSION = {
    "hs_code": "8517.13.90",
    "confidence": "high",
    "reasoning": "Smartphones are telephones for cellular networks (heading 85.17, GRI 1).",
    "alternatives": [
        {"hs_code": "85171310", "reason_rejected": "Only for CKD/SKD kits"},
        {"hs_code": "99999999", "reason_rejected": "not a real code"},
    ],
    "questions": [],
}


# --- knowledge --------------------------------------------------------------


def test_tokenize_singularises_and_drops_stopwords():
    assert tokenize("Telephones for the cellular networks") == ["telephone", "cellular", "network"]


def test_search_finds_heading_by_tariff_wording(knowledge):
    assert knowledge.search_headings("telephones cellular networks")[0][0] == "8517"
    assert knowledge.search_headings("lip make-up")[0][0] == "3304"


def test_describe_heading_lists_current_lines_and_book_text(knowledge):
    text = knowledge.describe_heading("85.17")
    assert "CURRENT OFFICIAL TARIFF LINES" in text
    assert "85171390" in text and "duty 15%" in text
    assert "Tariff Book 2021 text" in text


def test_describe_chapter_includes_section_and_chapter_notes(knowledge):
    text = knowledge.describe_chapter("85")
    assert "SECTION XVI" in text and "This Section does not cover" in text
    assert "This Chapter does not cover" in text
    assert "- 85.17:" in text


def test_describe_unknown_heading(knowledge):
    assert "does not exist" in knowledge.describe_heading("9999")


# --- AgentRun ---------------------------------------------------------------


def test_submit_rejects_codes_not_in_tariff(knowledge):
    run = AgentRun(knowledge)
    text, is_error = run.call("submit_classification", {**SUBMISSION, "hs_code": "85171200"})
    assert is_error and "not a current official tariff line" in text
    assert run.decision is None


def test_submit_normalises_code_and_filters_alternatives(knowledge):
    run = AgentRun(knowledge)
    text, is_error = run.call("submit_classification", SUBMISSION)
    assert not is_error
    assert run.decision.hs_code == "85171390"
    assert [a.hs_code for a in run.decision.alternatives] == ["85171310"]


def test_submit_rejects_invalid_payload(knowledge):
    run = AgentRun(knowledge)
    text, is_error = run.call("submit_classification", {"hs_code": "85171390"})
    assert is_error and "Invalid submission" in text


def test_unknown_tool(knowledge):
    assert AgentRun(knowledge).call("delete_everything", {})[1] is True


def test_build_prompt_includes_invoice_context():
    prompt = build_prompt("Lipstick", {"country_of_origin": "France", "unit": None})
    assert "Lipstick" in prompt and "country_of_origin: France" in prompt and "unit" not in prompt


# --- Claude loop ------------------------------------------------------------


def claude_response(*blocks, stop_reason="tool_use"):
    return SimpleNamespace(content=list(blocks), stop_reason=stop_reason, model="claude-test")


def tool_use(id_, name, input_):
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=input_)


class ScriptedClaude:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def create(self, **kwargs):
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})  # snapshot
        return self.responses.pop(0)


def test_claude_classifier_runs_tools_until_submission(knowledge):
    messages = ScriptedClaude(
        [
            claude_response(tool_use("t1", "get_heading", {"heading": "8517"})),
            claude_response(tool_use("t2", "submit_classification", SUBMISSION)),
        ]
    )
    classifier = ClaudeClassifier(SimpleNamespace(beta=SimpleNamespace(messages=messages)), knowledge)

    result = classifier.classify("Smartphone 6.5in, 128GB")

    assert result.hs_code == "85171390"
    assert result.duty_rate == 15.0
    assert [s.tool for s in result.steps] == ["get_heading", "submit_classification"]
    tool_result = messages.requests[1]["messages"][-1]["content"][0]
    assert tool_result["tool_use_id"] == "t1" and "85171390" in tool_result["content"]
    assert messages.requests[0]["fallbacks"] == "default"


def test_claude_classifier_feeds_back_invalid_code(knowledge):
    messages = ScriptedClaude(
        [
            claude_response(tool_use("t1", "submit_classification", {**SUBMISSION, "hs_code": "85171200"})),
            claude_response(tool_use("t2", "submit_classification", SUBMISSION)),
        ]
    )
    classifier = ClaudeClassifier(SimpleNamespace(beta=SimpleNamespace(messages=messages)), knowledge)
    assert classifier.classify("Smartphone").hs_code == "85171390"
    first_result = messages.requests[1]["messages"][-1]["content"][0]
    assert first_result["is_error"] is True


def test_claude_classifier_gives_up_after_max_steps(knowledge):
    responses = [claude_response(tool_use(f"t{i}", "list_chapters", {})) for i in range(3)]
    classifier = ClaudeClassifier(
        SimpleNamespace(beta=SimpleNamespace(messages=ScriptedClaude(responses))), knowledge, max_steps=3
    )
    with pytest.raises(ClassificationError):
        classifier.classify("Something")


# --- Gemini loop ------------------------------------------------------------


class ScriptedGemini:
    def __init__(self, calls):
        self.calls = list(calls)
        self.requests = []

    def generate_content(self, *, model, contents, config):
        self.requests.append(list(contents))
        name, args = self.calls.pop(0)
        call = genai_types.FunctionCall(name=name, args=args, id=f"c{len(self.requests)}")
        content = genai_types.Content(role="model", parts=[genai_types.Part(function_call=call)])
        return SimpleNamespace(candidates=[SimpleNamespace(content=content)], function_calls=[call])


def test_gemini_classifier_runs_tools_until_submission(knowledge):
    models = ScriptedGemini([("search_tariff", {"query": "telephones cellular"}), ("submit_classification", SUBMISSION)])
    classifier = GeminiClassifier(SimpleNamespace(models=models), knowledge, model="gemini-test")

    result = classifier.classify("Smartphone")

    assert result.hs_code == "85171390"
    assert result.model == "gemini-test"
    function_response = models.requests[1][-1].parts[0].function_response
    assert function_response.name == "search_tariff" and "85.17" in function_response.response["result"]


def test_gemini_classifier_errors_when_model_stops_calling_tools(knowledge):
    class Silent:
        def generate_content(self, **kwargs):
            return SimpleNamespace(candidates=[], function_calls=None)

    with pytest.raises(ClassificationError):
        GeminiClassifier(SimpleNamespace(models=Silent()), knowledge, model="g").classify("Smartphone")


# --- API --------------------------------------------------------------------


class StubClassifier:
    model = "stub"

    def __init__(self, knowledge, fail_on: str | None = None):
        self.knowledge = knowledge
        self.fail_on = fail_on
        self.seen = []

    def classify(self, description, context=None):
        from clearpath.classification import _result

        self.seen.append((description, context))
        if self.fail_on and self.fail_on in description:
            raise ClassificationError("Could not decide")
        run = AgentRun(self.knowledge)
        run.call("submit_classification", SUBMISSION)
        return _result(run, description, "stub")


def test_classify_endpoint(client, knowledge):
    from clearpath.main import get_classifier

    client.app.dependency_overrides[get_classifier] = lambda: StubClassifier(knowledge)
    response = client.post("/classify", json={"description": "Smartphone"})
    assert response.status_code == 200
    assert response.json()["hs_code"] == "85171390"
    assert client.post("/classify", json={"description": "  "}).status_code == 400


def test_classify_document_requires_extraction(client, knowledge):
    from clearpath.main import get_classifier
    from tests.test_extraction import upload_invoice

    client.app.dependency_overrides[get_classifier] = lambda: StubClassifier(knowledge)
    shipment_id, document_id = upload_invoice(client)
    assert client.post(f"/shipments/{shipment_id}/documents/{document_id}/classify").status_code == 409


def test_classify_document_classifies_each_line_and_stores(client, knowledge):
    from clearpath.main import get_classifier, get_extractor
    from tests.test_extraction import StubExtractor, upload_invoice

    stub = StubClassifier(knowledge, fail_on="Phone case")
    client.app.dependency_overrides[get_extractor] = lambda: StubExtractor()
    client.app.dependency_overrides[get_classifier] = lambda: stub
    shipment_id, document_id = upload_invoice(client)
    client.post(f"/shipments/{shipment_id}/documents/{document_id}/extract")

    outputs = client.post(f"/shipments/{shipment_id}/documents/{document_id}/classify").json()
    assert [o["item_index"] for o in outputs] == [0, 1]
    assert outputs[0]["result"]["hs_code"] == "85171390"
    assert outputs[1]["error"] == "Could not decide"
    assert stub.seen[0][1]["quantity"] == "10 pcs"

    stored = client.get(f"/shipments/{shipment_id}/documents/{document_id}/classifications").json()
    assert [(s["item_index"], s["result"]["hs_code"]) for s in stored] == [(0, "85171390")]


def test_line_search_uses_tariff_wording_and_synonyms():
    real = TariffKnowledge()  # the full tariff
    assert "85414300" in real.search_lines("solar panels", 3)
    assert real.search_lines("lipstick", 1) == ["33041000"]
    assert real.search_lines("roasted coffee", 1) == ["09012100"]
    assert real.search_lines("cotton t-shirts", 1) == ["61091000"]  # not men's shirts
    # whole words only: "SALMOSOLAR" in a fish description must not match "solar"
    assert not any(code.startswith("03") for code in real.search_lines("solar panels", 20))
