# Electronics Agent Orchestrator for OpenCode V2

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
scripts/flow.py                # project-local execution gate and JSON summaries
orchestration.json             # run limits and allowlisted verification commands
examples/demo/                 # simulated handoff/review/revision (NOT a physical design)
workspaces/<project-id>/
  coordination/                # orchestrator assignments, child session IDs
    <run>.flow                 # controller state (JSON in a non-record extension)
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

Use `python3 scripts/flow.py <project-id> <run> <command> ...` for new runs in an existing `workspaces/<project-id>/` directory. Example (the named output and acceptance criterion are illustrative, not verified design):

```sh
python3 scripts/flow.py sensor-node prototype init
python3 scripts/flow.py sensor-node prototype add firmware --owner firmware-engineer --output firmware/main.cpp --acceptance 'compiles for target board' --check validator-tests
python3 scripts/flow.py sensor-node prototype advance planning
python3 scripts/flow.py sensor-node prototype advance implementation
python3 scripts/flow.py sensor-node prototype claim firmware
# Launch child with concise task context, then bind the real returned session ID:
python3 scripts/flow.py sensor-node prototype bind firmware ses_EXAMPLE
python3 scripts/flow.py sensor-node prototype submit firmware
python3 scripts/flow.py sensor-node prototype advance verification
python3 scripts/flow.py sensor-node prototype check firmware validator-tests
python3 scripts/flow.py sensor-node prototype advance acceptance
python3 scripts/flow.py sensor-node prototype status
```

`claim` reserves budget **before** launching a child; `bind` stores its returned ID; `submit` requires an owned output changed since the baseline and all dependencies to be verified before claiming. Assign meaningful project-specific checks in `orchestration.json` before the run: the example `validator-tests` check only tests this repository and **does not compile firmware**. `check` executes only allowlisted non-deployment commands with captured diagnostics. Run all assigned checks, then `advance correction` once to group failures; use `advance implementation`, `claim <task> --session <original-ID>` and correct the artifact. After all deliverables are verified, `advance acceptance` is a stop for product-owner review, **not** a human acceptance action. Pending tasks can follow a verified dependency using `advance implementation` from verification. A missing check tool blocks the task and must be reported; it is not a pass.

Keep authoritative interfaces in `interfaces/`, with a single orchestrator modification owner and explicit version. Affected specialists read them directly and acknowledge material changes before baselining. Existing schema records and handoffs remain available for traceable work; avoid generating redundant narrative records. Validate JSON engineering records with `python3 scripts/validate.py workspaces/<project-id>`; this checks structure, **not** electrical safety, physical functionality or manufacturability. Only a human can authorize purchasing, fabrication or deployment through a named approved record under `approvals/`; a pending record is not approval.

`orchestration.json` contains initial experimental targets (120 reported steps, 8 reserved child invocations, 2 planning passes, 2 correction rounds, 10% planning tokens if a total token cap is configured). The controller enforces transitions, file scopes, checks, revision and invocation counts **for commands routed through it**. Report usage explicitly using `usage --role <agent> --phase <phase> --steps N --input N --output N --cached N`; `status` emits a machine-readable summary with reported usage and limitations. OpenCode calls and provider tokens are not automatically intercepted, and targets for administrative ratios, model routing, costs, first-artifact timing and project-quality outcomes are not hard-enforced. Hash changes are only proxies for modifications; checks must actually cover acceptance criteria. Report overages and constraints instead of treating missing telemetry as zero. The prior buzzer statistics mix setup and project work and are only an approximate comparison baseline.

## Reproducible demonstration

Run `python3 scripts/validate.py examples/demo` and `python3 -m unittest discover -s scripts -p 'test_*.py'`. The validator uses Python's `jsonschema` package if it is already installed; if unavailable, request approval before installing it. The fixture illustrates an orchestrator assignment, an electrical handoff, an independent verification finding, a revised handoff targeting the same *example* child session ID, and pending fabrication approval. These are **synthetic records**, not evidence that an actual model was delegated, resumed, or ran an engineering check.

For a live multi-agent smoke test, after confirming model costs/availability:

```sh
opencode run --agent engineering-orchestrator "Delegate to electrical-engineer to review examples/demo/interfaces/interface.json without changing files; then delegate to verification-engineer to independently critique the electrical report; resume the original electrical child session with one review finding using its returned sessionID. Report actual session IDs, outcomes and any failures. Do not claim that fixture IDs are real, and do not fabricate, purchase or deploy."
```

Live child sessions run in the background and may outlast the initiating CLI turn. Confirm child reports in the OpenCode session before treating a live smoke test as complete. This command can consume paid model tokens. A read-only live test using these roles has also been recorded in `examples/live-smoke.md`.

Configuration discovery check: `opencode --standalone api get /api/agent` (the response includes prompts; do not share it unredacted). Use `opencode --standalone api get /api/model/default` to check the default model; live skill loading is demonstrated by the smoke test. In this directory, the shared service's bare `opencode api` resolved a different location; `--standalone` was used for project-scoped checks. Config and agents reload on save; `/reload` forces a full reload if needed.
