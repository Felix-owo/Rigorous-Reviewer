# Changelog

## v2.4.0

Behavioral contracts, strict-by-default validation, and cross-skill schema
compatibility release.

- Makes scientific checks the default for Markdown and structured JSON reports;
  retains `--strict` as a compatibility flag and adds explicit `--lenient` only
  for legacy, non-decision drafts.
- Adds `Insufficient Information` and blocks forced editorial recommendations
  when decisive manuscript material is missing.
- Adds profile-aware `claim_gate`, `manuscript_full`, and `delta_review` routing;
  the default no longer loads or runs the six-role panel without an explicit or
  risk-based escalation.
- Strengthens semantic-lite scoring by linking expected concepts to explicit
  findings, severity, bidirectional decisive readouts, evidence support, and the
  final recommendation; reports conservative finding-precision and unsupported-
  finding proxies.
- Adds adversarial keyword-stuffing, Chinese-output, no-problem negative, and
  hallucinated-finding regression coverage. No model outputs or performance
  scores are claimed for this release.
- Synchronizes the claim-readout handoff with canonical contract `1.0.0`, closes
  undeclared root/item fields, enforces source-ID uniqueness and minimum length,
  and limits extensions to reviewer-specific namespaces.
- Gives the Rigorous Reviewer issue schema a domain-specific stable URN and adds
  local `$defs`, `const`, `additionalProperties`, and `uniqueItems` support to the
  portable structured-review linter.
- Separates installed-package self-validation from repository-only release
  checks and verifies copied package artifacts without repository metadata.
- Normalizes English and Chinese recommendation labels without allowing
  cross-line rationale prose to masquerade as the selected decision; draft and
  partial/missing-material contracts now share one final-decision gate. Exactly
  one recommendation is allowed, and unresolved Critical/Major findings block
  Accept and Minor Revision.
- Adds a profile-aware structured `delta_review_trace`, a compact Markdown delta
  trace template, disjoint exact prior-finding partitioning, and reproducible
  per-profile resource/character budgets calculated from all required resources
  plus the largest allowed optional resources.
- Pins the canonical handoff schema SHA-256 inside package and release checks,
  requires the bundled canonical checker, and marks lenient outputs
  `decision_eligible=false`.
- Adds a term-complete pseudo-reasoning adversarial benchmark gate and explicitly
  requires finding-linked severity, evidence with stable source/artifact handle,
  implication, and decisive test. Semantic-lite results remain lexical/structural
  regression proxies that require expert adjudication.
- Rejects empty, placeholder, unknown, or `TBD` decisive-material entries and
  expands installed-package dependency-closure checks for linter schemas,
  checkers, templates, and regression fixtures.

## v2.3.1

Validation hardening patch.

- Adds a real pre-review contract regression fixture and unit coverage for `check_review_contract.py`.
- Adds `check_claim_strength_fixture.py` and wires the claim-strength fixture into CI.
- Machine-enforces Critical/Major issue traceability against `claim_maturity_gate` and `evidence_ledger` in strict structured-review linting.
- Adds explicit Assumption Ledger fields to the Markdown report template and structured JSON schema.
- Replaces synthetic fake DOI handles with non-citation `benchmark:rr.synthetic.*` identifiers.
- Tightens benchmark recommendation parsing so negated phrases such as "do not Accept" are not counted as an Accept recommendation.
- Expands release metadata drift checks for docs, leaderboard, agent metadata, validation report, and claim-strength fixtures.
- Adds Python 3.13 to the GitHub Actions validation matrix.

## v2.3.0

- Clean replacement release built from the validated v2.1.3 baseline to avoid schema/validator drift introduced by partial hotfixes.
- Switches repository and skill metadata license to MPL-2.0.
- Adds scoped agent-behavior, issue-traceability, and final-verification reference modules.
- Synchronizes README, Chinese README, docs, benchmarks, templates, fixtures, pyproject metadata, and release metadata checks.
- Preserves the v2.1.3 strict Markdown validator, rich structured-review schema, strict JSON linter, benchmark validators, trigger overlay system, and unit-test suite.

## v2.1.3

- Adds Agent Skill package compliance checks for version consistency across
  `SKILL.md`, templates, and regression fixtures.
- Adds regression fixtures for the pre-review contract, claim-maturity gate, and
  cross-skill claim-readout handoff introduced after v2.1.0.
- Updates CI-facing validation so installability checks also execute the
  package version consistency gate.

## v2.1.0

- Expands `references/external_scientific_skills_bridge.md` into a general companion capability bridge covering K-Dense, official Life Science Research, bioinformatics, simulation, writing/output, design, and software-engineering companions.
- Adds optional structured `external_companion_evidence` schema support and strict linter checks so companion outputs must retain concrete source, database, repository, accession, or standard identifiers.
- Adds lookup-only negative routing terms and evidence-review weak triggers for database-backed, omics, variant, drug-target, and code-artifact review requests.
- Updates README companion ecosystem guidance, install links, benchmark metadata, and installability checks for the v2.1.0 release.

## v2.0.2

- Fixes the trigger keyword portability test so CI uses a cross-platform temporary directory instead of the macOS-only `/private/tmp` path.
- Supersedes v2.0.1, whose code changes were valid locally but whose CI test fixture was not portable to Ubuntu runners.

## v2.0.1

- Fixes `apply_trigger_keywords.py` so its default trigger registry follows the provided `SKILL.md` path and works from any current working directory.
- Adds bilingual Markdown issue-label validation and avoids false placeholder failures on mathematical comparison text.
- Adds strict structured-review linting for source IDs, evidence-ledger linkage, decisive-readout logic, external evidence handles, and unsafe recommendations with unresolved Critical issues.
- Reduces activation-time resource loading by moving rubric and templates to phase-gated loading.
- Updates CI, docs, tests, and benchmark metadata for the stricter validation path.

## v2.0.0

- Adds host-neutral English/Chinese trigger routing in `SKILL.md`, `references/trigger_keywords.md`, and `templates/trigger_keywords.json`.
- Replaces the older MCP capability note with a stricter `references/mcp_tool_use_policy.md` that keeps MCP tools as evidence-gathering helpers, not reviewer decision-makers.
- Adds public-source benchmark track `benchmarks/v1.1-public/` and deterministic semantic-lite scorer.
- Adds installable skill smoke checks, compatibility documentation, security policy, and contribution rules.
- Expands CI to validate Python 3.10, 3.11, and 3.12 with JSON, installability, trigger, fixture, schema, benchmark, and unit-test checks.

## v1.9.0

- Added schema-backed structured review validation, Markdown review fixtures, golden-output fixtures, and synthetic benchmark definitions.
- Added top-journal issue-block standards, reviewer-panel protocol, calibration protocol, and red-line failure-mode playbook.
