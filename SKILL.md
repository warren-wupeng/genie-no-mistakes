---
name: genie-no-mistakes
description: Databricks data engineering quality gate for Git-managed projects. Use when an AI coding agent or automation harness is asked to validate, review, gate, prepare a PR report for, or safely ship Databricks SQL, PySpark, notebooks, Asset Bundles, jobs, DLT pipelines, Unity Catalog config, schema changes, data quality checks, backfills, or other data engineering changes.
---

# genie-no-mistakes

Use this skill in any compatible agent harness to turn a Git-managed Databricks data engineering change into a reviewable validation report.
The goal is to collect evidence, identify risky data engineering changes, and separate mechanical fixes from business decisions that need the user.

## Core Workflow

1. Inspect the repository state with Git before editing or validating.
2. Require an intent that explains the business and data purpose of the change.
3. Use the Git diff to classify changed Databricks assets.
4. Review the change for schema, data quality, backfill, lineage, performance, and deployment risks.
5. Run practical local or Databricks checks when available.
6. Produce a concise report the user can attach to a pull request.

## Required Intent

Always ask for or infer the intent before running the gate.
The intent should describe what the user wanted to accomplish, affected tables or datasets, downstream consumers, and any explicit constraints.

Good intents:

- Fix refund status logic in the daily order wide table without changing existing revenue metrics.
- Add a customer segment column to the gold customer table and keep existing columns backward compatible.
- Backfill the last 30 days of device attribution after correcting the join key.

## Run The MVP Helper

From the target data engineering repository, run the bundled helper script:

```sh
python3 <path-to-this-skill>/scripts/genie_no_mistakes.py --intent "<intent>"
```

Use `--base <ref>` when the target branch is not auto-detected:

```sh
python3 <path-to-this-skill>/scripts/genie_no_mistakes.py --base origin/main --intent "<intent>"
```

The helper is read-only by default.
It inspects Git status, committed branch diff, changed files, and lightweight static risk patterns.

Use `--run-local-checks` only when it is appropriate to execute local validation commands in the current repository.
The helper may run commands such as `databricks bundle validate` or `pytest` when their project files are present.

## Interpret Findings

Treat findings as structured gate decisions:

- `auto-fix`: Safe mechanical cleanup the agent may fix.
- `ask-user`: Business, metric, schema contract, backfill, privacy, or production behavior decision that needs user approval.
- `no-op`: Informational finding.

Do not silently approve `ask-user` findings.
Bring them to the user with the file and full description, then follow their decision.

## Databricks Review Checklist

Check the changed files for these common risks:

- Metric definition changes
- Join cardinality changes
- Missing partition filters
- Full table overwrites
- Non-idempotent writes
- Schema deletions, renames, type changes, or nullable changes
- Unplanned historical backfills
- Late arriving data behavior
- Timezone changes
- Null handling changes
- Duplicate record behavior
- PII exposure or Unity Catalog permission changes
- Cost regressions from large shuffles, `collect`, `toPandas`, or missing filters
- Job, DLT, or bundle deployment behavior changes

## Recommended Evidence

Prefer concrete validation evidence over verbal confidence:

- Git branch and diff summary
- `databricks bundle validate`
- Unit or integration test results
- SQL syntax or parse checks
- Sample partition job run
- Schema diff
- Row count comparison
- Key metric before and after comparison
- Data quality rule output
- Backfill range and command
- Rollback notes

## Report Shape

End with a short report containing:

- Intent
- Branch and base ref
- Changed asset summary
- Findings grouped by severity
- Checks run and their results
- Human decisions needed
- Suggested next steps

If a finding points to a data contract or business behavior change, call it out explicitly.
