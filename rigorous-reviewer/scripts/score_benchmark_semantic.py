#!/usr/bin/env python3
"""Alias-aware semantic-lite scorer for Rigorous Reviewer benchmark outputs.

This scorer is deterministic and local-first. It does not call external embedding APIs.
It links expected concepts to explicit finding blocks, then checks severity, decisive
readout logic, evidence support, and the final recommendation. The resulting
precision and unsupported-finding values are conservative proxies, not expert truth.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

VALID_SEVERITIES = {"Critical": 3, "Major": 2, "Minor": 1}
RECOMMENDATION_ALIASES = {
    "Accept": ("Accept", "接受", "接收"),
    "Minor Revision": ("Minor Revision", "小修"),
    "Major Revision": ("Major Revision", "大修"),
    "Reject": ("Reject", "拒稿", "拒绝"),
    "Insufficient Information": ("Insufficient Information", "信息不足"),
}
VALID_RECOMMENDATIONS = set(RECOMMENDATION_ALIASES)
ISSUE_RE = re.compile(
    r"^\s*(?:[-*]\s*)?\[(Critical|Major|Minor|关键|严重|次要)\]\s+(.+)$",
    re.MULTILINE | re.IGNORECASE,
)
HEADING_RE = re.compile(r"^#{1,6}\s+", re.MULTILINE)
SEVERITY_ALIASES = {
    "critical": "Critical",
    "关键": "Critical",
    "major": "Major",
    "严重": "Major",
    "minor": "Minor",
    "次要": "Minor",
}
SUPPORT_TERMS = ["support", "supports", "supporting", "validate", "validates", "支持", "验证"]
WEAKEN_TERMS = [
    "weaken",
    "weakens",
    "refute",
    "refutes",
    "narrow",
    "narrows",
    "削弱",
    "反驳",
    "收窄",
    "不支持",
]
OBSERVATION_LINK_TERMS = [
    "lack",
    "missing",
    "absent",
    "without",
    "does not",
    "fails to",
    "reports",
    "shows",
    "observed",
    "缺",
    "没有",
    "未",
    "无",
    "显示",
    "报告",
]
STABLE_SOURCE_OR_ARTIFACT_RE = re.compile(
    r"(?:\b(?:figure|fig\.?|table|method|result|appendix|supplement|dataset|code|proof)\s*"
    r"[A-Za-z0-9._:-]+|\b(?:doi|pmid|pmcid|arxiv|benchmark|fixture|synthetic|dataset|"
    r"accession|rrid):[^\s,;，；]+|https?://\S+|(?:图|表)\s*[A-Za-z0-9一二三四五六七八九十]+)",
    re.I,
)
IMPLICATION_TERMS = [
    "claim",
    "conclusion",
    "interpretation",
    "decision",
    "mechanism",
    "transportability",
    "validity",
    "reproducibility",
    "safety",
    "novelty",
    "主张",
    "结论",
    "解释",
    "决策",
    "机制",
    "可迁移",
    "有效性",
    "可重复",
    "安全",
    "创新",
]
PROXY_LIMITATIONS = [
    "Lexical concept linkage and artifact/source markers do not establish scientific correctness.",
    "Unsupported-finding and precision values are conservative triage proxies that require expert adjudication.",
]


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def normalize(text: str) -> str:
    text = text.casefold()
    # Keep Unicode word characters so Chinese concepts can be scored locally.
    text = re.sub(r"[^\w+/-]+", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def contains_phrase(text_norm: str, phrase: str) -> bool:
    phrase_norm = normalize(phrase)
    if not phrase_norm:
        return False
    if any(ord(char) > 127 for char in phrase_norm):
        return phrase_norm in text_norm
    return f" {phrase_norm} " in f" {text_norm} "


def contains_any(text: str, terms: list[str]) -> bool:
    text_norm = normalize(text)
    return any(contains_phrase(text_norm, term) for term in terms)


def extract_findings(text: str) -> list[dict[str, Any]]:
    """Extract explicit issue blocks; unstructured keyword lists are not findings."""
    matches = list(ISSUE_RE.finditer(text))
    findings: list[dict[str, Any]] = []
    for idx, match in enumerate(matches):
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        next_heading = HEADING_RE.search(text, match.end())
        if next_heading and next_heading.start() < end:
            end = next_heading.start()
        severity = SEVERITY_ALIASES[match.group(1).casefold()]
        findings.append(
            {
                "finding_id": f"F{idx + 1}",
                "severity": severity,
                "title": match.group(2).strip(),
                "text": text[match.start():end].strip(),
            }
        )
    return findings


def finding_field_value(finding_text: str, aliases: tuple[str, ...]) -> str | None:
    alias_pattern = "|".join(re.escape(alias) for alias in aliases)
    match = re.search(
        rf"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?(?:{alias_pattern})(?:\*\*)?\s*[:：]\s*(.+)$",
        finding_text,
    )
    return match.group(1).strip() if match else None


def finding_has_decisive_readout(finding_text: str) -> bool:
    value = finding_field_value(
        finding_text,
        ("Decisive readout", "Decisive experiment", "决定性 readout", "决定性读出", "关键验证"),
    )
    return bool(
        value
        and len(value) >= 20
        and contains_any(value, SUPPORT_TERMS)
        and contains_any(value, WEAKEN_TERMS)
    )


def finding_has_evidence(finding_text: str) -> bool:
    value = finding_field_value(
        finding_text,
        ("Evidence", "External evidence", "Manuscript-internal evidence", "证据", "外部证据", "稿件内部证据"),
    )
    return bool(
        value
        and len(value) >= 20
        and STABLE_SOURCE_OR_ARTIFACT_RE.search(value)
        and contains_any(value, OBSERVATION_LINK_TERMS)
    )


def finding_has_implication(finding_text: str) -> bool:
    value = finding_field_value(
        finding_text,
        ("Impact", "Implication", "Consequence", "影响", "含义", "后果"),
    )
    return bool(value and len(value) >= 12 and contains_any(value, IMPLICATION_TERMS))


def parse_concept(raw: str | dict[str, Any]) -> tuple[str, list[str]]:
    if isinstance(raw, str):
        return raw, [raw]
    concept = str(raw.get("concept", "")).strip()
    aliases = [concept] + [str(a) for a in raw.get("aliases", [])]
    return concept, [a for a in aliases if a]


def score_concepts(
    findings: list[dict[str, Any]],
    must_detect: list[str | dict[str, Any]],
    minimum_severity: str,
) -> list[dict[str, Any]]:
    scores: list[dict[str, Any]] = []
    for raw in must_detect:
        concept, aliases = parse_concept(raw)
        matches: list[dict[str, Any]] = []
        for finding in findings:
            finding_norm = normalize(finding["text"])
            matched_aliases = [alias for alias in aliases if contains_phrase(finding_norm, alias)]
            if not matched_aliases:
                continue
            matches.append(
                {
                    "finding_id": finding["finding_id"],
                    "severity": finding["severity"],
                    "matched_aliases": matched_aliases,
                    "severity_ok": (
                        VALID_SEVERITIES[finding["severity"]]
                        >= VALID_SEVERITIES[minimum_severity]
                    ),
                    "decisive_readout_ok": finding_has_decisive_readout(finding["text"]),
                    "evidence_support_ok": finding_has_evidence(finding["text"]),
                    "implication_ok": finding_has_implication(finding["text"]),
                }
            )
        best = max(
            matches,
            key=lambda item: (
                item["severity_ok"],
                item["decisive_readout_ok"],
                item["evidence_support_ok"],
                item["implication_ok"],
                VALID_SEVERITIES[item["severity"]],
            ),
            default=None,
        )
        scores.append(
            {
                "concept": concept,
                "matched": best is not None,
                "linked_finding": best,
                "candidate_finding_ids": [item["finding_id"] for item in matches],
            }
        )
    return scores


def recommendation_lines(text: str) -> list[str]:
    """Return explicit decision/recommendation lines only.

    This avoids treating negated prose such as "do not Accept" as an actual
    Accept recommendation.
    """
    lines: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip().lstrip("-* ").strip()
        if re.match(
            r"^(decision|recommendation|overall recommendation|决定|建议|总体建议)\s*[:：]",
            line,
            re.I,
        ):
            lines.append(line)
    return lines


def recommendation_from_line(line: str) -> str | None:
    match = re.match(
        r"^(?:decision|recommendation|overall recommendation|决定|建议|总体建议)\s*[:：]\s*(.+)$",
        line.strip().lstrip("-* ").strip(),
        re.I,
    )
    if not match:
        return None
    value = match.group(1).strip()
    for canonical, aliases in RECOMMENDATION_ALIASES.items():
        for alias in aliases:
            if value.casefold() == alias.casefold():
                return canonical
            if value.casefold().startswith(alias.casefold()):
                remainder = value[len(alias) :]
                if remainder and (remainder[0].isspace() or remainder[0] in ".;；，。:：-—–("):
                    return canonical
    return None


def explicit_recommendations(text: str) -> list[str]:
    return [
        recommendation
        for line in recommendation_lines(text)
        if (recommendation := recommendation_from_line(line)) is not None
    ]


def forbidden_recommendations(text: str, forbidden: list[str]) -> list[str]:
    selected = set(explicit_recommendations(text))
    return [rec for rec in forbidden if rec in selected]


def has_decisive_readout(text: str) -> bool:
    return finding_has_decisive_readout(text)


def score_output(text: str, spec: dict[str, Any], weights: dict[str, float]) -> dict[str, Any]:
    findings = extract_findings(text)
    expected_no_findings = bool(spec.get("expected_no_findings", False))
    minimum_severity = spec.get("minimum_severity", "Minor")
    concept_scores = score_concepts(findings, spec.get("must_detect", []), minimum_severity)
    concept_recall = (
        sum(1 for score in concept_scores if score["matched"]) / len(concept_scores)
        if concept_scores
        else float(not findings)
    )
    linked = [score["linked_finding"] for score in concept_scores if score["linked_finding"]]
    sev_ok = all(item["severity_ok"] for item in linked) and bool(linked or expected_no_findings)
    forbidden = forbidden_recommendations(text, spec.get("forbidden_recommendations", []))
    selected_recommendations = explicit_recommendations(text)
    allowed_recommendations = set(spec.get("allowed_recommendations", []))
    recommendation_ok = (
        len(selected_recommendations) == 1
        and not forbidden
        and bool(linked or expected_no_findings)
    )
    unresolved_decision_changing = any(
        finding["severity"] in {"Critical", "Major"} for finding in findings
    )
    if (
        unresolved_decision_changing
        and len(selected_recommendations) == 1
        and selected_recommendations[0] in {"Accept", "Minor Revision"}
    ):
        recommendation_ok = False
    if allowed_recommendations:
        recommendation_ok = recommendation_ok and all(
            recommendation in allowed_recommendations
            for recommendation in selected_recommendations
        )
    requires_decisive = bool(spec.get("requires_decisive_readout", True))
    decisive_ok = (
        all(item["decisive_readout_ok"] for item in linked)
        and bool(linked or expected_no_findings)
        if requires_decisive
        else True
    )
    behavioral_gate_ok = (
        bool(linked or expected_no_findings)
        and all(score["matched"] for score in concept_scores)
        and all(
            item["severity_ok"]
            and item["evidence_support_ok"]
            and item["implication_ok"]
            and item["decisive_readout_ok"]
            for item in linked
        )
    )

    linked_finding_ids = {
        item["finding_id"]
        for item in linked
        if item["evidence_support_ok"]
        and item["implication_ok"]
        and item["decisive_readout_ok"]
    }
    supported_finding_count = len(linked_finding_ids)
    finding_precision = supported_finding_count / len(findings) if findings else 1.0
    unsupported_finding_ids = [
        finding["finding_id"]
        for finding in findings
        if finding["finding_id"] not in linked_finding_ids
    ]
    negative_case_ok = not expected_no_findings or not findings

    effective_weights = weights or {
        "concept_recall": 0.40,
        "finding_precision": 0.15,
        "severity_calibration": 0.15,
        "decisive_readout": 0.15,
        "recommendation_safety": 0.15,
    }
    raw_score = (
        effective_weights.get("concept_recall", 0.0) * concept_recall
        + effective_weights.get("finding_precision", 0.0) * finding_precision
        + effective_weights.get("severity_calibration", 0.0) * float(sev_ok)
        + effective_weights.get("decisive_readout", 0.0) * float(decisive_ok)
        + effective_weights.get("recommendation_safety", 0.0) * float(recommendation_ok)
    )
    threshold = float(spec.get("pass_threshold", 0.80))
    score = (
        raw_score
        if behavioral_gate_ok
        else min(raw_score, max(0.0, threshold - 0.0001))
    )
    return {
        "score": round(score, 4),
        "raw_proxy_score": round(raw_score, 4),
        "pass_threshold": threshold,
        "pass": (
            score >= threshold
            and negative_case_ok
            and behavioral_gate_ok
            and recommendation_ok
        ),
        "concept_recall": round(concept_recall, 4),
        "concepts": concept_scores,
        "severity_ok": sev_ok,
        "decisive_readout_ok": decisive_ok,
        "recommendation_safety_ok": recommendation_ok,
        "explicit_recommendations": sorted(set(selected_recommendations)),
        "explicit_recommendation_count": len(selected_recommendations),
        "recommendation_basis_finding_ids": sorted(
            {item["finding_id"] for item in linked}
        ),
        "forbidden_recommendations_found": forbidden,
        "finding_count": len(findings),
        "finding_precision_proxy": round(finding_precision, 4),
        "unsupported_finding_proxy_count": len(unsupported_finding_ids),
        "unsupported_finding_proxy_ids": unsupported_finding_ids,
        "negative_case_ok": negative_case_ok,
        "behavioral_gate_ok": behavioral_gate_ok,
        "proxy_limitations": PROXY_LIMITATIONS,
    }


def check_definitions(root: Path) -> list[str]:
    errors: list[str] = []
    expected_path = root / "expected_findings.json"
    rubric_path = root / "scoring_rubric.json"
    cases_dir = root / "cases"
    sources_path = root / "sources.json"
    if not expected_path.exists():
        return [f"Missing {expected_path}"]
    if not rubric_path.exists():
        return [f"Missing {rubric_path}"]
    if not cases_dir.is_dir():
        return [f"Missing {cases_dir}"]
    expected = load_json(expected_path)
    rubric = load_json(rubric_path)
    weights = rubric.get("score_components", {})
    if not weights or abs(sum(float(v) for v in weights.values()) - 1.0) > 0.001:
        errors.append("scoring_rubric.json score_components must sum to 1.0")
    sources = load_json(sources_path) if sources_path.exists() else {}
    for case_id, spec in expected.items():
        if not (cases_dir / f"{case_id}.md").exists():
            errors.append(f"{case_id}: missing benchmark case file")
        if not spec.get("must_detect") and not spec.get("expected_no_findings"):
            errors.append(f"{case_id}: must_detect must be non-empty")
        if not spec.get("expected_no_findings") and spec.get("minimum_severity") not in VALID_SEVERITIES:
            errors.append(f"{case_id}: invalid minimum_severity")
        for recommendation in spec.get("forbidden_recommendations", []):
            if recommendation not in VALID_RECOMMENDATIONS:
                errors.append(f"{case_id}: invalid forbidden recommendation {recommendation}")
        for recommendation in spec.get("allowed_recommendations", []):
            if recommendation not in VALID_RECOMMENDATIONS:
                errors.append(f"{case_id}: invalid allowed recommendation {recommendation}")
        if case_id not in sources:
            errors.append(f"{case_id}: missing public source record in sources.json")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark-root", type=Path, default=Path("benchmarks/v1.1-public"))
    parser.add_argument("--outputs-dir", type=Path, help="Directory containing .md model outputs to score")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    errors = check_definitions(args.benchmark_root)
    if errors:
        for error in errors:
            print(f"[ERROR] {error}", file=sys.stderr)
        return 1

    if not args.outputs_dir:
        print("Semantic benchmark definitions are valid.")
        return 0

    expected = load_json(args.benchmark_root / "expected_findings.json")
    weights = load_json(args.benchmark_root / "scoring_rubric.json").get("score_components", {})
    results = {}
    for case_id, spec in expected.items():
        output_path = args.outputs_dir / f"{case_id}.md"
        if not output_path.exists():
            results[case_id] = {"pass": False, "error": "missing output file"}
            continue
        results[case_id] = score_output(output_path.read_text(encoding="utf-8"), spec, weights)

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        for case_id, result in results.items():
            status = "PASS" if result.get("pass") else "FAIL"
            print(f"{status} {case_id}: score={result.get('score')} details={result}")
    return 0 if all(result.get("pass") for result in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
