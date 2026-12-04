# Engineering collaboration contract

This workspace uses OpenCode V2 agents in `.opencode/agents/` and reusable workflows in `.opencode/skills/`. Read `README.md` and load the relevant skill before engineering work. Never treat an example as a verified physical design.

- The orchestrator owns coordination and integration, delegates discipline work, and tracks child `sessionID`s. The electrical, mechanical, and firmware agents own only their respective deliverables; verification owns independent findings, not design fixes.
- Place a project's shared records under `workspaces/<project-id>/`: `coordination/`, `interfaces/`, `electrical/`, `mechanical/`, `firmware/`, `integration/`, `verification/`, `approvals/`. The example under `examples/` is a deterministic fixture, not an actual design.
- Every artifact has exactly one owner. Do not edit another owner's records: create a finding or revision request for the owner. Interfaces are owned by the orchestrator, proposed by specialists, and baselined only after the affected owners acknowledge them. Refer to the schema and validator in `schemas/` and `scripts/`.
- Every handoff names inputs, outputs, units, assumptions, evidence, and outstanding risks. Prefer measured or reproducible checks; distinguish calculations, simulations, and physical tests. Never invent tool output, performance numbers, compliance, or completed tests.
- Independent tasks may run in parallel; interface dependencies and integration gates are sequential. For each finding, resume the original specialist child session using its `sessionID`, with a focused revision request. At most two revisions per finding; if still open, stop and escalate to the user. Never silently close a finding.
- Fabrication, component purchasing, and firmware/hardware deployment require an explicit human approval recorded by a human in `approvals/`. A request or pending record is not approval. Do not run commands that fabricate, order, publish, flash, or deploy without that approval. Permissions are defense in depth, not a substitute for the human gate.
- Make model choices in each agent's Markdown frontmatter, not in skills. Never store credentials in this workspace.
