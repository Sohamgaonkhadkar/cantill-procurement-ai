> **Reading the Corvo 2.0 branch?** Start with the current workflow, validation, and deployment notes. [Branch guide](docs/CORVO_2_0.md)

The saved-requirement edition adds catalog-driven clarification, reviewed quotations and a bounded evidence follow-up. [Engineering report](FINAL_ENGINEERING_REPORT.md) · [Architecture diagrams](docs/PORTFOLIO_ARCHITECTURE.md)

<div align="center">

<img src="docs/assets/corvo-banner.svg" alt="Corvo Procurement OS — Every request. A reasoned decision." width="100%" />

# CORVO PROCUREMENT OS

A policy-driven procurement platform that converts purchase requests into explainable purchase-order and sourcing recommendations.

**[Live demo](https://corvo-portfolio-soham-3n67.onrender.com/) · [API documentation](https://corvo-portfolio-soham-3n67.onrender.com/docs) · [Corvo 2.0 branch guide](docs/CORVO_2_0.md) · [Architecture](SOLUTION_DESIGN.md) · [Engineering decisions](DECISIONS.md)**

![React and TypeScript](https://img.shields.io/badge/React_19-TypeScript_5.9-3178C6?style=flat-square)
![FastAPI and PostgreSQL](https://img.shields.io/badge/FastAPI-PostgreSQL-009688?style=flat-square)
![Render](https://img.shields.io/badge/Deployment-Render-111111?style=flat-square)

</div>

## What changed in Corvo 2.0

Request Studio combines the conversation and former Batch Lab workflows. Reviewable file imports and multi-item text go through a draft before processing. Overview gives users a searchable purchase history, and Buyer Inbox brings older pending work into one queue for buyers and admins. Policy Reactor keeps attachment provenance with the draft. In the local portfolio, buyers can investigate a saved requirement from Buyer Inbox or Decision X-Ray. The case preserves the original purchase lines, requests any configured specification confirmations, and links verified evidence back to the existing review. [Changes, walkthrough and release status](docs/CORVO_2_0.md) · [Local portfolio setup](portfolio/README.md)

## Access the right workspace

Open [Corvo on Render](https://corvo-portfolio-soham-3n67.onrender.com/), select **Controlled role account**, choose **Requester**, **Buyer** or **Admin** and click **Sign in**. The demo password updates automatically when you switch roles.

Use Requester for Request Studio, Buyer for Buyer Inbox and Admin for Policy Reactor. All three roles share fictional data that resets on restart. Demo Admin cannot manage users or replace master data. Keep private information and assessment files out of the demo.

To run the demo locally, follow the [local portfolio guide](portfolio/README.md).

<details>
<summary>Access options for the earlier assessment and local setups</summary>

The following instructions apply to the original assessment environment or a separately configured local setup.

| Access | Select | Data and permissions |
|---|---|---|
| Fictional demonstration | **Controlled role account**, then Admin, Buyer or Requester | Its public demo password fills automatically. Admin provides the complete demonstration; Requester has a restricted workflow. |
| Private evaluation | **Individual account → Assessment** | Requires an owner-provisioned account. Assessment credentials are never published. The evaluator can use procurement and policy workflows but cannot administer identities or replace master data. |
| Personal fictional account | **Individual account → New here? Create account** | Creates a Requester in the fictional workspace with a password chosen by that user. It grants no assessment access. |
| Local Corvo 2.0 portfolio | **Controlled role account → Buyer or Admin** | The fictional role password fills automatically in the seeded local workspace. The Investigations pilot is available here. |

The header and banner identify the data mode. Demo and assessment tokens and signing keys are separate; the demo uses a restricted PostgreSQL role and an isolated schema. Demo changes persist only in the shared fictional workspace. The session token stays in memory; reloading requires sign-in. **Assessment credentials stay private. If reviewers need them, use an approved private channel; no separate credential-email requirement is claimed.**

</details>

## What Corvo does

```mermaid
flowchart LR
    Request[Conversation, file, or multi-item text] --> Draft[Review and submit request lines]
    Draft --> Match[Item resolution]
    CSV[Exact-schema CSV] --> Match
    Match --> Group[Fixed-anchor grouping]
    Group --> Value[Exact valuation and contract checks]
    Value --> Policy[Versioned policy routing]
    Policy --> Supplier[Eligible supplier selection]
    Supplier --> Review[Buyer review]
    Review --> Commit[Internal PO or sourcing record]
```

Each saved run includes the source lines, item-match evidence, grouping anchors, price references, rejected contracts, evaluated rules and supplier scores. Replay uses that immutable snapshot. Processing and simulation produce recommendations; buyer approval separately rechecks current headroom and duplicate commitments.

| Capability | Where to inspect it |
|---|---|
| Conversation, multi-item text and explicit request confirmation | Request Studio |
| File extraction, editable rows, persisted runs, replay, same-input comparison and CSV exports | Request Studio → Files and multiple items |
| Matching, grouping, valuation, contract and rule evidence; readable fields with optional exact JSON | Decision X-Ray |
| Cross-run pending queue, constrained sourcing overrides and explicit consolidated approval scope | Buyer Inbox |
| PDF, DOCX, TXT or JSON amendment drafts, reconciliation, simulation, review, approval and activation | Policy Reactor |
| Dated supplier rankings, score components and reference-price exports | Supplier Constellation |
| Contract validity, remaining ceiling, source documents and reviewed proposals | Contract Vault |
| Searchable purchase history across accessible runs, with pagination | Overview |
| Committed records with actor and time evidence | Purchase Orders, Sourcing and Audit Trail |
| Cited fictional option comparison with a guarded buyer handoff | Investigations in the local portfolio |

In Contract Vault, Buyer and Admin can review extracted contract terms against the original PDF. Older pending proposals with an extraction error can recover from their saved source text when opened. For an image-only scan, enter the terms manually or upload a searchable PDF. Approval still requires a reviewer to check the original document and record a reason.

## Historical assessment walkthrough

1. **Sign in.** Choose the built-in Admin for fictional exploration or the privately provisioned Individual assessment account for supplied data.
2. **Create a request or process a batch.** In Request Studio, inspect the assembled specification before confirming. For evaluation Run 1, upload the complete supplied CSV in Batch Lab and select **Historical: pin selected policy** and **5.0** explicitly. Retain its run ID, input hash and export.
3. **Inspect the decision.** Use Decision X-Ray and Buyer Inbox to check matching, grouping, valuation, supplier eligibility and approval scope. Invalid input lines remain explicit `NOT_PROCESSED` outcomes.
4. **Upload and review the amendment.** In Policy Reactor, select the base version and enter a unique new version and effective date. Inspect every source clause. Unsupported wording stays unresolved until faithfully implemented through the registered DSL and mapped to saved executable changes.
5. **Simulate, review, approve and activate.** Save edits before simulation. Complete clause evidence and precedence acknowledgments, then perform the separate governance actions. Activating a policy does not approve a purchase order.
6. **Reprocess the original bytes.** For Run 2, select **Run 2: dated calendar through selected amendment** and the activated version. Earlier PR dates retain earlier effective policies. Compare the input hashes and replay both runs. Do not make purchasing approvals between Run 1 and Run 2.
7. **Export the results.** Download both exact decision CSVs. In Supplier Constellation, select the requested policy and as-of date, then download preferred suppliers for all applicable items, not only the chart selection. Validate all three files before submission.

For a quick fictional experiment, the file view in Request Studio has **Try an isolated demo**. This separate preview computes through the same engine without saving runs or changing dashboard totals, policies or ceilings. It accepts at most 200 lines; use the exact CSV path for assessment processing.

## Architecture and technology

| Layer | Implementation |
|---|---|
| Interface | Arena-based React 19, TypeScript 5.9, Vite 7, Tailwind CSS 4; Three.js/R3F, GSAP and Motion retain the established industrial visuals |
| Client transport | TanStack Query, Zod and OpenAPI-generated TypeScript; monetary values remain decimal strings |
| Backend | FastAPI, Pydantic, Python `Decimal`, RapidFuzz and a validated first-match policy DSL |
| Persistence | PostgreSQL, SQLAlchemy, psycopg and Alembic; immutable run snapshots and transactional commitments |
| Documents and retrieval | pypdf, openpyxl, local text and Word extraction, and PostgreSQL retrieval. Optional Gemini assistance is restricted to fictional or approved public content. |
| Hosting | Render with temporary PostgreSQL for the public demo · Docker Compose for local development |

The backend owns financial arithmetic, matching, grouping, routing, ranking and approvals. Optional demo conversation does not determine purchasing results. Live procurement records and private challenge documents stay local to the application. See [solution design](SOLUTION_DESIGN.md), [DECISIONS](DECISIONS.md) and the honest [AI-tool disclosure](APPROACH.md).

### Run locally

With Docker Desktop's Linux engine running:

```sh
docker compose up --build -d
```

Open **http://localhost:8000** and **http://localhost:8000/docs**. Docker builds the frontend, starts persistent PostgreSQL, runs migrations and launches FastAPI. Local controlled roles are `requester`, `buyer` and `admin`, with local-only password `corvo-demo`. Replace these defaults before any public hosting.

The private task kit is deliberately absent from Git and the image. Extract your supplied copy to `.private/Cantill_FullStack_Task_Kit/`, retaining `master_data/`, `contracts/` and `pr_batches/`, then import it through the read-only mount:

```sh
docker compose exec api python -m scripts.import_kit /app/.private/Cantill_FullStack_Task_Kit
```

The CLI reconciles register/PDF terms and includes PDF-only contracts. Bulk import is refused after purchasing commitments exist. The hosted assessment database is already initialized; its evaluator account cannot replace it.

<details>
<summary>Manual backend and frontend setup</summary>

Use Python 3.12+ and Node 24+. Run from the repository root:

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.lock
python -m alembic upgrade head
python -m scripts.import_kit .private/Cantill_FullStack_Task_Kit
npm ci --prefix frontend
npm run build --prefix frontend
python -m uvicorn backend.api:app --host 127.0.0.1 --port 8000
```

Without `DATABASE_URL`, local Python uses ignored `.private/corvo.db`. For frontend development, run `npm run dev --prefix frontend` alongside FastAPI; the development proxy targets port 8000. Docker Compose reads `.env` for overrides. A standalone Python process reads shell environment variables; copying `.env.example` alone does not load those variables.

</details>

Configuration templates are [`.env.example`](.env.example) and [`frontend/.env.example`](frontend/.env.example). `DATABASE_URL` and a stable private `SESSION_SECRET` are required for hosted state. `CORS_ORIGINS` permits explicit cross-origin clients; `VITE_API_BASE_URL` is empty for same-origin hosting. Private credentials and `GEMINI_API_KEY` must never use a `VITE_` prefix. External AI is disabled in the assessment workspace. The application caps batch CSVs at **4,000,000 bytes**; neither that cap nor the 20,000-row parser bound guarantees hosted capacity. Never split a business batch across independent uploads: doing so changes grouping and ceiling allocation.

The [public portfolio](https://corvo-portfolio-soham-3n67.onrender.com/) runs from [`deploy/render-portfolio-demo`](https://github.com/Sohamgaonkhadkar/cantill-procurement-ai/tree/deploy/render-portfolio-demo). Its [Render configuration](https://github.com/Sohamgaonkhadkar/cantill-procurement-ai/blob/deploy/render-portfolio-demo/render.yaml) and [Dockerfile](https://github.com/Sohamgaonkhadkar/cantill-procurement-ai/blob/deploy/render-portfolio-demo/Dockerfile.render) define the hosted environment. The earlier [Vercel configuration](vercel.json) applies to a separate deployment.

## API and exact exports

Business endpoints use bearer authentication, stable IDs, pagination and structured errors. The checked-in OpenAPI specification reflects this branch, including `/api/intake/extract`, `/api/intake/draft-text` and `/api/intake/process`. [Branch OpenAPI](openapi.json) · [Live demo API docs](https://corvo-portfolio-soham-3n67.onrender.com/docs)

Decisions are downloaded from `GET /api/runs/{id}/export.csv`, using the bearer header:

```text
pr_no,pr_line,resolved_item_code,group_id,po_id,decision,route,supplier_id,unit_price,group_value_inr,suggested_supplier_ids,policy_version,reason
```

Preferred suppliers use `GET /api/preferred-suppliers/export.csv` with explicit `as_of` and policy parameters, and exactly `item_code,rank,supplier_id,reference_price`. API exports preserve one decision row per input line, including invalid outcomes.

## Verification

The Corvo 2.0 application revision passed 322 backend tests with four skips, five selected Chromium tests, lint, type checking, OpenAPI generation and a clean local run of the Vercel build script with PostgreSQL migrations. [Branch verification](VALIDATION.md#corvo-20-branch-checks)

The historical evaluator-polish verification produced the results below. [VALIDATION.md](VALIDATION.md) records environments, failure history, independent checks and hosted limits. Counts describe executed assertions, not an assessment score.

| Check | Verified result |
|---|---|
| Linux / PostgreSQL | **306 passed** |
| Windows / SQLite | **302 passed**, four PostgreSQL-only skips |
| Complete real-backend browser suite | **25 passed**, including all eleven desktop/mobile workspaces |
| Frontend unit tests | **7 passed** |
| ESLint, TypeScript, production build and API/client consistency | Passed |
| Privately checked worked examples | **14/14 decisions; 3/3 supplier rankings match** |
| Original sample | **186 outputs; 149 requirements; 2 invalid outcomes; unchanged business-output hash** |

Disclosed-example success does not establish unseen accuracy. The original sample hash is `9f4352ff8b07a32ce146194d44e336f4470de19c26fc2daba7a4000d55ebd94f`.

```sh
python -m pytest -q
npm run test:unit --prefix frontend
npm run lint --prefix frontend
npm run typecheck --prefix frontend
npm run build --prefix frontend
npm run test:e2e --prefix frontend
python -m scripts.generate_frontend_contract --check
python -m scripts.check_repository
```

Browser tests start isolated FastAPI/SQLite with synthetic masters. Install Chromium with `npx playwright install chromium` from `frontend/`. The Python virtual environment must exist; `CORVO_PYTHON` selects another interpreter. PostgreSQL-specific tests require an explicitly disposable database named `corvo_test`; never point tests at hosted assessment data.

## Request intake and review queue

In **Request Studio**, choose the conversation or **Files and multiple items**. Exact-schema CSVs still use the existing batch processor and export. Reviewable intake accepts CSV, TSV, XLSX, JSON, DOCX, plain text and text-based PDF. It maps known header aliases, formats unambiguous dates, and proposes item and unit matches using the catalog. Compare the editable rows with the source before processing. Structured formats with unsupported, scanned or unreadable content can be entered manually or pasted as text. Use exact CSV for batches above the 2,000-row review limit.

For multiple items, enter one item per line or separate explicit quantities in the same text. The optional demo provider may identify verbatim item spans on consented fictional text. The local parser and procurement engine validate all extracted fields. Private files and live workspace text stay local.

**Buyer Inbox** defaults to pending requirements across processing runs and supports sorting by due date and searching by requester or PR number. The **Overview** lists recent and older purchase requests with pagination. Requesters see their own runs. Buyers and admins can open the requirement in its original processing run.

**Policy Reactor** imports PDF, DOCX, TXT or structured JSON into a draft. The draft records the source filename, format and upload hash. Review, approval and activation remain separate actions.

## Historical assessment freeze and submission

**19 November 2026, 10:00 AM IST:** source-code freeze and application-link deadline. Afterward, do not change source, documentation, dependencies or tests. Apply the received amendment through the frozen application.

**19 November 2026, 12:00 noon IST:** output deadline. Push only the actual permitted CSVs to the existing `submission/` directory, using the recruiter-confirmed names:

```text
Soham_Gaonkhadkar__run1.csv
Soham_Gaonkhadkar__run2.csv
Soham_Gaonkhadkar__preferred.csv
```

Keep supplied inputs, private documents, credentials and evidence snapshots outside Git. No synthetic submission files are included. [BLIND_TEST_READINESS.md](BLIND_TEST_READINESS.md) gives the exact two-run procedure and read-only validation command. Official Forms submission must be confirmed separately. Do not claim credentials were delivered without confirmation.

Unsupported amendment wording needs faithful structured authoring and human review. Rules requiring unregistered facts or new engine operations cannot be promised without source changes. Scanned policies need transcription; PDF extraction does not verify signatures. Free services can cold-start or throttle, and large concurrent workloads remain unqualified. Corporate SSO/MFA/recovery, external supplier dispatch and exhaustive security certification are outside scope. These limitations do not change the deterministic authority of the implemented engine.

## Engineering documentation

| Document | Distinct evaluator purpose |
|---|---|
| [Corvo 2.0 branch guide](docs/CORVO_2_0.md) | Current behavior, walkthrough, architecture overview, and deployment status |
| [Portfolio guide](portfolio/README.md) | Fictional setup, investigation walkthrough, and code navigation |
| [APPROACH.md](APPROACH.md) | Implementation strategy and AI-tool disclosure |
| [DECISIONS.md](DECISIONS.md) | Policy ambiguities, financial/grouping/ranking choices and rejected alternatives |
| [SOLUTION_DESIGN.md](SOLUTION_DESIGN.md) | Modules, algorithms, persistence and governance architecture |
| [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) | Concise requirement-to-code and verification index |
| [VALIDATION.md](VALIDATION.md) | Executed tests, private original-data checks, synthetic rehearsals and production observations |
| [BLIND_TEST_READINESS.md](BLIND_TEST_READINESS.md) | Access, freeze and actual output-submission procedure |
| [Asset credits](frontend/ASSET_CREDITS.md) | Attribution for the photographs, footage and original visuals actually used |


## Hosted portfolio

[Open the portfolio](https://corvo-portfolio-soham-3n67.onrender.com/) or [check the service](https://corvo-portfolio-soham-3n67.onrender.com/health). Render runs the application and a temporary PostgreSQL database in one container. The [earlier Vercel release procedure](docs/VERCEL_PORTFOLIO.md) documents the previous deployment.

## Fictional dataset and interview kit

The Banyan Forge dataset, measured Policy Reactor demonstration, and downloadable ZIP are documented together. [Dataset and kit](docs/BANYAN_FORGE_PORTFOLIO.md)

Use the [interview guide](INTERVIEW_GUIDE.md) for the five-minute and longer walkthroughs, including exact upload files and expected results.
