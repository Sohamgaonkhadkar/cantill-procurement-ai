# Solution design

The portfolio architecture diagrams cover the evidence pipeline, state machine, approval transaction and deployment isolation. [Portfolio architecture](docs/PORTFOLIO_ARCHITECTURE.md)

Corvo turns employee requests into explainable purchasing recommendations, then turns authorized approvals into durable purchasing records. Recommendations and commitments are deliberately separate: processing the same batch twice must not purchase twice or consume contract ceiling merely because somebody opened a preview.

This document describes implemented behavior. It does not claim an independent assessment score, unrestricted policy interpretation or external supplier fulfillment.

## 1. Architecture and responsibility boundaries

```mermaid
flowchart LR
  UI[Arena React / TypeScript UI] --> HTTP[FastAPI contracts and authorization]
  HTTP --> Intake[File and text draft extraction]
  HTTP --> Service[Application services and transactions]
  Intake --> Review[Editable candidate rows]
  Review --> Service
  Service --> Engine[Deterministic procurement engine]
  Engine --> Policy[Typed first-match policy interpreter]
  Engine --> Matching[Catalog resolution]
  Engine --> Suppliers[Supplier ranking]
  Service --> DB[(PostgreSQL)]
  DB --> Evidence[Run snapshots and evidence]
  DB --> Queue[Cross-run buyer queue and request history]
  HTTP --> Export[Exact CSV serialization]
```

| Layer | Responsibility | Main implementation |
|---|---|---|
| Interface | Intake, review, evidence inspection, authenticated downloads | `frontend/src/pages/`, `frontend/src/api/` |
| Transport | Typed inputs, validation, authentication, pagination, error envelope | `backend/api.py`, `backend/schemas.py` |
| Intake drafts | Local file readers, column mapping, text segmentation, normalization and issue reporting | `backend/intake.py`, `frontend/src/pages/IntakeWorkspace.tsx` |
| Application services | Snapshot creation, persistence, comparisons and audit events | `backend/service.py` |
| Review queues | Role-filtered requests with run-specific evidence and cross-run commitment exclusion | `backend/api.py`, `frontend/src/pages/BuyerInbox.tsx`, `frontend/src/pages/Overview.tsx` |
| Business engine | Matching, grouping, valuation, contract allocation, routing, consolidation | `backend/engine.py`, `backend/matching.py`, `backend/suppliers.py` |
| Policy | Typed predicates, priorities, versioned parameters, bounded interpretation | `backend/policy.py`, `backend/language.py` |
| Persistence | Relational identities, source membership, commitments and JSON evidence | `backend/db.py`, `migrations/versions/` |

The engine takes explicit input rows, master data and policy snapshots. It does not perform HTTP calls or depend on browser state. The frontend displays server decisions and decimal strings; it does not implement a competing financial evaluator.

## Investigating a saved requirement

The buyer selects a pending requirement from Buyer Inbox or Decision X-Ray. The case stores its original identifiers, source line fingerprint, quantity, and a proposed order date. The source includes all grouped purchase lines. Catalog-defined specification questions are answered individually, with a request revision increment for each accepted answer.

The specialist checks the policy effective on the request date and replays the exact lines against current master data through the existing procurement engine. It reads approved workspace quotations by catalog item and contract sources by exact contract ID. The comparison keeps valuation distinct from the exact amount extended from a quotation. Unconfirmed delivery, incompatible specifications, quote expiry and supplier exclusion disqualify an offer. A saved engine decision that no longer agrees with current evidence requires reprocessing before a review can be prepared.

The verification checkpoint repeats the authoritative reads and hashes their results. Preparing review writes a requirement-scoped binding, then links back to the original Decision X-Ray record. The existing human approval transaction locks the requirement and checks the current investigation hash before running its ordinary policy, supplier, contract, duplicate commitment and approval-count validations. The built-in pump exercise still uses its own legacy binding because it begins before a requirement exists.

Saved-requirement checks run locally in the marked fictional workspace. Eligible quotation evidence in this slice is supplied as approved structured records. General extraction and approval of quotation terms from arbitrary documents remains open. [Workflow](backend/investigations/workflow.py) · [Evidence checks](backend/investigations/evidence.py)

## Unified intake and cross-run review

| Entry point | Input | State and authority |
|---|---|---|
| `POST /api/chat/messages` | Conversational request or grounded lookup | Maintains the leased chat draft. Explicit confirmation submits a complete purchase draft through the existing engine. |
| `POST /api/intake/extract` | File with text or tabular data | Returns candidate rows, source labels, normalization notes and validation issues. The draft remains editable in the browser. |
| `POST /api/intake/draft-text` | Text describing one or more items | Local parsing handles each segment. In the isolated fictional demo, an optional Gemini call proposes verbatim segments after user consent. The server validates that the excerpts occur in the source in order. |
| `POST /api/intake/process` | Reviewed canonical rows and policy selection | Checks the required column set and current masters. The authenticated requester owns their request rows. A successful transaction saves the immutable run, requirements and source memberships. |
| `POST /api/process-batch` | Exact-schema CSV | Retains the existing batch path, invalid-line outcomes, snapshot replay and exact CSV export. |

Text and spreadsheet readers treat document content as input data. Normalization maps recognized headers, preserves decimal text, accepts dates with clear interpretations and applies existing catalog matching. Reviewable intake is capped at 4 MB and 2,000 rows. Ambiguous values and unsupported media types require reviewer input. Uploaded files and live request text stay inside the application. The optional model-assisted path receives consented fictional text under the existing demo egress controls. [Intake implementation](backend/intake.py) · [API](backend/api.py)

Overview queries `GET /api/requirements` by newest run and paginates across the caller's authorized history. Buyer Inbox defaults to the pending cross-run view and due-date order. Search includes the source line's requester and PR number. Each result retains `run_id` and `record_id`, so its detail fetch and approval target the original recommendation. Requester visibility continues to follow run ownership.

The source identity is keyed by PR number and PR line. Migration `006` backfills that identity for existing requisition lines and adds an index. The cross-run pending query follows requirement membership to the commitment ledger, excluding a source already actioned through another run. The column is nullable during a rolling release, and new application writes supply the key. Transactional approval still performs the duplicate-commitment check and the current headroom check. [Migration](migrations/versions/006_request_line_source_key.py) · [Persistence service](backend/service.py)

Policy Reactor accepts PDF, TXT, DOCX and structured JSON. Text documents pass through local extraction and bounded amendment interpretation. Structured JSON is validated against the policy definition. The version records the original source text, upload filename and format, and a SHA-256 hash of the exact uploaded bytes. Review, approval and activation use the existing policy governance rules. [Amendment endpoint](backend/api.py)

## 2. Processing sequence

```text
validate rows and preserve errors
resolve item identities without changing numeric specifications
sort by creation time, PR number and line
select effective policy and group against fixed first-line anchors
for each requirement in chronological order:
    evaluate contract applicability and remaining ceiling
    determine the exact valuation benchmark
    evaluate versioned rules in priority order
    select eligible suppliers and reference prices
    record evidence and batch-local allocations
consolidate compatible PO recommendations against fixed PO anchors
serialize one output row for every original PR line
persist input, data, policy and evidence snapshots
```

Sorting and explicit tie rules make the business result reproducible. Grouping scans existing groups; a simple worst-case bound is quadratic in PR-line count. This favors transparent policy fidelity over an unverified claim of high-volume throughput. The API bounds batches at 20,000 rows, but maximum-size latency on Vercel has not been load-tested. Hosting payload limits can be reached earlier.

## 3. Item resolution and incomplete input

A supplied catalog code takes precedence. Incorrect supplied codes require correction rather than an unrelated fuzzy substitution. Description-only matching normalizes industrial abbreviations while protecting dimensions, model numbers and other numeric specifications. Fuzzy acceptance requires both a confidence threshold and a margin over the next candidate. Ambiguous candidates remain visible for clarification.

For example, a request for a bearing with a different model suffix must not become an apparently similar catalog bearing simply because most words match. An unmatched item follows the new-item path, remains separate from other new items and requires a positive estimate. Invalid quantities, unknown plants, incompatible UoM and malformed rows produce explicit validation outcomes rather than invented values.

Duplicate or blank CSV headers are rejected before processing. This prevents a second `quantity` column from silently replacing the first during dictionary parsing.

## 4. Grouping is separate from PO consolidation

Requirement grouping applies anti-splitting controls before financial limits are evaluated. The anchor is the requirement's first PR line; later members do not extend its creation or need-by windows. If multiple requirements qualify, the earliest eligible one wins. Item, plant and selected policy version must agree. New items remain singletons.

Illustrative example: with a 14-day grouping window, lines on days 0 and 10 may group, but a day-20 line cannot join merely because it is close to the day-10 member. Moving the anchor would silently defeat the limit.

PO consolidation happens after routing. Distinct requirements can share a PO when supplier, plant and route agree and their timestamps fall within the configured window measured from the first requirement. Sourcing requests remain separate. These are two different business relationships, with separate IDs and evidence.

## 5. Valuation, contract selection and exact arithmetic

Contract evaluation records both **applicability** and **usability**. A contract can be valid for the date/item/supplier yet unusable because its remaining ceiling is insufficient. The cheapest usable contract determines contract ordering. If all applicable contracts are exhausted, their lowest applicable rate can still supply the valuation benchmark. Otherwise valuation falls back to the configured historical window, then the item standard price.

Requirement value and eventual direct-PO reference price are distinct facts. Routing can use a negotiated valuation benchmark while a preferred-supplier order uses that supplier's own reference price. Both sources are retained so a buyer can explain the difference.

All financial arithmetic uses bounded `Decimal` values with a 64-digit context. Routing uses exact values; CSV presentation rounds requirement values to two decimals using half-up rounding. Unit rates retain supplied precision. JavaScript never recomputes these decisions.

## 6. Supplier eligibility and explainable ranking

Eligibility is checked before ranking: only Active suppliers with qualifying item history or a started contract enter the preferred list. A historical relationship can remain relevant after a contract expires; a future contract cannot qualify early. Blocked and Inactive suppliers cannot receive orders or sourcing suggestions.

The baseline score weights normalized frequency, recency, contract history, delivery and quality at 25/25/20/15/15. Frequency is logarithmically scaled and capped to avoid overwhelming performance measures. Ties use supplier ID. Reference prices come from the supplier's latest qualifying item PO, otherwise its latest started item contract. Exact formulae and alternative choices appear in DECISIONS.md.

Sourcing starts with the preferred list, then adds eligible category suppliers by delivery/quality performance. If fewer suppliers exist than requested, Corvo returns the actual eligible set and explains the shortfall. It never invents suppliers to fill a requested count.

## 7. Policy amendments without application code changes

```mermaid
stateDiagram-v2
  [*] --> Draft
  Draft --> Draft: edit structured rules / preview / simulate
  Draft --> ReviewedDraft: source reconciliation
  ReviewedDraft --> Approved: approval
  Approved --> Active: activation
  Active --> Superseded: withdrawal
```

ReviewedDraft in the diagram means a draft with its governance review flag set; it is not a separate API status. Editing a draft clears its review state.

The interpreter accepts registered facts, typed comparisons and nested AND/OR/NOT conditions. Limits, windows, supplier counts, weights, priorities and routes are policy data. Unknown facts/operators are rejected. Uploaded content cannot execute Python or JavaScript.

The following is an illustrative rule fragment, not a complete upload document:

```json
{
  "id": "chakan-bearing-review",
  "priority": 15,
  "when": {
    "all": [
      {"fact": "requirement.plant", "op": "eq", "value": "CHK1"},
      {"fact": "item.category", "op": "eq", "value": "Bearings"},
      {"fact": "requirement.group_value_inr", "op": "gte", "value": "250000"}
    ]
  },
  "route": "RFQ",
  "reason": "Additional competition for the specified plant and category"
}
```

A complete policy also requires version, effective date, parameters and all intended rules. Priority is a business choice: this fragment runs before the baseline contract rule and must therefore be reviewed consciously. The schema registry exposes supported facts and operators.

The controlled-language compiler proposes changes from supported statements. Unresolved clauses stay visible and block ordinary review. A reviewer can author the correct DSL through the existing editor and acknowledge manual reconciliation. This is policy-data editing, not an application-code change. A condition requiring an entirely new underlying business fact or engine operation is outside this guarantee.

## 8. Recommendations, approvals and concurrency

Each run contains immutable input, master-data and policy snapshots, hashes and detailed evidence. Replay evaluates those snapshots rather than current data. New policies and later purchasing actions do not rewrite an earlier recommendation.

Approval operates on durable records in a transaction. It checks role, run scope, duplicate source commitments and current contract headroom. PostgreSQL row locks coordinate concurrent approvals; unique source commitments prevent the same PR line from purchasing twice across runs. A consolidated PO approval states the affected requirement scope. Simulations reserve no live ceiling.

An override retains the original recommendation and requires a written reason. The implemented override surface supports conservative sourcing routes instead of arbitrary direct orders that could bypass supplier and contract safeguards. Records are internal purchasing actions; no external PO transmission is claimed.

## 9. Evidence and operational boundaries

Decision evidence includes matching candidates, source lines, fixed anchors, exact valuation, contract rejection reasons, evaluated policy rules, supplier score components and selected price references. The buyer can inspect why the route was chosen, not just see its label.

Production uses Vercel/FastAPI with persistent Neon PostgreSQL. PDFs are processed in memory; original task files and credentials remain outside public source. Evaluator accounts are private and scoped; public controlled-role credentials authorize only the isolated fictional demo. Individual accounts retain requester isolation, password hashing, revocable sessions and throttling.

Known limitations include bounded language parsing, manual handling of scanned amendments, no signature authenticity verification, no corporate SSO/MFA/recovery, no external supplier dispatch and no exhaustive load/penetration testing. See VALIDATION.md for executed evidence and the limits of the assessment.

## Isolated demonstration data

The optional demo in Request Studio’s file view uses explicit fictional inputs from backend/demo.py and the unchanged procurement engine. Authenticated preview/export endpoints compute in memory against a fresh synthetic dataset and v5.0 policy; they never invoke run persistence, current master-data loading or purchase approval services. Nine input rows exercise all supported route families, grouping and invalid-line handling. Uploaded demo CSVs can alter the calculations, with a 200-row resource bound. Responses identify synthetic_preview and persistent=false; downloads are named synthetic-demo-*.csv. Ordinary assessment processing is unchanged.

## Local RAG and optional Gemini conversation

The `backend/ai` subsystem separates conversational planning, authorized retrieval, independent field validation, read-only tools and final persistence. It never substitutes a language model for matching, grouping, financial arithmetic, policy evaluation, ranking or approval. The original parser remains available when the provider is disabled, misconfigured, rate limited or unavailable.

Knowledge ingestion is an explicit owner operation. Text paragraphs and PDF pages become versioned chunks with stable IDs, SHA-256 content hashes, source metadata, visibility, classification and review status. Drafts are excluded from search. Revised mutable sources supersede earlier contents. Policy retrieval checks the authoritative policy calendar, so a draft or future version cannot masquerade as the current rule. PostgreSQL combines parameterized full-text search and exact identifier matching; optional embeddings add reciprocal-rank fusion. The vector extension is optional, with a bounded local cosine fallback for stored embeddings. No private challenge PDF is indexed automatically, and cold starts perform neither indexing nor external calls.

Twelve Pydantic-validated tools expose finite read-only capabilities. They reuse current engine and authorization services rather than accepting SQL, arbitrary URLs or executable code. Current contract headroom and supplier rankings are retrieved from operational records. Source citations are constructed by the backend; model citation IDs, numeric claims and entity references are checked against supplied evidence. Insufficient or invalid grounding returns the actual local evidence instead of fabricated model output.

Each chat turn reserves a database-backed lease and revision in a short transaction. Retrieval and provider calls happen after it closes. Finalization rechecks the authenticated actor, lease and revision. Client request IDs make completed retries idempotent, including purchase confirmation. A knowledge acknowledgment cannot create a purchase request. Only explicit confirmation of a complete, freshly validated draft reaches `execute_run`; returned `run` objects are real stored engine results.

External processing is **disabled for the live workspace**, even if a provider key is present. The isolated fictional demo additionally requires a per-turn user acknowledgment, an explicit external-call flag and approved provenance. Known private identifiers and credential patterns are rejected before the SDK client is created. Arbitrary uploaded sources, procurement decisions and supplier rankings stay local unless their complete provenance is approved; public-looking identifiers alone are insufficient. No private conversation history is silently appended to a model prompt.

The optional provider calls Google directly using `GEMINI_API_KEY` on the server and Google's documented OpenAI-compatible endpoint. Vercel AI Gateway is not used. The reviewed free-tier allowlist is `gemini-3.5-flash-lite` for conversation/tool calls and `gemini-embedding-001` for text embeddings. Google project quotas and availability still apply; the application neither enables billing nor switches to a paid model. These model IDs and free-tier status were checked in [Google's pricing](https://ai.google.dev/gemini-api/docs/pricing) and [model documentation](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) on 17 November 2026. The key's Google project must remain on the Free plan. Free-tier content may be used to improve Google's products, reinforcing the fictional/public-only boundary.

Provider calls have a 20-second default timeout and at most one short, independently metered retry for HTTP 500, 502 or 503. Rate-limit responses and timeouts do not trigger that retry. Context/output, tool calls and distributed request/token budgets are bounded. Usage records contain model, token counts, status and latency, without prompts, source documents or credentials. Unknown-usage failures retain a conservative token reservation. `/api/ai/status` reports configuration and enablement; a configured key alone is not proof of a successful model response. Local and mocked tests are reported separately from deployed real-provider verification.

The data boundary combines deployment isolation, explicit user acknowledgment, source provenance and known-sensitive-pattern rejection. It cannot prove that arbitrary user-entered text is fictional. The public demo must therefore be used only with fictional requests and approved public documentation. Private evaluator workflows remain on the live workspace, where external calls are disabled.


## Evaluation hardening extensions

Source interpretation now records proposed, preserved, unresolved and conflicting clauses separately. Explicit exceptions compile to negated conditions; dated rules use registered date predicates. Exclusions, ranking weights and additional sourcing approvals are validated policy parameters, so the UI does not implement a second procurement engine. All source ambiguities still stop ordinary approval.

An additional-approval sourcing rule creates a pending vote record, then waits for a different authenticated reviewer. Only the quorum transaction creates the sourcing action and source commitments. Atomic row and advisory locks coordinate this flow with policy activation and catalog updates. Read-only simulations and immutable exports do not consume ceiling or trigger approvals.

Grouping indexes candidate groups by item, plant and policy version while preserving chronological earliest-anchor selection. Commit approval checks source identities in a set query and reuses one current contract-headroom snapshot. Direct contract retrieval removes client-side register-page scanning. None of these changes alter the original routing thresholds or ranking formula.

## Banyan Forge seed pipeline

The expanded fictional dataset enters Corvo through the existing master-data, policy, evidence, processing and approval services. The architecture diagram shows the workspace marker and the parallel document verification path. [Seed architecture](docs/BANYAN_FORGE_PORTFOLIO.md#how-records-reach-the-application)
