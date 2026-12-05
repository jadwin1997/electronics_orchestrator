#!/usr/bin/env python3
"""Small, deterministic execution gate. No model calls or consequential actions."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
OWNERS = {"electrical-engineer": "electrical", "mechanical-engineer": "mechanical",
          "firmware-engineer": "firmware", "verification-engineer": "verification",
          "engineering-orchestrator": "integration"}
PHASES = {"requirements": ("planning",), "planning": ("implementation",),
          "implementation": ("verification",), "correction": ("implementation",),
          "verification": ("correction", "implementation", "acceptance")}
ADMIN = {"planning", "management", "escalation"}
VERIFIERS = {"python3": (("scripts/validate.py",), ("-m", "unittest")),
             "arduino-cli": (("compile",),), "kicad-cli": (("sch", "erc"), ("pcb", "drc")),
             "openscad": (("-o",), ("-D",))}


class GateError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise GateError(message)


def config():
    data = json.loads((ROOT / "orchestration.json").read_text())
    limits = data["limits"]
    require(sum(limits["phase_tokens"].values()) <= 1.000001, "phase budgets exceed 100%")
    return data


def state_path(project, run):
    require(re.fullmatch(r"[a-z][a-z0-9-]*", project) and
            re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", run), "invalid project/run ID")
    workspace = (ROOT / "workspaces").resolve()
    project_path = (workspace / project).resolve()
    require(project_path.is_dir() and project_path.is_relative_to(workspace) and
            project_path != workspace, "project directory not found or outside workspace")
    return ROOT / "workspaces" / project / "coordination" / (run + ".flow")


def load(path):
    require(path.is_file(), "run not initialized")
    return json.loads(path.read_text())


def save(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".flow.tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def event(state, kind, **fields):
    state["events"].append({"kind": kind, "time": time.time(), **fields})


def safe_artifact(project, owner, name):
    require(owner in OWNERS, "unknown owner")
    project_path = (ROOT / "workspaces" / project).resolve()
    base = (project_path / OWNERS[owner]).resolve()
    path = (ROOT / "workspaces" / project / name).resolve()
    require(base.is_relative_to(project_path) and base != project_path and
            path.is_relative_to(base) and path != base, "artifact outside owner's directory")
    return path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def add_task(state, args, cfg):
    require(state["phase"] in ("requirements", "planning"), "task definition closed after planning")
    require(args.task not in state["tasks"], "duplicate task")
    require(args.owner in OWNERS and args.output and args.acceptance, "owner, output and acceptance required")
    require(all(d in state["tasks"] for d in args.depends), "declare dependencies before dependent task")
    require(args.check and all(c in cfg["checks"] for c in args.check),
            "at least one known verification check required")
    require(len(set(args.output)) == len(args.output), "duplicate output")
    for output in args.output:
        safe_artifact(state["project"], args.owner, output)
        require(all(output not in t["outputs"] for t in state["tasks"].values()),
                "output already has an owner")
    state["tasks"][args.task] = {
        "owner": args.owner, "outputs": args.output, "acceptance": args.acceptance,
        "dependencies": args.depends, "checks": args.check, "status": "NOT_STARTED",
        "baseline": {o: digest(safe_artifact(state["project"], args.owner, o)) for o in args.output},
        "hashes": {}, "results": {}, "revisions": 0, "session_id": None,
    }
    event(state, "task_added", task=args.task)


def advance(state, target, cfg):
    source = state["phase"]
    require(target in PHASES.get(source, ()), f"cannot advance {source} to {target}")
    if target == "planning":
        require(state["tasks"], "add a deliverable before planning")
    elif target == "implementation":
        if source == "planning":
            require(state["planning_passes"] < cfg["limits"]["planning_passes"], "planning limit reached")
            state["planning_passes"] += 1
        elif source == "correction":
            require(any(t["status"] == "VERIFICATION_FAILED" for t in state["tasks"].values()),
                    "correction requires a failed verification")
        else:
            require(not any(t["status"] in ("IMPLEMENTED", "VERIFICATION_FAILED", "IN_PROGRESS")
                            for t in state["tasks"].values()), "complete verification before next task")
            require(any(t["status"] == "NOT_STARTED" for t in state["tasks"].values()),
                    "no pending implementation task")
    elif target == "verification":
        require(any(t["status"] == "IMPLEMENTED" for t in state["tasks"].values()),
                "produce an artifact before review")
        require(not any(t["status"] == "IN_PROGRESS" for t in state["tasks"].values()),
                "finish active tasks before review")
    elif target == "acceptance":
        require(all(t["status"] == "VERIFIED" for t in state["tasks"].values()),
                "all deliverables need passing independent checks")
    elif target == "correction":
        require(any(t["status"] == "VERIFICATION_FAILED" for t in state["tasks"].values()),
                "correction requires actionable failed verification")
        require(all(t["status"] not in ("IMPLEMENTED", "VERIFICATION_FAILED") or
                    all(c in t["results"] for c in t["checks"]) for t in state["tasks"].values()),
                "run each assigned check once before grouped correction")
        for task in state["tasks"].values():
            if task["status"] == "VERIFICATION_FAILED":
                task["revisions"] += 1
                if task["revisions"] >= cfg["limits"]["revisions_per_finding"]:
                    task["status"] = "BLOCKED"
                    state["phase"] = "blocked"
                    event(state, "escalation", reason="revision cap", task_owner=task["owner"])
                    return
    state["phase"] = target
    event(state, "phase", from_phase=source, to_phase=target)


def claim(state, args, cfg):
    require(state["phase"] == "implementation", "claim requires implementation phase")
    require(args.task in state["tasks"], "task not found")
    task = state["tasks"][args.task]
    require(task["status"] in ("NOT_STARTED", "VERIFICATION_FAILED"), "task not ready")
    require(all(state["tasks"][d]["status"] == "VERIFIED" for d in task["dependencies"]),
            "dependencies require verified evidence")
    require(state["subagent_invocations"] < cfg["limits"]["subagent_invocations"],
            "subagent budget reached; report or escalate")
    if task["status"] == "VERIFICATION_FAILED":
        require((task["owner"] == "engineering-orchestrator" and not task["session_id"] and not args.session) or
                (task["session_id"] and args.session == task["session_id"]),
                "resume original child session")
    elif args.session:
        require(args.session.startswith("ses"), "invalid child session ID")
        task["session_id"] = args.session
    task["status"] = "IN_PROGRESS"
    state["subagent_invocations"] += 1
    event(state, "claim", task=args.task, session=task["session_id"])
    return {"task": args.task, "owner": task["owner"], "outputs": task["outputs"],
            "acceptance": task["acceptance"], "dependencies": task["dependencies"],
            "remaining_invocations": cfg["limits"]["subagent_invocations"] - state["subagent_invocations"]}


def bind(state, task_id, session):
    task = state["tasks"].get(task_id)
    require(task is not None and task["status"] == "IN_PROGRESS", "task not claimed")
    require(session.startswith("ses") and (task["session_id"] is None or task["session_id"] == session),
            "cannot replace original child session")
    task["session_id"] = session
    event(state, "child_bound", task=task_id, session=session)


def submit(state, task_id):
    require(state["phase"] == "implementation", "submit requires implementation phase")
    task = state["tasks"].get(task_id)
    require(task is not None and task["status"] == "IN_PROGRESS", "task not claimed")
    require(task["session_id"] is not None or task["owner"] == "engineering-orchestrator",
            "bind returned specialist session ID before submitting")
    hashes = {o: digest(safe_artifact(state["project"], task["owner"], o))
              for o in task["outputs"]}
    require(all(hashes.values()), "expected output missing; keep task in progress")
    prior = task["hashes"] or task["baseline"]
    require(any(hashes[o] != prior[o] for o in hashes), "no meaningful output change detected")
    task["hashes"] = hashes
    task["results"] = {}
    task["status"] = "IMPLEMENTED"
    state["artifact_changes"] += sum(hashes[o] != prior[o] for o in hashes)
    event(state, "artifact", task=task_id, outputs=list(hashes))


def checked_command(spec, project):
    argv = [part.replace("{project}", "workspaces/" + project) for part in spec["argv"]]
    require(argv and argv[0] in VERIFIERS and
            any(tuple(argv[1:1 + len(prefix)]) == prefix for prefix in VERIFIERS[argv[0]]),
            "only configured non-deployment verification tools are permitted")
    require(not any(a in ("upload", "flash", "deploy", "install", "--upload", "-c", "--export-binaries")
                    for a in argv), "consequential or dynamic verification command denied")
    return argv


def check(state, task_id, name, cfg, which=shutil.which, runner=subprocess.run):
    require(state["phase"] == "verification", "checks require verification phase")
    task = state["tasks"].get(task_id)
    require(task is not None and task["status"] in ("IMPLEMENTED", "VERIFICATION_FAILED")
            and name in task["checks"] and name not in task["results"],
            "check already run or not assigned to implemented task")
    require(all(digest(safe_artifact(state["project"], task["owner"], o)) == value
                for o, value in task["hashes"].items()),
            "submitted artifact changed; resubmit before verification")
    spec = cfg["checks"][name]
    argv = checked_command(spec, state["project"])
    if not which(argv[0]):
        task["status"] = "BLOCKED"
        result = {"status": "BLOCKED", "reason": f"missing tool: {argv[0]}", "argv": argv}
    else:
        try:
            proc = runner(argv, cwd=ROOT, text=True, capture_output=True,
                          timeout=spec.get("timeout_seconds", 120))
            result = {"status": "pass" if proc.returncode == 0 else "fail",
                      "returncode": proc.returncode, "argv": argv,
                      "stdout": proc.stdout[-4000:], "stderr": proc.stderr[-4000:]}
        except subprocess.TimeoutExpired:
            result = {"status": "fail", "reason": "verification timeout", "argv": argv}
        if result["status"] == "fail":
            task["status"] = "VERIFICATION_FAILED"
        else:
            task["results"][name] = result
            if task["status"] != "VERIFICATION_FAILED" and all(
                    task["results"].get(c, {}).get("status") == "pass" for c in task["checks"]):
                task["status"] = "VERIFIED"
    task["results"][name] = result
    event(state, "check", task=task_id, name=name, status=result["status"])
    return result


def usage(state, args, cfg):
    require(args.role in OWNERS and args.phase in cfg["limits"]["phase_tokens"],
            "unknown role or phase")
    require(min(args.input, args.output, args.cached, args.steps) >= 0, "negative usage")
    limits = cfg["limits"]
    step_total = state["usage"]["steps"] + args.steps
    require(step_total <= limits["model_steps"], "model-step budget exceeded")
    require(state["artifact_changes"] or step_total < limits["first_artifact_step"],
            "stagnation: artifact required within first step budget")
    totals = state["usage"]
    tokens = args.input + args.output
    if limits["total_tokens"] is not None:
        require(totals["tokens"] + tokens <= limits["total_tokens"], "token budget exceeded")
        consumed = totals["by_phase"].get(args.phase, 0) + tokens
        require(consumed <= limits["phase_tokens"][args.phase] * limits["total_tokens"],
                "phase token budget exceeded; report constraint")
    totals["steps"] = step_total
    totals["tokens"] += tokens
    totals["input"] += args.input
    totals["output"] += args.output
    totals["cached_read"] += args.cached
    totals["by_phase"][args.phase] = totals["by_phase"].get(args.phase, 0) + tokens
    totals["by_role"][args.role] = totals["by_role"].get(args.role, 0) + args.steps
    event(state, "usage", role=args.role, phase=args.phase, steps=args.steps, tokens=tokens)


def summary(state, cfg):
    u = state["usage"]
    admin_tokens = sum(u["by_phase"].get(k, 0) for k in ADMIN)
    started = state["events"][0]["time"] if state["events"] else None
    first_artifact = next((e["time"] for e in state["events"] if e["kind"] == "artifact"), None)
    return {"run": state["run"], "project": state["project"], "phase": state["phase"],
            "task_states": {k: t["status"] for k, t in state["tasks"].items()},
            "artifact_changes_sha256": state["artifact_changes"],
            "subagent_invocations": state["subagent_invocations"], "planning_passes": state["planning_passes"],
            "verified_deliverables": sum(t["status"] == "VERIFIED" for t in state["tasks"].values()),
            "failed_checks": sum(e["kind"] == "check" and e["status"] == "fail" for e in state["events"]),
            "blocked_tasks": sum(t["status"] == "BLOCKED" for t in state["tasks"].values()),
            "usage_reported": u, "admin_token_ratio_reported": admin_tokens / u["tokens"] if u["tokens"] else None,
            "orchestrator_step_ratio_reported": u["by_role"].get("engineering-orchestrator", 0) / u["steps"] if u["steps"] else None,
            "elapsed_seconds_measured": time.time() - started if started is not None else None,
            "time_to_first_artifact_seconds_measured": first_artifact - started if first_artifact is not None else None,
            "telemetry_limitations": ["usage only counts explicitly reported model steps/tokens; not an OpenCode hard cap",
                                      "hash changes are not proof of functional progress",
                                      "no authenticated human acceptance or physical verification"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", help="existing workspaces/<project-id> directory")
    parser.add_argument("run", help="run identifier; state stored as coordination/<run>.flow")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    add = commands.add_parser("add")
    add.add_argument("task"); add.add_argument("--owner", required=True)
    add.add_argument("--output", action="append", required=True)
    add.add_argument("--acceptance", action="append", required=True)
    add.add_argument("--depends", action="append", default=[])
    add.add_argument("--check", action="append", default=[])
    move = commands.add_parser("advance"); move.add_argument("phase", choices=sorted({p for v in PHASES.values() for p in v}))
    c = commands.add_parser("claim"); c.add_argument("task"); c.add_argument("--session")
    b = commands.add_parser("bind"); b.add_argument("task"); b.add_argument("session")
    s = commands.add_parser("submit"); s.add_argument("task")
    v = commands.add_parser("check"); v.add_argument("task"); v.add_argument("name")
    r = commands.add_parser("usage"); r.add_argument("--role", required=True)
    r.add_argument("--phase", required=True); r.add_argument("--steps", type=int, required=True)
    r.add_argument("--input", type=int, default=0); r.add_argument("--output", type=int, default=0)
    r.add_argument("--cached", type=int, default=0)
    commands.add_parser("status")
    args = parser.parse_args(argv)
    try:
        path = state_path(args.project, args.run)
        cfg = config()
        path.parent.mkdir(parents=True, exist_ok=True)
        # Serialize read/modify/write to avoid conflicting concurrent task claims.
        with path.with_suffix(".flow.lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return execute(args, path, cfg)
    except (GateError, OSError, ValueError, KeyError) as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2


def execute(args, path, cfg):
    try:
        if args.command == "init":
            require(not path.exists(), "run already exists")
            state = {"run": args.run, "project": args.project, "phase": "requirements",
                     "tasks": {}, "events": [], "planning_passes": 0, "subagent_invocations": 0,
                     "artifact_changes": 0, "usage": {"steps": 0, "tokens": 0, "input": 0,
                      "output": 0, "cached_read": 0, "by_phase": {}, "by_role": {}}}
            event(state, "init")
        else:
            state = load(path)
        result = None
        if args.command == "add": add_task(state, args, cfg)
        elif args.command == "advance": advance(state, args.phase, cfg)
        elif args.command == "claim": result = claim(state, args, cfg)
        elif args.command == "bind": bind(state, args.task, args.session)
        elif args.command == "submit": submit(state, args.task)
        elif args.command == "check": result = check(state, args.task, args.name, cfg)
        elif args.command == "usage": usage(state, args, cfg)
        if args.command != "status": save(path, state)
        print(json.dumps(result if result is not None else summary(state, cfg), sort_keys=True))
    except (GateError, OSError, ValueError, KeyError) as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
