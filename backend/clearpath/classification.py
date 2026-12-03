"""HS classification agent: finds the 8-digit Ethiopian tariff code for one product.

The model works like a customs officer: it searches the tariff, reads chapter and section notes,
opens headings, and then submits a code. Code (not the model) checks that the submitted codes exist
in the current official tariff and attaches the official rates.

Two interchangeable providers run the same tools and prompt: Claude and Gemini (free tier, testing only).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import anthropic
from google import genai
from google.genai import types as genai_types
from pydantic import BaseModel, Field, ValidationError

from clearpath.extraction import FALLBACK_BETA, ProviderError, gemini_generate
from clearpath.knowledge import TariffKnowledge

MAX_STEPS = 14

SYSTEM_PROMPT = """\
You are an experienced Ethiopian customs classification officer. Your job: find the correct \
8-digit national tariff code for ONE product, using the tools.

How to work:
1. Decide what the product is, what it is made of and what it is used for.
2. Find candidate headings: use search_tariff with formal tariff wording (e.g. "telephone sets" \
rather than "mobile", "lip make-up" rather than "lipstick", "photovoltaic" rather than "solar \
panel"), try several queries, or browse with list_chapters / get_chapter.
3. Read the chapter and section notes (get_chapter) for the likely chapter: notes can exclude goods \
or send them elsewhere. Apply the General Rules of Interpretation (GRI 1: headings and notes first; \
GRI 3: most specific description, then essential character; GRI 6: same rules at subheading level).
4. Open the candidate headings (get_heading) and pick the most specific current 8-digit line.
5. Lines like "CKD/SKD for the assembly industry" apply only when the goods are imported unassembled \
for local assembly; for finished goods choose the CBU / "Other" line. Used goods, sizes, materials \
and engine capacity often decide the line: if the description lacks that information, choose the \
most likely line, lower your confidence and ask the question.
6. Finish by calling submit_classification exactly once. Only codes listed as CURRENT OFFICIAL \
TARIFF LINES are valid.

Be efficient: usually 3 to 8 tool calls are enough.
"""


class Alternative(BaseModel):
    hs_code: str = Field(description="Another plausible 8-digit code")
    reason_rejected: str = Field(description="Why it is less suitable than the chosen code")


class ClassificationDecision(BaseModel):
    hs_code: str = Field(description="The chosen 8-digit code from the current official tariff lines")
    confidence: Literal["high", "medium", "low"]
    reasoning: str = Field(description="Short explanation citing the heading, notes and rules (GRI) used")
    alternatives: list[Alternative] = Field(default_factory=list, description="Up to 3 other plausible codes")
    questions: list[str] = Field(
        default_factory=list, description="Facts about the goods that could change the code, if unknown"
    )


class ToolCall(BaseModel):
    tool: str
    input: dict[str, Any]


class ClassificationResult(BaseModel):
    description: str
    hs_code: str
    tariff_description: str
    confidence: Literal["high", "medium", "low"]
    reasoning: str
    alternatives: list[Alternative]
    questions: list[str]
    duty_rate: float
    excise_rate: float
    vat_rate: float
    surtax_rate: float
    withholding_rate: float
    model: str
    steps: list[ToolCall]


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict


TOOLS = [
    Tool(
        "search_tariff",
        "Keyword search over the tariff headings (titles, Tariff Book text and current tariff lines). "
        "Returns matching 4-digit headings. Use formal tariff wording; try several queries.",
        {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Words describing the goods"}},
            "required": ["query"],
        },
    ),
    Tool("list_chapters", "List all 97 HS chapters with their titles.", {"type": "object", "properties": {}}),
    Tool(
        "get_chapter",
        "A chapter's section notes, chapter notes (legal rules: exclusions, definitions) and list of headings.",
        {
            "type": "object",
            "properties": {"chapter": {"type": "string", "description": "2-digit chapter, e.g. '85'"}},
            "required": ["chapter"],
        },
    ),
    Tool(
        "get_heading",
        "A heading's full Tariff Book text (subheading hierarchy) and its CURRENT official 8-digit lines with rates.",
        {
            "type": "object",
            "properties": {"heading": {"type": "string", "description": "4-digit heading, e.g. '8517'"}},
            "required": ["heading"],
        },
    ),
    Tool(
        "submit_classification",
        "Submit the final classification. Call exactly once, at the end.",
        ClassificationDecision.model_json_schema(),
    ),
]


@dataclass
class AgentRun:
    """State of one classification: the tools' view of the tariff and the steps taken."""

    knowledge: TariffKnowledge
    steps: list[ToolCall] = field(default_factory=list)
    decision: ClassificationDecision | None = None

    def call(self, name: str, arguments: dict) -> tuple[str, bool]:
        """Run a tool. Returns (result text, is_error)."""
        self.steps.append(ToolCall(tool=name, input=arguments))
        try:
            if name == "search_tariff":
                return self.knowledge.describe_search(str(arguments.get("query", ""))), False
            if name == "list_chapters":
                return self.knowledge.describe_chapters(), False
            if name == "get_chapter":
                return self.knowledge.describe_chapter(str(arguments.get("chapter", ""))), False
            if name == "get_heading":
                return self.knowledge.describe_heading(str(arguments.get("heading", ""))), False
            if name == "submit_classification":
                return self._submit(arguments)
        except Exception as error:  # a tool bug must not crash the run; let the model recover
            return f"Tool error: {error}", True
        return f"Unknown tool {name!r}.", True

    def _submit(self, arguments: dict) -> tuple[str, bool]:
        try:
            decision = ClassificationDecision.model_validate(arguments)
        except ValidationError as error:
            return f"Invalid submission: {error.errors()[:3]}. Fix it and call submit_classification again.", True
        decision.hs_code = "".join(ch for ch in decision.hs_code if ch.isdigit())
        if decision.hs_code not in self.knowledge.lines:
            return (
                f"{decision.hs_code} is not a current official tariff line. Open the heading with get_heading "
                "and choose one of its CURRENT OFFICIAL TARIFF LINES, then submit again.",
                True,
            )
        for alternative in decision.alternatives:
            alternative.hs_code = "".join(ch for ch in alternative.hs_code if ch.isdigit())
        decision.alternatives = [a for a in decision.alternatives if a.hs_code in self.knowledge.lines][:3]
        self.decision = decision
        return "Classification recorded.", False


def build_prompt(description: str, context: dict | None = None) -> str:
    lines = [f"Classify this product:\n{description}"]
    details = {k: v for k, v in (context or {}).items() if v not in (None, "", [])}
    if details:
        lines.append("\nOther details from the invoice:")
        lines.extend(f"- {key}: {value}" for key, value in details.items())
    return "\n".join(lines)


class ClassificationError(Exception):
    """The agent could not reach a valid classification."""


class Classifier(Protocol):
    model: str

    def classify(self, description: str, context: dict | None = None) -> ClassificationResult: ...


def _result(run: AgentRun, description: str, model: str) -> ClassificationResult:
    if run.decision is None:
        raise ClassificationError("The agent did not finish the classification. Try again.")
    decision = run.decision
    line = run.knowledge.lines[decision.hs_code]
    return ClassificationResult(
        description=description,
        hs_code=line.hs_code,
        tariff_description=line.description,
        confidence=decision.confidence,
        reasoning=decision.reasoning,
        alternatives=decision.alternatives,
        questions=decision.questions,
        duty_rate=line.duty_rate,
        excise_rate=line.excise_rate,
        vat_rate=line.vat_rate,
        surtax_rate=line.surtax_rate,
        withholding_rate=line.withholding_rate,
        model=model,
        steps=run.steps,
    )


# --- Claude ---------------------------------------------------------------


class ClaudeClassifier:
    def __init__(self, client: anthropic.Anthropic, knowledge: TariffKnowledge, model: str = "claude-opus-5-5",
                 effort: str = "medium", max_steps: int = MAX_STEPS):
        self.client = client
        self.knowledge = knowledge
        self.model = model
        self.effort = effort
        self.max_steps = max_steps

    def classify(self, description: str, context: dict | None = None) -> ClassificationResult:
        run = AgentRun(self.knowledge)
        tools = [{"name": t.name, "description": t.description, "input_schema": t.parameters} for t in TOOLS]
        messages: list[dict] = [{"role": "user", "content": build_prompt(description, context)}]

        for _ in range(self.max_steps):
            try:
                response = self.client.beta.messages.create(
                    model=self.model,
                    max_tokens=16000,
                    system=SYSTEM_PROMPT,
                    tools=tools,
                    messages=messages,
                    betas=[FALLBACK_BETA],
                    fallbacks="default",
                    output_config={"effort": self.effort},
                )
            except anthropic.RateLimitError as error:
                raise ProviderError(429, "The AI service is busy. Try again in a minute.") from error
            except anthropic.AuthenticationError as error:
                raise ProviderError(503, "The Anthropic API key is invalid.") from error
            except (anthropic.APIStatusError, anthropic.APIConnectionError) as error:
                raise ProviderError(502, "The AI service could not be reached. Try again.") from error

            if response.stop_reason == "refusal":
                raise ClassificationError("The model declined to classify this product.")
            messages.append({"role": "assistant", "content": response.content})
            tool_uses = [block for block in response.content if block.type == "tool_use"]
            if not tool_uses:
                messages.append({"role": "user", "content": "Finish by calling submit_classification."})
                continue
            results = []
            for block in tool_uses:
                text, is_error = run.call(block.name, dict(block.input or {}))
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": text, "is_error": is_error})
            if run.decision is not None:
                return _result(run, description, response.model or self.model)
            messages.append({"role": "user", "content": results})
        return _result(run, description, self.model)


# --- Gemini ---------------------------------------------------------------


class GeminiClassifier:
    """Gemini free tier, for testing with sample goods only. Overloaded models: see `gemini_generate`."""

    def __init__(self, client: genai.Client, knowledge: TariffKnowledge, model: str,
                 fallback_models: tuple[str, ...] = (), max_steps: int = MAX_STEPS,
                 sleep: Callable[[float], None] = time.sleep):
        self.client = client
        self.knowledge = knowledge
        self.model = model
        self.fallback_models = tuple(m for m in fallback_models if m != model)
        self.max_steps = max_steps
        self.sleep = sleep

    def classify(self, description: str, context: dict | None = None) -> ClassificationResult:
        run = AgentRun(self.knowledge)
        declarations = [
            genai_types.FunctionDeclaration(name=t.name, description=t.description, parameters_json_schema=t.parameters)
            for t in TOOLS
        ]
        config = genai_types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[genai_types.Tool(function_declarations=declarations)],
            automatic_function_calling=genai_types.AutomaticFunctionCallingConfig(disable=True),
            # Every turn must be a tool call; the answer comes through submit_classification.
            tool_config=genai_types.ToolConfig(
                function_calling_config=genai_types.FunctionCallingConfig(mode=genai_types.FunctionCallingConfigMode.ANY)
            ),
        )
        contents: list = [
            genai_types.Content(role="user", parts=[genai_types.Part.from_text(text=build_prompt(description, context))])
        ]
        models = (self.model, *self.fallback_models)
        served_by = self.model

        for _ in range(self.max_steps):
            response, served_by = gemini_generate(self.client, models, contents, config, sleep=self.sleep)
            calls = response.function_calls or []
            if not response.candidates or not calls:
                raise ClassificationError("The model stopped without classifying. Try again.")
            contents.append(response.candidates[0].content)
            parts = []
            for call in calls:
                text, is_error = run.call(call.name, dict(call.args or {}))
                payload = {"error": text} if is_error else {"result": text}
                parts.append(genai_types.Part.from_function_response(name=call.name, response=payload, id=call.id))
            if run.decision is not None:
                return _result(run, description, served_by)
            contents.append(genai_types.Content(role="user", parts=parts))
        return _result(run, description, served_by)


def summarize_steps(steps: list[ToolCall]) -> str:
    return " → ".join(f"{s.tool}({json.dumps(s.input, ensure_ascii=False)[:40]})" for s in steps)
