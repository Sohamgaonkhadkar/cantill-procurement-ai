"""Allowlisted optional follow-up selection for reviewed fictional evidence."""
from decimal import Decimal
import json
import os
from time import monotonic
from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..ai.budget import BudgetExceeded, failed, reserve, settle
from ..ai.provider import ProviderResult, ProviderUnavailable, _strict_schema
from ..ai.safety import safe_provider_error

TOOL_NAMES = ("policy_and_contract_evidence", "sourcing_comparison")
MODEL = "gpt-4.1-mini"
INPUT_RATE = Decimal("0.0000004")
OUTPUT_RATE = Decimal("0.0000016")
MAX_OUTPUT_TOKENS = 90


Objective = Literal["review_options", "explain_policy", "verify_delivery"]
Followup = Literal["quote_lifecycle", "policy_boundary", "delivery_readiness", "none"]


class InvestigationPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    followup: Followup


def local_plan(objective, options):
    preferred = {
        "review_options": "quote_lifecycle",
        "explain_policy": "policy_boundary",
        "verify_delivery": "delivery_readiness",
    }[objective]
    return preferred if preferred in options else "none"


class OpenAIProvider:
    def __init__(self, factory, actor):
        self.factory = factory
        self.actor = actor

    def structured(self, deadline, objective, options):
        key = os.getenv("OPENAI_API_KEY")
        if os.getenv("CORVO_PORTFOLIO_OPENAI") != "true" or not key:
            raise ProviderUnavailable("External portfolio planning is unavailable")
        from openai import OpenAI

        # The caller checked provenance before projecting this closed enum-only payload.
        messages = [
            {"role": "system", "content": "Select one available follow-up evidence analysis consistent with the fictional review objective. "
             "Policy boundary compares request and order-date policies. Quote lifecycle examines offer dates and revisions. "
             "Delivery readiness examines fulfillment evidence. Select none if no follow-up fits."},
            {"role": "user", "content": json.dumps({"objective": objective, "available_followups": options})},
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


def choose(factory, actor, *, deadline, objective, options, external, approved, simulate_failure=False):
    started = monotonic()
    followup = local_plan(objective, options)
    model = "deterministic-followup-v1"
    input_tokens = output_tokens = 0
    mode = status = "deterministic"
    if simulate_failure:
        mode, status = "simulated", "unavailable_local_fallback"
    elif external and not approved:
        mode, status = "blocked", "unverified_provenance_local_fallback"
    elif external:
        mode = "actual_requested"
        try:
            result = OpenAIProvider(factory, actor).structured(deadline, objective, options)
            input_tokens, output_tokens = result.input_tokens, result.output_tokens
            if result.value.followup not in options:
                status = "unsupported_followup_local_fallback"
            else:
                mode, status, followup, model = "actual", "completed", result.value.followup, result.model
        except (ProviderUnavailable, BudgetExceeded) as error:
            status = "unavailable_local_fallback"
            input_tokens = getattr(error, "input_tokens", 0)
            output_tokens = getattr(error, "output_tokens", 0)
    return followup, {
        "mode": mode, "status": status, "model": model,
        "input_tokens": input_tokens, "output_tokens": output_tokens,
        "cost_usd": str(input_tokens * INPUT_RATE + output_tokens * OUTPUT_RATE) if input_tokens or output_tokens else "0",
        "usage_known": mode != "actual_requested" or bool(input_tokens or output_tokens),
        "latency_ms": round((monotonic() - started) * 1000),
    }
