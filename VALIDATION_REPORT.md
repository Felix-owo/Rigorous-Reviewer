# Validation Report for Rigorous Reviewer v2.4.0

This local release candidate advances the validated v2.3.1 package with
strict-by-default scientific validation, profile-aware review scope, stronger
behavioral benchmark proxies, and canonical cross-skill handoff compatibility.

## Included release targets

- Strict-by-default Markdown and structured JSON validators with explicit
  `--lenient` compatibility mode that emits `decision_eligible=false`.
- English/Chinese recommendation aliases plus `Insufficient Information` for
  aligned partial-contract and missing-decisive-material states; exactly one
  decision is allowed and unresolved Critical/Major issues block Accept/Minor.
- `claim_gate`, `manuscript_full`, and machine-auditable `delta_review` runtime
  profiles with disjoint exact finding partitions and release-checked
  required-plus-largest-optional loaded-character ceilings.
- Finding-linked semantic-lite scorer with conservative precision and unsupported-
  finding proxies; a finding needs separate evidence, implication, decisive-test,
  and stable source/artifact anatomy. Adversarial, Chinese, and no-problem
  negative tests are included.
- Canonical claim-readout handoff contract `1.0.0`, strict checker, and
  domain-specific Rigorous Reviewer issue-schema URN.
- Installed-package self-validation separated from repository release checks.

The bundled claim-readout schema is expected to be byte-identical to
`felix-research-codex/contracts/claim-readout-handoff-v1.schema.json`; the local
release-candidate validation hash is
`3bf5e477c9a9c745eb3e238adc235754710aa4bf1ac22800550f1bbc2002eeb0`.

## Local validation chain

```bash
python -m py_compile rigorous-reviewer/scripts/*.py
python rigorous-reviewer/scripts/check_installable_skill.py --package-dir rigorous-reviewer
python rigorous-reviewer/scripts/check_version_consistency.py
python rigorous-reviewer/scripts/run_regression_fixtures.py
python rigorous-reviewer/scripts/apply_trigger_keywords.py --skill-md rigorous-reviewer/SKILL.md --check
python rigorous-reviewer/scripts/validate_review_report.py tests/fixtures/markdown/valid_review.md
python rigorous-reviewer/scripts/validate_review_report.py rigorous-reviewer/examples/full_review_example.md
python rigorous-reviewer/scripts/lint_structured_review.py tests/fixtures/json/valid_structured_review.json
python rigorous-reviewer/scripts/check_release_metadata.py
python rigorous-reviewer/scripts/check_claim_strength_fixture.py benchmarks/fixtures/claim_strength_fixture.json
python rigorous-reviewer/scripts/score_benchmark.py --benchmark-root benchmarks/v1.0
python rigorous-reviewer/scripts/score_benchmark_semantic.py --benchmark-root benchmarks/v1.1-public
python -m unittest discover -s tests
```

## Local validation outcome

On 2026-07-11, all 77 unit tests passed. JSON parsing, Python compilation,
isolated installed-package validation, version and release consistency, bundled
regression fixtures, trigger overlay, Markdown and structured JSON reports,
claim-strength fixture, both benchmark-definition tracks, canonical schema/checker
hash, dependency-closure deletion tests, exact delta-set tests, worst-case optional
profile budget checks, targeted Ruff checks for the new implementation, and
`git diff --check` all passed locally. The test matrix targets Python 3.10-3.13.

## Interpretation boundary

The deterministic benchmark definitions and scorer regression tests are
validated. Model outputs have not been scored for v2.4.0, so no model accuracy,
mean score, pass rate, or scientific-performance improvement is claimed.

## Release note

The files are prepared locally as `v2.4.0`. A release tag, commit, push, or
publication remains a separate approval-gated action.
