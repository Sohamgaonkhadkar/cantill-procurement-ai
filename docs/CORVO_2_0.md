# Corvo 2.0 branch guide

The `portfolio/corvo-2` branch contains the fictional investigation pilot and the unified request workflow. The application changes are in `e5de88b`. This guide describes the branch behavior and the release evidence. [GitHub branch](https://github.com/Sohamgaonkhadkar/cantill-procurement-ai/tree/portfolio/corvo-2)

## Problems addressed

| Previous workflow | Current behavior | What to inspect |
|---|---|---|
| Request Studio and Batch Lab were separate navigation destinations. | Request Studio has two modes, **Describe a request** and **Files and multiple items**. An existing `/batch-lab` link still opens the file and run view. | [Intake workspace](../frontend/src/pages/IntakeWorkspace.tsx) |
| The conversational draft held one item. | A user can enter multiple items in the same text, upload several lines or add rows manually. An optional Gemini pass can suggest verbatim item excerpts from consented fictional text. | [Intake service](../backend/intake.py) |
| A source file needed the exact CSV headers before the batch could be processed. | Reviewable intake accepts CSV, TSV, XLSX, JSON, DOCX, plain text and text-based PDF. Known headers, unambiguous dates, catalog items and units are normalized. The user can correct missing or flagged values before processing. | [Intake API and export contracts](../openapi.json) |
| Overview showed requests from the latest run. | Overview shows purchase request history across accessible runs, with search, pagination and links to the original run evidence. | [Overview](../frontend/src/pages/Overview.tsx) |
| Buyers had to open runs individually to find previous pending work. | Buyer Inbox includes pending requirements across runs by default. Buyers and admins can search by requester or PR number, sort by due date and narrow to a run. | [Buyer Inbox](../frontend/src/pages/BuyerInbox.tsx) |
| Policy Reactor accepted PDF, TXT and JSON, with limited visible attachment detail. | Policy Reactor also accepts DOCX and shows the filename and format on the draft. The draft records a SHA-256 hash of the uploaded bytes alongside the extracted text. | [Policy Reactor](../frontend/src/pages/PolicyReactor.tsx) |
| Buyers had individual records and rule evidence to examine. | The local **Investigations** pilot assembles a cited comparison for a fictional pump purchase, asks for the material specification and passes a verified option into existing buyer review. | [Investigation guide](../portfolio/README.md) |

## Try the branch

1. Run the fictional PostgreSQL setup and sign in through **Controlled role account** as **Buyer** or **Admin**. The portfolio fills a fictional role password automatically. [Local setup](../portfolio/README.md#start-locally)
2. Go to **Request Studio → Files and multiple items**. Upload a file with labels such as `Request ID`, `Site`, `SKU` and `Qty`, or choose **Describe several items** and give an explicit quantity for each item. Review the normalized values and use **Process reviewed lines** to create a run.
3. Open **Overview**, look up the request number, and inspect the requirement. Use **Buyer Inbox** to locate older pending items by due date, requester, or PR number. The **Processing run** filter is available when a review concerns one run.
4. As an admin, open **Policy Reactor**. Choose the base policy, enter a new version and effective date, and upload an amendment. Inspect the source metadata and unresolved clauses before simulation and review.
5. Open **Investigations** to try the pump fixture and use **Decision X-Ray** to inspect its guarded buyer review. [Buyer demo](../portfolio/README.md#run-the-buyer-demo)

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
    F --> G[Authorized buyer approval]
    G --> H[(Commitment ledger and purchasing records)]
    P[Policy amendment document] --> Q[Draft, review, approval, activation]
    Q --> D
```

The three new intake endpoints are `POST /api/intake/extract`, `POST /api/intake/draft-text` and `POST /api/intake/process`. The first two return candidate rows and issues. The process endpoint checks the full canonical row shape and validates it against current masters before recording a run. The same procurement engine and policy calendar serve every entry point. [Architecture](../SOLUTION_DESIGN.md#unified-intake-and-cross-run-review) · [Engineering decisions](../DECISIONS.md#corvo-20-branch-decisions)

The queue reads from persisted requirements and ties each action to its original run. Migration `006` adds a stable source identity to existing requisition lines. The cross-run pending view excludes a recommendation whose source line already has a commitment. Transactional approval uses the commitment ledger to enforce the final check. [Migration](../migrations/versions/006_request_line_source_key.py) · [Traceability](../REQUIREMENTS_TRACEABILITY.md#corvo-20-branch-requirements)

## Verification and deployment

The application revision passed 322 backend tests with four skips. Five Chromium tests covered the fictional investigation, corrected imports, multi-item intake, cross-run review, mobile CSV preview, and policy presentation and governance. A clean local checkout completed the Vercel build script, frontend production build, PostgreSQL migrations and role bootstrap. [Branch verification](../VALIDATION.md#corvo-20-branch-checks)

The existing Vercel production project serves the assessment release. During the branch check, its public API schema still lacked `/api/intake/extract`. A Vercel deployment for this branch is awaiting authenticated project access. Once the release is deployed, verify that Vercel reports the intended Git revision and that the deployment exposes the new intake route before treating its URL as the branch release. [Existing production API schema](https://corvo-procurement.vercel.app/openapi.json)
