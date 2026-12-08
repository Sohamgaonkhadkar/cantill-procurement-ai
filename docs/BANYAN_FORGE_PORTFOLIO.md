# Banyan Forge fictional procurement portfolio

Banyan Forge Systems is a fictional industrial manufacturer. The generated records use invented supplier names, department assignments and identifiers. The reference date is **1 April 2028**. The fixed seed used for the recorded run is `202812`.

## Reproduce the work

Use a **fresh local database** whose final name is `corvo_portfolio.db`. The expanded seed checks the existing portfolio marker and rejects hosted deployment contexts, unmarked databases and a different seed over an existing expansion. Keep the original assessment and the Vercel portfolio database separate.

```bash
mkdir -p /tmp/banyan-standard
export DATABASE_URL=sqlite:////tmp/banyan-standard/corvo_portfolio.db
export CORVO_PORTFOLIO_ENABLED=true
.venv/bin/python -m portfolio.bootstrap --with-valve
.venv/bin/python -m portfolio.seed validate --profile standard --seed 202812
.venv/bin/python -m portfolio.seed seed --profile standard --seed 202812 --output /tmp/banyan-standard/report.json
.venv/bin/python -m portfolio.seed kit --profile standard --seed 202812 --output portfolio/demo_documents/Corvo_Procurement_Demo_Kit.zip
VITE_PORTFOLIO_INVESTIGATIONS=true npm --prefix frontend run build
.venv/bin/python -m uvicorn backend.api:app --port 3000
```

Choose `small` for testing, `standard` for an interview, or `large` for scale experiments. All three profiles passed generator validation and were seeded in local SQLite. Standard was also seeded on PostgreSQL 16. Running the same seed again preserves counts. A different seed or profile needs a fresh database.

## How records reach the application

```mermaid
flowchart LR
  A[Deterministic generator] --> B[Validate identifiers, rates and dates]
  B --> C[Local fictional workspace marker]
  C --> D[Existing master-data and quotation services]
  D --> E[Policy Reactor proposal, review and approval]
  E --> F[Engine processing and approval services]
  F --> G[Existing application views]
  B --> H[Generate documents]
  H --> I[Read back with application parsers]
  I --> J[ZIP, manifest and expected outcomes]
```

Catalog variants and department profiles generate the purchase mix. Supplier categories are explicit and repeat suppliers explain historic price patterns. Recent purchases are weighted more heavily. Historic prices, quantities, dates and correctness are checked against master data. Contracts cover expired, near-expiry, active, exhausted, and future states. Seed approvals use the normal purchasing transaction. They are fictional records.

There are eight additional Policy Reactor versions. BFS-01 through BFS-06 are effective-dated active versions. BFS-07 has been reviewed and approved. BFS-08 is saved as a draft. The program uses the existing proposal, review, approval and activation actions. It indexes valid policy sources for retrieval.

## Observed Standard database

Standard adds 12 plants, 600 items, 160 suppliers, 225 contracts, 1,125 contract lines, 12,000 historical lines, 2,400 requisitions, 4,920 requisition lines, 1,440 quotations and 45 investigation cases. It covers 16 departments and 20 categories with 30 items each. Suppliers include 138 active, 14 inactive and 8 blocked. History is generated over up to 1,095 days with a recent-purchase bias.

The generated contract register includes 38 expired, 38 expiring within 30 days, 38 exhausted, 37 active with ordinary utilization, 37 future and 37 active at 97% of cap.

| Table | Actual rows including base fixtures |
|---|---:|
| plants | 13 |
| items | 603 |
| suppliers | 167 |
| contracts | 228 |
| contract_lines | 1,128 |
| historical_po_lines | 12,002 |
| purchase_requisitions | 2,401 |
| pr_lines | 4,922 |
| processing_runs | 12 |
| run_requirements | 4,921 |
| requirement_pr_membership | 4,922 |
| policy_versions | 13 |
| policy_approvals | 7 |
| knowledge_documents | 2,416 |
| knowledge_chunks | 2,980 |
| investigations | 45 |
| purchase_orders | 24 |
| sourcing_requests | 20 |
| approved_pr_lines | 44 |
| contract_ledger | 15 |
| audit_events | 130 |

![Policy Reactor impact from the Standard dataset](assets/banyan-policy-impact.png)

The table is from a fresh SQLite run after stabilizing the approval selection order and adding the specification sheets. It includes 45 approval actions, of which 44 created commitments and one required another approver. Rerunning the same seed preserved counts. The separate PostgreSQL rehearsal, seeded before that ordering fix, held 45 commitments and 19 contract ledger entries. The initial PostgreSQL seed took 93 seconds. The SQLite repeat took 11 seconds under concurrent test load before the specification sheets were added. The search index includes **120 approved fictional specification sheets**, with six sheets per category and five catalog items per sheet, as well as indexed quotes and master records. The sheets link their clauses to actual fictional item codes, order units and planning rates. They are available inside the workspace and are ineligible for external model use.

A pinned BFS-01 comparison affected **134 lines**, with 116 supplier selection or ranking changes and nine approval-count changes. The route transitions include 12 RFQ-to-RFP and three SPOT_PO-to-RFQ changes. Its result had zero processing issues. Pinned versions BFS-01 through BFS-06 affected 134, 140, 162, 224, 272 and 254 lines respectively. The later versions intentionally leave some earlier inputs without an effective version when pinned. The six comparisons preserved commitment and contract ledger counts.

For a clean grouping comparison, process the two dated rows in `purchase_requests/15-grouping-window.csv` under pinned policy 5.0, then simulate `policy_amendments/09-structured-grouping.json` under a version effective 1 April 2028. The 14-day baseline groups the two lines. The 11-day draft splits them into two requirements. The Bearings, Motors and Hydraulics smoke cases gathered 19, 17 and 17 evidence references respectively and stopped at **Needs evidence**.

## Demonstrate the portfolio

1. **Intake and approval.** Upload a requisition in Request Studio, check its normalized rows, then process it and open Decision X-Ray. Review the policy and source evidence. Use the buyer role for a deliberate approval.
2. **Investigation.** Find a pending Bearings, Motors or Hydraulics case. Compare dated offers and rejection reasons. For the curated valve walkthrough use requisition `VALVES-001`, proposed order date `2027-09-20` and `PN40`. The expected recommendation is RFQ at ₹576,000.
3. **Policy change.** In Policy Reactor choose BFS-01, select run `RUN-35746fe8e1ca724987fe`, select **Selected policy only**, and click **Simulate selected policy**. Compare routes, plants and categories. To demonstrate governance, upload a structured amendment from the ZIP and inspect the draft before starting review.

The kit contains **47 upload examples and 13 supporting files**. It includes 15 purchase request files, 10 supplier quotations, eight contracts, 11 policy amendments and three negative examples. The supporting files are 10 investigation scenarios, the manifest and two guides. The manifest records parser results or expected negative outcomes. The kit uses CSV, XLSX, DOCX, text PDF, JSON and TXT. Quotation and contract uploads require review. Existing contract IDs cannot be approved as new contracts. [Download the ZIP](../portfolio/demo_documents/Corvo_Procurement_Demo_Kit.zip) · [Interview demo guide](../portfolio/demo_documents/DEMO_GUIDE.md)

## Large profile benchmark

Large seeded in **280 seconds** into a 137 MiB SQLite database. Including base fixtures, it contains 903 catalog items, 227 suppliers, 333 contracts, 1,653 contract lines, 20,002 historical lines, 4,001 requisitions, 8,202 requisition lines, and 60 investigations. The generator contributed 2,700 quotations and 180 approved specification sheets. A pinned BFS-01 simulation affected 143 lines while retaining all 69 purchasing commitments.

The timings below use authenticated requests to the in-process FastAPI app on the same Cloud machine. Each read shows the median of three calls. The simulation is one call per profile. The Standard sample ran during concurrent browser tests. These are local observations under different load, so the readings do not establish relative scaling or hosted latency.

| Operation | Standard | Large |
|---|---:|---:|
| Overview | 410 ms | 351 ms |
| Pending queue, first 25 requirements | 499 ms | 429 ms |
| Search by requisition ID | 493 ms | 361 ms |
| Supplier ranking for one item | 847 ms | 594 ms |
| Contract Vault, first 25 contracts | 616 ms | 547 ms |
| Second page of saved investigations | 6 ms | 8 ms |
| Pinned BFS-01 simulation | 3.55 s | 4.04 s |

## Boundaries and remaining validation

The operating dataset includes 45 approval actions, below the earlier several-hundred target. The saved investigations begin as pending cases. The Standard cross-category workflow is separate from held-out AI evaluation. Some examples exercise manual review or conflicting-term detection. The Large evidence covers local SQLite seed and API timing. Production performance and expanded Vercel data are outside this release.
