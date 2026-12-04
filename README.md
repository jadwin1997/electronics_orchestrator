# Modular engineering agents for OpenCode V2

Project-local setup for OpenCode **v2.2.0**. Nothing here changes user/global configuration or installs CAD toolchains. Official references: [config](https://opencode.ai/v2/docs/config), [agents](https://opencode.ai/v2/docs/agents), [skills](https://opencode.ai/v2/docs/skills), [permissions](https://opencode.ai/v2/docs/permissions), [tools/subagents](https://opencode.ai/v2/docs/tools#subagent).

## Start

From this directory, run `opencode` and select `engineering-orchestrator` if it is not already selected. Describe the engineering requirements, target toolchains, constraints and desired deliverables. Start with a request such as:

> Create a new project `workspaces/sensor-node` with requirements and interface proposals. Delegate circuit and enclosure feasibility to independent specialists; ask verification to review their handoffs. Do not fabricate, purchase, flash or deploy anything. Track each subagent session ID and show me unresolved assumptions.

The default and individual models are set in `opencode.jsonc` and `.opencode/agents/*.md` respectively. Current assignments use already-listed OpenAI model IDs; change any agent's `model:` frontmatter independently to an available `provider/model` (or remove it to inherit the parent's selected model). `opencode models` or `/models` shows what this project can use. OpenAI models may incur charges; inspect your account terms. Free `opencode/*` models can be substituted if their tool-calling capabilities are adequate. No credentials are committed here.

## Layout and responsibility

```text
opencode.jsonc                 # default model, primary agent and shared permissions
AGENTS.md                      # rules for all agents
.opencode/agents/              # orchestration and discipline responsibilities/models
.opencode/skills/              # task-specific methods and portable templates
schemas/engineering.schema.json # versioned record contract
scripts/validate.py            # schema and cross-record invariants
scripts/test_validation.py     # deterministic negative/positive tests
examples/demo/                 # simulated handoff/review/revision (NOT a physical design)
workspaces/<project-id>/
  coordination/                # orchestrator assignments, child session IDs
  interfaces/                  # orchestrator-owned versioned baselines
  electrical/                  # electrical source, manifest and handoffs
  mechanical/                  # CAD source, exports and handoffs
  firmware/                    # firmware, tests and handoffs
  integration/                 # orchestrator integration summary
  verification/                # independent review findings
  approvals/                   # human-owned decisions only
```

Add new specialist teams by defining new agents, skills and owned artifact directories; extend the schema/owner map rather than changing the delegation pattern. Files in each project directory are shared across child sessions. One owner writes each artifact. Other roles raise review findings and request revisions instead of editing it directly. Agent-specific edit rules enforce their owned project directories; the built-in `build` agent is **not** restricted by these role rules. Shell execution requires approval, but its host authority means permissions are not a sandbox. Restrict access at the OS/container level if adversarial isolation is needed.

## Workflow

1. Orchestrator records tasks with dependencies and acceptance criteria; specialists propose or acknowledge explicit units and interface values. An interface becomes `baselined` only after affected owners acknowledge it.
2. Start independent child sessions in parallel if outputs do not conflict. Start dependent work only after required interfaces are stable. Record `sessionID` from the subagent tool in the task/coordination record.
3. Specialists load the relevant technical skill plus `engineering-handoff`, write owned artifacts and handoffs, and state whether each check passed, failed, or was not run.
4. Verification independently reviews inputs against the same interface revision and writes findings under `verification/`. Orchestrator resumes the **same specialist child** by passing its `sessionID` to the subagent tool with the finding and expected correction. Count revisions; after two unsuccessful rounds mark `escalated` and request human direction.
5. Validate the whole project: `python3 scripts/validate.py workspaces/<project-id>`. A passing record validator checks structure and references, **not electrical safety or manufacturability**.
6. Stop at fabrication, purchasing and deployment. A human must explicitly approve the particular action and scope; only a human writes the named, timestamped approved record under `approvals/`. A pending record never grants permission.

## Reproducible demonstration

Run `python3 scripts/validate.py examples/demo` and `python3 -m unittest discover -s scripts -p 'test_*.py'`. The validator uses Python's `jsonschema` package if it is already installed; if unavailable, request approval before installing it. The fixture illustrates an orchestrator assignment, an electrical handoff, an independent verification finding, a revised handoff targeting the same *example* child session ID, and pending fabrication approval. These are **synthetic records**, not evidence that an actual model was delegated, resumed, or ran an engineering check.

For a live multi-agent smoke test, after confirming model costs/availability:

```sh
opencode run --agent engineering-orchestrator "Delegate to electrical-engineer to review examples/demo/interfaces/interface.json without changing files; then delegate to verification-engineer to independently critique the electrical report; resume the original electrical child session with one review finding using its returned sessionID. Report actual session IDs, outcomes and any failures. Do not claim that fixture IDs are real, and do not fabricate, purchase or deploy."
```

Live child sessions run in the background and may outlast the initiating CLI turn. Confirm child reports in the OpenCode session before treating a live smoke test as complete. This command can consume paid model tokens. A read-only live test using these roles has also been recorded in `examples/live-smoke.md`.

Configuration discovery check: `opencode --standalone api get /api/agent` (the response includes prompts; do not share it unredacted). Use `opencode --standalone api get /api/model/default` to check the default model; live skill loading is demonstrated by the smoke test. In this directory, the shared service's bare `opencode api` resolved a different location; `--standalone` was used for project-scoped checks. Config and agents reload on save; `/reload` forces a full reload if needed.
