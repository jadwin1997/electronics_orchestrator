"""Deterministic tests for the shared exchange contract; no model calls."""
import copy
import json
import pathlib
import tempfile
import unittest

from validate import ROOT, validate


class ContractTest(unittest.TestCase):
    def test_demo_handoff_review_revision_pending_gate(self):
        files, failures = validate(ROOT / "examples/demo")
        self.assertEqual(failures, [])
        self.assertEqual(len(files), 7)
        records = {json.loads(f.read_text())["id"]: json.loads(f.read_text()) for f in files}
        self.assertEqual(records["review-led-v1"]["requested_owner"], "electrical-engineer")
        self.assertEqual(records["handoff-led-v2"]["finding_id"], "review-led-v1")
        self.assertEqual(records["handoff-led-v2"]["child_session_id"], records["task-led-example"]["child_session_id"])
        self.assertEqual(records["approval-demo-1"]["status"], "pending")

    def test_bad_owner_and_false_approval_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "approvals" / "false.json"
            path.parent.mkdir()
            fixture = {"kind": "approval", "id": "approval-false-1", "project": "demo", "owner": "engineering-orchestrator", "revision": 1, "action": "purchasing", "status": "approved", "scope": "parts"}
            path.write_text(json.dumps(fixture))
            _, errors = validate(tmp)
            self.assertTrue(any("only humans" in error for error in errors))
            self.assertTrue(any("named approver" in error for error in errors))

    def test_revision_limit_requires_escalation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "verification" / "review.json"
            path.parent.mkdir()
            fixture = json.loads((ROOT / "examples/demo/verification/review-v1.json").read_text())
            fixture["revision_count"] = 2
            path.write_text(json.dumps(fixture))
            _, errors = validate(tmp)
            self.assertTrue(any("escalate" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
