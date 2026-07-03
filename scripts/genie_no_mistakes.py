#!/usr/bin/env python3
"""MVP helper for the genie-no-mistakes Databricks data engineering gate."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable


@dataclass
class ChangedFile:
    status: str
    path: str
    category: str


@dataclass
class Finding:
    id: str
    severity: str
    action: str
    category: str
    file: str
    description: str


@dataclass
class CheckResult:
    name: str
    status: str
    command: str
    detail: str


def run(cmd: list[str], cwd: Path, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=check,
    )


def git_output(args: list[str], cwd: Path) -> str:
    result = run(["git", *args], cwd)
    if result.returncode != 0:
        raise SystemExit((result.stderr or result.stdout).strip())
    return result.stdout.strip()


def detect_base(cwd: Path) -> str:
    candidates = [
        "origin/main",
        "origin/master",
        "main",
        "master",
    ]
    for candidate in candidates:
        result = run(["git", "rev-parse", "--verify", candidate], cwd)
        if result.returncode == 0:
            return candidate
    return "HEAD~1"


def classify(path: str) -> str:
    lower = path.lower()
    name = Path(lower).name
    if name == "databricks.yml" or lower.endswith(".bundle.yml") or "/resources/" in lower:
        return "databricks-bundle"
    if lower.endswith(".sql"):
        return "sql"
    if lower.endswith(".py"):
        if "test" in lower:
            return "test"
        return "pyspark-python"
    if lower.endswith(".ipynb"):
        return "notebook"
    if "dlt" in lower or "delta_live" in lower:
        return "dlt"
    if "workflow" in lower or "job" in lower:
        return "job-workflow"
    if "permission" in lower or "grant" in lower or "unity" in lower or "catalog" in lower:
        return "governance"
    if lower.endswith((".yml", ".yaml", ".json")):
        return "config"
    if lower.endswith((".md", ".rst")):
        return "docs"
    return "other"


def changed_files(base: str, cwd: Path) -> list[ChangedFile]:
    result = run(["git", "diff", "--name-status", f"{base}...HEAD"], cwd)
    if result.returncode != 0:
        result = run(["git", "diff", "--name-status", base, "HEAD"], cwd)
    if result.returncode != 0:
        raise SystemExit((result.stderr or result.stdout).strip())

    files: list[ChangedFile] = []
    for line in result.stdout.splitlines():
        parts = line.split("\t")
        if not parts:
            continue
        status = parts[0]
        path = parts[-1]
        files.append(ChangedFile(status=status, path=path, category=classify(path)))
    return files


def read_changed_text(path: Path) -> str:
    if not path.exists() or path.is_dir():
        return ""
    try:
        if path.stat().st_size > 512_000:
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def add_finding(findings: list[Finding], severity: str, action: str, category: str, file: str, description: str) -> None:
    findings.append(
        Finding(
            id=f"{category[:3]}-{len(findings) + 1:03d}",
            severity=severity,
            action=action,
            category=category,
            file=file,
            description=description,
        )
    )


def review_files(files: Iterable[ChangedFile], cwd: Path) -> list[Finding]:
    findings: list[Finding] = []
    for changed in files:
        path = cwd / changed.path
        text = read_changed_text(path)
        lower = text.lower()

        if changed.status.startswith("D"):
            add_finding(
                findings,
                "warning",
                "ask-user",
                "data-contract",
                changed.path,
                "File was deleted. Confirm that no downstream Databricks job, table, dashboard, or dependency still relies on it.",
            )
            continue

        if changed.category in {"sql", "pyspark-python", "notebook"}:
            if re.search(r"\bselect\s+\*", lower):
                add_finding(
                    findings,
                    "warning",
                    "auto-fix",
                    "sql",
                    changed.path,
                    "Query uses SELECT *. Prefer explicit columns to protect schema contracts and downstream consumers.",
                )
            if "insert overwrite" in lower or "create or replace table" in lower or ".mode(\"overwrite\")" in lower or ".mode('overwrite')" in lower:
                add_finding(
                    findings,
                    "error",
                    "ask-user",
                    "write-safety",
                    changed.path,
                    "Change contains overwrite-style write behavior. Confirm target table, partition scope, rollback plan, and whether historical data may be replaced.",
                )
            if re.search(r"\b(delete|update)\b[\s\S]{0,200}\bfrom\b", lower) and " where " not in lower:
                add_finding(
                    findings,
                    "error",
                    "ask-user",
                    "write-safety",
                    changed.path,
                    "Change appears to modify data without a WHERE clause. Confirm this is intentional and scoped safely.",
                )
            if "to_pandas(" in lower or ".topandas(" in lower or ".collect(" in lower:
                add_finding(
                    findings,
                    "warning",
                    "ask-user",
                    "performance",
                    changed.path,
                    "Change collects distributed data to the driver. Confirm data volume is bounded and cluster memory risk is acceptable.",
                )
            if re.search(r"\bjoin\b", lower) and not re.search(r"\b(left|right|inner|full|cross|anti|semi)\s+join\b", lower):
                add_finding(
                    findings,
                    "info",
                    "no-op",
                    "join-review",
                    changed.path,
                    "Join logic changed or exists in this file. Review join type, key uniqueness, and row multiplication risk.",
                )
            if re.search(r"\b(date|timestamp|timezone|utc|current_date|current_timestamp)\b", lower):
                add_finding(
                    findings,
                    "info",
                    "no-op",
                    "time-semantics",
                    changed.path,
                    "Time-related logic is present. Review timezone, partition date, and late arriving data behavior.",
                )

        if changed.category in {"databricks-bundle", "job-workflow", "dlt", "config"}:
            add_finding(
                findings,
                "info",
                "no-op",
                "deployment",
                changed.path,
                "Databricks deployment or workflow configuration changed. Run bundle validation and confirm target environment behavior.",
            )

        if changed.category == "governance":
            add_finding(
                findings,
                "warning",
                "ask-user",
                "governance",
                changed.path,
                "Governance or Unity Catalog related file changed. Confirm permissions, PII exposure, and downstream access expectations.",
            )

    if not findings:
        add_finding(
            findings,
            "info",
            "no-op",
            "review",
            "-",
            "No static Databricks data engineering risk pattern was detected. This does not replace runtime validation.",
        )
    return findings


def has_any(cwd: Path, names: Iterable[str]) -> bool:
    return any((cwd / name).exists() for name in names)


def run_local_checks(cwd: Path) -> list[CheckResult]:
    checks: list[CheckResult] = []

    if (cwd / "databricks.yml").exists():
        if shutil.which("databricks"):
            result = run(["databricks", "bundle", "validate"], cwd)
            checks.append(
                CheckResult(
                    name="databricks-bundle-validate",
                    status="passed" if result.returncode == 0 else "failed",
                    command="databricks bundle validate",
                    detail=(result.stdout or result.stderr).strip()[-2000:],
                )
            )
        else:
            checks.append(
                CheckResult(
                    name="databricks-bundle-validate",
                    status="skipped",
                    command="databricks bundle validate",
                    detail="databricks CLI was not found on PATH.",
                )
            )

    if has_any(cwd, ["pytest.ini", "pyproject.toml", "setup.cfg"]) and shutil.which("pytest"):
        result = run(["pytest", "-q"], cwd)
        checks.append(
            CheckResult(
                name="pytest",
                status="passed" if result.returncode == 0 else "failed",
                command="pytest -q",
                detail=(result.stdout or result.stderr).strip()[-2000:],
            )
        )

    if not checks:
        checks.append(
            CheckResult(
                name="local-checks",
                status="skipped",
                command="-",
                detail="No supported local check was detected or --run-local-checks was not requested.",
            )
        )
    return checks


def markdown_report(intent: str, cwd: Path, base: str, files: list[ChangedFile], findings: list[Finding], checks: list[CheckResult]) -> str:
    branch = git_output(["branch", "--show-current"], cwd) or "detached HEAD"
    status = git_output(["status", "--short"], cwd)
    grouped: dict[str, int] = {}
    for item in files:
        grouped[item.category] = grouped.get(item.category, 0) + 1

    lines: list[str] = []
    lines.append("# genie-no-mistakes report")
    lines.append("")
    lines.append(f"Intent: {intent}")
    lines.append(f"Repository: {cwd}")
    lines.append(f"Branch: {branch}")
    lines.append(f"Base ref: {base}")
    lines.append(f"Working tree: {'clean' if not status else 'has uncommitted changes'}")
    lines.append("")
    lines.append("## Changed assets")
    if grouped:
        for category, count in sorted(grouped.items()):
            lines.append(f"- {category}: {count}")
    else:
        lines.append("- No changed files detected against the base ref.")
    lines.append("")
    lines.append("## Files")
    if files:
        for item in files:
            lines.append(f"- `{item.status}` `{item.path}` - {item.category}")
    else:
        lines.append("- None")
    lines.append("")
    lines.append("## Findings")
    for finding in findings:
        lines.append(f"- `{finding.severity}` `{finding.action}` `{finding.id}` `{finding.file}` - {finding.description}")
    lines.append("")
    lines.append("## Checks")
    for check in checks:
        lines.append(f"- `{check.status}` `{check.name}` - `{check.command}`")
        if check.detail:
            detail = check.detail.replace("\n", " ")
            lines.append(f"  {detail[:500]}")
    lines.append("")
    ask_user = [f for f in findings if f.action == "ask-user"]
    lines.append("## Human decisions needed")
    if ask_user:
        for finding in ask_user:
            lines.append(f"- `{finding.id}` `{finding.file}` - {finding.description}")
    else:
        lines.append("- None from static review.")
    lines.append("")
    lines.append("## Suggested next steps")
    lines.append("- Resolve or explicitly approve every `ask-user` finding.")
    lines.append("- Attach this report to the pull request.")
    lines.append("- Add Databricks runtime evidence when the change affects production tables, jobs, or metric definitions.")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate an MVP Databricks data engineering gate report from a Git diff.")
    parser.add_argument("--intent", required=True, help="Business and data purpose of the change.")
    parser.add_argument("--base", help="Base Git ref to diff against. Defaults to origin/main, origin/master, main, master, or HEAD~1.")
    parser.add_argument("--repo", default=".", help="Target Git repository. Defaults to the current directory.")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown", help="Output format.")
    parser.add_argument("--output", help="Write report to this path instead of stdout.")
    parser.add_argument("--run-local-checks", action="store_true", help="Run supported local checks such as databricks bundle validate or pytest.")
    args = parser.parse_args()

    cwd = Path(args.repo).resolve()
    if not (cwd / ".git").exists():
        inside = run(["git", "rev-parse", "--show-toplevel"], cwd)
        if inside.returncode != 0:
            raise SystemExit(f"{cwd} is not inside a Git repository.")
        cwd = Path(inside.stdout.strip())

    base = args.base or detect_base(cwd)
    files = changed_files(base, cwd)
    findings = review_files(files, cwd)
    checks = run_local_checks(cwd) if args.run_local_checks else [
        CheckResult(
            name="local-checks",
            status="skipped",
            command="-",
            detail="Run again with --run-local-checks to execute supported local validation commands.",
        )
    ]

    if args.format == "json":
        payload = {
            "intent": args.intent,
            "repo": str(cwd),
            "base": base,
            "changed_files": [asdict(item) for item in files],
            "findings": [asdict(item) for item in findings],
            "checks": [asdict(item) for item in checks],
        }
        output = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    else:
        output = markdown_report(args.intent, cwd, base, files, findings, checks)

    if args.output:
        Path(args.output).write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
