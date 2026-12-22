#!/usr/bin/env python3
"""Check repository release metadata consistency for rigorous-reviewer.

This script validates repository metadata that has drifted in previous releases:
README badges and install URLs, pyproject version/license, changelog top entry,
benchmark latest version, documentation references, validation report, agent
metadata, and synthetic fixture version/identifier hygiene. This is intentionally
repository-only; installed packages self-validate with check_installable_skill.py.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from check_installable_skill import CANONICAL_HANDOFF_SHA256

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO_ROOT / "rigorous-reviewer"
VERSIONED_TEXT_FILES = [
    "README.md",
    "README.zh-CN.md",
    "docs/compatibility/agent_matrix.md",
    "docs/routing/trigger_keyword_support.md",
    "docs/release_notes/v2.4.0.md",
    "VALIDATION_REPORT.md",
]
FORBIDDEN_RELEASE_MARKERS = [
    "License-MIT-",
    "License: MIT]",
    "License-MPL--2.0",
    "License: MPL-2.0",
    "tree/v2.1.3/rigorous-reviewer",
]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def skill_version() -> str:
    text = read(SKILL_DIR / "SKILL.md")
    match = re.search(r'^  version:\s*"([^"]+)"', text, flags=re.MULTILINE)
    if not match:
        raise RuntimeError("metadata.version not found in SKILL.md")
    return match.group(1)


def require_contains(errors: list[str], rel: str, text: str, markers: list[str]) -> None:
    for marker in markers:
        if marker not in text:
            errors.append(f"{rel} missing {marker!r}")


def reject_contains(errors: list[str], rel: str, text: str, markers: list[str]) -> None:
    for marker in markers:
        if marker in text:
            errors.append(f"{rel} contains stale marker {marker!r}")


def main() -> int:
    errors: list[str] = []
    if not (REPO_ROOT / "pyproject.toml").is_file():
        print(
            "[ERROR] release metadata validation requires a repository checkout; "
            "run scripts/check_installable_skill.py --package-dir <installed-package> "
            "for an installed artifact",
            file=sys.stderr,
        )
        return 2
    version = skill_version()
    tag = f"v{version}"

    skill_text = read(SKILL_DIR / "SKILL.md")
    if "license: LicenseRef-MITNC-1.0" not in skill_text.splitlines():
        errors.append("SKILL.md license must be LicenseRef-MITNC-1.0")

    handoff_schema = SKILL_DIR / "schemas" / "claim_readout_handoff.schema.json"
    actual_handoff_hash = hashlib.sha256(handoff_schema.read_bytes()).hexdigest()
    if actual_handoff_hash != CANONICAL_HANDOFF_SHA256:
        errors.append(
            "claim_readout_handoff.schema.json canonical SHA-256 mismatch: "
            f"expected {CANONICAL_HANDOFF_SHA256}, found {actual_handoff_hash}"
        )

    license_text = read(REPO_ROOT / "LICENSE")
    if not license_text.startswith(
        "MIT + NO CLAUDE License (MITNC-1.0)\nSPDX-License-Identifier: LicenseRef-MITNC-1.0\n"
    ) or "2. NO CLAUDE EXCLUSION AND RESERVATION OF RIGHTS." not in license_text:
        errors.append("Root LICENSE must contain MITNC-1.0 text")
    if read(SKILL_DIR / "LICENSE") != license_text:
        errors.append("Installable skill LICENSE must match the root LICENSE")

    for rel in ["README.md", "README.zh-CN.md"]:
        text = read(REPO_ROOT / rel)
        require_contains(
            errors,
            rel,
            text,
            ["License-MITNC--1.0", "License: MITNC-1.0", f"Version-{tag}", f"tree/{tag}/rigorous-reviewer"],
        )
        reject_contains(errors, rel, text, FORBIDDEN_RELEASE_MARKERS)

    for rel in VERSIONED_TEXT_FILES:
        text = read(REPO_ROOT / rel)
        if tag not in text:
            errors.append(f"{rel} must mention current tag {tag}")

    agent = read(SKILL_DIR / "agents" / "openai.yaml")
    for required in [
        "Rigorous Reviewer",
        tag,
        "pre-review contract",
        "claim maturity gate",
        "evidence ledger",
    ]:
        if required not in agent:
            errors.append(f"agents/openai.yaml missing expected metadata phrase {required!r}")

    pyproject = read(REPO_ROOT / "pyproject.toml")
    if f'version = "{version}"' not in pyproject:
        errors.append("pyproject.toml version does not match SKILL.md")
    require_contains(
        errors,
        "pyproject.toml",
        pyproject,
        ['license = "LicenseRef-MITNC-1.0"', 'license-files = ["LICENSE"]'],
    )
    if "License :: OSI Approved" in pyproject:
        errors.append("pyproject.toml still contains an OSI Approved classifier")

    changelog = read(REPO_ROOT / "CHANGELOG.md")
    if not re.search(rf"^##\s+{re.escape(tag)}\s*$", changelog, flags=re.MULTILINE):
        errors.append(f"CHANGELOG.md missing top-level entry for {tag}")

    benchmark = json.loads(read(REPO_ROOT / "benchmarks" / "benchmark_results.json"))
    if benchmark.get("latest_evaluated_version") != tag:
        errors.append("benchmarks/benchmark_results.json latest_evaluated_version does not match SKILL.md")
    if not any(item.get("version") == tag for item in benchmark.get("results", [])):
        errors.append(f"benchmarks/benchmark_results.json missing result row for {tag}")
    current_results = [item for item in benchmark.get("results", []) if item.get("version") == tag]
    for item in current_results:
        if item.get("model_outputs_scored") is not False:
            errors.append(f"{tag} must keep model_outputs_scored=false until real outputs are scored")
        if any(key in item for key in ["accuracy", "mean_score", "pass_rate"]):
            errors.append(f"{tag} must not claim accuracy/mean_score/pass_rate without model outputs")

    leaderboard = read(REPO_ROOT / "benchmarks" / "leaderboard.md")
    if f"| {tag} |" not in leaderboard:
        errors.append(f"benchmarks/leaderboard.md missing row for {tag}")

    expected = f"rigorous-reviewer {tag}"
    for rel in [
        "templates/review_contract_template.json",
        "examples/regression_fixtures/review_strong_sop_overclaimed_manuscript.json",
        "examples/regression_fixtures/contract_valid_claim_dependency.json",
    ]:
        text = read(SKILL_DIR / rel)
        if expected not in text:
            errors.append(f"{rel} does not contain {expected!r}")

    claim_fixture = json.loads(read(REPO_ROOT / "benchmarks" / "fixtures" / "claim_strength_fixture.json"))
    if claim_fixture.get("skill_version") != expected:
        errors.append("benchmarks/fixtures/claim_strength_fixture.json skill_version does not match SKILL.md")
    if "DOI:10.0000" in json.dumps(claim_fixture):
        errors.append("claim_strength_fixture.json still contains a fake DOI handle")

    if errors:
        for error in errors:
            print(f"[ERROR] {error}", file=sys.stderr)
        return 1
    print(f"Release metadata consistency passed: rigorous-reviewer {tag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
