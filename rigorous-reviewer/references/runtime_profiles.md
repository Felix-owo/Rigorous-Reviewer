# Runtime Profiles

Select one profile before loading review resources. Profiles change scope and
context cost, never evidence, traceability, severity, or validation standards.
The machine-readable routes and ceilings in `runtime_profiles.json` are
authoritative and release-checked. The checker counts every required resource
plus the largest `max_optional_resources` entries in that profile's explicit
optional allowlist; the sum must fit the UTF-8 character ceiling. If a live route
would exceed the same ceiling, record the escalation reason and move to the next
appropriate profile instead of silently widening context.

| Profile | Required resources | Maximum optional resources | Worst-case character ceiling |
| --- | ---: | ---: | ---: |
| `claim_gate` | 8 | 2 | 48,000 |
| `manuscript_full` | 20 | 4 | 145,000 |
| `delta_review` | 9 | 2 | 49,000 |

## `claim_gate` — default

Use for a central claim, ANL-to-SUM gate, abstract, figure-level decision, or
bounded scientific question. Run one integrated pass that reconstructs the
claim, checks the strongest alternative explanation, links findings to evidence,
and returns the smallest decision-changing readout.

Load:

- `reviewer_rigor_contract.md`
- `agent_behavior_core.md`
- `rubric.json` and `claim_maturity_gate.md`
- `pre_review_contract_protocol.md`
- `final_verification_contract.md` before return

Load at most two allowlisted optional resources, normally the issue-traceability
reference plus the single domain, handoff, figure, evidence-isolation, venue, or
language reference that can change the bounded decision.

Do not load the six-role panel, full report template, broad literature mapping,
or every domain standard unless an escalation condition applies.

## `manuscript_full` — explicit or risk-escalated

Use when the user asks for a full manuscript/referee report or journal decision,
or when the artifact has multiple central claims and at least one of these risks:
clinical/safety/ethics impact, contradictory evidence that can reverse the
decision, a cross-domain bridge central to the paper, or several interacting
Critical/Major candidates that a single pass cannot resolve.

Load the 20 required resources recorded in `runtime_profiles.json`, including the
reviewer panel, failure-mode playbook, calibration, article-specific literature
mapping, output standards, full templates, domain standards, evidence isolation,
and pre-review contract. Add at most four allowlisted conditional resources such
as figure, handoff, MCP/companion, language, phase-boundary, or revision-response
guidance. Six independent role passes belong here, not in the default profile.

## `delta_review` — changed evidence only

Use when a prior review and locked contract are available and the user supplies a
revision, diff, new result, or response. Load the prior unresolved finding IDs,
the changed artifact, relevant evidence-ledger rows, and the contract thresholds.
Re-evaluate only affected claims; carry forward untouched open findings by ID.
Use `templates/delta_review_trace_template.md`; every prior open finding ID must
be classified exactly once as resolved, carried forward unchanged, or stale,
all four outcome lists must be mutually exclusive, and new findings must receive
new stable IDs. `Changed artifacts`, `Affected claim IDs`, and `Evidence delta`
cannot be `none`. Structured outputs must populate
`delta_review_trace` in `schemas/review_report.schema.json`.
Escalate to `manuscript_full` only if the change introduces a new central claim,
invalidates the old contract, or creates a new high-risk bridge.

## Missing material and escalation

Missing decisive material does not itself trigger a larger profile. Mark the
contract `partial_material_contract`, identify the missing artifacts, and use
`Insufficient Information` when an editorial recommendation cannot be supported.
Never infer missing methods, data, figures, or results.

Record the selected profile and any escalation reason. Resource/file/source/tool
counts are token and call proxies; show them only when diagnostics are requested.
