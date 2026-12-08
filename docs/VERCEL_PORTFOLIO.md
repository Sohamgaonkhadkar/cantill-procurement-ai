# Vercel portfolio release procedure

The hosted profile uses the same reviewed portfolio application and a dedicated PostgreSQL database. The original assessment deployment and its database credentials must be preserved. Keep its immutable deployment URL and record which deployment the production domain points to before promotion.

## Provision an empty fictional database

Use a direct PostgreSQL endpoint and a new database named `corvo_portfolio`. Allocate a distinct login named `corvo_portfolio_app`, with no role memberships, superuser rights, database creation rights, role creation rights, replication rights or row-security bypass. Give it a schema named `corvo_portfolio` and permission to connect to that database. It needs to own the schema for migration and seed, while the assessment database remains outside its access.

Configure these on the candidate deployment at build and runtime.

| Variable | Value |
|---|---|
| `WORKSPACE_MODE` | `portfolio` |
| `CORVO_PORTFOLIO_ENABLED` | `true` |
| `DATABASE_URL` | Dedicated PostgreSQL role and database, with TLS and `options=-csearch_path%3Dcorvo_portfolio`. Prefer server certificate verification when supported. |
| `SESSION_SECRET` | A separate secret of at least 32 characters |
| `REQUESTER_PASSWORD`, `BUYER_PASSWORD`, `ADMIN_PASSWORD` | Three distinct private passwords, each at least 15 characters |
| `AI_EXTERNAL_CALLS_ENABLED`, `CORVO_PORTFOLIO_OPENAI` | `false` during release verification |

Hosted Buyer and Admin sign-in uses private role passwords. The live portfolio can enable a separate public fictional Requester via `CORVO_PUBLIC_REQUESTER=true`. Its demo password is autofilled, and it has no Buyer or Admin privileges. Use **Open the Buyer and Admin demo** on the portfolio sign-in page to show the two public Buyer and Admin passwords in the separate fictional workspace. The marked local fictional profile retains its local controlled-role options. Share hosted operational passwords through an approved private channel. Set candidate variables separately from the assessment configuration.

The build validates the database URL and actual PostgreSQL role, schema and privileges. It refuses an unmarked nonempty portfolio schema. Migrations and fictional bootstrap commit atomically and can be rerun. The alternate `vercel.portfolio.json` configuration omits the assessment site's demo rewrite.

## Verify the candidate before promotion

1. Authenticate with the Vercel account that owns the project. Identify the exact project and record the immutable assessment deployment URL.
2. Create a production-target candidate with automatic domain assignment disabled. Use the isolated portfolio configuration and deployment-specific environment bindings. Keep assessment settings and credentials separate.
3. Verify the candidate's `/health` is healthy and reports `workspace_mode: portfolio`. Compare its deployed Git revision with the reviewed local revision. Confirm in deployment metadata when `VERCEL_GIT_COMMIT_SHA` is absent.
4. Verify the candidate OpenAPI includes `/api/intake/extract`, `/api/investigations/from-requirement` and `/api/investigations/quotation-drafts`.
5. Check that auth options expose only the fictional Requester password when that option is enabled. Sign in with the candidate buyer credentials. Process a fictional request, verify older pending entries, then investigate `VALVES-001` and review the original requirement in Decision X-Ray.
6. Promote only the verified deployment. Repeat health, schema and sign-in checks at the production domain. If verification fails, roll the domain back to the recorded assessment deployment.

After linking to the verified project and setting the candidate's isolated environment, use:

```bash
vercel --local-config vercel.portfolio.json deploy --prod --skip-domain
vercel inspect "$PORTFOLIO_CANDIDATE_URL"
```

After the smoke checks, `vercel promote "$PORTFOLIO_CANDIDATE_URL"` assigns the project domains to the candidate. Keep the prior assessment URL for rollback.

A local Vercel build or a successful Cloud preview does not establish a hosted deployment. [Release evidence](../VALIDATION.md)


## Recorded production release

On 7 December 2026, Vercel promoted commit `1be4d62180d96a77bb23fc3e2a41db78960a9255` from deployment `dpl_67rwLVGjhMsdM7kLXUQQ1MnsCieV`. Hosting uses a distinct Neon resource and role, with TLS and required channel binding. Public health and OpenAPI checks confirmed the portfolio profile and the intake, investigation and quotation endpoints. Private buyer sign-in and the INR 576,000 valve RFQ passed on both the staged candidate and the public production domain.

The prior assessment deployment `dpl_BmTTVozVzX1v4Ls8QGEWpdL572a6` is retained as the rollback target. [Production site](https://corvo-procurement.vercel.app/)

The GitHub portfolio branch can advance independently of production. The Vercel project was verified as disconnected from GitHub during the completion review. The expanded seed rejects hosted execution. A future deployment requires separate authorization and an isolated, reviewed hosting strategy for the desired data.

The requester autofill update was published in deployment `dpl_mmCe1UqYgC9Szs5nkki9nS4PHuNW`. The expanded Banyan Forge data and Policy Reactor changes are available on the GitHub portfolio branch.

On 8 December 2026, deployment `dpl_4W58aS5eVYz6rinHcMTwvEzJg7Ks` added the Buyer and Admin demo link to the production sign-in page. The isolated demo fills both public role passwords automatically. The production auth endpoint still exposes only its fictional Requester credentials. [Portfolio sign-in](https://corvo-procurement.vercel.app/) · [Isolated demo sign-in](https://corvo-procurement-demo.vercel.app/)
