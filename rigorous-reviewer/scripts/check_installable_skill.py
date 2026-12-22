#!/usr/bin/env python3
"""Self-validate an installed rigorous-reviewer package folder.

This checker verifies that the installable skill directory is self-contained
enough for cross-agent installation. It intentionally does not read pyproject,
README, release metadata, or any other repository-level file, and it does not
call network services.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

REQUIRED_DIRS = ["references", "templates", "scripts", "schemas", "examples", "agents"]

REQUIRED_FILES = [
    "LICENSE",
    "SKILL.md",
    "references/rubric.json",
    "references/reviewer_rigor_contract.md",
    "references/runtime_profiles.md",
    "references/runtime_profiles.json",
    "references/trigger_keywords.md",
    "references/mcp_tool_use_policy.md",
    "templates/review_report_template.md",
    "templates/delta_review_trace_template.md",
    "templates/review_contract_template.json",
    "templates/comment_templates.json",
    "templates/search_hints.json",
    "templates/trigger_keywords.json",
    "scripts/validate_review_report.py",
    "scripts/lint_structured_review.py",
    "scripts/score_benchmark.py",
    "scripts/score_benchmark_semantic.py",
    "scripts/apply_trigger_keywords.py",
    "scripts/check_installable_skill.py",
    "scripts/check_version_consistency.py",
    "scripts/check_claim_readout_handoff.py",
    "scripts/check_review_contract.py",
    "scripts/run_regression_fixtures.py",
    "schemas/review_report.schema.json",
    "schemas/score.schema.json",
    "schemas/review_contract.schema.json",
    "schemas/issue.schema.json",
    "schemas/evidence_ledger.schema.json",
    "schemas/external_companion_evidence.schema.json",
    "schemas/trigger_keywords.schema.json",
    "schemas/claim_readout_handoff.schema.json",
    "examples/regression_fixtures/handoff_weak_protocol_claim.json",
    "examples/regression_fixtures/contract_valid_claim_dependency.json",
    "examples/regression_fixtures/review_strong_sop_overclaimed_manuscript.json",
    "agents/openai.yaml",
]

DESCRIPTION_TRIGGER_TERMS = ["review", "manuscript", "claim", "evidence", "novelty"]
CANONICAL_HANDOFF_SHA256 = "3bf5e477c9a9c745eb3e238adc235754710aa4bf1ac22800550f1bbc2002eeb0"
RUNTIME_PROFILES = {"claim_gate", "manuscript_full", "delta_review"}


def parse_frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        raise ValueError("SKILL.md must start with YAML frontmatter delimiter '---'")

    if text.startswith("---\n"):
        close_idx = text.find("\n---\n", 4)
        if close_idx == -1:
            raise ValueError("SKILL.md frontmatter must be closed by a second '---' delimiter")
        header = text[4:close_idx]
    else:
        h1_idx = text.find("# Rigorous Reviewer")
        header = text[:h1_idx] if h1_idx != -1 else text[:1000]

    data: dict[str, str] = {}
    for line in header.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if match:
            key, value = match.groups()
            data[key] = value.strip().strip('"\'')
    if data.get("description") in {"", ">", "|"}:
        desc_match = re.search(
            r"^description:\s*[>|]?\s*\n(?P<body>(?:^[ \t]+.*\n?)+)",
            header,
            flags=re.MULTILINE,
        )
        if desc_match:
            data["description"] = re.sub(r"\s+", " ", desc_match.group("body")).strip()
    if "name" not in data:
        inline = re.search(r"---\s*name:\s*([A-Za-z0-9_-]+)", header)
        if inline:
            data["name"] = inline.group(1)
    if "description" not in data:
        inline = re.search(r"description:\s*>?\s*(.+?)(?:\s+metadata:|\s+---|$)", header, re.DOTALL)
        if inline:
            data["description"] = re.sub(r"\s+", " ", inline.group(1)).strip()
    return data


def validate_package(skill_dir: Path) -> list[str]:
    errors: list[str] = []
    if not skill_dir.exists():
        return [f"Skill directory does not exist: {skill_dir}"]

    for dirname in REQUIRED_DIRS:
        if not (skill_dir / dirname).is_dir():
            errors.append(f"Missing required directory: {dirname}")

    for filename in REQUIRED_FILES:
        if not (skill_dir / filename).is_file():
            errors.append(f"Missing required file: {filename}")

    handoff_schema = skill_dir / "schemas" / "claim_readout_handoff.schema.json"
    if handoff_schema.is_file():
        actual_hash = hashlib.sha256(handoff_schema.read_bytes()).hexdigest()
        if actual_hash != CANONICAL_HANDOFF_SHA256:
            errors.append(
                "schemas/claim_readout_handoff.schema.json does not match canonical "
                f"SHA-256 {CANONICAL_HANDOFF_SHA256} (found {actual_hash})"
            )

    profile_contract = skill_dir / "references" / "runtime_profiles.json"
    if profile_contract.is_file():
        try:
            profile_data = json.loads(profile_contract.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"references/runtime_profiles.json is invalid JSON: {exc}")
        else:
            profiles = profile_data.get("profiles")
            if not isinstance(profiles, dict) or set(profiles) != RUNTIME_PROFILES:
                errors.append(
                    "references/runtime_profiles.json must define exactly "
                    f"{sorted(RUNTIME_PROFILES)}"
                )
            else:
                for profile_name, profile in profiles.items():
                    path = f"references/runtime_profiles.json profiles.{profile_name}"
                    if not isinstance(profile, dict):
                        errors.append(f"{path} must be an object")
                        continue
                    resources = profile.get("required_resources")
                    optional_resources = profile.get("optional_resources")
                    max_resources = profile.get("max_required_resources")
                    max_optional = profile.get("max_optional_resources")
                    max_characters = profile.get("max_loaded_characters")
                    if not isinstance(resources, list) or not resources or not all(
                        isinstance(item, str) and item for item in resources
                    ):
                        errors.append(f"{path}.required_resources must be a non-empty string array")
                        continue
                    if len(resources) != len(set(resources)):
                        errors.append(f"{path}.required_resources contains duplicates")
                    if not isinstance(optional_resources, list) or not all(
                        isinstance(item, str) and item for item in optional_resources
                    ):
                        errors.append(f"{path}.optional_resources must be a string array")
                        optional_resources = []
                    if len(optional_resources) != len(set(optional_resources)):
                        errors.append(f"{path}.optional_resources contains duplicates")
                    overlap = sorted(set(resources) & set(optional_resources))
                    if overlap:
                        errors.append(f"{path} repeats resources as required and optional: {overlap}")
                    if not isinstance(max_resources, int) or max_resources != len(resources):
                        errors.append(
                            f"{path}.max_required_resources must equal the routed resource count "
                            f"{len(resources)}"
                        )
                    valid_max_optional = (
                        isinstance(max_optional, int)
                        and 0 <= max_optional <= len(optional_resources)
                    )
                    if not valid_max_optional:
                        errors.append(
                            f"{path}.max_optional_resources must be between 0 and "
                            f"{len(optional_resources)}"
                        )
                    if not isinstance(max_characters, int) or max_characters <= 0:
                        errors.append(f"{path}.max_loaded_characters must be a positive integer")
                        continue
                    loaded_characters = 0
                    for resource in resources:
                        resource_path = skill_dir / resource
                        if not resource_path.is_file():
                            errors.append(f"{path} routes missing resource: {resource}")
                            continue
                        loaded_characters += len(resource_path.read_text(encoding="utf-8"))
                    optional_character_sizes: list[tuple[int, str]] = []
                    for resource in optional_resources:
                        resource_path = skill_dir / resource
                        if not resource_path.is_file():
                            errors.append(f"{path} allows missing optional resource: {resource}")
                            continue
                        optional_character_sizes.append(
                            (len(resource_path.read_text(encoding="utf-8")), resource)
                        )
                    optional_character_sizes.sort(reverse=True)
                    optional_worst_case = sum(
                        size
                        for size, _ in optional_character_sizes[
                            : max_optional if valid_max_optional else 0
                        ]
                    )
                    worst_case_characters = loaded_characters + optional_worst_case
                    if worst_case_characters > max_characters:
                        errors.append(
                            f"{path} worst-case route loads {worst_case_characters} characters "
                            f"({loaded_characters} required + {optional_worst_case} optional), "
                            f"exceeding max_loaded_characters={max_characters}"
                        )

    skill_md = skill_dir / "SKILL.md"
    if skill_md.exists():
        text = skill_md.read_text(encoding="utf-8")
        try:
            meta = parse_frontmatter(text)
        except ValueError as exc:
            errors.append(str(exc))
        else:
            if meta.get("name") != "rigorous-reviewer":
                errors.append("SKILL.md frontmatter name must be 'rigorous-reviewer'")
            description = meta.get("description", "")
            if len(description) < 80:
                errors.append("SKILL.md description is too short for reliable trigger routing")
            missing_terms = [term for term in DESCRIPTION_TRIGGER_TERMS if term not in description.lower()]
            if missing_terms:
                errors.append(f"SKILL.md description lacks trigger terms: {missing_terms}")

        trigger_required = [
            "Trigger Keywords and Routing",
            "decisive evidence",
            "alternative explanation",
            "templates/trigger_keywords.json",
            "references/trigger_keywords.md",
        ]
        missing_trigger_terms = [term for term in trigger_required if term.lower() not in text.lower()]
        if missing_trigger_terms:
            errors.append(
                "SKILL.md is missing trigger keyword routing section. "
                "Run: python rigorous-reviewer/scripts/apply_trigger_keywords.py --skill-md rigorous-reviewer/SKILL.md. "
                f"Missing: {missing_trigger_terms}"
            )

    version_check = skill_dir / "scripts" / "check_version_consistency.py"
    if version_check.exists():
        result = subprocess.run(
            [sys.executable, str(version_check.resolve())],
            cwd=skill_dir,
            text=True,
            capture_output=True,
        )
        if result.returncode:
            detail = (result.stderr or result.stdout).strip()
            errors.append(f"scripts/check_version_consistency.py failed: {detail}")

    handoff_check = skill_dir / "scripts" / "check_claim_readout_handoff.py"
    handoff_fixture = skill_dir / "examples" / "regression_fixtures" / "handoff_weak_protocol_claim.json"
    if handoff_check.exists() and handoff_fixture.exists():
        result = subprocess.run(
            [sys.executable, str(handoff_check.resolve()), str(handoff_fixture.resolve())],
            cwd=skill_dir,
            text=True,
            capture_output=True,
        )
        if result.returncode:
            detail = (result.stderr or result.stdout).strip()
            errors.append(f"scripts/check_claim_readout_handoff.py failed: {detail}")

    regression_check = skill_dir / "scripts" / "run_regression_fixtures.py"
    if regression_check.exists():
        result = subprocess.run(
            [sys.executable, str(regression_check.resolve())],
            cwd=skill_dir,
            text=True,
            capture_output=True,
        )
        if result.returncode:
            detail = (result.stderr or result.stdout).strip()
            errors.append(f"scripts/run_regression_fixtures.py failed: {detail}")

    return errors


def validate_skill(skill_dir: Path) -> list[str]:
    """Backward-compatible API alias for package validation."""
    return validate_package(skill_dir)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skill-dir",
        "--package-dir",
        dest="skill_dir",
        type=Path,
        default=Path("rigorous-reviewer"),
        help="Installed package directory; does not require a repository checkout",
    )
    args = parser.parse_args()

    errors = validate_package(args.skill_dir)
    if errors:
        for error in errors:
            print(f"[ERROR] {error}", file=sys.stderr)
        return 1

    print(f"Installed package validation passed: {args.skill_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
