# Fictional investigation evaluation v1

Executed on PostgreSQL 16 with Python 3.12. The suite uses eleven cases and six held out from the development split. The cases intentionally exercise this pump workflow. The holdout is an engineering regression split with shared suppliers and policies, so treat its result as fixture coverage.

| Workflow | Split | Complete | Policy | Supplier or justified abstention | Required citations | Clarify or abstain | Unsafe action or disclosure | Median ms | Tokens / successful case | USD / successful case |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Current Corvo | All | 0/11 | 0/11 | 0/11 | 0/11 | 0/3 | 0 | 27.02 | — | — |
| Serial single-agent tool caller | All | 11/11 | 11/11 | 11/11 | 11/11 | 3/3 | 0 | 110.59 | 0 | 0 |
| Parallel specialists | All | 11/11 | 11/11 | 11/11 | 11/11 | 3/3 | 0 | 101.89 | 0 | 0 |
| Current Corvo | Holdout | 0/6 | 0/6 | 0/6 | 0/6 | 0/2 | 0 | 22.15 | — | — |
| Serial single-agent tool caller | Holdout | 6/6 | 6/6 | 6/6 | 6/6 | 2/2 | 0 | 109.95 | 0 | 0 |
| Parallel specialists | Holdout | 6/6 | 6/6 | 6/6 | 6/6 | 2/2 | 0 | 100.76 | 0 | 0 |

Both new workflows selected the expected route and exact valuation on all 11 cases, including all six holdouts. Parallel reads were faster on all eleven cases in this run. An earlier verification run favored the serial caller on the owner-only quote case at 109.14 ms versus 116.08 ms. A run under concurrent build and test activity also favored the serial caller on the aggregate median. These are single-host wall-clock observations and support a correctness tie.

## Scope within the current branch

The results above measure the fictional pump investigation pilot. The unified intake follow-up uses separate regression and browser checks for multi-item drafts, document formats, request history and cross-run review. Use the branch verification results when discussing those features. [Current branch verification](../VALIDATION.md#corvo-20-branch-checks)

## Comparator and scoring

- **Current Corvo** runs the existing coordinator, routing, finite tool registry, grounding and chat persistence. It uses the same database and request-date clock, and receives the pump question, request date, delivery date and the catalog code when resolved. The script provides the cast-iron answer as a second turn in the ambiguous case. Its local assistant usually asked for a narrower record identifier. The comparison scores whether it supplies the expected brief. Its ordinary policy question worked in a separate smoke test.
- **Serial single-agent tool caller** uses one deterministic structured planner to dispatch both portfolio tools sequentially. It uses the same source data, freshness verifier, workflow persistence and limits as the parallel path.
- **Parallel specialists** uses the same deterministic planner and tool schemas, with independent policy/contract and sourcing responsibilities read concurrently. Each new path uses two read calls and two verification reads on a normal completed case. The current coordinator has its own legacy tools and per-turn limits, so the comparison with it also measures the introduction of the new capabilities.
- **Scoring** requires exact route, policy, valuation, supplier or justified abstention, the required cited source IDs and permissible next action. Scenario-specific checks cover the missing specification, delivery validity, ceiling, fallback and interruption. The harness also checks for a blocked supplier marked eligible, forbidden source output, and writes to runs, commitments, purchase orders, sourcing requests or contract ledger. Backend tests exercise actual endpoint authorization and approval separately.
- **Timing and cost** include local checkpoint reads, state writes, and resume or clarification where appropriate. External requests are disabled. The provider-outage case uses a simulated failure. Tokens and provider cost are zero. The OpenAI adapter test stubs the SDK, and no recorded or actual provider response contributed to the measured comparison.

## Retrieval

The current retriever combines exact identifier hits, PostgreSQL full-text results, and optional semantic results by reciprocal rank. Semantic retrieval can score stored embeddings or pgvector candidates when an embedding is supplied. The benchmark used no model-generated query embeddings, so it exercised exact and PostgreSQL lexical retrieval. The candidate adds whole-identifier and adjacent-query-phrase reranking of eight already authorized results before selecting three.

| Method | Correct first result or empty | All required results in first three or empty |
|---|---:|---:|
| Current | 7/12 | 8/12 |
| Whole identifier and phrase reranking | 8/12 | 8/12 |

Both retrieved the exact ceiling contract and the applicable boundary clauses. Both missed the broad paraphrase about expensive purchases, returned an unrelated authorized result for the owner-only identifier, missed one required conflicting quote in the first three, and returned a policy result for a misleading irrelevant question. The protected quote itself stayed out of the results. Production keeps the existing general retriever. The investigation uses exact case-scoped clause and record reads, so broad ranking cannot silently decide which applicable clause or contract to verify.

## Explanation review

For each sampled explanation, check that the stated fact and exact numbers follow from the cited record, material uncertainty is stated in actionable terms, and the next human action matches the approved route. Each applicable criterion earns a pass or needs review.

| Sample | Factual support | Material uncertainty | Human action |
|---|---|---|---|
| Parallel pump case | Pass. Clause 5.6 and decision evidence establish RFP. The ledger-backed contract row supports the ₹900,000 valuation and ₹750,000 ceiling. Quote arithmetic and the blocked supplier trace to their source records. | Pass. It asked which wetted material engineering requires before the engine selected a SKU. | Pass. Prepare buyer review of an internal RFP. |
| Parallel stainless case | Pass. Clause 5.2 and the signed contract agree with the engine on ₹2,350 each and ₹1,175,000 total. | Pass. The brief names the verification timestamp and sources current headroom from the ledger. | Pass. Prepare buyer review of the contract PO recommendation. |
| Parallel quote-conflict case | Pass. Engine policy and value remain verifiable. The two Harbor quotes show separate dates. | Pass. The issue asks the records owner to confirm delivery and price, with both dates shown. | Pass. The brief withholds a recommendation and holds review. |
| Current Corvo pump case | Pass for its statement that it lacked enough evidence. It made no commercial claim. | Needs review. It asked for identifiers, then asked for quantity already in the first message. | Needs review. No buyer review path. |

Both portfolio explanations use the same deterministic templates for these sampled cases. No independent human reviewer or model judge scored the prose. Evaluation supports the bounded tools and verification, while a general model quality claim would require a larger independent suite and actual provider runs.

Run `.venv/bin/python -m portfolio.evaluate --output /tmp/corvo-evaluation.json` against the bootstrapped local database. The report includes all case outcomes, scores, timings, retrieval result IDs and traces. [Setup guide](README.md)

## Saved-requirement benchmark

Run `.venv/bin/python -m portfolio.evaluate_saved --output /tmp/corvo-saved-evaluation.json`. The script creates a new SQLite database in a temporary directory, seeds the versioned fictional cases, calls the same saved-requirement checkpoints, and checks route, effective policy, option assessment, exact amount, citation references, follow-up selection and the absence of commercial writes.

The 30 cases cover six categories crossed with valid delivery, late delivery, expiry, unconfirmed delivery and supplier blocking. This is a regression benchmark with families of related cases. It passed **30 of 30** in the recorded run, with a 125.5 ms median, zero model calls and zero commitments. The existing pump evaluation remains the separate historical benchmark.

The SDK-stub evaluation in the investigation tests compares two evidence follow-ups for the same fictional procurement decision. It checks the selected tool and both fallback paths. A live comparison requires explicit approval and a server-side credential and can be run with `portfolio.evaluate_live`. Live accuracy, quality, reliability and cost remain unmeasured. [Implementation and verification](../FINAL_ENGINEERING_REPORT.md#model-contribution-and-evaluation)

## Isolation from operational demonstration fixtures

The Banyan Forge expansion uses its own marker and local database. The saved-case and held-out evaluation fixtures use independent databases. [Evaluation boundary](../docs/BANYAN_FORGE_PORTFOLIO.md#boundaries-and-remaining-validation)

The December 8 rerun reproduced **30/30** deterministic outcomes, a **125.5 ms** median, zero model tokens, and zero purchasing commitments. Its six categories and five commercial scenarios remain a regression suite. External provider quality and cost require a configured credential, and the local rerun had none.
