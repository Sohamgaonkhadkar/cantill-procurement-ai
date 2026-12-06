"""Authenticated API for the local portfolio pilot."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from .. import db
from ..security import consume_rate_limit, user
from . import evidence, fixtures as fx, workflow
from .schemas import InvestigationEvidence, InvestigationIndex, InvestigationResponse


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Start(Input):
    scenario: str = Field(default="pump", max_length=32)
    question: str | None = Field(default=None, min_length=24, max_length=500)
    provider: Literal["deterministic", "openai"] = "deterministic"
    fictional_prompt_approved: bool = False


class Command(Input):
    expected_revision: int = Field(ge=0)
    action: Literal["advance", "clarify", "pause", "resume", "retry", "refresh", "recheck", "prepare_review"]
    item_code: Literal["PORT-PUMP-CI", "PORT-PUMP-SS"] | None = None


def install(app, factory, lock):
    router = APIRouter(prefix="/api/investigations", tags=["Portfolio Investigations"])

    @router.get("", response_model=InvestigationIndex)
    def list_cases(actor=Depends(user)):
        with factory()() as session:
            workflow.require_workspace(session, actor)
            rows = session.scalars(select(db.Investigation).where(db.Investigation.actor == str(actor))
                                   .order_by(db.Investigation.updated_at.desc()).limit(40))
            return {
                "question": fx.QUESTION,
                "items": fx.ITEMS,
                "cases": [{"id": row.id, "label": fx.SCENARIOS[row.payload["scenario"]].label,
                           "status": row.payload["status"], "updated_at": row.updated_at} for row in rows],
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
            case = workflow.get_case(session, actor, case_id, lock=True)
            workflow.check_revision(case, body.expected_revision)
            workflow.transition(session, actor, case, body.action, body.item_code)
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
