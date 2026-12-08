# Corvo Procurement OS interview demo

Every company, person, offer and transaction in this kit is fictional. The Banyan Forge exercise uses the Standard profile with seed `202812` and a reference date of **1 April 2028**. Keep this workspace separate from the assessment. For a private release demo, use the local portfolio roles listed in the [setup guide](../README.md). The hosted public Requester account cannot access the buyer or admin steps.

## Prepare once

1. From the repository root, follow [Banyan Forge setup](../../docs/BANYAN_FORGE_PORTFOLIO.md#reproduce-the-work). Include `portfolio.bootstrap --with-valve` for the valve walkthrough. Use a fresh database for each rehearsal that activates a policy or approves an order.
2. Extract `Corvo_Procurement_Demo_Kit.zip` next to this guide. In an extracted copy, `MANIFEST.json` gives the expected line count, document hash, upload destination, and expected validation for each file.
3. Open separate sessions for Requester, Buyer and Admin. Keep the standard fixture dates below when a workflow asks for a date.

## Five-minute walkthrough

| Time | Role | Action and expected result |
|---|---|---|
| 0:00–1:30 | Requester | Open **Request Studio → Files and multiple items**. Upload `purchase_requests/02-multi-item.csv`. Review four rows and their detected item codes, dates and units. Click **Process reviewed lines**. Open **Decision X-Ray** for the run and show the policy and calculation behind a route. |
| 1:30–3:30 | Buyer | In **Buyer Inbox**, search for `VALVES-001`. Set proposed order to `2027-09-20`, select **Investigate requirement**, then answer **PN40**. Gather evidence and verify. The decision remains RFQ. The eligible offer is **₹576,000**. Open the citations for the excluded supplier and the expired quote, then show **Prepare buyer review** and its link to the original requirement. |
| 3:30–5:00 | Buyer | In **Policy Reactor**, choose `BFS-01`, run `RUN-35746fe8e1ca724987fe`, and **Selected policy only**. Select **Simulate selected policy**. The fixed run changes 134 lines and shows route transitions, supplier changes, and approval changes. The simulation leaves commitments and contract ceilings unchanged. |

## 15–20-minute walkthrough

1. **Intake and validation, 4 minutes.** As Requester, upload `purchase_requests/04-workbook.xlsx` and inspect ten normalized rows. Try `purchase_requests/06-pdf-order.pdf` for three text PDF rows, or `purchase_requests/05-word-order.docx` for three Word rows. Upload `invalid_examples/ambiguous-specification.csv` to show a review issue. Pick the correct catalog item before processing, or discard the draft. In **Overview → Purchase requests**, search for the requisition ID and compare it with an older request. In **Buyer Inbox**, show the pending queue across runs.
2. **Applied AI and evidence, 5 minutes.** Repeat the valve investigation. Frame the question aloud as “For 120 control valves, can we use the approved PN40 quotation for delivery by 15 October 2027?” In the saved requirement, select PN40 when asked for the pressure class. The requested specification is a persistent fact, and the brief links the effective policy, quote terms, and supplier exclusion. Check the original **Decision X-Ray** link and the separate authorization to commit. For a free-text pump example, enter “We need 500 industrial pumps by 30 September 2027. Investigate the eligible sourcing options.” in the built-in question box. Choose cast iron only after the material clarification, and inspect the ceiling evidence.
3. **Commercial documents, 3 minutes.** As Admin, upload `supplier_quotations/01-valid.json` in **Investigations → Review a supplier quotation** and inspect supplier, quantity, unit price, expiry, and delivery before any evidence approval. Compare `07-conflict-a.json` and `08-conflict-b.pdf` from the same folder. Review the different delivery dates without choosing one arbitrarily. In **Contract Vault**, preview `contracts/04-active.pdf` and its multi-page schedule. `contracts/08-incomplete.pdf` should require manual entry. The seeded contract IDs already exist, so use these files for extraction review.
4. **Policy governance, 5 minutes.** In Request Studio, process `purchase_requests/15-grouping-window.csv` using pinned policy `5.0` and retain the resulting run ID. As Admin, choose base policy `5.0`. Enter a new version such as `KIT-GROUP-REHEARSAL` and `2028-04-01`, then upload `policy_amendments/09-structured-grouping.json`. Simulate it pinned against the run you saved. Two compatible lines dated 12 days apart form one requirement under the 14-day baseline and two under the proposed 11-day window. Upload `policy_amendments/10-scoped-approval.pdf` under another version to show a plant/category predicate and two distinct sourcing approvers for Capex. For older requests, use **Effective-date calendar** or choose an effective start that covers the historical period being tested.
5. **Conflicts and human review, 2 minutes.** Upload `policy_amendments/11-conflicting-thresholds.txt` under a fresh draft version. Verify the two conflicting spot limits. Review is blocked until an administrator records a structured resolution and maps the source clause. For a supported draft, inspect precedence, enter a reason, review and approve. Activate only in the disposable rehearsal database and verify the Policy Reactor status and audit entry.

## Recover a rehearsal

- If a file is rejected, check that you uploaded it in its designated screen and that the isolated database uses the Standard profile. The invalid examples are designed to produce validation errors.
- For stale evidence, reopen the original requirement and recheck the dated sources. If a canonical request field changed, submit a corrected request and reconnect the case to the new requirement.
- If a saved case is outside the first page, use **Next cases** in Investigations or open it from the original requirement.
- For a conflicting policy, keep the original document attached. Save an explicit structural correction, map the affected clause, and repeat review. Choose a fresh version identifier if a draft already exists.
- To reset procurement or policy actions after a rehearsal, create another isolated database and rerun the documented seed commands.
