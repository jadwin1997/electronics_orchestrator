"""Deterministic controller tests; all artifacts are temporary and checks are mocked."""
import argparse
import contextlib
import io
import pathlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import flow


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        self.root_patch = patch.object(flow, "ROOT", root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)
        self.project = "prototype"
        (root / "workspaces" / self.project / "firmware").mkdir(parents=True)
        self.output = "firmware/main.cpp"
        self.path = root / "workspaces" / self.project / self.output
        self.cfg = {"limits": {"planning_passes": 2, "revisions_per_finding": 2,
                               "subagent_invocations": 8, "model_steps": 120,
                               "first_artifact_step": 12, "total_tokens": None,
                               "phase_tokens": {p: 1 for p in ("planning", "implementation", "verification",
                                                               "correction", "management", "escalation")}},
                    "checks": {"build": {"argv": ["python3", "scripts/validate.py", "{project}"]},
                               "lint": {"argv": ["python3", "scripts/validate.py", "{project}"]}}}
        self.state = {"project": self.project, "run": "run", "phase": "requirements", "tasks": {},
                      "events": [], "planning_passes": 0, "subagent_invocations": 0,
                      "artifact_changes": 0, "usage": {"steps": 0, "tokens": 0, "input": 0,
                       "output": 0, "cached_read": 0, "by_phase": {}, "by_role": {}}}

    def args(self, **kwargs):
        return argparse.Namespace(**kwargs)

    def prepare(self, checks=("build",)):
        flow.add_task(self.state, self.args(task="code", owner="firmware-engineer",
                      output=[self.output], acceptance=["compiles"], depends=[], check=list(checks)), self.cfg)
        flow.advance(self.state, "planning", self.cfg)
        flow.advance(self.state, "implementation", self.cfg)

    def launch(self):
        flow.claim(self.state, self.args(task="code", session=None), self.cfg)
        flow.bind(self.state, "code", "ses123")
        self.path.write_text("v1")
        flow.submit(self.state, "code")
        flow.advance(self.state, "verification", self.cfg)

    def verify(self, name="build", success=True, available=True):
        proc = subprocess.CompletedProcess([], 0 if success else 1, "ok" if success else "error", "")
        return flow.check(self.state, "code", name, self.cfg,
                          which=lambda _: "/usr/bin/python3" if available else None,
                          runner=lambda *a, **kw: proc)

    def test_routine_execution_and_success_stops_revision(self):
        self.prepare()
        self.launch()
        self.assertEqual(self.verify()["status"], "pass")
        flow.advance(self.state, "acceptance", self.cfg)
        self.assertEqual(self.state["tasks"]["code"]["status"], "VERIFIED")
        with self.assertRaises(flow.GateError):
            flow.advance(self.state, "implementation", self.cfg)
        with self.assertRaises(flow.GateError):
            flow.claim(self.state, self.args(task="code", session="ses123"), self.cfg)

    def test_planning_and_no_artifact_stagnation(self):
        self.prepare()
        with self.assertRaises(flow.GateError):
            flow.advance(self.state, "planning", self.cfg)
        with self.assertRaises(flow.GateError):
            flow.submit(self.state, "code")
        flow.usage(self.state, self.args(role="engineering-orchestrator", phase="planning",
                   steps=11, input=100, output=50, cached=500), self.cfg)
        with self.assertRaisesRegex(flow.GateError, "stagnation"):
            flow.usage(self.state, self.args(role="engineering-orchestrator", phase="management",
                       steps=1, input=10, output=0, cached=0), self.cfg)
        self.assertEqual(self.state["usage"]["steps"], 11)

    def test_grouped_evidence_correction_original_session_and_cap(self):
        self.prepare(checks=("build", "lint"))
        self.launch()
        self.assertEqual(self.verify("build", False)["stderr"], "")
        with self.assertRaisesRegex(flow.GateError, "each assigned check"):
            flow.advance(self.state, "correction", self.cfg)
        self.verify("lint", False)
        flow.advance(self.state, "correction", self.cfg)
        self.assertEqual(self.state["tasks"]["code"]["revisions"], 1)
        flow.advance(self.state, "implementation", self.cfg)
        with self.assertRaisesRegex(flow.GateError, "original child"):
            flow.claim(self.state, self.args(task="code", session="sesOTHER"), self.cfg)
        flow.claim(self.state, self.args(task="code", session="ses123"), self.cfg)
        self.path.write_text("v2")
        flow.submit(self.state, "code")
        self.assertEqual(self.state["tasks"]["code"]["results"], {})
        flow.advance(self.state, "verification", self.cfg)
        self.verify("build", False)
        self.verify("lint", False)
        flow.advance(self.state, "correction", self.cfg)
        self.assertEqual(self.state["phase"], "blocked")
        self.assertEqual(self.state["tasks"]["code"]["status"], "BLOCKED")

    def test_missing_tool_is_actionable_blocker(self):
        self.prepare(); self.launch()
        result = self.verify(available=False)
        self.assertEqual(result["reason"], "missing tool: python3")
        self.assertEqual(self.state["tasks"]["code"]["status"], "BLOCKED")
        with self.assertRaises(flow.GateError):
            flow.advance(self.state, "acceptance", self.cfg)

    def test_corrected_check_passes_and_stale_artifact_rejected(self):
        self.prepare(); self.launch()
        self.verify(success=False)
        flow.advance(self.state, "correction", self.cfg)
        flow.advance(self.state, "implementation", self.cfg)
        flow.claim(self.state, self.args(task="code", session="ses123"), self.cfg)
        self.path.write_text("v2")
        flow.submit(self.state, "code")
        flow.advance(self.state, "verification", self.cfg)
        self.path.write_text("tampered")
        with self.assertRaisesRegex(flow.GateError, "changed"):
            self.verify()
        self.path.write_text("v2")
        self.verify()
        flow.advance(self.state, "acceptance", self.cfg)
        self.assertEqual(self.state["tasks"]["code"]["revisions"], 1)

    def test_cli_init_status_and_incompatible_reinit(self):
        with patch.object(flow, "config", return_value=self.cfg), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(flow.main([self.project, "run", "init"]), 0)
            self.assertEqual(flow.main([self.project, "run", "status"]), 0)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(flow.main([self.project, "run", "init"]), 2)
        self.assertTrue((flow.ROOT / "workspaces" / self.project / "coordination" / "run.flow").exists())

    def test_scope_authority_and_human_gate(self):
        self.prepare()
        with self.assertRaisesRegex(flow.GateError, "outside owner's directory"):
            flow.safe_artifact(self.project, "firmware-engineer", "approvals/yes.json")
        with self.assertRaises(flow.GateError):
            flow.checked_command({"argv": ["arduino-cli", "upload", "board"]}, self.project)
        with self.assertRaises(flow.GateError):
            flow.checked_command({"argv": ["python3", "-c", "print(1)"]}, self.project)
        with self.assertRaises(flow.GateError):
            flow.add_task(self.state, self.args(task="other", owner="firmware-engineer",
                          output=[self.output], acceptance=["ok"], depends=[], check=["build"]), self.cfg)

    def test_reported_budgets_not_open_code_hard_caps(self):
        self.prepare()
        self.cfg["limits"]["total_tokens"] = 100
        self.cfg["limits"]["phase_tokens"]["planning"] = 0.10
        flow.usage(self.state, self.args(role="engineering-orchestrator", phase="planning",
                   steps=1, input=6, output=4, cached=20), self.cfg)
        with self.assertRaisesRegex(flow.GateError, "phase token budget"):
            flow.usage(self.state, self.args(role="engineering-orchestrator", phase="planning",
                       steps=1, input=1, output=0, cached=0), self.cfg)
        self.assertIn("not an OpenCode hard cap", flow.summary(self.state, self.cfg)["telemetry_limitations"][0])
        self.cfg["limits"]["subagent_invocations"] = 1
        flow.claim(self.state, self.args(task="code", session=None), self.cfg)
        with self.assertRaisesRegex(flow.GateError, "task not ready"):
            flow.claim(self.state, self.args(task="code", session=None), self.cfg)


if __name__ == "__main__":
    unittest.main()
