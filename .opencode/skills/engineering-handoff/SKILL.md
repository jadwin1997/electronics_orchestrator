---
name: Engineering Handoff
description: Structure engineering tasks, interface acknowledgments, deliverable manifests and revision requests between owners
---

Use `references/handoff-checklist.md` and `templates/handoff.json` from this skill directory. Create one handoff per revision, with input/output paths, units, assumptions, evidence, open risks and owner. Schema is in project `schemas/engineering.schema.json`. Run `python3 scripts/validate.py <workspace-or-file>`; do not declare success unless it passes. For revisions, include the original child `sessionID`, review finding ID and revision count in the orchestrator's assignment. The originator edits only their own deliverables.
