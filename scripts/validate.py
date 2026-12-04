#!/usr/bin/env python3
"""Validate engineering records and cross-record invariants without network access."""
import json
import pathlib
import sys

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    sys.exit("jsonschema unavailable: ask before installing dependencies")

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas/engineering.schema.json").read_text())
OWNERS = {
    "coordination": "engineering-orchestrator", "interfaces": "engineering-orchestrator",
    "integration": "engineering-orchestrator", "electrical": "electrical-engineer",
    "mechanical": "mechanical-engineer", "firmware": "firmware-engineer",
    "verification": "verification-engineer", "approvals": "human",
}


def validate(target):
    target = pathlib.Path(target).resolve()
    base = target if target.is_dir() else target.parent
    files = sorted(base.rglob("*.json")) if target.is_dir() else [target]
    records, errors = {}, []
    validator = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
    for file in files:
        if file.is_symlink():
            errors.append(f"{file}: symlink not accepted")
            continue
        try:
            data = json.loads(file.read_text())
        except (ValueError, OSError) as exc:
            errors.append(f"{file}: invalid JSON: {exc}")
            continue
        for err in validator.iter_errors(data):
            errors.append(f"{file}: schema: {err.message}")
        if not isinstance(data, dict) or not isinstance(data.get("id"), str):
            continue
        if data["id"] in records:
            errors.append(f"{file}: duplicate id {data['id']}")
        records[data["id"]] = data
        relative = file.relative_to(base).parts
        if target.is_dir() and relative and relative[0] in OWNERS:
            expected = OWNERS[relative[0]]
            if data.get("owner") != expected:
                errors.append(f"{file}: {relative[0]} records must belong to {expected}")
        if data.get("kind") == "approval":
            if data.get("owner") != "human":
                errors.append(f"{file}: only humans own approval records")
            if data.get("status") == "approved" and not (data.get("approver") and data.get("approved_at")):
                errors.append(f"{file}: approved action needs named approver and timestamp")
        if data.get("kind") == "review" and data.get("revision_count", 0) >= 2 and data.get("status") == "open":
            errors.append(f"{file}: revision limit reached; escalate")
        if data.get("kind") == "interface" and data.get("status") == "baselined":
            needed = {c["source_owner"] for c in data.get("contracts", []) if isinstance(c, dict) and "source_owner" in c}
            needed |= {c["consumer_owner"] for c in data.get("contracts", []) if isinstance(c, dict) and "consumer_owner" in c}
            if not needed.issubset(set(data.get("acknowledged_by", []))):
                errors.append(f"{file}: baselined interface lacks affected owners' acknowledgments")

    for id_, item in records.items():
        if item.get("kind") == "handoff":
            iface = records.get(item.get("interface_id"))
            if iface is None or iface.get("kind") != "interface":
                errors.append(f"{id_}: referenced interface is absent from validation set")
            if item.get("finding_id"):
                finding = records.get(item["finding_id"])
                if not finding or finding.get("kind") != "review" or finding.get("requested_owner") != item.get("owner"):
                    errors.append(f"{id_}: revision finding must request this handoff's owner")
                if not item.get("child_session_id"):
                    errors.append(f"{id_}: revision handoff needs original child session ID")
            for path in item.get("outputs", []):
                parts = pathlib.PurePosixPath(path).parts
                if not parts or parts[0] not in OWNERS or OWNERS[parts[0]] != item.get("owner") or ".." in parts:
                    errors.append(f"{id_}: output {path} is outside owner's directory")
                elif target.is_dir() and not (base / path).is_file():
                    errors.append(f"{id_}: output {path} does not exist")
        if item.get("kind") == "artifact":
            if item.get("interface_id") not in records:
                errors.append(f"{id_}: missing interface record")
            parts = pathlib.PurePosixPath(item.get("path", "")).parts
            if not parts or parts[0] not in OWNERS or OWNERS[parts[0]] != item.get("owner") or ".." in parts:
                errors.append(f"{id_}: artifact path is outside owner's directory")
        if item.get("kind") == "review":
            if item.get("artifact_id") not in records:
                errors.append(f"{id_}: missing referenced artifact or handoff")
            if item.get("status") == "resolved" and not any(e.get("status") == "pass" for e in item.get("evidence", []) if isinstance(e, dict)):
                errors.append(f"{id_}: resolved finding needs passing review evidence")
        if item.get("kind") == "task":
            for dep in item.get("dependencies", []):
                if dep not in records:
                    errors.append(f"{id_}: missing dependency {dep}")
    return files, errors


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 scripts/validate.py <workspace-directory-or-json-file>")
    checked, failures = validate(sys.argv[1])
    for failure in failures:
        print(f"FAIL: {failure}")
    print(f"Checked {len(checked)} JSON record(s): {'FAIL' if failures or not checked else 'PASS'}")
    sys.exit(1 if failures or not checked else 0)
