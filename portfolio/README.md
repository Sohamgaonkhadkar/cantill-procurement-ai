# Corvo 2.0 portfolio edition

The Corvo 2.0 branch starts from the assessment commit `e28bf60d17e6992908ea0e855d7013dac68b140a`. It includes the local fictional investigation and the follow-up unified intake, purchase history and buyer queue. The local setup below uses a dedicated database populated with fictional data. [Current branch and deployment status](../docs/CORVO_2_0.md)

[Measured evaluation and review](EVALUATION.md) · [Investigation cases](cases.v1.json) · [Retrieval labels](retrieval.v1.json)

## Start locally

Use Python 3.12, Node 22.12 or newer, and Docker with access to PostgreSQL 16. Run these commands from the portfolio repository root. Reuse the named container if you already started it in this workspace.

```bash
docker run -d --name corvo-portfolio-db \
  -e POSTGRES_USER=corvo -e POSTGRES_PASSWORD=corvo-local \
  -e POSTGRES_DB=corvo_portfolio -p 127.0.0.1:55432:5432 postgres:16-alpine

python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
npm --prefix frontend ci

export DATABASE_URL='postgresql+psycopg://corvo:corvo-local@127.0.0.1:55432/corvo_portfolio'
export CORVO_PORTFOLIO_ENABLED=true
.venv/bin/python -m portfolio.bootstrap
VITE_PORTFOLIO_INVESTIGATIONS=true npm --prefix frontend run build
.venv/bin/python -m uvicorn backend.api:app --host 127.0.0.1 --port 3000
```

Open `http://127.0.0.1:3000` on the computer running the server. Select **Controlled role account** and choose **Buyer**. The fictional password fills automatically. The portfolio bootstrap applies Alembic migrations and seeds the database once. Its workspace marker and loopback, database-name, and feature checks keep the feature confined to this local exercise.

## Run the buyer demo

1. Open **Investigations**. Submit the prefilled question or enter a paraphrase about 500 pumps due 30 September 2027. The fictional request is dated 15 September 2027, for Bay Plant at normal urgency.
2. Answer **Does the service fluid require 316L stainless wetted parts, or is cast iron approved?** Select **Cast iron pump CP-500**.
3. Select **Gather evidence**, then **Pause investigation**. Reload, sign in again if needed, and reopen the saved case. Select **Resume investigation**, then **Verify and build brief**.
4. Open **Clause 5.6** and the **Contract record and current ledger availability** evidence for Delta Works. The brief records the verification time. Quote prices, valuation, and contract availability are labeled separately.
5. Select **Prepare buyer review**, then **Open buyer review**. Decision X-Ray shows the usual Corvo requirement and evidence. A buyer can record a reason, acknowledge the scope, and approve the fictional internal RFP. The approval route reruns evidence freshness and the existing backend commitment checks. If the evidence changed, return to the brief, select **Recheck evidence**, and refresh the case.
6. Expand **Execution trace** to inspect tool names, timing, checkpoint attempts, provider state, usage and configured cost. Raw prompts and credentials are excluded.

### Expected commercial decision

| Item | Evidence and result |
|---|---|
| Applicable amendment | `PORT-2027.2` takes effect on 15 September. The RFP boundary drops from ₹1,000,000 to ₹850,000. The same cast-iron requirement routes to RFQ on 14 September and RFP on the effective date. |
| Exact valuation | Corvo values the requirement at ₹900,000 using 500 × ₹1,800 from the applicable Delta contract. The contract has ₹750,000 remaining, so the valuation can use its rate while the order fails its ceiling check. |
| Incumbent contract | North Quay's ₹1,600 rate would extend to ₹800,000. Clause D-2 ends coverage on 20 September, ten days before delivery. |
| Incumbent quote | North Quay's new indicative rate is ₹2,050 per unit, up from ₹1,800 on its previous PO. The quote extends to ₹1,025,000 and indicates 28 September arrival. |
| Lowest eligible indicative quote | Harbor quotes ₹1,920 per unit, ₹960,000 total, with 29 September arrival. North Quay remains a sourcing option. |
| Rejected quotes | Lowbank quotes ₹1,500 per unit, ₹750,000 total, and its supplier master is Blocked. Delta's 2 October arrival misses the need-by date. |
| Alternative clarification | The 316L choice changes the item and activates the Harbor contract option at ₹2,350 per unit, ₹1,175,000 total, with ₹1,600,000 headroom in the seeded state. |

## Investigate a saved requirement

For a fictional control-valve example, run the optional fixture after bootstrap using the same database and environment variables:

```bash
.venv/bin/python -m portfolio.valve_fixture
```

In **Buyer Inbox**, search for `VALVES-001`, set the proposed order date to **20 September 2027**, and select **Investigate requirement**. Choose **PN40**, gather evidence, and verify the brief. The engine recommends RFQ. Supplier A offers the 120 units at ₹4,800 each for ₹576,000. The policy excludes supplier B, and supplier C’s quotation expires on 18 September. **Open buyer review** opens the original Decision X-Ray record. Preparing review creates no new purchase request or commitment.

## Follow a request through the code

1. The React investigation view calls the authenticated API client. FastAPI reuses the bearer session, role guard, actor validation and request throttling. The investigation routes require buyer or admin and scope case access to the owning actor. [Investigation view](../frontend/src/pages/Investigations.tsx) · [API client](../frontend/src/api/investigations.ts) · [Routes](../backend/investigations/routes.py)
2. The workflow stores the case, actor, request revision, pending clarification, execution trace and raw step results. Each checkpoint uses an optimistic revision and an expiring lease. The state moves from clarification to read, verification, and either a brief or an evidence hold. A pause saves the next checkpoint. Retrying an expired lease fences out the old worker. The standard path uses two checkpoints with at most two specialist tool calls per checkpoint. Ten checkpoint attempts cap work per case. Each step has a 12-second elapsed budget, 20-second lease, and PostgreSQL statement and lock limits. Review and evidence rechecks are explicit, separately throttled operations. [Workflow](../backend/investigations/workflow.py)
3. The evidence tools run independent reads concurrently. Policy and contract evidence reuses the existing `get_active_policy` registry tool and authorized clause query. Exact joins use the selected policy version and approved workspace-visible documents. Contract terms are read even when the contract expired, with live headroom sourced from the ledger-backed backend record. The sourcing comparison calls the existing engine and supplier-eligibility rules and checks typed quote metadata against the request. Owner-only quote evidence is excluded from case output. [Evidence tools](../backend/investigations/evidence.py)
4. The verifier reads the authoritative inputs again and compares the result fingerprint to the saved step outputs. It checks the indexed policy definition hash, reconciles signed terms with master records, and links specific claims to clause IDs and computed records. Quote conflicts pause the recommendation. Document instructions remain evidence text. Exact monetary values use Corvo's decimal arithmetic.
5. The built-in pump case creates a normal immutable Corvo run via `execute_run` when review is prepared. A case opened from an existing requirement uses a separate requirement-scoped binding to the original record. Decision X-Ray calls the existing approval endpoint. For a bound run, the approval guard reauthorizes and verifies the current fingerprint inside the approval transaction. Corvo then rechecks policy, supplier, contract schedule and headroom before the human action is recorded. The guard also prevents a batch copy of a known case line from skipping its evidence gate. [Run service](../backend/service.py) · [Approval guard](../backend/investigations/workflow.py) · [Approval endpoint](../backend/api.py)

Request Studio opens the conversational assistant in **Describe a request** and offers reviewed text and file intake under **Files and multiple items**. In a PostgreSQL smoke test, “What is the current procurement policy?” went through `POST /api/chat/messages`, a reserved chat turn, `policy_question` intent, the authenticated `get_active_policy` tool, and local grounding. It returned one backend citation and advanced the chat revision. [Coordinator](../backend/ai/coordinator.py) · [Tools](../backend/ai/tools.py) · [Retrieval](../backend/ai/retrieval.py) · [Provider](../backend/ai/provider.py) · [Grounding](../backend/ai/grounding.py) · [AI tests](../tests/test_ai.py)

## Provider modes

The deterministic follow-up selector is the default. For provenance-approved synthetic saved requirements, OpenAI can choose an additional review of quote lifecycle, policy dates or confirmed delivery after the main evidence has been verified. Enable `CORVO_PORTFOLIO_OPENAI=true`, keep `OPENAI_API_KEY` on the server, and opt in on the requirement form. The model receives the chosen focus and available follow-up names. Changed or unapproved evidence triggers local fallback. The pump regression exercises remain local.

Run the opt-in comparison with an explicitly approved synthetic fixture and approved budget:

```bash
.venv/bin/python -m portfolio.evaluate_live --approve-fictional-egress --output /tmp/corvo-live.json
```

Live model benefit is unmeasured. The mocked SDK test verifies that the branch executes a different evidence analysis and leaves the deterministic commercial decision intact. [Evaluation methodology](EVALUATION.md)

### Review quotation evidence

As **Admin**, open **Investigations → Review a supplier quotation**. Upload JSON, labeled UTF-8 text or a text PDF. Review the extracted fields and their excerpts, confirm the exact commercial terms, and approve the evidence. The original bytes are represented by their SHA-256 fingerprint. Overrides are stored as reviewer confirmations. A higher revision replaces the previous approved revision for that supplier, item and quote identifier.

## Reproduce verification

Run the first command against the bootstrapped PostgreSQL database. It uses the fixed fictional inputs and writes a detailed JSON report to the specified file. Add `--split holdout` to run the holdout partition. Repeated runs create new case IDs and chat turns. The comparison itself stops before approval.

```bash
.venv/bin/python -m portfolio.evaluate --output /tmp/corvo-evaluation.json
.venv/bin/python -m portfolio.evaluate_saved --output /tmp/corvo-saved-evaluation.json
.venv/bin/python -m pytest -q
.venv/bin/python -m scripts.generate_frontend_contract --check
npm --prefix frontend run lint
npm --prefix frontend run test:unit
cd frontend
npx playwright install chromium
npx playwright test --config playwright.portfolio.config.ts
```

The portfolio browser suite expects the built app on port 3000. It exercises a synthetic internal sourcing review and verifies repaired file imports, multi-item text, and older requests in both Overview and Buyer Inbox. Set `CORVO_PORTFOLIO_E2E_URL` to change its target or `CORVO_BROWSER_EXECUTABLE` to use an installed Chromium. The backend tests cover case ACLs, evidence revocation, two competing workers, retry after timeout, dated rules, conflict abstention, provider consent, and approval freshness. [Backend tests](../tests/test_investigations.py)

## Changed files and reuse

| Area | Portfolio changes | Existing Corvo behavior reused |
|---|---|---|
| Workflow and fixture | `backend/investigations/` adds the versioned pump fixture, typed API, orchestrator, forensic evidence, verification, planner and review binding. | Bearer sessions and roles, tool registry, policy selection, indexed knowledge ACLs, grounding identifiers, authorized ledger reads and budget accounting. |
| Procurement and persistence | `backend/api.py`, `engine.py`, `policy.py`, `schemas.py`, `db.py`, and migration `005_portfolio_investigations.py` add delivery-coverage policy, persisted cases and a guarded handoff. `backend/ai/tools.py` exposes a transaction-scoped read entry point and `knowledge.py` adds shared evidence advisory locks. | The delivery check is optional under existing policy definitions. Corvo continues to own matching, rate and ceiling arithmetic, supplier eligibility and routing, run replay and buyer approval. |
| Buyer experience | `frontend/src/pages/Investigations.tsx` and `frontend/src/api/investigations.ts` add the case view. App, Shell and configuration supply the gated route. ApprovalPanel links to the verified brief for portfolio requirements. OpenAPI and generated Zod models cover the new contract. | Arena's visual system, API authentication, React Query, decimal display and Decision X-Ray review. |
| Unified request workflow | `backend/intake.py`, `IntakeWorkspace.tsx`, and migration `006_request_line_source_key.py` add reviewed file and text intake and a cross-run queue. | Existing policy selection, financial engine, source membership, snapshots and purchasing approvals. |
| Reproduction | `portfolio/bootstrap.py`, `portfolio/evaluate.py`, the versioned labels and evaluation report, backend investigation tests, and the Playwright portfolio suite. | Existing Alembic migrations, API test patterns and browser tooling. |

## Interview preparation

[Engineering interview guide](INTERVIEW.md)

1. Two workers receive the same expected case revision. How do both the reservation and finalization prevent stale output, and how does a crashed worker become retryable? Study `workflow.py`, migration `005_portfolio_investigations.py` and the competing-worker and expired-lease tests.
2. Why does Delta's insufficient-headroom contract still set the ₹900,000 valuation, and where is that different from recommending a legal purchase? Walk through `engine.py`, `evidence.py`, and `api.py::commit_requirement`.
3. Which controls keep an approved quote's embedded instruction or an owner-only document from influencing authorization, and what did the specialist evaluation measure? Study `evidence.py`, `planning.py`, `ai/retrieval.py`, and `portfolio/evaluate.py`.

## Resume bullets

- Built a FastAPI and PostgreSQL procurement investigation workflow that completed 11 of 11 fictional cases, including six holdouts, with required citations and no unauthorized purchasing actions observed during evaluation.
- Developed a versioned 12-query retrieval benchmark covering exact identifiers, policy boundaries, conflicting records and no-answer inputs. Compared phrase reranking with the existing retriever and retained the baseline after both covered all required evidence on 8 of 12 questions.

## Release status and scope

Application revision `e5de88b` is on `portfolio/corvo-2`. The subsequent local revision adds cited investigations for saved requirements, with the optional fictional valve fixture. Reviewed quotations support labeled text, JSON and text PDF. Scanned documents, general clause extraction, live model measurements and production load testing are still open.

A hosted portfolio release needs a separate fictional deployment and authenticated Vercel project access. See the release guide for live revision checks and current capabilities. [Corvo 2.0 branch guide](../docs/CORVO_2_0.md#verification-and-deployment)


### Linux container deployment preparation

The optional `portfolio/compose.yaml` is intended for a single Linux host. Set `CORVO_PORTFOLIO_DB_PASSWORD`, `CORVO_PORTFOLIO_SESSION_SECRET` and `CORVO_PORTFOLIO_DATABASE_URL` through that host’s private environment. The URL must reach the separate `corvo_portfolio` database at loopback port `55435`. Start `docker compose -f portfolio/compose.yaml up --build -d` and check `curl --fail http://127.0.0.1:3000/health`. Bootstrap migrates the dedicated database and installs synthetic fixtures before serving. The API listens on loopback. Place any authorized remote preview behind authentication and keep this database separate from assessment resources.

Record the image revision and take a database backup before updating. Roll back by redeploying the previous tested image against the compatible schema, or restore the pre-release backup to a newly isolated database if compatibility requires it. The current Vercel assessment project is a separate release.

## Expanded local workspace

Bootstrap a new named database and choose Small, Standard, or Large. Use the instructions to build or extract the demonstration package. [Setup and walkthrough](../docs/BANYAN_FORGE_PORTFOLIO.md)

The [demo guide](demo_documents/DEMO_GUIDE.md) lists exact upload files, expected results, roles, and five- and 15–20-minute walkthroughs. [Download the fictional demo kit](demo_documents/Corvo_Procurement_Demo_Kit.zip)
