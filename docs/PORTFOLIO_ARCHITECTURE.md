# Portfolio architecture

[System design](../SOLUTION_DESIGN.md) · [Engineering decisions](../DECISIONS.md) · [Release report](../FINAL_ENGINEERING_REPORT.md)

## System and request execution

```mermaid
flowchart LR
    Studio[Request Studio] --> Draft[Conversation or reviewable rows]
    Draft --> Confirm[Explicit human confirmation]
    Confirm --> Engine[Deterministic procurement engine]
    Engine --> Run[(Run, requirements and PR membership)]
    Run --> Inbox[Buyer Inbox]
    Run --> Xray[Decision X-Ray]
    Inbox --> Investigation[Portfolio investigation]
    Xray --> Investigation
    Investigation --> Brief[Cited brief and human review]
    Run --> Approval[Purchasing transaction]
    Brief --> Approval
    Approval --> Ledger[(Commitments and contract ledger)]
```

The same engine resolves catalog identities, groups requirements, selects effective policy, calculates decimal values and evaluates business rules. The reviewable intake checks configured catalog specifications before submission. The conversational state records confirmed technical facts, then preserves them in canonical line descriptions. The legacy exact-schema assessment CSV path retains its usual behavior.

## Evidence and model-assisted investigation

```mermaid
flowchart TD
    Quote[TXT, JSON or text PDF] --> Candidate[Candidate terms and source excerpts]
    Candidate --> Review[Authorized admin reconciles commercial terms]
    Review --> Store[(Versioned knowledge documents and chunks)]
    Policy[Policy and contract records] --> Store
    Case[Authorized saved requirement] --> Tools[Policy, contract and sourcing reads]
    Store --> Tools
    Tools --> Verify[Re-read and compare fingerprints]
    Verify --> Optional[Select one bounded follow-up]
    Optional --> Local[Local objective rules]
    Optional --> Allowlist[Approved fixture and consent]
    Allowlist --> OpenAI[OpenAI receives closed enums]
    Local --> Evidence[Backend creates cited findings]
    OpenAI --> Evidence
    Evidence --> Brief[Verified brief or evidence hold]
```

The primary evaluation always runs locally. The model response is a strict one-field enum. The backend chooses the available follow-ups from verified evidence. At most one is executed. No raw sources, buyer free text, identifiers or credentials enter the external prompt. An unsupported response or an unverified source revision falls back to local rules. Follow-up findings supplement the brief, while the mandatory evidence fingerprint and transaction decide whether review can proceed.

## Data relationships

```mermaid
erDiagram
    RUN ||--o{ REQUIREMENT : records
    REQUIREMENT ||--|{ MEMBERSHIP : groups
    PR_LINE ||--o{ MEMBERSHIP : contributes
    REQUIREMENT ||--o| REVIEW_BINDING : governs
    INVESTIGATION ||--o{ REVIEW_BINDING : supplies
    KNOWLEDGE_DOCUMENT ||--|{ KNOWLEDGE_CHUNK : contains
    CONTRACT ||--o{ CONTRACT_LEDGER : consumes
    PR_LINE ||--o| COMMITMENT : uses_source_identity
```

The run snapshot contains the historical recommendation. Current approval status is stored on the requirement record. The investigation stores its case revision, request revision, source line hash, confirmed specifications, trace, evidence and lease. The review binding keys the verified case to the original requirement. The stable PR-line digest prevents a copied run from bypassing the binding.

## Authentication and authorization

```mermaid
flowchart LR
    Login[Role account or individual login] --> Session[Verified session and workspace scope]
    Session --> Requester[Requester sees owned requests]
    Session --> Buyer[Buyer reviews workspace requirements]
    Session --> Admin[Admin reviews documents and policy]
    Buyer --> Guard[Evidence freshness and purchasing authorization]
    Admin --> Guard
    Guard --> Commit[Audited transaction and distinct reviewer check]
```

The default hosted profile allows a fictional Requester when enabled. The disposable Render container also enables separate fictional Buyer and Admin identities using `CORVO_DISPOSABLE_ROLE_DEMO=true`. This requires the verified portfolio fixture and a database on 127.0.0.1. The public credentials map to guest accounts. Operational credentials stay private and owner actions remain blocked. Saved investigations are scoped to their owner. Policies, quotation reviews, and purchasing operations use separate role checks.

Request Studio accepts draft intake and explicit submission. Buyer and Admin can open Policy Reactor for cited rule and version questions. Buyer Inbox binds explanations to a specific stored run and requirement. The server checks the role and conversation scope before returning history or citations. Requester views omit policy snapshots and rule traces, and earlier requester chat sessions without an intake scope are closed to prevent disclosure from mixed conversations.

Request Studio is the canonical intake page. Bookmarks for `/batch-lab` open `/request-studio?view=upload` and retain the original run and intake parameters.

## Investigation state

```mermaid
stateDiagram-v2
    [*] --> AwaitingClarification
    [*] --> ReadyToGather
    AwaitingClarification --> ReadyToGather
    ReadyToGather --> Working
    ReadyToGather --> Paused
    Paused --> ReadyToGather
    Paused --> ReadyToVerify
    Working --> ReadyToVerify
    ReadyToVerify --> Working
    ReadyToVerify --> Paused
    Working --> Verified
    Working --> EvidenceHold
    Working --> Stale
    Working --> Retryable
    Retryable --> Working
    Verified --> Stale
    Verified --> ReadyToGather: correction
    EvidenceHold --> ReadyToGather
    Stale --> ReadyToGather
```

Checkpoints use optimistic revision, a lease, bounded transaction waits, and two read stages. An expired worker cannot save results after another worker reserves the checkpoint. A date correction evaluates a scenario and invalidates the old review. The corrected purchase request must be separately validated and saved before purchasing approval.

## Approval sequence

```mermaid
sequenceDiagram
    actor Buyer
    participant API
    participant DB
    Buyer->>API: Open review and submit approval
    API->>DB: Lock catalog, contracts, policy calendar and portfolio approval path
    API->>DB: Lock requirement and verify run binding
    API->>DB: Re-read required evidence and compare case fingerprint
    API->>DB: Validate current policy, group, headroom and duplicate commitments
    alt A check fails
        API-->>Buyer: Conflict with reason
    else Human approval requirements satisfied
        API->>DB: Commit sourcing or order and append audit
        API-->>Buyer: Recorded status
    end
```

## Contract proposal extraction

The upload extracts PDF text once, selects the parser for the workspace, and validates the draft against the catalog. The proposal stores the extracted text and SHA-256 of the original PDF bytes. When Buyer or Admin loads a pending proposal that saved a legacy parser error, the API reinterprets that text with the current workspace parser. This refreshes the review draft in the response. Approval separately validates the submitted terms and writes the contract and its provenance.

## Deployment isolation

```mermaid
flowchart LR
    Owner[Authenticated preview owner] --> Proxy[Codex Cloud preview]
    Proxy --> App[Portfolio FastAPI and static build]
    App --> Database[(Dedicated loopback corvo_portfolio database)]
    Assessment[Existing Vercel assessment] --> Private[(Assessment resources)]
```

The portfolio app requires its feature flag, dedicated loopback database identity and seed marker. The single-host Compose configuration is designed for Linux host networking and a loopback-only API. The Vercel candidate mode uses a dedicated TLS database, role and schema. [Hosted release procedure](VERCEL_PORTFOLIO.md) No persistent job worker is part of the checkpoint design.

## Fictional data and document generation

```mermaid
flowchart LR
    Generate[Fixed-seed generator] --> Validate[Validate relationships, values and dates]
    Validate --> Marked[Marked local portfolio workspace]
    Marked --> DB[(Master data, policy, runs and approvals)]
    DB --> Views[Procurement views and Policy Reactor]
    Validate --> Files[Demo document generation]
    Files --> Parse[Application parser checks]
    Parse --> Kit[Demo ZIP and manifest]
    DB --> Evidence[Indexed evidence and investigations]
```

The expansion requires a marked local portfolio database and rejects hosted execution. The seed creates runs, approvals and policy versions through the procurement and policy services. [Banyan Forge setup and validation](BANYAN_FORGE_PORTFOLIO.md)
