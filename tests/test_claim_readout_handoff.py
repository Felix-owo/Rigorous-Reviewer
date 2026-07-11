import copy
import importlib.util
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "rigorous-reviewer" / "scripts" / "check_claim_readout_handoff.py"
FIXTURE = (
    ROOT
    / "rigorous-reviewer"
    / "examples"
    / "regression_fixtures"
    / "handoff_weak_protocol_claim.json"
)
SCHEMA = ROOT / "rigorous-reviewer" / "schemas" / "claim_readout_handoff.schema.json"
ISSUE_SCHEMA = ROOT / "rigorous-reviewer" / "schemas" / "issue.schema.json"


def load_module(path: Path):
    spec = importlib.util.spec_from_file_location("check_claim_readout_handoff", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class ClaimReadoutHandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_module(CHECKER)
        cls.valid = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_fixture_matches_v1_contract(self):
        self.assertEqual(self.module.validate(copy.deepcopy(self.valid)), [])
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["contract_version"]["const"], "1.0.0")
        self.assertFalse(schema["additionalProperties"])
        self.assertFalse(schema["properties"]["claim_readout_map"]["items"]["additionalProperties"])
        self.assertTrue(
            schema["properties"]["claim_readout_map"]["items"]["properties"]["source_ids"]["uniqueItems"]
        )

    def test_wrong_contract_version_is_rejected(self):
        data = copy.deepcopy(self.valid)
        data["contract_version"] = "0.9.0"
        errors = self.module.validate(data)
        self.assertIn("contract_version must equal 1.0.0", errors)

    def test_extra_root_and_item_fields_are_rejected(self):
        data = copy.deepcopy(self.valid)
        data["unexpected_root"] = True
        data["claim_readout_map"][0]["unexpected_item"] = True
        errors = self.module.validate(data)
        self.assertTrue(any("handoff has unsupported fields" in error for error in errors))
        self.assertTrue(any("claim_readout_map[0] has unsupported fields" in error for error in errors))

    def test_duplicate_source_ids_are_rejected(self):
        data = copy.deepcopy(self.valid)
        data["claim_readout_map"][0]["source_ids"] = ["S1", "S1"]
        errors = self.module.validate(data)
        self.assertTrue(any("must contain unique values" in error for error in errors))

    def test_source_ids_are_non_empty_and_have_minimum_length(self):
        empty = copy.deepcopy(self.valid)
        empty["claim_readout_map"][0]["source_ids"] = []
        short = copy.deepcopy(self.valid)
        short["claim_readout_map"][0]["source_ids"] = ["X"]
        self.assertTrue(any("non-empty array" in error for error in self.module.validate(empty)))
        self.assertTrue(any("at least 2 characters" in error for error in self.module.validate(short)))

    def test_extensions_are_namespaced_and_finite(self):
        valid = copy.deepcopy(self.valid)
        valid["extensions"] = {
            "rigorous_reviewer": {
                "source_record_ids": ["S1", "S2"],
                "notes": "Validated against the claim evidence ledger.",
            }
        }
        self.assertEqual(self.module.validate(valid), [])

        invalid = copy.deepcopy(valid)
        invalid["extensions"]["unscoped"] = {"notes": "not allowed"}
        invalid["extensions"]["rigorous_reviewer"]["arbitrary"] = True
        errors = self.module.validate(invalid)
        self.assertTrue(any("extensions has unsupported fields" in error for error in errors))
        self.assertTrue(any("extensions.rigorous_reviewer has unsupported fields" in error for error in errors))

    def test_issue_schema_uses_rigorous_reviewer_urn(self):
        schema = json.loads(ISSUE_SCHEMA.read_text(encoding="utf-8"))
        self.assertEqual(
            schema["$id"],
            "urn:felix-research:rigorous-reviewer:schema:issue:1.0.0",
        )


if __name__ == "__main__":
    unittest.main()
