#!/usr/bin/env python3
"""Validate a structured JSON Rigorous Reviewer report against the local schema.

The linter intentionally implements the small JSON Schema subset used by this
repository, so CI can run with only the Python standard library.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"
DEFAULT_SCHEMA = SCHEMA_DIR / "review_report.schema.json"
SUPPORT_RE = re.compile(r"\b(support|supports|supporting|strengthen|strengthens|consistent with)\b|支持", re.I)
WEAKEN_RE = re.compile(r"\b(narrow|narrows|narrowing|weaken|weakens|refut|force narrowing)\b|削弱|反驳", re.I)
SOURCE_RE = re.compile(
    r"(doi|pmid|pmcid|arxiv|https?://|clinicaltrials|geo|sra|arrayexpress|"
    r"guideline|standard|benchmark|fixture:|synthetic:|dataset|accession|rrid|search target|manual|"
    r"chembl|bindingdb|chebi|cbioportal|civic|cellxgene|biostudies|alphafold|"
    r"pdb|uniprot|github|commit|zenodo|figshare|dryad|osf)",
    re.I,
)
COMPANION_IDENTIFIER_RE = re.compile(
    r"(doi:|pmid:|pmcid:|arxiv:|https?://|clinicaltrials|geo:|sra:|arrayexpress|"
    r"guideline|standard|benchmark:|fixture:|synthetic:|dataset|accession|rrid|manual|chembl|"
    r"bindingdb|chebi|cbioportal|civic|cellxgene|biostudies|alphafold|pdb|"
    r"uniprot|github|commit|zenodo|figshare|dryad|osf)",
    re.I,
)
VAGUE_IDENTIFIER_RE = re.compile(r"^(n/?a|none|unknown|not available|not found|unresolved|tbd|to be determined)$", re.I)
TRACEABILITY_FIELDS = {
    "artifact_ids",
    "manuscript_artifact_ids",
    "figure_id",
    "table_id",
    "method_id",
    "proof_step",
    "dataset_id",
    "code_artifact_id",
    "manuscript_location",
}
FULL_PROFILE_REQUIRED_FIELDS = {
    "category_scores",
    "field_evidence_map",
    "calibration",
    "reviewer_panel_synthesis",
    "revision_actions",
}
RECOMMENDATION_ALIASES = {
    "Accept": {"Accept", "接受", "接收"},
    "Minor Revision": {"Minor Revision", "小修"},
    "Major Revision": {"Major Revision", "大修"},
    "Reject": {"Reject", "拒稿", "拒绝"},
    "Insufficient Information": {"Insufficient Information", "信息不足"},
}
NON_MEANINGFUL_MATERIAL = {
    "n/a",
    "na",
    "none",
    "unknown",
    "unresolved",
    "tbd",
    "to be determined",
    "无",
    "未知",
    "待定",
}
STABLE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_ref(ref: str) -> dict[str, Any]:
    if "/" in ref or ref.startswith("#"):
        raise ValueError(f"unsupported schema reference: {ref}")
    return load_json(SCHEMA_DIR / ref)


def resolve_local_ref(root_schema: dict[str, Any], ref: str) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise ValueError(f"unsupported local schema reference: {ref}")
    current: Any = root_schema
    for raw_part in ref[2:].split("/"):
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if not isinstance(current, dict) or part not in current:
            raise ValueError(f"unresolvable local schema reference: {ref}")
        current = current[part]
    if not isinstance(current, dict):
        raise ValueError(f"local schema reference is not an object: {ref}")
    return current


def type_matches(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    return True


def validate_schema(
    value: Any,
    schema: dict[str, Any],
    path: str = "$",
    root_schema: dict[str, Any] | None = None,
) -> list[str]:
    errors: list[str] = []
    if root_schema is None:
        root_schema = schema

    if "$ref" in schema:
        ref = schema["$ref"]
        if ref.startswith("#/"):
            schema = resolve_local_ref(root_schema, ref)
        else:
            schema = resolve_ref(ref)
            root_schema = schema

    for idx, child_schema in enumerate(schema.get("allOf", [])):
        errors.extend(validate_schema(value, child_schema, f"{path}.allOf[{idx}]", root_schema))

    if_schema = schema.get("if")
    if isinstance(if_schema, dict):
        condition_matches = not validate_schema(value, if_schema, path, root_schema)
        branch = schema.get("then") if condition_matches else schema.get("else")
        if isinstance(branch, dict):
            errors.extend(validate_schema(value, branch, path, root_schema))

    not_schema = schema.get("not")
    if isinstance(not_schema, dict) and not validate_schema(value, not_schema, path, root_schema):
        errors.append(f"{path}: value matches a prohibited schema")

    expected_type = schema.get("type")
    if expected_type and not type_matches(value, expected_type):
        return [f"{path}: expected {expected_type}"]

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value must be one of {schema['enum']}")
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: value must equal {schema['const']!r}")

    if isinstance(value, str) and "minLength" in schema and len(value.strip()) < schema["minLength"]:
        errors.append(f"{path}: string shorter than minLength {schema['minLength']}")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: value below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: value above maximum {schema['maximum']}")

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required field `{key}`")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            unexpected = sorted(set(value) - set(properties))
            if unexpected:
                errors.append(f"{path}: unexpected fields not allowed: {unexpected}")
        for key, child_schema in properties.items():
            if key in value:
                errors.extend(
                    validate_schema(
                        value[key],
                        child_schema,
                        f"{path}.{key}",
                        root_schema,
                    )
                )

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: fewer than minItems {schema['minItems']}")
        item_schema = schema.get("items")
        if item_schema:
            for idx, item in enumerate(value):
                errors.extend(
                    validate_schema(item, item_schema, f"{path}[{idx}]", root_schema)
                )
        if schema.get("uniqueItems"):
            for idx, item in enumerate(value):
                if item in value[:idx]:
                    errors.append(f"{path}: duplicate item at index {idx}")

    return errors


def non_empty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def non_empty_string_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(non_empty_string(item) for item in value)


def string_set(value: Any) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {item.strip() for item in value if non_empty_string(item)}


def canonical_recommendation(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip().casefold()
    for canonical, aliases in RECOMMENDATION_ALIASES.items():
        if any(normalized == alias.casefold() for alias in aliases):
            return canonical
    return None


def meaningful_missing_material(value: Any) -> bool:
    if not non_empty_string(value):
        return False
    stripped = value.strip()
    normalized = stripped.rstrip(".;；，。").casefold()
    return (
        len(stripped) >= 4
        and normalized not in {item.casefold() for item in NON_MEANINGFUL_MATERIAL}
        and not (stripped.startswith("<") and stripped.endswith(">"))
    )


def meaningful_identifier(value: Any) -> bool:
    return (
        non_empty_string(value)
        and value.strip().casefold() not in {item.casefold() for item in NON_MEANINGFUL_MATERIAL}
        and bool(STABLE_ID_RE.fullmatch(value.strip()))
    )


def meaningful_delta_text(value: Any) -> bool:
    if not non_empty_string(value):
        return False
    stripped = value.strip()
    return (
        len(stripped) >= 8
        and stripped.rstrip(".;；，。").casefold()
        not in {item.casefold() for item in NON_MEANINGFUL_MATERIAL}
        and not (stripped.startswith("<") and stripped.endswith(">"))
    )


def issue_has_traceable_artifact(issue: dict[str, Any]) -> bool:
    for field in TRACEABILITY_FIELDS:
        value = issue.get(field)
        if non_empty_string(value) or non_empty_string_list(value):
            return True
    return False


def validate_strict_review(report: Any, schema: dict[str, Any]) -> list[str]:
    """Add review-specific checks beyond the portable schema subset."""
    if not isinstance(report, dict):
        return []

    errors: list[str] = []
    allowed_top_level = set(schema.get("properties", {}))
    unexpected = sorted(set(report) - allowed_top_level)
    if unexpected:
        errors.append(f"$: unexpected top-level fields in strict mode: {unexpected}")

    runtime_profile = report.get("runtime_profile")
    if runtime_profile == "manuscript_full":
        missing_full_fields = sorted(FULL_PROFILE_REQUIRED_FIELDS - set(report))
        if missing_full_fields:
            errors.append(
                "$: manuscript_full requires full-report fields: "
                f"{missing_full_fields}"
            )

    delta_trace: dict[str, Any] = {}
    if runtime_profile == "delta_review":
        raw_delta_trace = report.get("delta_review_trace")
        if isinstance(raw_delta_trace, dict):
            delta_trace = raw_delta_trace
            if raw_delta_trace.get("prior_contract_status") not in {"locked", "amended"}:
                errors.append("$.delta_review_trace: prior_contract_status must be locked or amended")
            prior_open = string_set(raw_delta_trace.get("prior_open_finding_ids"))
            resolved = string_set(raw_delta_trace.get("resolved_finding_ids"))
            unchanged = string_set(raw_delta_trace.get("unchanged_open_finding_ids"))
            stale = string_set(raw_delta_trace.get("stale_finding_ids"))
            new = string_set(raw_delta_trace.get("new_finding_ids"))
            for field in [
                "changed_artifact_ids",
                "affected_claim_ids",
                "prior_open_finding_ids",
                "resolved_finding_ids",
                "unchanged_open_finding_ids",
                "new_finding_ids",
                "stale_finding_ids",
            ]:
                raw_ids = raw_delta_trace.get(field)
                if isinstance(raw_ids, list):
                    invalid_ids = [item for item in raw_ids if not meaningful_identifier(item)]
                    if invalid_ids:
                        errors.append(
                            f"$.delta_review_trace.{field} contains invalid stable IDs: "
                            f"{invalid_ids}"
                        )
            if not string_set(raw_delta_trace.get("changed_artifact_ids")):
                errors.append("$.delta_review_trace.changed_artifact_ids cannot be empty")
            if not string_set(raw_delta_trace.get("affected_claim_ids")):
                errors.append("$.delta_review_trace.affected_claim_ids cannot be empty")
            if not meaningful_delta_text(raw_delta_trace.get("evidence_delta")):
                errors.append("$.delta_review_trace.evidence_delta must be substantive")
            outcome_sets = {
                "resolved_finding_ids": resolved,
                "unchanged_open_finding_ids": unchanged,
                "new_finding_ids": new,
                "stale_finding_ids": stale,
            }
            names = list(outcome_sets)
            for index, left_name in enumerate(names):
                for right_name in names[index + 1 :]:
                    overlap = sorted(outcome_sets[left_name] & outcome_sets[right_name])
                    if overlap:
                        errors.append(
                            "$.delta_review_trace: finding IDs cannot appear in both "
                            f"{left_name} and {right_name}: {overlap}"
                        )
            accounted = resolved | unchanged | stale
            if prior_open != accounted:
                missing = sorted(prior_open - accounted)
                unexpected = sorted(accounted - prior_open)
                errors.append(
                    "$.delta_review_trace: every prior open finding must be accounted for "
                    f"exactly once (missing={missing}, unexpected={unexpected})"
                )
            reused_as_new = sorted(prior_open & new)
            if reused_as_new:
                errors.append(
                    "$.delta_review_trace: new_finding_ids reuse prior finding IDs: "
                    f"{reused_as_new}"
                )

    evidence_ledger = report.get("evidence_ledger", [])
    evidence_ids = {
        item.get("source_id")
        for item in evidence_ledger
        if isinstance(item, dict) and isinstance(item.get("source_id"), str)
    }

    claim_maturity_gate = report.get("claim_maturity_gate", [])
    claim_ids = {
        item.get("claim_id")
        for item in claim_maturity_gate
        if isinstance(item, dict) and isinstance(item.get("claim_id"), str)
    }

    pre_review_contract = report.get("pre_review_contract", {})
    if not isinstance(pre_review_contract, dict):
        pre_review_contract = {}
    contract_claims = pre_review_contract.get("central_claim_dependency_map", [])
    contract_claim_ids = {
        item.get("claim_id")
        for item in contract_claims
        if isinstance(item, dict) and isinstance(item.get("claim_id"), str)
    }
    if claim_ids and contract_claim_ids:
        missing_from_contract = sorted(claim_ids - contract_claim_ids)
        if missing_from_contract:
            errors.append(f"$.claim_maturity_gate: claim_ids not present in pre_review_contract: {missing_from_contract}")
    if runtime_profile == "delta_review" and delta_trace:
        affected_claim_ids = string_set(delta_trace.get("affected_claim_ids"))
        unknown_affected_claims = sorted(affected_claim_ids - claim_ids)
        if unknown_affected_claims:
            errors.append(
                "$.delta_review_trace.affected_claim_ids not present in claim_maturity_gate: "
                f"{unknown_affected_claims}"
            )

    issues = report.get("issues", [])
    critical_present = False
    major_present = False
    if isinstance(issues, list):
        delta_issue_ids: set[str] = set()
        seen_issue_ids: set[str] = set()
        for idx, issue in enumerate(issues):
            if not isinstance(issue, dict):
                continue
            path = f"$.issues[{idx}]"
            severity = issue.get("severity")
            if severity == "Critical":
                critical_present = True
            if severity == "Major":
                major_present = True

            finding_id = issue.get("finding_id")
            if finding_id is not None:
                if not meaningful_identifier(finding_id):
                    errors.append(f"{path}: finding_id must be a stable identifier")
                elif finding_id.strip() in seen_issue_ids:
                    errors.append(f"{path}: duplicate finding_id {finding_id.strip()!r}")
                else:
                    seen_issue_ids.add(finding_id.strip())
            if runtime_profile == "delta_review":
                if not meaningful_identifier(finding_id):
                    errors.append(f"{path}: delta_review issues require finding_id")
                else:
                    delta_issue_ids.add(finding_id.strip())

            source_ids = issue.get("source_ids")
            if not isinstance(source_ids, list) or not source_ids:
                errors.append(f"{path}: strict mode requires non-empty source_ids")
            elif evidence_ids:
                missing = [sid for sid in source_ids if sid not in evidence_ids]
                if missing:
                    errors.append(f"{path}: source_ids not present in evidence_ledger: {missing}")

            external_standard = str(issue.get("external_standard", ""))
            if not SOURCE_RE.search(external_standard):
                errors.append(f"{path}: external_standard needs an identifier, guideline, benchmark, or search target")

            decisive_readout = str(issue.get("decisive_readout", ""))
            if not SUPPORT_RE.search(decisive_readout):
                errors.append(f"{path}: decisive_readout lacks a support condition")
            if not WEAKEN_RE.search(decisive_readout):
                errors.append(f"{path}: decisive_readout lacks a weakening/refuting/narrowing condition")

            if severity in {"Critical", "Major"}:
                linked_claims = issue.get("linked_claims")
                if not non_empty_string_list(linked_claims):
                    errors.append(f"{path}: Critical/Major issues require non-empty linked_claims")
                elif claim_ids:
                    missing_claims = [claim for claim in linked_claims if claim not in claim_ids]
                    if missing_claims:
                        errors.append(f"{path}: linked_claims not present in claim_maturity_gate: {missing_claims}")
                if not issue_has_traceable_artifact(issue):
                    errors.append(
                        f"{path}: Critical/Major issues require a manuscript artifact trace "
                        "(manuscript_artifact_ids, figure_id, table_id, method_id, proof_step, "
                        "dataset_id, code_artifact_id, or manuscript_location)"
                    )

        if runtime_profile == "delta_review" and delta_trace:
            new_finding_ids = string_set(delta_trace.get("new_finding_ids"))
            unchanged_ids = string_set(delta_trace.get("unchanged_open_finding_ids"))
            missing_new_blocks = sorted(new_finding_ids - delta_issue_ids)
            if missing_new_blocks:
                errors.append(
                    "$.delta_review_trace.new_finding_ids missing issue blocks: "
                    f"{missing_new_blocks}"
                )
            untracked_issue_ids = sorted(delta_issue_ids - new_finding_ids - unchanged_ids)
            if untracked_issue_ids:
                errors.append(
                    "$.issues: delta_review issue finding_ids are not new or unchanged open IDs: "
                    f"{untracked_issue_ids}"
                )

    companion_evidence = report.get("external_companion_evidence")
    if companion_evidence is not None:
        if not isinstance(companion_evidence, list):
            errors.append("$.external_companion_evidence: strict mode requires an array")
        else:
            for idx, item in enumerate(companion_evidence):
                path = f"$.external_companion_evidence[{idx}]"
                if not isinstance(item, dict):
                    errors.append(f"{path}: strict mode requires an object")
                    continue
                returned_identifier = str(item.get("returned_identifier", "")).strip()
                if VAGUE_IDENTIFIER_RE.match(returned_identifier):
                    errors.append(f"{path}: returned_identifier must not be vague or unresolved")
                elif not COMPANION_IDENTIFIER_RE.search(returned_identifier):
                    errors.append(
                        f"{path}: returned_identifier needs a concrete source, accession, DOI, URL, "
                        "repository, standard, benchmark, fixture, or database handle"
                    )

    recommendation = canonical_recommendation(report.get("overall_recommendation"))
    contract_status = pre_review_contract.get("contract_status")
    material_basis = pre_review_contract.get("material_basis", {})
    if not isinstance(material_basis, dict):
        material_basis = {}
    missing_decisive = material_basis.get("missing_decisive_material", [])
    invalid_missing_material: list[int] = []
    if isinstance(missing_decisive, list):
        invalid_missing_material = [
            idx
            for idx, item in enumerate(missing_decisive)
            if not meaningful_missing_material(item)
        ]
        for idx in invalid_missing_material:
            errors.append(
                "$.pre_review_contract.material_basis.missing_decisive_material"
                f"[{idx}] must name a concrete missing artifact"
            )
    named_missing_decisive = (
        bool(missing_decisive)
        and isinstance(missing_decisive, list)
        and not invalid_missing_material
    )
    if contract_status == "draft":
        errors.append("$: a draft pre-review contract is not eligible for a final recommendation")
    if contract_status == "partial_material_contract" and not named_missing_decisive:
        errors.append("$: partial_material_contract requires named missing_decisive_material")
    if named_missing_decisive and contract_status != "partial_material_contract":
        errors.append("$: missing_decisive_material requires contract_status partial_material_contract")
    if (
        contract_status == "partial_material_contract" or named_missing_decisive
    ) and recommendation != "Insufficient Information":
        errors.append(
            "$: missing decisive material requires overall_recommendation "
            "`Insufficient Information`"
        )
    if (critical_present or major_present) and recommendation in {"Accept", "Minor Revision"}:
        errors.append(
            "$: strict mode forbids Accept/Minor Revision when unresolved "
            "Critical/Major issues remain"
        )
    delta_decision_basis = (
        string_set(delta_trace.get("new_finding_ids"))
        | string_set(delta_trace.get("unchanged_open_finding_ids"))
    )
    if not issues and not delta_decision_basis and recommendation in {"Major Revision", "Reject"}:
        errors.append("$: Major Revision/Reject requires at least one traceable issue")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_report", type=Path)
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--strict",
        action="store_true",
        help="Compatibility flag; review-specific checks are enabled by default",
    )
    mode.add_argument(
        "--lenient",
        action="store_true",
        help="Disable review-specific evidence and recommendation checks for legacy drafts",
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable diagnostics")
    args = parser.parse_args()

    try:
        report = load_json(args.json_report)
        schema = load_json(args.schema)
    except Exception as exc:
        print(f"Invalid JSON input: {exc}", file=sys.stderr)
        return 2

    errors = validate_schema(report, schema)
    if not args.lenient:
        errors.extend(validate_strict_review(report, schema))
    warnings: list[str] = []
    if args.lenient:
        warnings.append(
            "lenient validation disables review-specific decision gates; decision_eligible=false"
        )
    decision_eligible = not args.lenient and not errors
    if args.json:
        print(
            json.dumps(
                {
                    "ok": not errors,
                    "decision_eligible": decision_eligible,
                    "errors": errors,
                    "warnings": warnings,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 1 if errors else 0
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    if errors:
        print("Structured review validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    suffix = " decision_eligible=false" if args.lenient else ""
    print(f"Structured review validation passed.{suffix}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
