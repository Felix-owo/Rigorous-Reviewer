import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


def load_module(path: Path):
    spec = importlib.util.spec_from_file_location("check_installable_skill", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class InstallableSkillTests(unittest.TestCase):
    def test_frontmatter_parser_accepts_standard_skill_md(self):
        module = load_module(Path("rigorous-reviewer/scripts/check_installable_skill.py"))
        text = """---\nname: rigorous-reviewer\ndescription: Use this skill to review manuscript claim evidence novelty and reproducibility.\n---\n# Body\n"""
        metadata = module.parse_frontmatter(text)
        self.assertEqual(metadata["name"], "rigorous-reviewer")
        self.assertIn("manuscript", metadata["description"])

    def test_copied_package_self_validates_without_repository_files(self):
        source = Path("rigorous-reviewer").resolve()
        with tempfile.TemporaryDirectory() as tmpdir:
            artifact = Path(tmpdir) / "installed-rigorous-reviewer"
            shutil.copytree(source, artifact)
            checker = artifact / "scripts" / "check_installable_skill.py"
            result = subprocess.run(
                [sys.executable, "-S", str(checker), "--package-dir", str(artifact)],
                cwd=tmpdir,
                text=True,
                capture_output=True,
            )
            release_result = subprocess.run(
                [sys.executable, "-S", str(artifact / "scripts" / "check_release_metadata.py")],
                cwd=tmpdir,
                text=True,
                capture_output=True,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(release_result.returncode, 2)
        self.assertIn("requires a repository checkout", release_result.stderr)

    def test_canonical_handoff_schema_and_checker_are_package_gates(self):
        module = load_module(Path("rigorous-reviewer/scripts/check_installable_skill.py"))
        source = Path("rigorous-reviewer").resolve()
        schema = source / "schemas" / "claim_readout_handoff.schema.json"
        self.assertEqual(
            hashlib.sha256(schema.read_bytes()).hexdigest(),
            module.CANONICAL_HANDOFF_SHA256,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            artifact = Path(tmpdir) / "installed-rigorous-reviewer"
            shutil.copytree(source, artifact)
            (artifact / "scripts" / "check_claim_readout_handoff.py").unlink()
            missing_checker = module.validate_package(artifact)
            shutil.copy2(
                source / "scripts" / "check_claim_readout_handoff.py",
                artifact / "scripts" / "check_claim_readout_handoff.py",
            )
            handoff_schema = artifact / "schemas" / "claim_readout_handoff.schema.json"
            handoff_schema.write_text("{}\n", encoding="utf-8")
            wrong_hash = module.validate_package(artifact)
        self.assertTrue(any("check_claim_readout_handoff.py" in error for error in missing_checker))
        self.assertTrue(any("canonical SHA-256" in error for error in wrong_hash))

    def test_runtime_profile_resource_and_character_budgets_are_reproducible(self):
        module = load_module(Path("rigorous-reviewer/scripts/check_installable_skill.py"))
        source = Path("rigorous-reviewer").resolve()
        self.assertEqual(module.validate_package(source), [])
        with tempfile.TemporaryDirectory() as tmpdir:
            artifact = Path(tmpdir) / "installed-rigorous-reviewer"
            shutil.copytree(source, artifact)
            contract_path = artifact / "references" / "runtime_profiles.json"
            contract = json.loads(contract_path.read_text(encoding="utf-8"))
            contract["profiles"]["claim_gate"]["max_loaded_characters"] = 1
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            errors = module.validate_package(artifact)
        self.assertTrue(any("exceeding max_loaded_characters=1" in error for error in errors))

    def test_runtime_profile_budget_includes_largest_allowed_optional_resources(self):
        module = load_module(Path("rigorous-reviewer/scripts/check_installable_skill.py"))
        source = Path("rigorous-reviewer").resolve()
        with tempfile.TemporaryDirectory() as tmpdir:
            artifact = Path(tmpdir) / "installed-rigorous-reviewer"
            shutil.copytree(source, artifact)
            contract_path = artifact / "references" / "runtime_profiles.json"
            contract = json.loads(contract_path.read_text(encoding="utf-8"))
            contract["profiles"]["claim_gate"]["max_loaded_characters"] = 999999
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            required = contract["profiles"]["claim_gate"]["required_resources"]
            required_characters = sum(
                len((artifact / resource).read_text(encoding="utf-8")) for resource in required
            )
            contract["profiles"]["claim_gate"]["max_loaded_characters"] = (
                required_characters + 100
            )
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            errors = module.validate_package(artifact)
        self.assertTrue(
            any("required +" in error and "optional" in error for error in errors),
            errors,
        )

    def test_installable_dependency_closure_rejects_missing_linter_assets(self):
        module = load_module(Path("rigorous-reviewer/scripts/check_installable_skill.py"))
        source = Path("rigorous-reviewer").resolve()
        closure = [
            "scripts/check_review_contract.py",
            "scripts/check_claim_readout_handoff.py",
            "schemas/score.schema.json",
            "schemas/review_contract.schema.json",
            "schemas/issue.schema.json",
            "schemas/evidence_ledger.schema.json",
            "schemas/external_companion_evidence.schema.json",
            "schemas/claim_readout_handoff.schema.json",
            "templates/review_contract_template.json",
            "templates/review_report_template.md",
            "templates/delta_review_trace_template.md",
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            for index, relative in enumerate(closure):
                artifact = Path(tmpdir) / f"artifact-{index}"
                shutil.copytree(source, artifact)
                (artifact / relative).unlink()
                errors = module.validate_package(artifact)
                self.assertTrue(
                    any(relative in error for error in errors),
                    f"{relative} was not closed over: {errors}",
                )

    def test_runtime_profiles_keep_full_panel_out_of_default_route(self):
        skill = Path("rigorous-reviewer/SKILL.md").read_text(encoding="utf-8")
        profiles = Path("rigorous-reviewer/references/runtime_profiles.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("Default to the bounded `claim_gate`", skill)
        self.assertIn("Run reviewer-panel passes only when routed", skill)
        for profile in ["claim_gate", "manuscript_full", "delta_review"]:
            self.assertIn(f"`{profile}`", profiles)


if __name__ == "__main__":
    unittest.main()
