#!/usr/bin/env python3
"""Validate a cross-skill claim-readout handoff artifact."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "1.0.0"
ROOT_FIELDS = {
    "contract_version",
    "handoff_id",
    "skill_context",
    "claim_readout_map",
    "notes",
    "extensions",
}
ITEM_FIELDS = {
    "claim_id",
    "claim_text",
    "evidence_role",
    "readout_id",
    "readout_supports",
    "protocol_step_or_method",
    "parameter_authority",
    "qc_gate",
    "failure_mode",
    "manuscript_impact",
    "revision_action",
    "source_ids",
}
EXTENSION_NAMES = {"biological_protocol_reviewer", "rigorous_reviewer"}
EXTENSION_FIELDS = {"source_record_ids", "notes"}
ALLOWED_ROLES = {"decisive", "supporting", "contextual", "exploratory"}
ALLOWED_AUTHORITY = {
    "original",
    "local_validated",
    "external_benchmark",
    "vendor_manual",
    "institutional_sop",
    "recommended_unvalidated",
    "unresolved",
    "not_applicable",
}
ALLOWED_ACTIONS = {
    "add_control",
    "add_validation",
    "add_qc_gate",
    "narrow_claim",
    "mark_preliminary",
    "author_input_needed",
    "no_action_needed",
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def substantive(value: Any, min_len: int = 4) -> bool:
    return isinstance(value, str) and len(value.strip()) >= min_len


def reject_extra_fields(value: dict[str, Any], allowed: set[str], path: str) -> list[str]:
    extras = sorted(set(value) - allowed)
    return [f"{path} has unsupported fields: {extras}"] if extras else []


def validate_id_list(value: Any, path: str, *, required: bool) -> list[str]:
    errors: list[str] = []
    if not isinstance(value, list):
        return [f"{path} must be an array"]
    if required and not value:
        errors.append(f"{path} must be a non-empty array")
    for idx, source_id in enumerate(value):
        if not substantive(source_id, 2):
            errors.append(f"{path}[{idx}] must be a string with at least 2 characters")
        if source_id in value[:idx]:
            errors.append(f"{path} must contain unique values; duplicate at index {idx}")
    return errors


def validate_extensions(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, dict):
        return ["extensions must be an object"]

    errors = reject_extra_fields(value, EXTENSION_NAMES, "extensions")
    for namespace, extension in value.items():
        path = f"extensions.{namespace}"
        if not isinstance(extension, dict):
            errors.append(f"{path} must be an object")
            continue
        errors.extend(reject_extra_fields(extension, EXTENSION_FIELDS, path))
        if "source_record_ids" in extension:
            errors.extend(
                validate_id_list(
                    extension["source_record_ids"],
                    f"{path}.source_record_ids",
                    required=False,
                )
            )
        if "notes" in extension and not isinstance(extension["notes"], str):
            errors.append(f"{path}.notes must be a string")
    return errors


def validate(data: Any) -> list[str]:
    if not isinstance(data, dict):
        return ["handoff must be a JSON object"]
    errors: list[str] = []
    errors.extend(reject_extra_fields(data, ROOT_FIELDS, "handoff"))
    if data.get("contract_version") != CONTRACT_VERSION:
        errors.append(f"contract_version must equal {CONTRACT_VERSION}")
    if not substantive(data.get("handoff_id"), 3):
        errors.append("handoff_id must be a substantive string")
    if data.get("skill_context") not in {"rigorous-reviewer", "biological-protocol-reviewer", "cross-skill"}:
        errors.append("skill_context is invalid")
    if "notes" in data and not isinstance(data["notes"], str):
        errors.append("notes must be a string")
    errors.extend(validate_extensions(data.get("extensions")))
    items = data.get("claim_readout_map")
    if not isinstance(items, list) or not items:
        errors.append("claim_readout_map must be a non-empty array")
        return errors
    for idx, item in enumerate(items):
        path = f"claim_readout_map[{idx}]"
        if not isinstance(item, dict):
            errors.append(f"{path} must be an object")
            continue
        errors.extend(reject_extra_fields(item, ITEM_FIELDS, path))
        minimum_lengths = {
            "claim_id": 2,
            "claim_text": 8,
            "readout_id": 2,
            "readout_supports": 8,
            "protocol_step_or_method": 4,
            "qc_gate": 8,
            "failure_mode": 8,
            "manuscript_impact": 8,
        }
        for key, minimum_length in minimum_lengths.items():
            if not substantive(item.get(key), minimum_length):
                errors.append(f"{path}.{key} must be substantive")
        if item.get("evidence_role") not in ALLOWED_ROLES:
            errors.append(f"{path}.evidence_role is invalid")
        if item.get("parameter_authority") not in ALLOWED_AUTHORITY:
            errors.append(f"{path}.parameter_authority is invalid")
        if item.get("revision_action") not in ALLOWED_ACTIONS:
            errors.append(f"{path}.revision_action is invalid")
        errors.extend(validate_id_list(item.get("source_ids"), f"{path}.source_ids", required=True))
        if item.get("evidence_role") == "decisive":
            if item.get("parameter_authority") in {"recommended_unvalidated", "unresolved"}:
                if item.get("revision_action") not in {"add_validation", "add_qc_gate", "narrow_claim", "author_input_needed"}:
                    errors.append(f"{path}: decisive unresolved/unvalidated readout needs validation, QC, claim narrowing, or author input")
            if "control" not in str(item.get("qc_gate", "")).lower() and "对照" not in str(item.get("qc_gate", "")):
                errors.append(f"{path}: decisive readout qc_gate should name control logic")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("handoff", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        data = load_json(args.handoff)
    except Exception as exc:
        print(f"Invalid JSON input: {exc}", file=sys.stderr)
        return 2
    errors = validate(data)
    if args.json:
        print(json.dumps({"ok": not errors, "errors": errors}, indent=2, ensure_ascii=False))
    elif errors:
        print("Claim-readout handoff validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
    else:
        print("Claim-readout handoff validation passed.")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
