# Engineering interview guide

## Walk through the buyer decision

Open **Buyer Inbox**, find `VALVES-001`, and set the order date to 20 September 2027. The requirement contains two request lines totaling 120 units. Choose PN40 when prompted. The comparison exposes three distinct facts.

- The engine routes the requirement to RFQ under the policy effective on the PR date.
- Supplier A has confirmed delivery and a valid quote. The quoted extension is INR 576,000. The engine's valuation is also INR 576,000 in this fixture, with the item standard rate as its source.
- Supplier B is active in the supplier register and excluded by policy. Supplier C is eligible as a supplier and its specific quotation expires before the proposed order date.

Preparing the review links to the original Decision X-Ray record. A human approval remains a separate transaction. If a revised quotation loses its delivery confirmation, the old approval attempt returns HTTP 409 and creates no commitment. [Walkthrough](README.md#investigate-a-saved-requirement) · [Integration tests](../tests/test_investigations.py)

## Explain the boundaries

| Interview question | Engineering answer |
|---|---|
| Why retain a deterministic procurement engine? | It owns exact decimal arithmetic, effective-dated rules, route selection, supplier status, and contract ceilings. Its decisions are replayable and can be enforced in the approval transaction. |
| Why bind the investigation to a requirement? | A requirement can contain multiple original PR lines. Reusing its identity preserves its audit trail and allows the existing commitment ledger to detect duplicates across runs. |
| Why repeat the reads? | The first checkpoint gathers evidence in separate transactions. Verification reconciles it against the same authoritative inputs, and approval checks that fingerprint again while protecting the affected requirement. |
| Why keep dates separate? | Request creation selects the effective policy. The proposed order date determines quote expiry and adds a contract availability check. Required delivery tests whether an offer can fulfill the requirement. |
| What does the LLM contribute today? | The unified intake can use an optional Gemini pass for candidate excerpts from multiple items. The saved workflow can use OpenAI to select one allowed follow-up after the first evidence reads. The choice can add cited quotation, policy or delivery findings. The backend retains commercial decisions and can fall back to the same local workflow. The mocked test proves execution changes. Live model benefit remains unmeasured. |
| What would change for a hosted deployment? | The local portfolio currently enforces a marked, loopback database. A hosted release needs a dedicated isolated data store, hosted workspace configuration, and a release test that confirms assessment data and identities are outside its reach. |

[Architecture](../SOLUTION_DESIGN.md#investigating-a-saved-requirement) · [Earlier pilot evaluation](EVALUATION.md) · [Current validation](../VALIDATION.md)


## Debug a stale case

1. Inspect the case revision and state before issuing a command. A different writer can advance the case and return HTTP 409 to the older browser state.
2. If the checkpoint lease expired, retry from the saved state. A worker that lost the lease cannot overwrite newer data.
3. If approval returns a freshness conflict, compare the proof of original membership, policy version, reviewed quotation revision and exact commercial fields in the brief.
4. Correct the delivery date as a scenario to explore feasibility, then submit a corrected requirement through validated intake for purchasing review.
5. Inspect the audit trail for a quotation review, investigation state change or sourcing commitment. The recorded actor is authorized at the relevant API boundary.

The project uses a single coordinator backed by specialist functions. It does not claim autonomous multi-agent behavior. FastAPI, SQLAlchemy, PostgreSQL and React Query already address the workflow’s required transaction, persistence and client-state concerns. A separate agent framework would add extra execution and troubleshooting paths at the current scale.

## Expanded Banyan Forge walkthrough

Use the ZIP and follow the intake, valve investigation and governed amendment sequences. [Interview walkthrough](../docs/BANYAN_FORGE_PORTFOLIO.md#demonstrate-the-portfolio)
