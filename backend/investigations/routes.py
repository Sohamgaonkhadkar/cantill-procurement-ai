"""Authenticated API for the local portfolio pilot."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from .. import db
from ..security import consume_rate_limit, user
from . import evidence, fixtures as fx, planning, quotations, workflow
from .schemas import InvestigationEvidence, InvestigationIndex, InvestigationResponse


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Start(Input):
    scenario: str = Field(default="pump", max_length=32)
    question: str | None = Field(default=None, min_length=24, max_length=500)
    provider: Literal["deterministic", "openai"] = "deterministic"
    fictional_prompt_approved: bool = False


class StartRequirement(Input):
    run_id: str = Field(min_length=1, max_length=100)
    requirement_id: str = Field(min_length=1, max_length=100)
    proposed_order_date: date | None = None
    objective: planning.Objective = "review_options"
    provider: Literal["deterministic", "openai"] = "deterministic"
    fictional_prompt_approved: bool = False


class Command(Input):
    expected_revision: int = Field(ge=0)
    action: Literal["advance", "clarify", "correct_specification", "correct_delivery", "pause", "resume", "retry", "refresh", "recheck", "prepare_review"]
    item_code: Literal["PORT-PUMP-CI", "PORT-PUMP-SS"] | None = None
    specification: str | None = Field(default=None, min_length=1, max_length=120)
    field_name: str | None = Field(default=None, min_length=1, max_length=120)
    delivery_date: date | None = None


def install(app, factory, lock):
    router = APIRouter(prefix="/api/investigations", tags=["Portfolio Investigations"])

    quotations.install(router, factory, lock)

    @router.get("", response_model=InvestigationIndex)
    def list_cases(actor=Depends(user), offset: int = Query(default=0, ge=0),
                   limit: int = Query(default=40, ge=1, le=100)):
        with factory()() as session:
            workflow.require_workspace(session, actor)
            rows = list(session.scalars(select(db.Investigation).where(db.Investigation.actor == str(actor))
                                       .order_by(db.Investigation.updated_at.desc(), db.Investigation.id)
                                       .offset(offset).limit(limit + 1)))
            return {
                "question": fx.QUESTION,
                "items": fx.ITEMS,
                "cases": [{"id": row.id, "label": workflow.case_label(row.payload),
                           "status": row.payload["status"], "updated_at": row.updated_at} for row in rows[:limit]],
                "next_offset": offset + limit if len(rows) > limit else None,
            }

    @router.post("", status_code=201, response_model=InvestigationResponse)
    def start(body: Start, actor=Depends(user)):
        with factory()() as session:
            workflow.require_workspace(session, actor)
        consume_rate_limit(actor, "investigation.start", 25)
        if body.scenario not in fx.SCENARIOS:
            raise HTTPException(404, "Unknown fictional scenario")
        with lock, factory().begin() as session:
            case = workflow.create(
                session, actor, fx.SCENARIOS[body.scenario], body.provider,
                body.fictional_prompt_approved, question=body.question,
            )
            return workflow.public_case(session, actor, case)

    @router.post("/from-requirement", status_code=201, response_model=InvestigationResponse)
    def start_requirement(body: StartRequirement, actor=Depends(user)):
        with factory()() as session:
            workflow.require_workspace(session, actor)
        consume_rate_limit(actor, "investigation.start", 25)
        with lock, factory().begin() as session:
            workflow.require_workspace(session, actor)
            case = workflow.create_for_requirement(
                session, actor, body.run_id, body.requirement_id, body.proposed_order_date,
                body.objective, body.provider, body.fictional_prompt_approved,
            )
            return workflow.public_case(session, actor, case)

    @router.get("/{case_id}", response_model=InvestigationResponse)
    def detail(case_id: str, actor=Depends(user)):
        with factory()() as session:
            workflow.require_workspace(session, actor)
            case = workflow.get_case(session, actor, case_id)
            return workflow.public_case(session, actor, case)

    @router.post("/{case_id}/commands", response_model=InvestigationResponse)
    def command(case_id: str, body: Command, actor=Depends(user)):
        with factory()() as session:
            workflow.require_workspace(session, actor)
        consume_rate_limit(actor, "investigation.command", 100)
        if body.action in {"advance", "retry"}:
            return workflow.checkpoint(factory(), lock, actor, case_id, body.expected_revision, body.action)
        with lock, factory().begin() as session:
            workflow.require_workspace(session, actor)
            case = workflow.get_case(session, actor, case_id)
            if body.action in {"prepare_review", "recheck"}:
                workflow.lock_review_inputs(session, actor, case)
            case = workflow.get_case(session, actor, case_id, lock=True)
            workflow.check_revision(case, body.expected_revision)
            workflow.transition(session, actor, case, body.action, body.item_code, body.specification, body.field_name, body.delivery_date)
            return workflow.public_case(session, actor, case)

    @router.get("/{case_id}/evidence/{evidence_id}", response_model=InvestigationEvidence)
    def inspect(case_id: str, evidence_id: str, actor=Depends(user)):
        with factory()() as session:
            workflow.require_workspace(session, actor)
            case = workflow.get_case(session, actor, case_id)
            brief = case.payload["brief"]
            source = brief["evidence"].get(evidence_id) if brief else None
            readable = evidence.read_evidence(session, actor, source) if source else None
            if not readable:
                raise HTTPException(404, "Investigation evidence not found or no longer visible")
            return readable

    app.include_router(router)
