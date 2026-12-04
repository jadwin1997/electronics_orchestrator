---
name: Systems Integration and Verification
description: Integrate independent discipline deliverables and review interface compliance with deterministic evidence
---

Compare artifacts against the *same* baselined interface revision, verify ownership and handoffs with `python3 scripts/validate.py <workspace>`. Check mechanical envelope versus PCB outline, power/pin budgets versus firmware usage, test coverage, unresolved findings, and approval state. Generate reproducible findings with severity and expected correction, not guessed validation results. Use `templates/review.json` to start a review. Resume the owning child for each correction; maximum two revisions per finding before human escalation. Never declare fabrication, purchasing, or deployment approved from a pending request.
