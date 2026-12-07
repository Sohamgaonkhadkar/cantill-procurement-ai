# Corvo 2.0 branch guide

For the later release-candidate work, see quotation review, adaptive follow-up, correction and verification in the [engineering report](../FINAL_ENGINEERING_REPORT.md).

The `portfolio/corvo-2` branch contains unified intake, the fictional pump pilot, and a local workflow for investigating saved purchase requirements. The published intake revision is `e5de88b`. The saved-requirement work is a subsequent local revision. [GitHub branch](https://github.com/Sohamgaonkhadkar/cantill-procurement-ai/tree/portfolio/corvo-2)

## Problems addressed

| Previous workflow | Current behavior | What to inspect |
|---|---|---|
| Request Studio and Batch Lab were separate navigation destinations. | Request Studio has two modes, **Describe a request** and **Files and multiple items**. An existing `/batch-lab` link still opens the file and run view. | [Intake workspace](../frontend/src/pages/IntakeWorkspace.tsx) |
| The conversational draft held one item. | A user can enter multiple items in the same text, upload several lines or add rows manually. An optional Gemini pass can suggest verbatim item excerpts from consented fictional text. | [Intake service](../backend/intake.py) |
| A source file needed the exact CSV headers before the batch could be processed. | Reviewable intake accepts CSV, TSV, XLSX, JSON, DOCX, plain text and text-based PDF. Known headers, unambiguous dates, catalog items and units are normalized. The user can correct missing or flagged values before processing. | [Intake API and export contracts](../openapi.json) |
| Overview showed requests from the latest run. | Overview shows purchase request history across accessible runs, with search, pagination and links to the original run evidence. | [Overview](../frontend/src/pages/Overview.tsx) |
| Buyers had to open runs individually to find previous pending work. | Buyer Inbox includes pending requirements across runs by default. Buyers and admins can search by requester or PR number, sort by due date and narrow to a run. | [Buyer Inbox](../frontend/src/pages/BuyerInbox.tsx) |
| Policy Reactor accepted PDF, TXT and JSON, with limited visible attachment detail. | Policy Reactor also accepts DOCX and shows the filename and format on the draft. The draft records a SHA-256 hash of the uploaded bytes alongside the extracted text. | [Policy Reactor](../frontend/src/pages/PolicyReactor.tsx) |
| Buyers had individual records and rule evidence to examine. | **Investigate requirement** opens a case for an existing pending requirement. The case checks the saved decision against current evidence and links back to the same run and requirement. The separate pump walkthrough remains available in **Investigations**. | [Investigation guide](../portfolio/README.md) |

## Try the branch

1. Run the fictional PostgreSQL setup and sign in through **Controlled role account** as **Buyer** or **Admin**. The portfolio fills a fictional role password automatically. [Local setup](../portfolio/README.md#start-locally)
2. Go to **Request Studio → Files and multiple items**. Upload a file with labels such as `Request ID`, `Site`, `SKU` and `Qty`, or choose **Describe several items** and give an explicit quantity for each item. Review the normalized values and use **Process reviewed lines** to create a run.
3. Open **Overview**, look up the request number, and inspect the requirement. Use **Buyer Inbox** to locate older pending items by due date, requester, or PR number. The **Processing run** filter is available when a review concerns one run.
4. As an admin, open **Policy Reactor**. Choose the base policy, enter a new version and effective date, and upload an amendment. Inspect the source metadata and unresolved clauses before simulation and review.
5. In **Buyer Inbox**, select a pending requirement and choose **Investigate requirement**. Enter the proposed order date, answer applicable specification questions, and use the cited brief to return to the original record in **Decision X-Ray**. The optional valve fixture provides a complete example. [Buyer demo](../portfolio/README.md#run-the-buyer-demo)

Reviewable input is capped at 4 MB and 2,000 rows. Exact-schema CSV uses the established batch processor, which has a 4,000,000-byte HTTP cap and a separate 20,000-row parser bound. Paste text or enter rows manually when the source is scanned, encrypted, or in an unsupported format. For a date such as `04/05/2027`, choose the intended day and month during review.

## Architecture at a glance

```mermaid
flowchart LR
    A[Conversation, file, or multi-item text] --> B[Candidate request fields]
    B --> C[User review and explicit submission]
    X[Exact-schema CSV] --> D[Deterministic validation and procurement]
    C --> D
    D --> E[(Immutable run and requirement snapshots)]
    E --> F[Overview, Buyer Inbox, and Decision X-Ray]
    F --> I[Saved requirement investigation]
    I --> J[Read policy, contract and quotation evidence]
    J --> K[Verify brief and bind original requirement]
    K --> G[Authorized buyer approval]
    F --> G
    G --> H[(Commitment ledger and purchasing records)]
    P[Policy amendment document] --> Q[Draft, review, approval, activation]
    Q --> D
```

The three new intake endpoints are `POST /api/intake/extract`, `POST /api/intake/draft-text` and `POST /api/intake/process`. The first two return candidate rows and issues. The process endpoint checks the full canonical row shape and validates it against current masters before recording a run. The same procurement engine and policy calendar serve every entry point. [Architecture](../SOLUTION_DESIGN.md#unified-intake-and-cross-run-review) · [Engineering decisions](../DECISIONS.md#corvo-20-branch-decisions)

The queue reads from persisted requirements and ties each action to its original run. Migration `006` adds a stable source identity to existing requisition lines. The cross-run pending view excludes a recommendation whose source line already has a commitment. Transactional approval uses the commitment ledger to enforce the final check. [Migration](../migrations/versions/006_request_line_source_key.py) · [Traceability](../REQUIREMENTS_TRACEABILITY.md#corvo-20-branch-requirements)

## Saved requirement investigations

The portfolio API opens cases through `POST /api/investigations/from-requirement`. It records the original run, requirement, line membership, quantity, unit, delivery location and dates. It reads the policy effective on the request date. Quote expiry and contract validity are checked against the proposed order date, and delivery evidence is compared to the earliest required delivery across the grouped lines. Migration `007` binds the prepared review to the original requirement. No new processing run is created for that handoff. [Architecture](../SOLUTION_DESIGN.md#investigating-a-saved-requirement) · [Migration](../migrations/versions/007_requirement_investigation_reviews.py)

## Verification and deployment

The application revision passed 322 backend tests with four skips. Five Chromium tests covered the fictional investigation, corrected imports, multi-item intake, cross-run review, mobile CSV preview, and policy presentation and governance. A clean local checkout completed the Vercel build script, frontend production build, PostgreSQL migrations and role bootstrap. [Branch verification](../VALIDATION.md#corvo-20-branch-checks)

The existing Vercel production project serves the assessment release. During the branch check, its public API schema still lacked `/api/intake/extract`. A Vercel deployment for this branch is awaiting authenticated project access. Once the release is deployed, verify that Vercel reports the intended Git revision and that the deployment exposes the new intake route before treating its URL as the branch release. [Existing production API schema](https://corvo-procurement.vercel.app/openapi.json)
