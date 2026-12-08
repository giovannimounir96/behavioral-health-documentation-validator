# Portfolio progress

Last updated: 2026-12-08

## Current milestone

**Phase 4 — reviewer audit trail: complete.**
**Phase 5 — portfolio packaging: implementation prepared; full Docker CI verification pending.**

The repository has a CSV CLI, a local JSON REST API, and an exported n8n
workflow around one deterministic rule engine. Phase 4 added effective-rules
fingerprints and an append-only reviewer-disposition history. Phase 5 adds a
local-only Docker setup, a synthetic API demo, and a CI smoke run of that demo.
The 91-test Python suite passes locally. The [existing GitHub Actions run on
commit `9aa41c7`](https://github.com/giovannimounir96/behavioral-health-documentation-validator/actions/runs/47235742019)
successfully built the container. This computer does not have Docker installed,
so the expanded Compose smoke run must be confirmed by GitHub Actions after
these changes are published.

## Completed features and evidence

| Feature | Business purpose | Evidence / verification | Skills demonstrated |
|---|---|---|---|
| Synthetic input datasets | Demonstrate the workflow without PHI or employer data | `data/sample/`; inspect for opaque IDs only | Data minimization, safe portfolio design |
| Versioned JSON rules | Change practical policy values without editing logic | `config/validation_rules.json`; no-show policy test | JSON, configuration validation, business-rule modeling |
| CSV data-contract checks | Stop bad inputs with actionable messages | `src/bh_doc_validator/io.py`; invalid-date and duplicate-ID tests | pandas, defensive programming, error handling |
| Exact-key reconciliation | Reliably compare appointments and notes | `validation.py`; matching and order-independence tests | Data reconciliation, deterministic design |
| Rule precedence and issue codes | Make outcomes auditable when several problems coexist | `docs/validation-rules.md`; simultaneous-issue test | Requirements analysis, decision tables, traceability |
| Human-review boundary | Prevent automation from guessing about ambiguous records | `requires_review` versus `is_exception` in outputs | Human-in-the-loop workflow design |
| Three operational reports | Turn validation into actionable provider and exception views | `examples/output/`; end-to-end test | pandas aggregation, KPI definition, reporting |
| Command-line workflow and logs | Make the batch repeatable and automation-ready | `python -m bh_doc_validator ...` | CLI design, logging, pipeline orchestration |
| Phase 1 Git restore point | Preserve the trusted CLI/rule baseline before infrastructure changes | Commit `52751a0` | Git staging, commits, safe incremental delivery |
| Shared validation service | Keep CSV and API paths on one deterministic implementation | `service.py`; complete regression suite | Application-layer design, separation of concerns |
| SQLite schema and history | Retain completed batches without a paid service | `persistence.py`; schema/restart tests | SQL, relational modeling, schema versioning |
| Atomic run persistence | Prevent partially stored run history | forced-failure rollback test | Transactions, integrity, failure handling |
| UUIDs and UTC timestamps | Give automation stable globally unique run references | service and uniqueness tests | UUIDs, timezone-aware metadata, traceability |
| Persisted exceptions | Keep actionable rows queryable without duplicate state | `is_exception = 1` query and test | Normalization, derived views, data integrity |
| Versioned FastAPI endpoints | Make the validator callable by n8n and other tools | `/api/v1/runs`; `docs/api.md` | REST, HTTP methods/statuses, OpenAPI |
| Typed JSON contract | Validate nested inputs and serialize typed outputs | `api_models.py`; API schema/type tests | JSON, Pydantic, contract-first integration |
| Sanitized API errors | Return actionable codes without leaking paths/payloads | error handlers and negative tests | Error taxonomy, security boundaries |
| Automated test suite | Prove rules, CSV, database, API, reviewer, and workflow contracts are stable | `.venv\Scripts\python.exe -m pytest` → `91 passed` | pytest, unit, integration, API, transaction, workflow testing |
| Architecture and setup documentation | Let a recruiter run and evaluate the work | `README.md`, `docs/architecture.md` | Technical communication, system design |
| Retry-safe idempotent run creation | Make automation retries replay a run instead of creating duplicates | `Idempotency-Key`, `201` create / `200` replay / `409` conflict tests | Distributed-systems thinking, API contracts, concurrency |
| Schema-versioned idempotency metadata | Preserve existing SQLite databases while adding the retry boundary | schema v2 migration and partial unique-index tests | Safe migrations, SQL constraints, backward compatibility |
| n8n workflow export | Demonstrate a publishable automation artifact around the existing API | `n8n/workflows/behavioral-health-validation.json`; n8n 2.34.6 import/execute | Workflow orchestration, HTTP, JSON, webhooks |
| Branching and human-review routing | Turn deterministic exceptions into explicit operational paths | clean, deterministic-exception, and review scenarios | Conditional routing, human-in-the-loop design |
| Bounded API retries and failure route | Keep transient retries safe and make outages visible | three-attempt HTTP nodes plus failed-execution marker path | Reliability, failure handling, observability |
| Live local end-to-end verification | Prove trigger → API → SQLite → retrieval → branch behavior | webhook/manual runs, replay, and API-unavailable checks | Integration testing, reproducibility, troubleshooting |
| Effective rules fingerprint | Identify the normalized rule settings used by each saved run | Persisted SHA-256 fingerprint and rules-version tests | Traceability, canonicalization, configuration management |
| Reviewer disposition audit trail | Preserve human decisions without rewriting deterministic results | Append-only create/list API and persistence tests | Human review, audit history, data integrity |
| Local Docker packaging | Make the API reproducible with persistent local SQLite storage | `Dockerfile`, `compose.yaml`, non-root user, health check, loopback-only port | Packaging, containers, local operations |
| Synthetic API demo | Show a safe API run, saved results, exceptions, and replay | `scripts/demo.py`; live local API run succeeded | HTTP, JSON, idempotency, reproducible demos |
| Docker build and demo in CI | Check the image and then exercise health, saved results, exceptions, and retry behavior | Image build passed in [run #4 on `9aa41c7`](https://github.com/giovannimounir96/behavioral-health-documentation-validator/actions/runs/47235742019); expanded Compose demo awaits the next run | Continuous integration, integration checks |

## Technical concepts learned

- Why an exact business key should be separated from consistency checks.
- How rule precedence chooses one primary result without discarding secondary
  `issue_codes`.
- Why an operational exception is not always a case requiring human judgment.
- How schema validation differs from record-level business validation.
- How to define a defensible percentage denominator and explicit exclusions.
- How package entry points, modules, logging, and pytest make a script into a
  maintainable automation project.
- How configuration should expose stable parameters without becoming an unsafe,
  hard-to-test rules programming language.
- Why APIs should accept portable JSON data rather than arbitrary server paths.
- How an application service lets CLI and HTTP adapters reuse one rule engine.
- Why a database transaction must commit run metadata and results together.
- Why exceptions can be a filtered result set instead of a duplicate table.
- How UUIDs differ from database auto-increment IDs in distributed workflows.
- How HTTP `POST`, `GET`, `201`, `404`, `422`, `500`, and `503` communicate
  different outcomes to an automation client.
- Why synchronous pandas/sqlite work should use normal FastAPI `def` handlers.
- How dependency injection and temporary database files make APIs testable.
- How an idempotency key names one logical automation job, why the request
  fingerprint protects against accidental key reuse, and how `201`, `200`, and
  `409` make create/replay/conflict behavior explicit.
- Why the definitive idempotency check belongs in the atomic database
  transaction, even when a preliminary lookup makes common replays fast.
- How a `202 Accepted` webhook response acknowledges receipt while n8n owns the
  eventual workflow outcome.
- How an orchestrator should move JSON and route state without duplicating the
  deterministic rule engine.
- How bounded retries, a separate error output, and a human-review branch turn
  API failures and ambiguous records into visible operational work.

## Possible next improvements

- Capture a short synthetic walkthrough or screenshots for a portfolio page.
- Add a small reviewer dashboard if it makes the existing API easier to show.
- Consider AI summaries only if they solve a concrete need. They must preserve
  source issue codes and never create or overwrite validation outcomes.

## Known limitations and open decisions

- SQLite is a local single-service database and is not presented as a high-scale
  production architecture.
- The API is synchronous and designed for small synthetic batches.
- The API has no authentication, TLS, rate limiting, or body-size limit and must
  remain local during this phase.
- Invalid requests do not create failed-run audit rows; only completed runs are
  persisted.
- Raw input payloads are not stored, so a run cannot yet be replayed from SQLite.
- Idempotency keys are operational identifiers, not secrets; production use
  would add authentication, TLS, rate limits, and retention/cleanup policy.
- Duplicate primary IDs fail the run; future ingestion may add a separate reject
  file if partial processing becomes a requirement.
- Date tolerance is symmetric; a real policy could need separate before/after
  limits.
- Provider summaries exclude documentation-only orphan records to avoid counting
  them as appointments. They remain visible in the exception report.
- The sample fixture is deliberately small; it proves branches, not performance.
- No real EHR integration is claimed or planned for the public demo.
- “HIPAA compliant,” “production-ready,” and quantified time-savings are not
  claimed because this portfolio MVP does not provide evidence for those claims.

## Bugs / issues

All 91 automated tests pass on Python 3.13.14 with the installed dependency
versions. The synthetic API demo passed against a local FastAPI/SQLite process.
The local environment does not have Docker. The existing image build passed in
GitHub Actions; the expanded Compose smoke run awaits the next published update.

## Ideas for future improvement

- Add service-type-specific rules only if a concrete workflow requirement exists.
- Add a separate input-reject report for partial batch acceptance.
- Consider storing an input checksum without retaining raw inputs.
- Measure validation time on generated synthetic batches of increasing size.
- Connect the human-review packet to a real notification or ticketing adapter
  only when a concrete deployment context exists.
- Compare deterministic output snapshots across rules versions.
