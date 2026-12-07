from datetime import datetime, timezone
import os
from pathlib import Path
from sqlalchemy import create_engine, String, JSON, ForeignKey, UniqueConstraint, event, Integer, Boolean,Text,text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

class Base(DeclarativeBase): pass

class User(Base):
    __tablename__='users'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    role:Mapped[str]=mapped_column(String,index=True)
    payload:Mapped[dict]=mapped_column(JSON)

class AuthSession(Base):
    __tablename__='auth_sessions'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    user_id:Mapped[str]=mapped_column(ForeignKey('users.id'),index=True)
    expires_at:Mapped[int]=mapped_column(Integer,index=True)
    revoked:Mapped[bool]=mapped_column(Boolean,default=False)
class AuthThrottle(Base):
    __tablename__='auth_throttles'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    failures:Mapped[int]=mapped_column(Integer)
    window_started:Mapped[int]=mapped_column(Integer)

class Plant(Base):
    __tablename__='plants'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    payload:Mapped[dict]=mapped_column(JSON)
class Item(Base):
    __tablename__='items'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    payload:Mapped[dict]=mapped_column(JSON)
class Supplier(Base):
    __tablename__='suppliers'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    payload:Mapped[dict]=mapped_column(JSON)
class History(Base):
    __tablename__='historical_po_lines'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    item_id:Mapped[str]=mapped_column(ForeignKey('items.id'),index=True)
    supplier_id:Mapped[str]=mapped_column(ForeignKey('suppliers.id'),index=True)
    payload:Mapped[dict]=mapped_column(JSON)
class Contract(Base):
    __tablename__='contracts'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    supplier_id:Mapped[str]=mapped_column(ForeignKey('suppliers.id'),index=True)
    payload:Mapped[dict]=mapped_column(JSON)
class ContractLine(Base):
    __tablename__='contract_lines'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    contract_id:Mapped[str]=mapped_column(ForeignKey('contracts.id'),index=True)
    item_id:Mapped[str]=mapped_column(ForeignKey('items.id'),index=True)
    payload:Mapped[dict]=mapped_column(JSON)
class Dataset(Base):
    __tablename__='data_snapshots'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    payload:Mapped[dict]=mapped_column(JSON)
class Policy(Base):
    __tablename__='policy_versions'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    status:Mapped[str]=mapped_column(String,index=True)
    payload:Mapped[dict]=mapped_column(JSON)
class Run(Base):
    __tablename__='processing_runs'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    created_at:Mapped[str]=mapped_column(String)
    input_hash:Mapped[str]=mapped_column(String,index=True)
    data_hash:Mapped[str]=mapped_column(ForeignKey('data_snapshots.id'))
    payload:Mapped[dict]=mapped_column(JSON)
class Requisition(Base):
    __tablename__='purchase_requisitions'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    payload:Mapped[dict]=mapped_column(JSON)
class RequisitionLine(Base):
    __tablename__='pr_lines'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    requisition_id:Mapped[str]=mapped_column(ForeignKey('purchase_requisitions.id'),index=True)
    source_key:Mapped[str|None]=mapped_column(String,index=True,nullable=True)
    payload:Mapped[dict]=mapped_column(JSON)
class RequirementRecord(Base):
    __tablename__='run_requirements'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    run_id:Mapped[str]=mapped_column(ForeignKey('processing_runs.id'),index=True)
    group_id:Mapped[str]=mapped_column(String,index=True)
    payload:Mapped[dict]=mapped_column(JSON)
class Membership(Base):
    __tablename__='requirement_pr_membership'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    requirement_id:Mapped[str]=mapped_column(ForeignKey('run_requirements.id'),index=True)
    pr_line_id:Mapped[str]=mapped_column(ForeignKey('pr_lines.id'),index=True)
class PolicyApproval(Base):
    __tablename__='policy_approvals'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    policy_id:Mapped[str]=mapped_column(ForeignKey('policy_versions.id'),index=True)
    payload:Mapped[dict]=mapped_column(JSON)
class PurchaseOrder(Base):
    __tablename__='purchase_orders'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    run_id:Mapped[str]=mapped_column(ForeignKey('processing_runs.id'),index=True)
    supplier_id:Mapped[str]=mapped_column(ForeignKey('suppliers.id'))
    payload:Mapped[dict]=mapped_column(JSON)
class PurchaseOrderLine(Base):
    __tablename__='purchase_order_lines'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    order_id:Mapped[str]=mapped_column(ForeignKey('purchase_orders.id'),index=True)
    requirement_id:Mapped[str]=mapped_column(ForeignKey('run_requirements.id'),index=True)
    payload:Mapped[dict]=mapped_column(JSON)
class SourcingRequest(Base):
    __tablename__='sourcing_requests'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    run_id:Mapped[str]=mapped_column(ForeignKey('processing_runs.id'))
    payload:Mapped[dict]=mapped_column(JSON)
class Commitment(Base):
    __tablename__='approved_pr_lines'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    action_id:Mapped[str]=mapped_column(String)
class ContractLedger(Base):
    __tablename__='contract_ledger'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    contract_id:Mapped[str]=mapped_column(ForeignKey('contracts.id'),index=True)
    payload:Mapped[dict]=mapped_column(JSON)
class Override(Base):
    __tablename__='buyer_overrides'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    payload:Mapped[dict]=mapped_column(JSON)
class Audit(Base):
    __tablename__='audit_events'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    created_at:Mapped[str]=mapped_column(String,index=True)
    payload:Mapped[dict]=mapped_column(JSON)
class Chat(Base):
    __tablename__='chat_sessions'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    payload:Mapped[dict]=mapped_column(JSON)
class ChatMessage(Base):
    __tablename__='chat_messages'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    chat_id:Mapped[str]=mapped_column(ForeignKey('chat_sessions.id'),index=True)
    payload:Mapped[dict]=mapped_column(JSON)
class ContractProposal(Base):
    __tablename__='contract_proposals'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    payload:Mapped[dict]=mapped_column(JSON)

class KnowledgeDocument(Base):
    __tablename__='knowledge_documents'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    source_key:Mapped[str]=mapped_column(String,index=True)
    source_hash:Mapped[str]=mapped_column(String,index=True)
    owner_id:Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True,index=True)
    classification:Mapped[str]=mapped_column(String,index=True)
    status:Mapped[str]=mapped_column(String,index=True)
    updated_at:Mapped[str]=mapped_column(String)
    payload:Mapped[dict]=mapped_column(JSON)
    __table_args__=(UniqueConstraint('source_key','source_hash',name='uq_knowledge_source_revision'),)

class KnowledgeChunk(Base):
    __tablename__='knowledge_chunks'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    document_id:Mapped[str]=mapped_column(ForeignKey('knowledge_documents.id'),index=True)
    ordinal:Mapped[int]=mapped_column(Integer)
    content:Mapped[str]=mapped_column(Text)
    content_hash:Mapped[str]=mapped_column(String)
    embedding:Mapped[list|None]=mapped_column(JSON,nullable=True)
    embedding_model:Mapped[str|None]=mapped_column(String,nullable=True)
    payload:Mapped[dict]=mapped_column(JSON)
    __table_args__=(UniqueConstraint('document_id','ordinal',name='uq_knowledge_chunk_position'),)

class ChatTurn(Base):
    __tablename__='chat_turns'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    chat_id:Mapped[str]=mapped_column(ForeignKey('chat_sessions.id'),index=True)
    actor:Mapped[str]=mapped_column(ForeignKey('users.id'),index=True)
    request_hash:Mapped[str]=mapped_column(String)
    revision:Mapped[int]=mapped_column(Integer)
    status:Mapped[str]=mapped_column(String,index=True)
    expires_at:Mapped[int]=mapped_column(Integer)
    response:Mapped[dict|None]=mapped_column(JSON,nullable=True)
    payload:Mapped[dict]=mapped_column(JSON)

class AIUsage(Base):
    __tablename__='ai_usage'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    actor:Mapped[str]=mapped_column(ForeignKey('users.id'),index=True)
    created_at:Mapped[str]=mapped_column(String,index=True)
    model:Mapped[str]=mapped_column(String)
    status:Mapped[str]=mapped_column(String)
    input_tokens:Mapped[int]=mapped_column(Integer)
    output_tokens:Mapped[int]=mapped_column(Integer)
    cost_usd:Mapped[str]=mapped_column(String)
    payload:Mapped[dict]=mapped_column(JSON)

class AIBudget(Base):
    __tablename__='ai_budgets'
    id:Mapped[str]=mapped_column(String,primary_key=True)
    tokens:Mapped[int]=mapped_column(Integer)
    cost_usd:Mapped[str]=mapped_column(String)

def now(): return datetime.now(timezone.utc).isoformat()

CATALOG_LOCK=63827101
POLICY_CALENDAR_LOCK=63827102
PORTFOLIO_REVIEW_LOCK=63827103

def transaction_lock(session,key,exclusive=False):
    if session.bind.dialect.name=='postgresql':
        statement='SELECT pg_advisory_xact_lock(:key)' if exclusive else 'SELECT pg_advisory_xact_lock_shared(:key)'
        session.execute(text(statement),{'key':key})

def connect(url=None):
    if os.getenv('VERCEL') and not (url or os.getenv('DATABASE_URL')):
        raise RuntimeError('Persistent DATABASE_URL is required on Vercel; SQLite fallback is disabled')
    url=url or os.getenv('DATABASE_URL','sqlite:///.private/corvo.db')
    from .workspace import check_workspace_database, hosted_portfolio_requested, PORTFOLIO_DATABASE, PORTFOLIO_ROLE, PORTFOLIO_SCHEMA
    check_workspace_database(url)
    if url.startswith('postgres://'): url=url.replace('postgres://','postgresql+psycopg://',1)
    if url.startswith('postgresql://'): url=url.replace('postgresql://','postgresql+psycopg://',1)
    if url.startswith('sqlite:///.private/'): Path('.private').mkdir(exist_ok=True)
    options={'connect_args':{'check_same_thread':False}} if url.startswith('sqlite') else {'connect_args':{'prepare_threshold':None,'connect_timeout':20},'pool_size':2,'max_overflow':1,'pool_recycle':240}
    engine=create_engine(url,**options,pool_pre_ping=True,hide_parameters=True)
    if hosted_portfolio_requested():
        @event.listens_for(engine, "connect")
        def verify_portfolio_identity(connection, _):
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT current_database(), current_user, current_schema(), "
                    "r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls, "
                    "EXISTS (SELECT 1 FROM pg_auth_members WHERE member = r.oid) "
                    "FROM pg_roles r WHERE r.rolname = current_user"
                )
                identity = cursor.fetchone()
            connection.rollback()
            if identity != (PORTFOLIO_DATABASE, PORTFOLIO_ROLE, PORTFOLIO_SCHEMA, False, False):
                raise RuntimeError("Hosted portfolio database identity or privileges do not match its configuration")
    if url.startswith('sqlite'):
        @event.listens_for(engine,'connect')
        def configure(dbapi,_):
            dbapi.execute('PRAGMA foreign_keys=ON'); dbapi.execute('PRAGMA busy_timeout=10000')
    return engine,sessionmaker(engine,expire_on_commit=False)


class Investigation(Base):
    __tablename__ = "investigations"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    actor: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    updated_at: Mapped[str]
    revision: Mapped[int]
    payload: Mapped[dict] = mapped_column(JSON)


class InvestigationReview(Base):
    __tablename__ = "investigation_reviews"
    run_id: Mapped[str] = mapped_column(ForeignKey("processing_runs.id"), primary_key=True)
    investigation_id: Mapped[str] = mapped_column(ForeignKey("investigations.id"))
    requirement_id: Mapped[str]
    request_revision: Mapped[int]
    fingerprint: Mapped[str]


class RequirementInvestigationReview(Base):
    __tablename__ = "requirement_investigation_reviews"
    record_id: Mapped[str] = mapped_column(ForeignKey("run_requirements.id"), primary_key=True)
    investigation_id: Mapped[str] = mapped_column(ForeignKey("investigations.id"))
    request_revision: Mapped[int]
    fingerprint: Mapped[str]
