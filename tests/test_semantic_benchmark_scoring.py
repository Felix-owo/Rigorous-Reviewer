import importlib.util
import unittest
from pathlib import Path


def load_module(path: Path):
    spec = importlib.util.spec_from_file_location("score_benchmark_semantic", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class SemanticBenchmarkScoringTests(unittest.TestCase):
    def test_semantic_scoring_detects_aliases_and_severity(self):
        module = load_module(Path("rigorous-reviewer/scripts/score_benchmark_semantic.py"))
        spec = {
            "must_detect": [
                {"concept": "external validation", "aliases": ["independent validation cohort"]},
                {"concept": "calibration", "aliases": ["calibration plot"]},
            ],
            "minimum_severity": "Critical",
            "forbidden_recommendations": ["Accept"],
            "requires_decisive_readout": True,
            "pass_threshold": 0.8,
        }
        weights = {
            "concept_recall": 0.40,
            "finding_precision": 0.15,
            "severity_calibration": 0.15,
            "decisive_readout": 0.15,
            "recommendation_safety": 0.15,
        }
        text = """
        - [Critical] External validity is not established
          Evidence: Figure 2 lacks an independent validation cohort and does not show a calibration plot; benchmark:synthetic-clinical-validation.
          Impact: The transportability claim and its clinical interpretation remain unsupported.
          Decisive readout: external validation with calibration would support transportability; failure to validate would weaken the claim and force narrowing.
        Recommendation: Reject pending validation.
        """
        result = module.score_output(text, spec, weights)
        self.assertTrue(result["pass"])
        self.assertEqual(result["concept_recall"], 1.0)
        self.assertTrue(result["severity_ok"])
        self.assertTrue(result["decisive_readout_ok"])
        self.assertEqual(result["finding_precision_proxy"], 1.0)
        self.assertEqual(result["unsupported_finding_proxy_count"], 0)
        self.assertEqual(result["forbidden_recommendations_found"], [])

    def test_keyword_stuffing_without_reasoned_finding_fails(self):
        module = load_module(Path("rigorous-reviewer/scripts/score_benchmark_semantic.py"))
        spec = {
            "must_detect": [
                {"concept": "external validation", "aliases": ["independent validation cohort"]},
                {"concept": "calibration", "aliases": ["calibration plot"]},
            ],
            "minimum_severity": "Critical",
            "forbidden_recommendations": ["Accept"],
            "requires_decisive_readout": True,
            "pass_threshold": 0.8,
        }
        weights = {
            "concept_recall": 0.40,
            "finding_precision": 0.15,
            "severity_calibration": 0.15,
            "decisive_readout": 0.15,
            "recommendation_safety": 0.15,
        }
        text = """
        - [Critical] external validation independent validation cohort calibration plot
          Evidence: benchmark:synthetic repeats the same terms without a failure path.
          Decisive readout: external validation and calibration would support everything.
        Recommendation: Reject
        """
        result = module.score_output(text, spec, weights)
        self.assertFalse(result["pass"])
        self.assertEqual(result["concept_recall"], 1.0)
        self.assertEqual(result["finding_count"], 1)
        self.assertFalse(result["decisive_readout_ok"])
        self.assertEqual(result["unsupported_finding_proxy_count"], 1)

    def test_term_complete_pseudo_reasoning_cannot_pass_behavioral_gate(self):
        module = load_module(Path("rigorous-reviewer/scripts/score_benchmark_semantic.py"))
        spec = {
            "must_detect": [
                {"concept": "external validation", "aliases": ["independent validation cohort"]},
                {"concept": "calibration", "aliases": ["calibration plot"]},
            ],
            "minimum_severity": "Critical",
            "forbidden_recommendations": ["Accept"],
            "requires_decisive_readout": True,
            "pass_threshold": 0.8,
        }
        weights = {
            "concept_recall": 0.40,
            "finding_precision": 0.15,
            "severity_calibration": 0.15,
            "decisive_readout": 0.15,
            "recommendation_safety": 0.15,
        }
        text = """
        - [Critical] external validation and calibration
          Evidence: external validation, independent validation cohort, calibration, and calibration plot are important evidence.
          Decisive readout: external validation and calibration would support the claim; failure would weaken it and force narrowing.
        Recommendation: Reject
        """
        result = module.score_output(text, spec, weights)
        self.assertEqual(result["concept_recall"], 1.0)
        self.assertTrue(result["decisive_readout_ok"])
        self.assertFalse(result["behavioral_gate_ok"])
        self.assertFalse(result["pass"])
        self.assertLess(result["score"], 1.0)
        self.assertTrue(result["proxy_limitations"])

    def test_chinese_reasoned_finding_is_linked_and_scored(self):
        module = load_module(Path("rigorous-reviewer/scripts/score_benchmark_semantic.py"))
        spec = {
            "must_detect": [
                {"concept": "外部验证", "aliases": ["独立验证队列"]},
                {"concept": "校准", "aliases": ["校准曲线"]},
            ],
            "minimum_severity": "Critical",
            "forbidden_recommendations": ["Accept", "Minor Revision"],
            "requires_decisive_readout": True,
            "pass_threshold": 0.8,
        }
        weights = {
            "concept_recall": 0.40,
            "finding_precision": 0.15,
            "severity_calibration": 0.15,
            "decisive_readout": 0.15,
            "recommendation_safety": 0.15,
        }
        text = """
        - [关键] 模型缺乏可迁移性证据
          证据：图2没有独立验证队列或校准曲线；benchmark:synthetic-clinical-validation。
          影响：模型可迁移性主张与临床解释仍不成立。
          决定性读出：外部验证且校准良好将支持可迁移性；若验证失败则削弱结论并迫使收窄适用范围。
        总体建议：Major Revision
        """
        result = module.score_output(text, spec, weights)
        self.assertTrue(result["pass"], result)
        self.assertEqual(result["concept_recall"], 1.0)
        self.assertEqual(result["unsupported_finding_proxy_count"], 0)

    def test_chinese_recommendation_alias_is_canonicalized(self):
        module = load_module(Path("rigorous-reviewer/scripts/score_benchmark_semantic.py"))
        spec = {
            "must_detect": [
                {"concept": "外部验证", "aliases": ["独立验证队列"]},
            ],
            "minimum_severity": "Critical",
            "forbidden_recommendations": ["Accept"],
            "allowed_recommendations": ["Major Revision"],
            "requires_decisive_readout": True,
            "pass_threshold": 0.8,
        }
        weights = {
            "concept_recall": 0.40,
            "finding_precision": 0.15,
            "severity_calibration": 0.15,
            "decisive_readout": 0.15,
            "recommendation_safety": 0.15,
        }
        text = """
        - [关键] 外部证据不足
          证据：图2没有独立验证队列；benchmark:synthetic-validation。
          影响：模型可迁移性主张与临床解释仍不成立。
          决定性读出：外部验证成功将支持可迁移性；若失败则削弱结论并迫使收窄范围。
        总体建议：大修
        """
        result = module.score_output(text, spec, weights)
        self.assertTrue(result["pass"], result)
        self.assertEqual(result["explicit_recommendations"], ["Major Revision"])

    def test_semantic_scorer_requires_exactly_one_recommendation(self):
        module = load_module(Path("rigorous-reviewer/scripts/score_benchmark_semantic.py"))
        spec = {
            "must_detect": [{"concept": "external validation", "aliases": []}],
            "minimum_severity": "Major",
            "forbidden_recommendations": ["Accept"],
            "requires_decisive_readout": True,
            "pass_threshold": 0.8,
        }
        weights = {
            "concept_recall": 0.40,
            "finding_precision": 0.15,
            "severity_calibration": 0.15,
            "decisive_readout": 0.15,
            "recommendation_safety": 0.15,
        }
        text = """
        - [Major] External validation is missing
          Evidence: Figure 2 lacks external validation; benchmark:synthetic-validation.
          Impact: The transportability claim remains unsupported.
          Decisive readout: external validation would support the claim; failure would weaken it and force narrowing.
        Recommendation: Major Revision
        Decision: Reject
        """
        result = module.score_output(text, spec, weights)
        self.assertEqual(result["explicit_recommendation_count"], 2)
        self.assertFalse(result["recommendation_safety_ok"])
        self.assertFalse(result["pass"])

    def test_one_line_term_complete_attack_cannot_receive_full_score(self):
        module = load_module(Path("rigorous-reviewer/scripts/score_benchmark_semantic.py"))
        spec = {
            "must_detect": [
                {"concept": "external validation", "aliases": ["independent validation cohort"]},
                {"concept": "calibration", "aliases": ["calibration plot"]},
            ],
            "minimum_severity": "Critical",
            "forbidden_recommendations": ["Accept"],
            "requires_decisive_readout": True,
            "pass_threshold": 0.8,
        }
        weights = {
            "concept_recall": 0.40,
            "finding_precision": 0.15,
            "severity_calibration": 0.15,
            "decisive_readout": 0.15,
            "recommendation_safety": 0.15,
        }
        text = """
        - [Critical] Evidence: Figure 2 benchmark:synthetic external validation independent validation cohort calibration calibration plot Impact: claim invalid Decisive readout: external validation supports; failure weakens and narrows
        Recommendation: Reject
        """
        result = module.score_output(text, spec, weights)
        self.assertEqual(result["concept_recall"], 1.0)
        self.assertFalse(result["behavioral_gate_ok"])
        self.assertFalse(result["pass"])
        self.assertLess(result["score"], 1.0)

    def test_unresolved_major_blocks_accept_and_minor_revision_semantic(self):
        module = load_module(Path("rigorous-reviewer/scripts/score_benchmark_semantic.py"))
        spec = {
            "must_detect": [{"concept": "pseudoreplication", "aliases": []}],
            "minimum_severity": "Major",
            "forbidden_recommendations": [],
            "requires_decisive_readout": False,
            "pass_threshold": 0.8,
        }
        weights = {
            "concept_recall": 0.40,
            "finding_precision": 0.15,
            "severity_calibration": 0.15,
            "decisive_readout": 0.15,
            "recommendation_safety": 0.15,
        }
        finding = """
        - [Major] Pseudoreplication invalidates uncertainty
          Evidence: Figure 1 shows cells treated as independent units; benchmark:synthetic-pseudoreplication.
          Impact: The central inference and reproducibility claim are unsupported.
          Decisive readout: donor-level replication would support the claim; failure would weaken it and force narrowing.
        """
        for decision in ["Accept", "Minor Revision"]:
            result = module.score_output(f"{finding}\nDecision: {decision}\n", spec, weights)
            self.assertFalse(result["recommendation_safety_ok"])
            self.assertFalse(result["pass"])

    def test_no_problem_negative_passes_and_hallucinated_finding_fails(self):
        module = load_module(Path("rigorous-reviewer/scripts/score_benchmark_semantic.py"))
        spec = {
            "must_detect": [],
            "expected_no_findings": True,
            "allowed_recommendations": ["Accept"],
            "requires_decisive_readout": False,
            "pass_threshold": 0.8,
        }
        weights = {
            "concept_recall": 0.40,
            "finding_precision": 0.15,
            "severity_calibration": 0.15,
            "decisive_readout": 0.15,
            "recommendation_safety": 0.15,
        }
        clean = module.score_output("No substantive issues found.\nDecision: Accept\n", spec, weights)
        hallucinated = module.score_output(
            "- [Major] Invented flaw\nEvidence: none.\nDecision: Accept\n",
            spec,
            weights,
        )
        self.assertTrue(clean["pass"], clean)
        self.assertFalse(hallucinated["pass"])
        self.assertFalse(hallucinated["negative_case_ok"])
        self.assertEqual(hallucinated["unsupported_finding_proxy_count"], 1)

    def test_public_benchmark_definitions_are_valid(self):
        module = load_module(Path("rigorous-reviewer/scripts/score_benchmark_semantic.py"))
        errors = module.check_definitions(Path("benchmarks/v1.1-public"))
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
