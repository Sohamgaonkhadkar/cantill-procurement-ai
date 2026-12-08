"""Public shapes exclude leases, raw tool results, prompt contents, and consent."""
from typing import Any, Literal

from pydantic import BaseModel

InvestigationStatus = Literal[
    "awaiting_clarification", "ready_to_gather", "ready_to_verify", "paused", "running",
    "failed", "needs_evidence", "stale", "completed",
]


class InvestigationSource(BaseModel):
    id: str
    title: str
    kind: str
    source_id: str
    clause: str | None
    effective_date: str | None
    content_hash: str


class InvestigationEvidence(InvestigationSource):
    value: Any


class InvestigationFinding(BaseModel):
    text: str
    evidence: list[str]


class InvestigationIssue(BaseModel):
    code: str
    message: str
    evidence: list[str]


class InvestigationOption(BaseModel):
    id: str
    kind: Literal["contract", "indicative quote"]
    supplier_id: str
    supplier: str
    status: Literal["eligible", "rejected", "unresolved"]
    reason: str
    unit_price: str
    total: str
    remaining: str | None
    currency: str | None = None
    date: str
    evidence: list[str]


class InvestigationBrief(BaseModel):
    verified_at: str | None = None
    route: str
    policy: str
    effective_date: str
    valuation: str
    options: list[InvestigationOption]
    findings: list[InvestigationFinding]
    issues: list[InvestigationIssue]
    action: Literal["prepare_review", "resolve_evidence"]
    recommended_option: str | None
    evidence: dict[str, InvestigationSource]


class InvestigationTrace(BaseModel):
    step: str
    latency_ms: int
    status: str
    mode: str | None = None
    model: str | None = None
    tool_calls: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: str | None = None
    usage_known: bool | None = None
    source_hash: str | None = None


class InvestigationHandoff(BaseModel):
    run_id: str
    requirement_id: str


class InvestigationRequirement(InvestigationHandoff):
    purchase_requests: list[str]
    plant: str
    description: str
    quantity: str
    unit: str
    urgencies: list[str]
    item_code: str
    request_date: str
    proposed_order_date: str
    need_by_date: str
    original_need_by_date: str | None = None
    approval_status: str
    specifications: dict[str, str]


class InvestigationClarification(BaseModel):
    field: str
    options: list[str]


class InvestigationResponse(BaseModel):
    id: str
    actor: str
    updated_at: str
    revision: int
    fixture: str
    scenario: str
    label: str
    question: str
    request_revision: int
    item: str | None
    request_date: str
    need_by_date: str
    quantity: int | str
    source: InvestigationRequirement | None
    objective: Literal["review_options", "explain_policy", "verify_delivery"]
    clarification: InvestigationClarification | None
    specification_options: dict[str, list[str]]
    status: InvestigationStatus
    attempts: int
    outstanding: list[str]
    retry_available: bool
    trace: list[InvestigationTrace]
    review: InvestigationHandoff | None
    brief: InvestigationBrief | None


class InvestigationIndexEntry(BaseModel):
    id: str
    label: str
    status: InvestigationStatus
    updated_at: str


class InvestigationIndex(BaseModel):
    question: str
    items: dict[str, str]
    cases: list[InvestigationIndexEntry]
    next_offset: int | None = None
