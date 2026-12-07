"""Review candidate commercial terms before they become sourcing evidence."""
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from .. import db
from ..ai.knowledge import lock_source, store_document
from ..domain import digest, number
from ..ingest import pdf_text
from ..security import consume_rate_limit, require, user
from ..service import audit
from ..workspace import assert_demo_text
from . import workflow
from .evidence import Quote


class ReviewedQuotation(Quote):
    supplier_id: str = Field(min_length=1, max_length=100)
    item_code: str = Field(min_length=1, max_length=100)
    quantity: str = Field(min_length=1, max_length=64)
    unit_price: str = Field(min_length=1, max_length=64)
    quote_id: str = Field(min_length=1, max_length=100)
    revision: int = Field(ge=1, le=100000)
    unit: str = Field(min_length=1, max_length=20)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    issued: date
    validity: date
    reason: str = Field(min_length=10, max_length=1000)

    @model_validator(mode="after")
    def commercial_terms(self):
        if self.validity < self.issued or (self.delivery and self.delivery < self.issued):
            raise ValueError("Quotation dates are out of order")
        if number(self.quantity) <= 0 or number(self.unit_price) <= 0:
            raise ValueError("Price and quantity must be positive")
        if self.confirmed and not self.delivery:
            raise ValueError("Confirmed delivery requires a date")
        return self


class QuotationDraft(BaseModel):
    id: str
    filename: str
    source_hash: str
    candidate: dict[str, str]
    excerpts: dict[str, str]
    status: str


class QuotationReviewResult(BaseModel):
    document_id: str
    source_hash: str
    status: str


LABELS = {
    "supplier id": "supplier_id", "item code": "item_code", "quote id": "quote_id",
    "revision": "revision", "unit": "unit", "currency": "currency", "quantity": "quantity",
    "unit price": "unit_price", "issued": "issued", "expiry": "validity",
    "delivery date": "delivery", "delivery confirmed": "confirmed",
}


def extract_candidate(raw, filename):
    ext = Path(filename).suffix.lower()
    try:
        text = pdf_text(raw) if ext == ".pdf" else raw.decode("utf-8-sig")
    except UnicodeError as exc:
        raise ValueError("Use a UTF-8 quotation document") from exc
    if not text.strip() or len(text) > 50000 or "\x00" in text:
        raise ValueError("Provide readable quotation text of up to 50,000 characters")
    assert_demo_text(text)
    if ext == ".json":
        data = json.loads(text, parse_float=str)
        if not isinstance(data, dict):
            raise ValueError("Use a single quotation object")
        pairs = [(key, json.dumps(data[key], ensure_ascii=False), data[key]) for key in set(LABELS.values()) & data.keys()]
    else:
        pairs = []
        for line in text.splitlines():
            label, separator, value = line.partition(":")
            if separator and (key := LABELS.get(label.strip().casefold())):
                pairs.append((key, line, value.strip()))
    candidate, excerpts, conflicts = {}, {}, set()
    for key, excerpt, value in pairs:
        if not isinstance(value, (str, int, bool)) or len(str(value)) > 200:
            continue
        normalized = str(value).lower() if isinstance(value, bool) else str(value)
        if key in candidate and candidate[key] != normalized:
            conflicts.add(key)
        candidate[key], excerpts[key] = normalized, excerpt[:500]
    for key in conflicts:
        candidate.pop(key)
        excerpts.pop(key)
    return text, candidate, excerpts


def install(router, factory, lock):
    @router.post("/quotation-drafts", status_code=201, response_model=QuotationDraft)
    async def upload_quotation(file: UploadFile = File(...), actor=Depends(user)):
        require(actor, "admin")
        consume_rate_limit(actor, "investigation.quotation_upload", 20)
        with factory()() as session:
            workflow.require_workspace(session, actor)
        from ..api import content

        filename = Path(file.filename or "").name
        raw = await content(file, {".txt", ".json", ".pdf"})
        text, candidate, excerpts = extract_candidate(raw, filename)
        source_hash = sha256(raw).hexdigest()
        with lock, factory().begin() as session:
            workflow.require_workspace(session, actor)
            doc = store_document(
                session, "quote-draft:" + uuid4().hex, filename,
                [{"content": text[i:i + 12000]} for i in range(0, len(text), 12000)],
                owner_id=str(actor), status="draft", source_hash=source_hash,
                metadata={"source_type": "quote_draft", "candidate": candidate, "excerpts": excerpts, "filename": filename},
            )
            audit(session, actor, "quotation.drafted", {"document_id": doc.id, "source_hash": source_hash})
            return {"id": doc.id, "filename": filename, "source_hash": source_hash,
                    "candidate": candidate, "excerpts": excerpts, "status": "draft"}

    @router.post("/quotation-drafts/{draft_id}/review", response_model=QuotationReviewResult)
    def review_quotation(draft_id: str, body: ReviewedQuotation, actor=Depends(user)):
        require(actor, "admin")
        consume_rate_limit(actor, "investigation.quotation_review", 30)
        with lock, factory().begin() as session:
            workflow.require_workspace(session, actor)
            db.transaction_lock(session, db.CATALOG_LOCK)
            draft = session.scalar(select(db.KnowledgeDocument).where(
                db.KnowledgeDocument.id == draft_id, db.KnowledgeDocument.owner_id == str(actor),
                db.KnowledgeDocument.payload["source_type"].as_string() == "quote_draft",
            ).with_for_update())
            if draft is None:
                raise HTTPException(404, "Quotation draft not found")
            if draft.status != "draft":
                raise HTTPException(409, "Quotation draft already reviewed")
            if not session.get(db.Item, body.item_code) or not session.get(db.Supplier, body.supplier_id):
                raise HTTPException(422, "Select a known item and supplier")
            assert_demo_text(json.dumps(body.model_dump(mode="json"), ensure_ascii=False))
            lock_source(session, "quote-item:" + body.item_code)
            key = "reviewed-quote:" + digest([body.supplier_id, body.item_code, body.quote_id])
            prior = session.scalar(select(db.KnowledgeDocument).where(
                db.KnowledgeDocument.source_key == key, db.KnowledgeDocument.status == "approved",
            ))
            if prior and body.revision <= prior.payload["revision"]:
                raise HTTPException(409, "The quotation revision must be newer than the approved version")
            terms = body.model_dump(mode="json", exclude={"reason"})
            extracted = draft.payload["candidate"]
            provenance = {
                key: {"kind": "document_excerpt", "excerpt": draft.payload["excerpts"][key]}
                if key in extracted and str(value).lower() == extracted[key].lower()
                else {"kind": "reviewer_confirmation"}
                for key, value in terms.items() if value is not None
            }
            doc = store_document(
                session, key, f"Reviewed quotation {body.quote_id} · revision {body.revision}",
                [{"clause": "Reviewed commercial terms", "quote": terms,
                  "content": json.dumps({"terms": terms, "provenance": provenance,
                                         "original_sha256": draft.source_hash}, ensure_ascii=False, indent=2)}],
                metadata={"source_type": "quote", "item_code": body.item_code, "revision": body.revision,
                          "effective_date": body.issued.isoformat(), "expires_at": body.validity.isoformat(),
                          "draft_id": draft.id, "original_sha256": draft.source_hash},
            )
            draft.status = "reviewed"
            audit(session, actor, "quotation.reviewed", {"draft_id": draft.id, "document_id": doc.id,
                                                         "revision": body.revision, "reason": body.reason})
            return {"document_id": doc.id, "source_hash": draft.source_hash, "status": "approved"}
