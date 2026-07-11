#!/usr/bin/env python3
"""Validate a rigorous-reviewer Markdown report.

This script intentionally checks structure, not scientific truth. It catches the
common failure mode where a saved report loses the required reviewer issue
anatomy after drafting or editing.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


FULL_REQUIRED_SECTIONS = [
    "Category Scores",
    "Pre-Review Contract Snapshot",
    "Claim Maturity Gate",
    "Field Evidence Map",
    "Calibration Against Gold / Near-Gold Papers",
    "Reviewer Panel Synthesis",
    "External Scientific Skills Used",
    "Identified Issues",
    "Literature / Source Search Hints",
    "Revision Suggested Actions",
    "Evidence Ledger",
    "Red-Line Self-Audit",
    "Overall Recommendation",
]
GATE_REQUIRED_SECTIONS = [
    "Pre-Review Contract Snapshot",
    "Claim Maturity Gate",
    "Identified Issues",
    "Evidence Ledger",
    "Red-Line Self-Audit",
    "Overall Recommendation",
]
DELTA_REQUIRED_SECTIONS = [
    *GATE_REQUIRED_SECTIONS,
    "Delta Review Trace",
]
PROFILE_RE = re.compile(
    r"^\*\*Runtime profile:\*\*\s*`?(claim_gate|manuscript_full|delta_review)`?\s*$",
    re.MULTILINE | re.IGNORECASE,
)

REQUIRED_LABEL_ALIASES = {
    "specific problem": ["具体问题", "Specific problem", "Problem"],
    "evidence": ["证据", "Evidence"],
    "impact": ["影响", "Impact"],
    "alternative explanation / loophole": [
        "替代解释/漏洞",
        "Alternative explanation",
        "Alternative explanations",
        "Alternative explanation / loophole",
        "Loophole",
    ],
    "resolution": ["解决", "Resolution", "Fix", "How to resolve"],
    "decisive readout": ["决定性 readout", "Decisive readout", "Decisive experiment"],
}
SERIOUSNESS_LABEL_ALIASES = [
    "为什么严重",
    "为什么重要",
    "Why serious",
    "Why important",
    "Why this is serious",
    "Why this matters",
]
EVIDENCE_SPLIT_ALIASES = {
    "manuscript-internal evidence": [
        "稿件内部证据",
        "Manuscript-internal evidence",
        "Internal evidence",
        "Evidence from manuscript",
    ],
    "external evidence / standard": [
        "外部证据/标准",
        "External evidence/standard",
        "External evidence / standard",
        "External evidence",
        "External standard",
        "External support",
    ],
}

SEVERITY_RE = re.compile(r"^\s*[-*]\s*\[(Critical|Major|Minor)\]\s+(.+)$", re.MULTILINE)
HEADING_RE = re.compile(r"^#{1,6}\s+", re.MULTILINE)
SOURCE_RE = re.compile(
    r"(doi|pmid|pmcid|arxiv|https?://|clinicaltrials|geo|sra|arrayexpress|"
    r"guideline|standard|benchmark|fixture:|synthetic:|dataset|accession|rrid|search target)",
    re.I,
)
RECOMMENDATION_ALIASES = {
    "Accept": ("Accept", "接受", "接收"),
    "Minor Revision": ("Minor Revision", "小修"),
    "Major Revision": ("Major Revision", "大修"),
    "Reject": ("Reject", "拒稿", "拒绝"),
    "Insufficient Information": ("Insufficient Information", "信息不足"),
}
RECOMMENDATIONS = list(RECOMMENDATION_ALIASES)
DECISION_PREFIXES = (
    "Decision",
    "Recommendation",
    "Overall Recommendation",
    "决定",
    "建议",
    "总体建议",
)
CONTRACT_STATUS_ALIASES = {
    "draft": ("draft", "草稿"),
    "locked": ("locked", "已锁定"),
    "partial_material_contract": ("partial_material_contract", "部分材料契约"),
    "amended": ("amended", "已修订"),
    "not_saved": ("not saved", "未保存"),
}
NONE_MISSING_VALUES = {"none", "n/a", "not applicable", "[]", "无", "没有"}
TRACE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
PLACEHOLDER_RE = re.compile(r"<(?:[A-Za-z][A-Za-z0-9_ /.,:+-]{1,80}|YYYY-MM-DD)>")
VAGUE_PHRASES = [
    "more controls are needed",
    "needs more validation",
    "improve the analysis",
    "optimize as needed",
    "standard conditions",
    "appropriate amount",
]


def section_text(text: str, title: str) -> str:
    pattern = re.compile(rf"^##\s+\d+\)\s+{re.escape(title)}\s*$", re.MULTILINE)
    match = pattern.search(text)
    if not match:
        return ""
    start = match.end()
    next_heading = re.search(r"^##\s+\d+\)\s+", text[start:], re.MULTILINE)
    end = start + next_heading.start() if next_heading else len(text)
    return text[start:end].strip()


def section_present(text: str, title: str) -> bool:
    pattern = re.compile(rf"^##\s+\d+\)\s+{re.escape(title)}\s*$", re.MULTILINE)
    return bool(pattern.search(text))


def report_profile(text: str) -> str | None:
    match = PROFILE_RE.search(text)
    return match.group(1).lower() if match else None


def _plain_line(raw_line: str) -> str:
    line = raw_line.strip()
    line = re.sub(r"^[-*]\s+", "", line)
    return line.replace("**", "").replace("__", "").replace("`", "").strip()


def _canonical_alias(value: str, aliases: dict[str, tuple[str, ...]]) -> str | None:
    candidate = value.strip().rstrip(".;；，。").strip()
    for canonical, choices in aliases.items():
        if any(candidate.casefold() == choice.casefold() for choice in choices):
            return canonical
    return None


def recommendation_values(text: str) -> list[str]:
    """Return explicit, same-line recommendations normalized to English.

    Bare choices are accepted only when the whole bullet is the choice.  A
    prefixed choice must remain on the same line as ``Decision:`` (or a Chinese
    alias), preventing rationale prose or a following line from being mistaken
    for the selected editorial decision.
    """

    prefix_pattern = "|".join(re.escape(prefix) for prefix in DECISION_PREFIXES)
    values: list[str] = []
    for raw_line in text.splitlines():
        line = _plain_line(raw_line)
        explicit = re.fullmatch(
            rf"(?:{prefix_pattern})\s*[:：]\s*(.+)",
            line,
            flags=re.IGNORECASE,
        )
        candidate = explicit.group(1) if explicit else line
        canonical = _canonical_alias(candidate, RECOMMENDATION_ALIASES)
        if canonical is not None:
            values.append(canonical)
    return values


def recommendation_value(text: str) -> str | None:
    values = recommendation_values(text)
    return values[0] if len(values) == 1 else None


def labeled_value(text: str, labels: tuple[str, ...]) -> str | None:
    label_pattern = "|".join(re.escape(label) for label in labels)
    for raw_line in text.splitlines():
        line = _plain_line(raw_line)
        match = re.fullmatch(rf"(?:{label_pattern})\s*[:：]\s*(.*)", line, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def contract_status_value(contract_text: str) -> str | None:
    value = labeled_value(contract_text, ("Contract status", "契约状态", "合约状态"))
    if value is None:
        return None
    return _canonical_alias(value, CONTRACT_STATUS_ALIASES)


def has_named_missing_material(value: str | None) -> bool:
    if value is None:
        return False
    normalized = value.strip().rstrip(".;；，。").strip().casefold()
    return bool(normalized) and normalized not in {item.casefold() for item in NONE_MISSING_VALUES}


def is_none_value(value: str | None) -> bool:
    if value is None:
        return False
    normalized = value.strip().rstrip(".;；，。").strip().casefold()
    return normalized in {item.casefold() for item in NONE_MISSING_VALUES}


def parse_trace_ids(value: str | None, label: str) -> tuple[list[str], list[str]]:
    if value is None:
        return [], [f"delta_review trace missing `{label}`"]
    if is_none_value(value):
        return [], []
    raw_items = [item.strip().strip("`") for item in re.split(r"[,;，；]", value)]
    items = [item for item in raw_items if item]
    errors: list[str] = []
    if not items:
        errors.append(f"delta_review trace `{label}` must contain stable IDs or `none`")
    invalid = [item for item in items if not TRACE_ID_RE.fullmatch(item)]
    if invalid:
        errors.append(f"delta_review trace `{label}` contains invalid stable IDs: {invalid}")
    duplicates = sorted({item for item in items if items.count(item) > 1})
    if duplicates:
        errors.append(f"delta_review trace `{label}` contains duplicate IDs: {duplicates}")
    return items, errors


def required_sections(profile: str) -> list[str]:
    if profile == "manuscript_full":
        return FULL_REQUIRED_SECTIONS
    if profile == "delta_review":
        return DELTA_REQUIRED_SECTIONS
    return GATE_REQUIRED_SECTIONS


def delta_trace_errors(text: str) -> list[str]:
    required_labels = (
        "Prior review ID",
        "Prior contract status",
        "Changed artifacts",
        "Affected claim IDs",
        "Prior open finding IDs",
        "Resolved finding IDs",
        "New finding IDs",
        "Carried-forward finding IDs",
        "Stale finding IDs",
        "Evidence delta",
    )
    errors: list[str] = []
    values = {label: labeled_value(text, (label,)) for label in required_labels}
    for label, value in values.items():
        if value is None or not value.strip():
            errors.append(f"delta_review trace missing `{label}`")
    prior_status = labeled_value(text, ("Prior contract status",))
    if prior_status is not None and prior_status.strip().rstrip(".;").casefold() not in {
        "locked",
        "amended",
    }:
        errors.append("delta_review requires a prior locked or amended contract")
    changed, changed_errors = parse_trace_ids(values["Changed artifacts"], "Changed artifacts")
    affected, affected_errors = parse_trace_ids(values["Affected claim IDs"], "Affected claim IDs")
    prior, prior_errors = parse_trace_ids(
        values["Prior open finding IDs"], "Prior open finding IDs"
    )
    resolved, resolved_errors = parse_trace_ids(
        values["Resolved finding IDs"], "Resolved finding IDs"
    )
    new, new_errors = parse_trace_ids(values["New finding IDs"], "New finding IDs")
    carried, carried_errors = parse_trace_ids(
        values["Carried-forward finding IDs"], "Carried-forward finding IDs"
    )
    stale, stale_errors = parse_trace_ids(values["Stale finding IDs"], "Stale finding IDs")
    for parse_errors in [
        changed_errors,
        affected_errors,
        prior_errors,
        resolved_errors,
        new_errors,
        carried_errors,
        stale_errors,
    ]:
        errors.extend(parse_errors)
    if not changed:
        errors.append("delta_review `Changed artifacts` cannot be none or empty")
    if not affected:
        errors.append("delta_review `Affected claim IDs` cannot be none or empty")
    evidence_delta = values["Evidence delta"]
    if (
        evidence_delta is None
        or is_none_value(evidence_delta)
        or len(evidence_delta.strip()) < 8
        or (evidence_delta.strip().startswith("<") and evidence_delta.strip().endswith(">"))
    ):
        errors.append("delta_review `Evidence delta` must state a substantive evidence change")

    classification = {
        "Resolved finding IDs": set(resolved),
        "New finding IDs": set(new),
        "Carried-forward finding IDs": set(carried),
        "Stale finding IDs": set(stale),
    }
    names = list(classification)
    for index, left_name in enumerate(names):
        for right_name in names[index + 1 :]:
            overlap = sorted(classification[left_name] & classification[right_name])
            if overlap:
                errors.append(
                    "delta_review finding IDs must be mutually exclusive across "
                    f"{left_name} and {right_name}: {overlap}"
                )
    accounted_prior = set(resolved) | set(carried) | set(stale)
    if set(prior) != accounted_prior:
        errors.append(
            "delta_review prior open findings must be partitioned exactly once into "
            "resolved, carried-forward, or stale "
            f"(missing={sorted(set(prior) - accounted_prior)}, "
            f"unexpected={sorted(accounted_prior - set(prior))})"
        )
    return errors


def extract_issue_blocks(text: str) -> list[tuple[str, str, str]]:
    blocks: list[tuple[str, str, str]] = []
    matches = list(SEVERITY_RE.finditer(text))
    for idx, match in enumerate(matches):
        start = match.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        next_heading = HEADING_RE.search(text, match.end())
        if next_heading and next_heading.start() < end:
            end = next_heading.start()
        blocks.append((match.group(1), match.group(2).strip(), text[start:end].strip()))
    return blocks


def contains_any(text: str, needles: list[str]) -> bool:
    lowered = text.lower()
    for needle in needles:
        if needle.lower() in lowered:
            return True
    return False


def label_present(text: str, aliases: list[str]) -> bool:
    for alias in aliases:
        if f"{alias}：" in text or f"{alias}:" in text:
            return True
    return False


def has_support_condition(text: str) -> bool:
    if "支持" in text:
        return True
    return bool(re.search(r"\b(support|supports|supporting|strengthen|strengthens|consistent with)\b", text, re.I))


def validate_issue_block(severity: str, title: str, block: str, strict: bool = False) -> list[str]:
    errors: list[str] = []
    for label, aliases in REQUIRED_LABEL_ALIASES.items():
        if not label_present(block, aliases):
            errors.append(f"[{severity}] {title}: missing label `{label}`")

    if not label_present(block, SERIOUSNESS_LABEL_ALIASES):
        errors.append(f"[{severity}] {title}: missing seriousness/importance label")

    for evidence_label, aliases in EVIDENCE_SPLIT_ALIASES.items():
        if not contains_any(block, aliases):
            errors.append(f"[{severity}] {title}: missing evidence split `{evidence_label}`")

    if not has_support_condition(block):
        errors.append(f"[{severity}] {title}: decisive readout lacks a support condition")

    if not contains_any(block, ["削弱", "反驳", "narrow", "weaken", "refut", "force narrowing"]):
        errors.append(
            f"[{severity}] {title}: decisive readout lacks a weakening/refuting/narrowing condition"
        )

    if strict and severity in {"Critical", "Major"}:
        if len(block) < 700:
            errors.append(f"[{severity}] {title}: issue block is too short for strict mode")
        if not SOURCE_RE.search(block):
            errors.append(
                f"[{severity}] {title}: strict mode requires an external identifier, standard, benchmark, or search target"
            )

    return errors


def evidence_ledger_present(text: str) -> bool:
    return (
        bool(re.search(r"^##\s+\d+\)\s+Evidence Ledger\s*$", text, re.MULTILINE))
        and "| ID | Source | Type | Supports / challenges | Decision role | Identifier / link |" in text
    )


def validate(path: Path, strict: bool = True) -> list[str]:
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []

    if not text.lstrip().startswith("# "):
        errors.append("report must start with a level-1 Markdown title")

    profile = report_profile(text)
    if strict and profile is None:
        errors.append("missing `**Runtime profile:**` metadata")
    effective_profile = profile or "manuscript_full"
    for section in required_sections(effective_profile):
        if not section_present(text, section):
            errors.append(f"missing required section: {section}")

    issue_blocks = extract_issue_blocks(text)
    issue_section = section_text(text, "Identified Issues")
    no_finding_declared = bool(re.search(r"\bNone found\b|未发现实质性问题", issue_section, re.I))
    if not issue_blocks and not no_finding_declared:
        errors.append("no `[Critical]`, `[Major]`, or `[Minor]` issue blocks found")
    else:
        for severity, title, block in issue_blocks:
            errors.extend(validate_issue_block(severity, title, block, strict=strict))

    if not evidence_ledger_present(text):
        errors.append("missing Evidence Ledger table with required columns")

    if strict:
        if "Cross-Skill Claim-Readout Handoff" in text and "parameter authority" not in text.lower():
            errors.append("Cross-Skill Claim-Readout Handoff must include parameter authority")
        recommendation = section_text(text, "Overall Recommendation")
        decisions = recommendation_values(recommendation)
        decision = decisions[0] if len(decisions) == 1 else None
        if not decisions:
            errors.append(
                "Overall Recommendation must include Accept, Minor Revision, Major Revision, "
                "Reject, or Insufficient Information"
            )
        elif len(decisions) != 1:
            errors.append(
                "Overall Recommendation must contain exactly one explicit editorial decision; "
                f"found {len(decisions)}: {decisions}"
            )
        contract = section_text(text, "Pre-Review Contract Snapshot")
        contract_status = contract_status_value(contract)
        missing_decisive_material = labeled_value(
            contract,
            ("Missing decisive material", "缺失决定性材料"),
        )
        missing_decisive = has_named_missing_material(missing_decisive_material)
        if contract_status is None:
            errors.append("Pre-Review Contract Snapshot must state a recognized Contract status")
        elif contract_status in {"draft", "not_saved"}:
            errors.append(
                "draft or not-saved pre-review contracts are not eligible for a final recommendation"
            )
        if missing_decisive_material is None:
            errors.append("Pre-Review Contract Snapshot must state `Missing decisive material`")
        if contract_status == "partial_material_contract" and not missing_decisive:
            errors.append("partial_material_contract requires named missing decisive material")
        if missing_decisive and contract_status != "partial_material_contract":
            errors.append(
                "named missing decisive material requires Contract status partial_material_contract"
            )
        if (
            contract_status == "partial_material_contract" or missing_decisive
        ) and decision != "Insufficient Information":
            errors.append(
                "partial_material_contract with missing decisive material requires "
                "Insufficient Information"
            )
        if effective_profile == "delta_review":
            errors.extend(delta_trace_errors(section_text(text, "Delta Review Trace")))
        if no_finding_declared and decision not in {"Accept", "Insufficient Information"}:
            errors.append(
                "a report with `None found` cannot recommend Minor Revision, "
                "Major Revision, or Reject"
            )
        unresolved_decision_changing = any(
            severity in {"Critical", "Major"} for severity, _, _ in issue_blocks
        )
        if unresolved_decision_changing and decision in {"Accept", "Minor Revision"}:
            errors.append(
                "strict mode: report with unresolved Critical/Major issues cannot recommend "
                "Accept or Minor Revision"
            )
        lowered = text.lower()
        for phrase in VAGUE_PHRASES:
            if phrase in lowered:
                errors.append(f"strict mode: vague phrase found: `{phrase}`")

    if PLACEHOLDER_RE.search(text):
        errors.append("report still appears to contain template placeholders")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="Markdown review report to validate")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--strict",
        action="store_true",
        help="Compatibility flag; scientific strict checks are enabled by default",
    )
    mode.add_argument(
        "--lenient",
        action="store_true",
        help="Disable scientific evidence and recommendation checks for legacy drafts",
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable diagnostics")
    args = parser.parse_args()

    if not args.report.exists():
        print(f"ERROR: file not found: {args.report}", file=sys.stderr)
        return 2

    errors = validate(args.report, strict=not args.lenient)
    warnings: list[str] = []
    if args.lenient:
        warnings.append(
            "lenient validation disables scientific decision gates; decision_eligible=false"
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
        print("Review report validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    suffix = " decision_eligible=false" if args.lenient else ""
    print(f"Review report validation passed.{suffix}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
