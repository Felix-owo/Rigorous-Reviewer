import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "rigorous-reviewer" / "scripts" / "validate_review_report.py"
LINTER = ROOT / "rigorous-reviewer" / "scripts" / "lint_structured_review.py"
BENCHMARK = ROOT / "rigorous-reviewer" / "scripts" / "score_benchmark.py"


def run_script(script, *args):
    return subprocess.run(
        [sys.executable, "-S", str(script), *map(str, args)],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


class ValidatorTests(unittest.TestCase):
    def test_valid_markdown_report_passes_strict_by_default(self):
        result = run_script(VALIDATOR, ROOT / "tests/fixtures/markdown/valid_review.md")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_invalid_markdown_report_fails(self):
        result = run_script(VALIDATOR, ROOT / "tests/fixtures/markdown/invalid_missing_sections.md")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing required section", result.stderr)

    def test_missing_evidence_ledger_fails(self):
        result = run_script(VALIDATOR, ROOT / "tests/fixtures/markdown/invalid_missing_evidence_ledger.md")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing Evidence Ledger table", result.stderr)

    def test_missing_decisive_readout_fails(self):
        result = run_script(VALIDATOR, ROOT / "tests/fixtures/markdown/invalid_missing_decisive_readout.md")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("decisive readout lacks", result.stderr)

    def test_accept_with_critical_fails_by_default(self):
        result = run_script(VALIDATOR, ROOT / "tests/fixtures/markdown/invalid_accepts_critical_case.md")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cannot recommend Accept", result.stderr)

    def test_recommendation_rationale_can_mention_accept_without_selecting_it(self):
        report = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        report = report.replace("- [Major]", "- [Critical]", 1)
        report = report.replace(
            "- Major Revision\n",
            "- Major Revision\n- Rationale: Accept would require resolving the Critical issue.\n",
            1,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "major_with_accept_rationale.md"
            path.write_text(report, encoding="utf-8")
            result = run_script(VALIDATOR, path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_recommendation_parser_does_not_cross_lines_into_rationale(self):
        report = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        report = report.replace("- [Major]", "- [Critical]", 1)
        report = report.replace(
            "- Major Revision\n",
            "- Rationale:\nAccept would require resolving the Critical issue.\n"
            "- Decision: Major Revision\n",
            1,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "cross_line_rationale.md"
            path.write_text(report, encoding="utf-8")
            result = run_script(VALIDATOR, path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_chinese_recommendation_aliases_are_normalized(self):
        report = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        major = report.replace("- Major Revision\n", "- 总体建议：大修\n", 1)
        critical_accept = report.replace("- [Major]", "- [Critical]", 1).replace(
            "- Major Revision\n", "- 总体建议：接受\n", 1
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            major_path = Path(tmpdir) / "major_zh.md"
            major_path.write_text(major, encoding="utf-8")
            major_result = run_script(VALIDATOR, major_path)
            accept_path = Path(tmpdir) / "accept_zh.md"
            accept_path.write_text(critical_accept, encoding="utf-8")
            accept_result = run_script(VALIDATOR, accept_path)
        self.assertEqual(major_result.returncode, 0, major_result.stdout + major_result.stderr)
        self.assertNotEqual(accept_result.returncode, 0)
        self.assertIn("cannot recommend Accept", accept_result.stderr)

    def test_markdown_requires_exactly_one_recommendation(self):
        report = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        report = report.replace("- Major Revision\n", "- Major Revision\n- Reject\n", 1)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "two_decisions.md"
            path.write_text(report, encoding="utf-8")
            result = run_script(VALIDATOR, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("exactly one explicit editorial decision", result.stderr)

    def test_unresolved_major_blocks_accept_and_minor_revision_markdown(self):
        base = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmpdir:
            for decision in ["Accept", "Minor Revision"]:
                report = base.replace("- Major Revision\n", f"- {decision}\n", 1)
                path = Path(tmpdir) / f"major_{decision.replace(' ', '_')}.md"
                path.write_text(report, encoding="utf-8")
                result = run_script(VALIDATOR, path)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("unresolved Critical/Major", result.stderr)

    def test_lenient_markdown_mode_preserves_legacy_behavior(self):
        report = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        report = report.replace("- [Major]", "- [Critical]", 1)
        report = report.replace("- Major Revision\n", "- Accept\n", 1)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "legacy_accept.md"
            path.write_text(report, encoding="utf-8")
            result = run_script(VALIDATOR, path, "--lenient")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("decision_eligible=false", result.stdout + result.stderr)

    def test_english_issue_labels_pass(self):
        report = """# Reviewer Report: Synthetic manuscript

**Runtime profile:** claim_gate

## 1) Category Scores
- Top-Journal Novelty & Significance: 5/10 - Limited by causal evidence.

## 2) Pre-Review Contract Snapshot
- Contract status: locked.
- Missing decisive material: none.
- Central claim dependency: C1, the model makes a causal biological claim.
- Decisive evidence threshold: perturbation with rescue supports the mechanism.
- Failure condition: no perturbation or rescue keeps the mechanism claim at Major Revision.

## 3) Claim Maturity Gate
| Claim | Current maturity | Evidence basis | Blocking loophole | Upgrade readout | Required narrowing |
| --- | ---: | --- | --- | --- | --- |
| C1 | 2 | Association is present without perturbation or rescue. | Batch composition or stress response. | Perturbation with rescue supports the claim. | Narrow to association if causal evidence is absent. |

## 4) Field Evidence Map
- Central claim under review: The model makes a causal biological claim.

## 5) Calibration Against Gold / Near-Gold Papers
- Anchor set: Synthetic benchmark.

## 6) Reviewer Panel Synthesis
- EIC: Major Revision.

## 7) External Scientific Skills Used
- None.

## 8) Identified Issues
- [Major] Causal claim is under-supported
  Specific problem: The manuscript interprets association as mechanism without a perturbation or rescue test.
  Why serious: The conclusion depends on causal evidence rather than correlation.
  Evidence:
  - Manuscript-internal evidence: The provided results only show co-variation between marker and phenotype.
  - External evidence / standard: Synthetic benchmark standard, benchmark:rr.synthetic.standard.
  Impact: The central mechanism remains overclaimed and should be narrowed.
  Alternative explanation / loophole: Batch composition or stress response could produce the same association.
  Resolution: Add perturbation and rescue, or narrow the conclusion to association.
  Decisive readout: Perturbation with rescue would support the claim; failure to perturb or rescue would weaken the mechanism and force narrowing.

## 9) Literature / Source Search Hints
- Evidence gap / claim tested: causal mechanism.

## 10) Revision Suggested Actions
### Essential for supporting the main claim
- Target: central mechanism.

## 11) Evidence Ledger
| ID | Source | Type | Supports / challenges | Decision role | Identifier / link |
| --- | --- | --- | --- | --- | --- |
| S1 | Synthetic benchmark standard | benchmark | Major issue | decisive | benchmark:rr.synthetic.standard |

## 12) Red-Line Self-Audit
- Citation support: pass

## 13) Overall Recommendation
- Decision: Major Revision
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "english_review.md"
            path.write_text(report, encoding="utf-8")
            result = run_script(VALIDATOR, path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_claim_gate_markdown_does_not_require_full_panel_sections(self):
        report = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        report = report.replace("**Runtime profile:** manuscript_full", "**Runtime profile:** claim_gate")
        blocks = re.split(r"(?=^##\s+\d+\)\s+)", report, flags=re.MULTILINE)
        keep = {
            "Pre-Review Contract Snapshot",
            "Claim Maturity Gate",
            "Identified Issues",
            "Evidence Ledger",
            "Red-Line Self-Audit",
            "Overall Recommendation",
        }
        compact = [blocks[0]]
        for block in blocks[1:]:
            if any(re.match(rf"^##\s+\d+\)\s+{re.escape(title)}\s*$", block, re.MULTILINE) for title in keep):
                compact.append(block)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "claim_gate.md"
            path.write_text("".join(compact), encoding="utf-8")
            result = run_script(VALIDATOR, path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_math_angle_brackets_do_not_trigger_placeholder_failure(self):
        base = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        report = base.replace(
            "The central causal claim is not supported.",
            "The central causal claim is not supported; the proof sketch uses x < y and y > 0.",
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "math_review.md"
            path.write_text(report, encoding="utf-8")
            result = run_script(VALIDATOR, path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_valid_structured_review_passes_strict_by_default(self):
        result = run_script(LINTER, ROOT / "tests/fixtures/json/valid_structured_review.json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_valid_structured_review_accepts_compatibility_strict_flag(self):
        result = run_script(
            LINTER,
            ROOT / "tests/fixtures/json/valid_structured_review.json",
            "--strict",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_claim_gate_structured_review_does_not_require_full_panel_fields(self):
        report = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        report["runtime_profile"] = "claim_gate"
        for field in [
            "category_scores",
            "field_evidence_map",
            "calibration",
            "reviewer_panel_synthesis",
            "revision_actions",
        ]:
            report.pop(field)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "claim_gate.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = run_script(LINTER, path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_profile_aware_schema_requires_delta_trace(self):
        report = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        report["runtime_profile"] = "delta_review"
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "delta_missing_trace.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = run_script(LINTER, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("delta_review_trace", result.stderr)

    def test_delta_trace_accounts_for_prior_findings_and_new_issue_ids(self):
        report = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        report["runtime_profile"] = "delta_review"
        report["issues"][0]["finding_id"] = "F1"
        report["delta_review_trace"] = {
            "prior_review_id": "RR-previous",
            "prior_contract_status": "locked",
            "changed_artifact_ids": ["Figure-2-v2"],
            "affected_claim_ids": ["C1"],
            "prior_open_finding_ids": ["F1"],
            "resolved_finding_ids": [],
            "unchanged_open_finding_ids": ["F1"],
            "new_finding_ids": [],
            "stale_finding_ids": [],
            "evidence_delta": "Figure 2 changed but the causal gap remains open.",
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            valid_path = Path(tmpdir) / "delta_valid.json"
            valid_path.write_text(json.dumps(report), encoding="utf-8")
            valid_result = run_script(LINTER, valid_path)
            report["delta_review_trace"]["resolved_finding_ids"] = ["F1"]
            invalid_path = Path(tmpdir) / "delta_double_counted.json"
            invalid_path.write_text(json.dumps(report), encoding="utf-8")
            invalid_result = run_script(LINTER, invalid_path)
        self.assertEqual(valid_result.returncode, 0, valid_result.stdout + valid_result.stderr)
        self.assertNotEqual(invalid_result.returncode, 0)
        self.assertIn("cannot appear in both", invalid_result.stderr)

    def test_structured_delta_rejects_none_inputs_and_cross_classified_ids(self):
        report = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        report["runtime_profile"] = "delta_review"
        report["issues"][0]["finding_id"] = "F1"
        report["delta_review_trace"] = {
            "prior_review_id": "RR-previous",
            "prior_contract_status": "locked",
            "changed_artifact_ids": ["none"],
            "affected_claim_ids": ["C1"],
            "prior_open_finding_ids": ["F1"],
            "resolved_finding_ids": ["F1"],
            "unchanged_open_finding_ids": [],
            "new_finding_ids": ["F1"],
            "stale_finding_ids": [],
            "evidence_delta": "none",
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "delta_invalid_values.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = run_script(LINTER, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("changed_artifact_ids contains invalid stable IDs", result.stderr)
        self.assertIn("evidence_delta must be substantive", result.stderr)
        self.assertIn("cannot appear in both", result.stderr)
        self.assertIn("reuse prior finding IDs", result.stderr)

    def test_duplicate_structured_finding_id_fails(self):
        report = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        report["issues"][0]["finding_id"] = "F1"
        duplicate = dict(report["issues"][0])
        duplicate["title"] = "Second issue with the same stable identifier"
        report["issues"].append(duplicate)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "duplicate_finding_id.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = run_script(LINTER, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("duplicate finding_id", result.stderr)

    def test_structured_review_enforces_canonical_handoff_extensions(self):
        report = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        handoff = json.loads(
            (
                ROOT
                / "rigorous-reviewer"
                / "examples"
                / "regression_fixtures"
                / "handoff_weak_protocol_claim.json"
            ).read_text(encoding="utf-8")
        )
        handoff["extensions"] = {
            "rigorous_reviewer": {"source_record_ids": ["S1"], "notes": "traceable"}
        }
        report["claim_readout_handoff"] = handoff
        with tempfile.TemporaryDirectory() as tmpdir:
            valid_path = Path(tmpdir) / "review_with_handoff.json"
            valid_path.write_text(json.dumps(report), encoding="utf-8")
            valid_result = run_script(LINTER, valid_path)

            report["claim_readout_handoff"]["unexpected_root"] = True
            invalid_path = Path(tmpdir) / "review_with_invalid_handoff.json"
            invalid_path.write_text(json.dumps(report), encoding="utf-8")
            invalid_result = run_script(LINTER, invalid_path)
        self.assertEqual(valid_result.returncode, 0, valid_result.stdout + valid_result.stderr)
        self.assertNotEqual(invalid_result.returncode, 0)
        self.assertIn("unexpected fields not allowed", invalid_result.stderr)

    def test_invalid_structured_review_fails(self):
        result = run_script(LINTER, ROOT / "tests/fixtures/json/invalid_structured_review.json")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing required field", result.stderr)

    def test_strict_structured_review_requires_source_ids(self):
        report = json.loads((ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8"))
        report["issues"][0]["source_ids"] = []
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "missing_source_ids.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = run_script(LINTER, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("non-empty source_ids", result.stderr)


    def test_strict_structured_review_requires_linked_claim_ids(self):
        report = json.loads((ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8"))
        report["issues"][0]["linked_claims"] = ["unmapped claim"]
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "bad_linked_claims.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = run_script(LINTER, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("linked_claims not present in claim_maturity_gate", result.stderr)

    def test_strict_structured_review_requires_artifact_traceability(self):
        report = json.loads((ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8"))
        report["issues"][0].pop("manuscript_artifact_ids", None)
        report["issues"][0].pop("manuscript_location", None)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "missing_artifact_trace.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = run_script(LINTER, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("require a manuscript artifact trace", result.stderr)

    def test_strict_structured_review_rejects_vague_companion_identifier(self):
        report = json.loads((ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8"))
        report["external_companion_evidence"][0]["returned_identifier"] = "unknown"
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "vague_companion_identifier.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = run_script(LINTER, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("returned_identifier must not be vague", result.stderr)

    def test_lenient_structured_mode_preserves_legacy_behavior(self):
        report = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        report["issues"][0]["source_ids"] = []
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "legacy_review.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = run_script(LINTER, path, "--lenient")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("decision_eligible=false", result.stdout + result.stderr)

    def test_structured_chinese_recommendations_and_draft_gate(self):
        report = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        report["overall_recommendation"] = "大修"
        with tempfile.TemporaryDirectory() as tmpdir:
            chinese_path = Path(tmpdir) / "chinese_recommendation.json"
            chinese_path.write_text(json.dumps(report), encoding="utf-8")
            chinese_result = run_script(LINTER, chinese_path)
            report["pre_review_contract"]["contract_status"] = "draft"
            draft_path = Path(tmpdir) / "draft_final.json"
            draft_path.write_text(json.dumps(report), encoding="utf-8")
            draft_result = run_script(LINTER, draft_path)
        self.assertEqual(chinese_result.returncode, 0, chinese_result.stdout + chinese_result.stderr)
        self.assertNotEqual(draft_result.returncode, 0)
        self.assertIn("draft pre-review contract", draft_result.stderr)

    def test_insufficient_information_is_valid_for_partial_material(self):
        report = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        report["pre_review_contract"]["contract_status"] = "partial_material_contract"
        report["pre_review_contract"]["material_basis"]["missing_decisive_material"] = [
            "full methods and source data"
        ]
        report["overall_recommendation"] = "Insufficient Information"
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "partial_review.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = run_script(LINTER, path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_decisive_material_requires_partial_status(self):
        report = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        report["pre_review_contract"]["material_basis"]["missing_decisive_material"] = [
            "source data"
        ]
        report["overall_recommendation"] = "信息不足"
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "locked_with_missing.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = run_script(LINTER, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("partial_material_contract", result.stderr)

    def test_missing_decisive_material_rejects_empty_and_placeholder_items(self):
        base = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            for index, value in enumerate(["", "<missing methods>", "TBD"]):
                report = json.loads(json.dumps(base))
                report["pre_review_contract"]["contract_status"] = "partial_material_contract"
                report["pre_review_contract"]["material_basis"]["missing_decisive_material"] = [
                    value
                ]
                report["overall_recommendation"] = "Insufficient Information"
                path = Path(tmpdir) / f"invalid_missing_{index}.json"
                path.write_text(json.dumps(report), encoding="utf-8")
                result = run_script(LINTER, path)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("missing_decisive_material", result.stderr)

    def test_unresolved_major_blocks_accept_and_minor_revision_structured(self):
        base = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            for decision in ["Accept", "Minor Revision"]:
                report = json.loads(json.dumps(base))
                report["overall_recommendation"] = decision
                path = Path(tmpdir) / f"major_{decision.replace(' ', '_')}.json"
                path.write_text(json.dumps(report), encoding="utf-8")
                result = run_script(LINTER, path)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("unresolved Critical/Major", result.stderr)

    def test_partial_material_cannot_force_editorial_decision(self):
        report = json.loads(
            (ROOT / "tests/fixtures/json/valid_structured_review.json").read_text(encoding="utf-8")
        )
        report["pre_review_contract"]["contract_status"] = "partial_material_contract"
        report["pre_review_contract"]["material_basis"]["missing_decisive_material"] = [
            "full methods and source data"
        ]
        report["overall_recommendation"] = "Major Revision"
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "forced_decision.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = run_script(LINTER, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing decisive material requires", result.stderr)

    def test_markdown_partial_material_requires_insufficient_information(self):
        report = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        report = report.replace("Contract status: locked", "Contract status: partial_material_contract")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "partial_review.md"
            path.write_text(report, encoding="utf-8")
            result = run_script(VALIDATOR, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("partial_material_contract", result.stderr)

    def test_markdown_partial_material_with_named_gap_accepts_chinese_information_status(self):
        report = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        report = report.replace("Contract status: locked", "Contract status: partial_material_contract")
        report = report.replace(
            "Missing decisive material: none.",
            "Missing decisive material: full methods and source data.",
        )
        report = report.replace("- Major Revision\n", "- 总体建议：信息不足\n", 1)
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "partial_information_zh.md"
            path.write_text(report, encoding="utf-8")
            result = run_script(VALIDATOR, path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_markdown_draft_contract_cannot_return_final_decision(self):
        report = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        report = report.replace("Contract status: locked", "Contract status: draft")
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "draft_final.md"
            path.write_text(report, encoding="utf-8")
            result = run_script(VALIDATOR, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not eligible for a final recommendation", result.stderr)

    def test_markdown_delta_review_requires_trace_section(self):
        report = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        report = report.replace("**Runtime profile:** manuscript_full", "**Runtime profile:** delta_review")
        with tempfile.TemporaryDirectory() as tmpdir:
            missing_path = Path(tmpdir) / "delta_missing.md"
            missing_path.write_text(report, encoding="utf-8")
            missing_result = run_script(VALIDATOR, missing_path)
            traced = report + """

## 14) Delta Review Trace
- Prior review ID: RR-previous
- Prior contract status: locked
- Changed artifacts: Figure-2-v2
- Affected claim IDs: C1
- Prior open finding IDs: F1
- Resolved finding IDs: none
- New finding IDs: none
- Carried-forward finding IDs: F1
- Stale finding IDs: none
- Evidence delta: Figure 2 changed but the causal gap remains open.
"""
            traced_path = Path(tmpdir) / "delta_traced.md"
            traced_path.write_text(traced, encoding="utf-8")
            traced_result = run_script(VALIDATOR, traced_path)
        self.assertNotEqual(missing_result.returncode, 0)
        self.assertIn("Delta Review Trace", missing_result.stderr)
        self.assertEqual(traced_result.returncode, 0, traced_result.stdout + traced_result.stderr)

    def test_markdown_delta_trace_enforces_nonempty_disjoint_partition(self):
        report = (ROOT / "tests/fixtures/markdown/valid_review.md").read_text(encoding="utf-8")
        report = report.replace("**Runtime profile:** manuscript_full", "**Runtime profile:** delta_review")
        report += """

## 14) Delta Review Trace
- Prior review ID: RR-previous
- Prior contract status: locked
- Changed artifacts: none
- Affected claim IDs: C1
- Prior open finding IDs: F1, F2, F2
- Resolved finding IDs: F1
- New finding IDs: F1
- Carried-forward finding IDs: F1
- Stale finding IDs: none
- Evidence delta: none
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "invalid_delta_sets.md"
            path.write_text(report, encoding="utf-8")
            result = run_script(VALIDATOR, path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Changed artifacts` cannot be none", result.stderr)
        self.assertIn("contains duplicate IDs", result.stderr)
        self.assertIn("must be mutually exclusive", result.stderr)
        self.assertIn("partitioned exactly once", result.stderr)
        self.assertIn("Evidence delta` must state", result.stderr)

    def test_benchmark_definitions_are_valid(self):
        result = run_script(BENCHMARK, "--benchmark-root", ROOT / "benchmarks/v1.0")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
