# Corvo Procurement OS portfolio engineering report

## Summary

The local portfolio branch connects reviewable intake to saved-requirement investigations, approved quotation records and the original human approval workflow. Evidence checks run through the existing procurement engine. An optional model can choose one bounded follow-up after seeing the set of available evidence analyses. It has no purchasing tools. The verified release targets are the Vercel production portfolio and the owner-authenticated Cloud preview. Both use fictional data.

The independently reviewed remote portfolio revision is `bb2827cc9e21f14eab1f9ad4c44b9f56838c4a4a`. This report describes implementation commit `b85d0310ce534b9aaf00716d6c3916af08a1f821` on `portfolio/corvo-2` and the subsequent dependency and documentation commits on the same branch. The lockfile additionally resolves the audited cross-spawn dependency to 7.1.2. The frozen assessment main revision is `e28bf60d17e6992908ea0e855d7013dac68b140a`.

## Preservation and parser decision

I inspected the two commits on `post-assessment/demo-contract-parser` through `9dd37db407cd786702859701735e4d56f392733d`. The portfolio adapts the text extraction branch and its tests directly. It accepts the two documented fictional layouts in the isolated public demo path. It validates grouped decimals, consumed value, complete line counts and canonical master identities. An incomplete contract remains a pending proposal labeled for manual entry. The assessment parser path, policy engine and frozen Git history retain their established semantics. [Parser](backend/ingest.py) · [Parser regressions](tests/test_demo_contract_parser.py)

## Implementation and architecture

| Area | Implementation |
|---|---|
| Intake and catalog validation | `backend/intake.py`, `backend/matching.py`, `backend/ai/intent.py` and `backend/ai/coordinator.py` validate configured technical options before draft submission and preserve the confirmed values in the original line descriptions. |
| Saved cases | `backend/investigations/context.py` and `workflow.py` preserve original run and requirement IDs, membership, quantity, unit, dates, revision and progress. Specification and delivery corrections invalidate the previous brief and approval binding. |
| Document intelligence | `backend/investigations/quotations.py` extracts candidate quotation fields and excerpts, stores original hashes, requires role-controlled review and supersedes earlier revisions. Raw drafts remain owner-scoped. |
| Commercial evaluation | `backend/investigations/evidence.py` compares supplier status, category, exact amount, units, currency, expiry, confirmed delivery and contract conditions using scoped records. Missing evidence leads to a hold. |
| Provider and egress | `backend/investigations/planning.py` validates one enum-only follow-up choice. The fixture registry pins source lineage and requires explicit consent. Unknown scope or output falls back locally. |
| Purchasing security | `backend/investigations/workflow.py`, `backend/api.py`, and `backend/db.py` protect same-run and copied-run purchasing paths. The portfolio approval lock precedes requirement locks, and final purchase writes require validated current state. |
| Frontend | `InvestigateRequirement.tsx` starts cases from Buyer Inbox and Decision X-Ray. `Investigations.tsx` shows context, clarification, options, citations and trace. `QuotationReview.tsx` supports administrator review. |
| Reproduction and delivery | `portfolio/compose.yaml`, `.github/workflows/portfolio.yml`, the evaluation scripts, OpenAPI and generated frontend contract reproduce core checks. |

[Architecture diagrams](docs/PORTFOLIO_ARCHITECTURE.md) · [Interview guide](portfolio/INTERVIEW.md) · [Traceability](REQUIREMENTS_TRACEABILITY.md)

## Representative workflow

The valve request `VALVES-001` groups two fictional lines into 120 units. The PR was created on 16 September 2027, the proposed order is 20 September, and delivery is required by 15 October. After PN40 clarification, the engine routes to RFQ. The eligible offer from A costs INR 4,800 per unit, extending to INR 576,000. Policy excludes B. C’s quotation expires before the order date. Preparing review links to the original requirement and creates no additional run. A delivery-date correction re-evaluates offers and invalidates the old review. If the corrected date differs from the canonical request, the user must submit a corrected request to enable purchasing review.

![Fictional control valve evidence brief](docs/assets/portfolio-valve-brief.png)

## Model contribution and evaluation

The previous pump benchmark remains reproducible. The additional saved-requirement benchmark has 30 synthetic cases covering six categories and five commercial conditions. These cases are reproducible independent fixtures for regression against the workflow, with related variants within each condition. They are not measurements of real-world inference quality or a separately collected held-out corpus. Its local run passed 30 of 30 checks, recorded zero commitments and used zero provider tokens. The median elapsed time was 125.5 ms in one run under concurrent workspace load.

The provider test uses an SDK stub. The approved fictional request supplies the user objective `review_options` and a closed set of available follow-ups. The stub returns `{"followup":"delivery_readiness"}`. The coordinator adds a cited fulfillment analysis where the deterministic comparator adds quote lifecycle evidence. Both select the same procurement route and feasible option. A malformed response and a changed source each produced local fallback. No live provider token count, cost or comparative quality can be inferred from these checks.

The live comparison command requires an approved server credential and consent for the built-in synthetic fixture. No approved OpenAI credential was available for this verification. [Evaluation details](portfolio/EVALUATION.md)

## Security and repository hygiene

The role and scope tests cover requester denial, owner-only quotation exclusion, incompatible provider output, source provenance changes, stale evidence, and copied-run approval. The dependency audit flagged the locked Windows process-spawning dependency. Updating the single transitive lockfile entry to `cross-spawn@7.1.2` cleared the production npm audit. Python dependency consistency passed. These runs cover the tested dependency inventory and application paths. They are not a production penetration test.

## Release-readiness

| Area | State |
|---|---|
| Saved requirements, catalog clarification, original review handoff, revised quote evidence, no duplicate purchasing action | Implemented and verified through backend, benchmark or browser checks as listed in Validation. |
| Adaptive follow-up and egress minimization | Implemented and verified at the SDK boundary with controlled data and a stub. Live contribution remains unverified. |
| PDF contracts and quote drafts | Contract parser supports two fictional layouts. The quotation workflow supports labeled UTF-8 text, JSON and text-based PDF. OCR, arbitrary quotation and contract clause interpretation, and broader document classes remain incomplete. |
| Retrieval | Approved workspace and effective-date filters, exact item and contract joins, typed evidence and claim-level citations are implemented. A new cross-category hybrid or semantic retrieval evaluation remains incomplete. |
| Contract and date semantics | Separates order date, request policy date, quotation validity and confirmed delivery. Structured contract delivery commitments are evaluated separately from validity obligations. The portfolio remains a planned-date simulation. Historical replay of superseded quotation documents and operational action-time semantics are incomplete. |
| Review and procurement route coverage | Existing routes remain visible. The investigation handoff supports RFQ, RFP and compatible contract PO. Evidence options for other routes and arbitrary grouped allocation behavior need additional validation. |
| CI and packaging | The GitHub Actions workflow is defined locally. No hosted CI run is claimed. The Compose configuration parses, but the Docker image build was blocked by workspace storage exhaustion and Python index certificate trust. |
| Vercel and GitHub | The main Vercel domain serves the portfolio using its dedicated Neon database. The prior assessment deployment remains available for rollback. The GitHub branch was not published as part of the Vercel promotion. |

Core code is suitable for local technical review. The full mandate is not yet ready for a hosted release. No new framework, autonomous purchasing action, or public administrator role was introduced.

## Setup, smoke checks and publication

Follow the [portfolio setup](portfolio/README.md) to initialize a dedicated loopback database, apply migrations, seed fictional records, and build the frontend. Use `GET /health` to verify database connectivity and `GET /openapi.json` to verify `/api/investigations/from-requirement` and `/api/investigations/quotation-drafts`. Open Buyer Inbox, work through the valve case and inspect the original requirement. See the [validation record](VALIDATION.md) for executed commands and the [deployment diagram](docs/PORTFOLIO_ARCHITECTURE.md#deployment-isolation) for network boundaries.

When authorized to publish this reviewed branch, use these Git commands from the portfolio checkout. They preserve the assessment branch.

```bash
git status --short --branch
git rev-parse HEAD
git ls-remote origin refs/heads/main refs/heads/portfolio/corvo-2
git push origin HEAD:refs/heads/portfolio/corvo-2
git ls-remote origin refs/heads/portfolio/corvo-2
```

A future Vercel update needs explicit approval, deployment-specific configuration for the separate portfolio database, and a hosted revision and workflow check. Reuse of the assessment project or its data is outside this release.

[Hosted release procedure](docs/VERCEL_PORTFOLIO.md)

## Banyan Forge expansion

Standard is verified on a separate local SQLite workspace. The release includes real seed counts, a non-mutating policy comparison, representative upload tests and the reproducible demonstration ZIP. [Implementation and limitations](docs/BANYAN_FORGE_PORTFOLIO.md)

## Completion verification

| Requirement | Status | Evidence |
|---|---|---|
| Unified request intake and authorization | Implemented and verified | Request Studio supports reviewable multi-item files and narrative, and the Buyer Inbox and Decision X-Ray use persisted requirement IDs. The selected-run actions now capture the selected ID for replay and export. |
| Saved-requirement investigation and evidence | Implemented and verified | Item and date context, clarification, scoped citations, quote and delivery checks, provider fallback, concurrency, and human approval checks ran in the backend regression and saved-case evaluation. The full 45-case Standard list is paginated. |
| External model quality | Externally blocked | The environment supplied no live OpenAI credential. The 30 held-out regression cases passed in deterministic mode. Related scenario families and provider stubs cannot measure general model quality or live cost. |
| Standard dataset | Implemented and verified | Migrations and Standard generation completed in SQLite and PostgreSQL 16. The generated register has 600 items, 160 suppliers, 225 contracts, 12 plants, 20 categories and 1,440 quotations. Whole-database counts and generated supplier and contract breakdowns are in the dataset guide. |
| Fictional knowledge documents | Implemented and verified | The Standard corpus includes 120 approved catalog specification sheets. The full index contains 2,416 documents, including approved quotations and underlying master records. |
| Large data stress test | Implemented and verified locally | Large seeded in SQLite with 20,002 historical lines and 8,202 requisition lines. Authenticated overview, queue, search, supplier, contract, investigation and simulation requests ran on real data. [Measured timings](docs/BANYAN_FORGE_PORTFOLIO.md#large-profile-benchmark) |
| Policy Reactor | Implemented and verified | Real API simulations, structured changes, four amendment formats, conflict handling, review, approval and activation are covered. Six pinned Standard comparisons preserved purchase commitments and contract ledger counts. Tests exercise a true grouping split and a second-approver change with no route change. |
| Document package | Implemented and verified | 47 upload files, 10 investigation prompts, a manifest and two guides. The generator rechecks actual parsers, and API tests exercise requisitions, contract PDFs, quotations and four amendment formats. The ZIP regenerated byte for byte. |
| Browser checks | Implemented and verified for Standard | All three expanded checks passed. The 11 failures from the first general browser run passed on focused reruns. A clean uninterrupted run of the full legacy suite has not been recorded. |
| CI | Implemented and verified | The published implementation passed both GitHub Actions jobs, with 360 backend tests and seven portfolio Chromium checks. [GitHub Actions](https://github.com/Sohamgaonkhadkar/cantill-procurement-ai/actions/runs/47991870036) |
| Deployment | Externally blocked pending separate authorization | The code and isolated local data are ready for review. Vercel still serves the earlier release with the public fictional Requester login. No new production or assessment deployment was part of this release. |

The [architecture](docs/PORTFOLIO_ARCHITECTURE.md) diagrams cover request execution, model and evidence boundaries, entity relationships, authentication, case state, purchasing and seed isolation. The [interview guide](INTERVIEW_GUIDE.md) links both walkthroughs and the [downloadable ZIP](portfolio/demo_documents/Corvo_Procurement_Demo_Kit.zip). [Commands and test results](VALIDATION.md#completion-verification)

[Desktop Policy Reactor screenshot](docs/assets/banyan-policy-desktop.png) · [Mobile request history screenshot](docs/assets/banyan-overview-mobile.png)
