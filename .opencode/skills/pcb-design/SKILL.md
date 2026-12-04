---
name: PCB Design and Verification
description: Plan PCB stackup, layout, DRC, fabrication outputs and independent board checks
---

Check schematic-to-board net equivalence, connector orientation, footprints, keepouts, board outline and mounting-hole coordinate system. Record stackup, trace/clearance assumptions, return paths, thermal and assembly constraints. Run ERC/DRC and inspect outputs only if CAD tools are present; mark unsupported checks `not-run`. Fabrication outputs are review artifacts only until explicit human fabrication approval. Handoff via `engineering-handoff` with versioned files and outstanding warnings.
