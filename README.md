# genie-no-mistakes

`genie-no-mistakes` is a Databricks data engineering quality gate inspired by the `no-mistakes` workflow.
It is designed for data engineers who use Git to manage Databricks project code and use AI coding agents to implement daily data engineering changes.

The goal is simple: before a change reaches a pull request or deployment, the agent should collect evidence that the change is correct, safe, and understandable.

## Why This Exists

Data engineering changes are different from ordinary application code changes.
A small SQL edit can change a metric definition.
A schema change can break a downstream dashboard.
A backfill decision can affect months of historical data.
A job configuration change can increase cost or silently skip partitions.

`genie-no-mistakes` treats those risks as first-class review targets.
It uses the Git diff as the source of truth for what changed, then validates the change against Databricks-specific expectations.

## Core Ideas

### Intent First

Every run should start with a clear intent.
The intent describes what the data engineer set out to accomplish in business and data terms, not just which files changed.

Good intent examples:

- Fix the refund status logic in the daily order wide table.
- Add a new customer segment field without changing existing metric definitions.
- Backfill the last 30 days of device attribution data after correcting the join key.

The intent helps the agent distinguish a deliberate data contract change from an accidental regression.

### Git As The Entry Point

The project assumes normal data engineering work happens in Git:

- Feature branches
- Pull requests
- Committed Databricks notebooks, SQL, PySpark, bundle configuration, tests, and docs
- CI or Databricks deployment steps

The first question is always: what changed in this branch?
The second question is: what evidence proves the change is safe?

### Databricks As The Validation Runtime

Git can show the code change, but Databricks proves the data behavior.
Validation should run against a dev workspace, dev catalog, sample partition, temporary schema, or controlled job run whenever practical.

Useful validation evidence includes:

- `databricks bundle validate`
- Job smoke test results
- SQL or PySpark unit test results
- Schema diffs
- Data quality checks
- Before and after row counts
- Before and after metric comparisons
- Backfill plans
- Rollback notes

## MVP Usage

This repository is an agent skill package intended to stay harness-neutral.
It can be used by Claude Code, Codex, Genie Code, or another agent environment that can read a `SKILL.md`-style instruction file and run local helper scripts.

After installing or checking out this repository, ask the agent to use `genie-no-mistakes` while working inside a Git-managed Databricks data engineering repository.

Example prompt:

```text
Use genie-no-mistakes to validate this branch.
Intent: Fix refund status logic in the daily order wide table without changing existing revenue metrics.
```

The skill includes a read-only helper script:

```sh
python3 <path-to-skill>/scripts/genie_no_mistakes.py --intent "Fix refund status logic in the daily order wide table"
```

If the target branch is not detected automatically:

```sh
python3 <path-to-skill>/scripts/genie_no_mistakes.py --base origin/main --intent "Fix refund status logic in the daily order wide table"
```

The helper currently performs:

- Git branch and working tree inspection
- Diff classification against the base ref
- Databricks asset categorization
- Lightweight static risk review
- Structured findings with `auto-fix`, `ask-user`, and `no-op` actions
- Markdown or JSON report output

Optional local checks can be enabled with:

```sh
python3 <path-to-skill>/scripts/genie_no_mistakes.py --intent "..." --run-local-checks
```

That mode may run supported local commands such as `databricks bundle validate` or `pytest` when the project contains the relevant files and tools.

## Repository Layout

```text
.
├── SKILL.md
├── agents/
│   └── openai.yaml
├── scripts/
│   └── genie_no_mistakes.py
└── README.md
```

`agents/openai.yaml` is optional compatibility metadata for harnesses that understand OpenAI-style skill metadata.
The core workflow lives in `SKILL.md` and `scripts/genie_no_mistakes.py`.

## Proposed Gate Flow

An initial version of `genie-no-mistakes` can focus on five gates.

### 1. Intent Gate

Require the user or agent to provide the purpose of the change.
Capture affected business concepts, target tables, downstream consumers, and known constraints.

### 2. Scope Gate

Inspect the current branch and Git diff.
Classify changed files into Databricks-relevant categories:

- SQL
- PySpark
- Notebooks
- Databricks Asset Bundles
- Jobs and workflows
- DLT pipelines
- Tests
- Docs
- Permissions or Unity Catalog configuration

### 3. Review Gate

Review the changed logic for data engineering risks:

- Join cardinality mistakes
- Missing partition filters
- Changed metric definitions
- Non-idempotent writes
- Unsafe overwrite behavior
- Timezone handling
- Late arriving data behavior
- Null handling
- Duplicate records
- PII exposure

### 4. Validation Gate

Run practical checks that produce evidence:

- Bundle validation
- Existing tests
- Query syntax checks
- Sample job run
- Data quality rules
- Schema contract checks
- Small partition comparison

### 5. Report Gate

Generate a concise report for the pull request.
The report should explain what changed, what was validated, what failed, what was fixed, and what still needs human approval.

## Findings

Findings should be structured so the agent can reason about them consistently.

Example:

```text
id: dq-001
severity: error
category: data-quality
file: sql/orders_daily.sql
description: Row count for 2026-07-01 decreased by 18.4 percent compared with the baseline.
action: ask-user
```

Recommended actions:

- `auto-fix`: Safe mechanical issue the agent can fix.
- `ask-user`: Business, product, data contract, or backfill decision that needs human approval.
- `no-op`: Informational finding.

## What The Agent Can Auto-Fix

The agent can usually fix mechanical issues without asking:

- SQL formatting
- Notebook output cleanup
- Missing lightweight test scaffolding
- Obvious bundle configuration typos
- Documentation updates that describe already validated behavior

## What Must Ask The User

The agent should not decide business or data contract changes on its own.

Examples:

- Metric definition changes
- Column deletion or rename
- Historical backfill range
- Accepting data loss or row count drops
- Changing deduplication logic
- Changing PII exposure
- Changing downstream table contracts

## Future CLI Shape

The project may eventually expose a CLI like this:

```sh
genie-no-mistakes run --intent "Fix refund status logic in the daily order wide table"
```

A minimal run could perform:

```text
1. Check Git branch and working tree state.
2. Read committed diff against the target branch.
3. Classify changed Databricks assets.
4. Run static data engineering review.
5. Run local tests and Databricks bundle validation.
6. Optionally trigger a dev Databricks job smoke test.
7. Produce a pull request report.
```

## Project Status

This repository is currently a design and implementation workspace.
The first milestone is to define the gate model and create a minimal Git-driven validator for Databricks data engineering projects.

## Design Principle

The agent should not merely say that the code looks correct.
It should provide validation evidence that a data engineer can trust, review, and attach to a pull request.
