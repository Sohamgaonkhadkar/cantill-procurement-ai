"""Optional planning adapter; the egress payload is built entirely from source code."""
from decimal import Decimal
import json
import os
from time import monotonic
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..ai.budget import BudgetExceeded, failed, reserve, settle
from ..ai.provider import ProviderResult, ProviderUnavailable, _strict_schema
from ..ai.safety import safe_provider_error
from .fixtures import QUESTION, VERSION

TOOL_NAMES = ("policy_and_contract_evidence", "sourcing_comparison")
MODEL = "gpt-4.1-mini"
INPUT_RATE = Decimal("0.0000004")
OUTPUT_RATE = Decimal("0.0000016")
MAX_OUTPUT_TOKENS = 90


class InvestigationPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    first_tool: Literal["policy_and_contract_evidence", "sourcing_comparison"]
    lead_with: Literal["policy", "valuation"]


class DeterministicProvider:
    def structured(self):
        return ProviderResult(
            InvestigationPlan(first_tool=TOOL_NAMES[0], lead_with="policy"),
            "deterministic-pump-planner-v1", 0, 0, 0,
        )


class OpenAIProvider:
    def __init__(self, factory, actor):
        self.factory = factory
        self.actor = actor

    def structured(self, deadline):
        key = os.getenv("OPENAI_API_KEY")
        if os.getenv("CORVO_PORTFOLIO_OPENAI") != "true" or not key:
            raise ProviderUnavailable("External portfolio planning is unavailable")
        from openai import OpenAI

        # User content, request/actor identifiers, retrieval, mutable records,
        # previous turns, source text, and headers cannot enter this payload.
        messages = [
            {"role": "system", "content": "Plan read-only evidence collection for the built-in fictional procurement exercise. "
             "Select the first tool and whether policy or valuation should appear first. Both tools always run."},
            {"role": "user", "content": json.dumps({"fixture": VERSION, "question": QUESTION, "tools": TOOL_NAMES})},
        ]
        reservation = reserve(self.factory, self.actor, len(json.dumps(messages).encode()), MAX_OUTPUT_TOKENS,
                              INPUT_RATE, OUTPUT_RATE, MODEL)
        started = monotonic()
        try:
            remaining = deadline - started
            if remaining <= 0:
                raise TimeoutError
            with OpenAI(api_key=key, base_url="https://api.openai.com/v1", timeout=min(5.0, remaining), max_retries=0) as client:
                response = client.chat.completions.create(
                    model=MODEL, messages=messages, max_completion_tokens=MAX_OUTPUT_TOKENS, store=False,
                    response_format={"type": "json_schema", "json_schema": {
                        "name": "InvestigationPlan", "strict": True,
                        "schema": _strict_schema(InvestigationPlan.model_json_schema()),
                    }},
                )
            usage = response.usage
            if not usage:
                raise ProviderUnavailable("Provider omitted usage")
            latency = round((monotonic() - started) * 1000)
            settle(self.factory, reservation, usage.prompt_tokens, usage.completion_tokens, INPUT_RATE, OUTPUT_RATE,
                   metadata={"provider": "openai", "latency_ms": latency})
            try:
                plan = InvestigationPlan.model_validate_json(response.choices[0].message.content)
            except (ValueError, IndexError, AttributeError) as error:
                raise InvalidPlan(usage.prompt_tokens, usage.completion_tokens) from error
            return ProviderResult(plan, response.model, usage.prompt_tokens, usage.completion_tokens, latency)
        except InvalidPlan:
            raise
        except Exception as error:
            failed(self.factory, reservation, safe_provider_error(error))
            raise ProviderUnavailable("OpenAI planning failed; deterministic fallback is available") from None


class InvalidPlan(ProviderUnavailable):
    def __init__(self, input_tokens, output_tokens):
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        super().__init__("Invalid structured plan")


def choose(factory, actor, *, deadline, external, acknowledged, simulate_failure=False):
    started = monotonic()
    input_tokens = output_tokens = 0
    mode = status = "deterministic"
    if not external and not simulate_failure:
        result = DeterministicProvider().structured()
    else:
        mode = "simulated" if simulate_failure else "actual_requested"
        try:
            if simulate_failure or not acknowledged:
                raise ProviderUnavailable("No eligible external provider")
            result = OpenAIProvider(factory, actor).structured(deadline)
            mode, status = "actual", "completed"
            input_tokens, output_tokens = result.input_tokens, result.output_tokens
        except (ProviderUnavailable, BudgetExceeded) as error:
            status = "unavailable_local_fallback"
            input_tokens = getattr(error, "input_tokens", 0)
            output_tokens = getattr(error, "output_tokens", 0)
            result = DeterministicProvider().structured()
    return result.value, {
        "mode": mode, "status": status, "model": result.model,
        "input_tokens": input_tokens, "output_tokens": output_tokens,
        "cost_usd": str(input_tokens * INPUT_RATE + output_tokens * OUTPUT_RATE) if input_tokens or output_tokens else "0",
        "usage_known": mode != "actual_requested" or bool(input_tokens or output_tokens),
        "latency_ms": round((monotonic() - started) * 1000),
    }
