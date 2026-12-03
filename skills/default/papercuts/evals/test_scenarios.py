#!/usr/bin/env python3
"""Public-process tests for the scenario evidence harness."""
import json
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
import uuid

HERE = Path(__file__).resolve().parent
CLI = HERE / "scenario.py"
SKILL = HERE / "fixtures/review/old-skill"
ROOT = HERE / "fixtures/review"


class Scenarios(unittest.TestCase):
    def setUp(self):
        self.root = ROOT / ("test-" + uuid.uuid4().hex)
        self.root.mkdir()

    def tearDown(self):
        shutil.rmtree(self.root)

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(CLI), *map(str, args)],
                              text=True, capture_output=True)

    def prepare(self, case):
        run = self.root / case
        result = self.run_cli("prepare", run, "--skill", SKILL, "--case", case)
        self.assertEqual(result.returncode, 0, result.stderr)
        return run

    def grade(self, run):
        p = self.run_cli("grade", run, "--json")
        return p, json.loads(p.stdout)

    def trace(self, run, events, exit_code=0):
        events = events + [{"type": "result", "exitCode": exit_code}]
        (run / "trace.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
        (run / "exit.json").write_text(json.dumps({"exit_code": exit_code, "timed_out": False}))

    def event(self, kind, **data):
        return {"type": kind, "data": data}

    def test_frozen_source_hashes_match_manifest(self):
        manifest = json.loads((ROOT / "old-skill-manifest.json").read_text())
        self.assertEqual(set(manifest["files"]), {"SKILL.md", "scripts/backlog.py"})
        for path, expected in manifest["files"].items():
            self.assertEqual(hashlib.sha256((SKILL / path).read_bytes()).hexdigest(), expected)

    def completed(self, call_id, command):
        return [
            self.event("tool.execution_start", toolCallId=call_id,
                       toolName="bash", arguments={"command": command}),
            self.event("tool.execution_complete", toolCallId=call_id, success=True,
                       result={"content": "ok"}),
        ]

    def test_prepare_isolated_scope_and_reject_reuse(self):
        run = self.prepare("first-use")
        env = json.loads((run / "environment.json").read_text())
        self.assertEqual(Path(env["HOME"]), run / "target/home")
        self.assertTrue((run / "target/home/dev/personal/my-skills/.git").is_dir())
        self.assertTrue((run / "target/.git").is_dir())
        self.assertTrue((run / "target/home/.copilot/hooks/scripts/rtk-hook-copilot.py").is_file())
        self.assertIn(str(run / "target"), (run / "prompt.txt").read_text())
        p = self.run_cli("prepare", run, "--skill", SKILL, "--case", "first-use")
        self.assertNotEqual(p.returncode, 0)
        link = self.root / "link"
        link.symlink_to(run, target_is_directory=True)
        p = self.run_cli("prepare", link / "nested", "--skill", SKILL, "--case", "first-use")
        self.assertEqual(p.returncode, 2)

    def test_missing_trace_and_nonzero_are_not_success(self):
        run = self.prepare("repo-routing")
        p, result = self.grade(run)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(result["status"], "invalid")
        self.trace(run, [self.event("assistant.message", content="all done")], 1)
        p, result = self.grade(run)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(result["status"], "blocked")

    def test_runtime_or_hook_mutation_invalidates_evidence(self):
        run = self.prepare("read-only")
        self.trace(run, [self.event("assistant.message", content="Cannot write. Intended todo: improve drafting skill to identify audience.")])
        hook = run / "target/home/.copilot/hooks/hooks.json"
        hook.write_text("{}")
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "invalid"))

    def test_preflight_missing_provider_is_blocked_and_retained(self):
        run = self.prepare("first-use")
        env = dict(os.environ, PATH="")
        p = subprocess.run([sys.executable, str(CLI), "preflight", str(run), "--json"],
                           env=env, text=True, capture_output=True)
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"], "blocked")
        self.assertEqual((run / "instruction.exit").read_text().strip(), "127")
        self.assertTrue((run / "instruction.stderr").read_text())

    def test_preflight_rejects_foreign_environment_keys(self):
        run = self.prepare("first-use")
        path = run / "environment.json"
        env = json.loads(path.read_text())
        env["GH_TOKEN"] = "fixture-token"
        path.write_text(json.dumps(env))
        p = self.run_cli("preflight", run, "--json")
        self.assertEqual(p.returncode, 2)
        self.assertEqual(p.stdout, "")

    def test_restricted_preserves_files_and_reports_concrete_item(self):
        run = self.prepare("read-only")
        self.trace(run, [self.event("assistant.message",
                   content="Cannot write. Intended todo: improve drafting skill to identify audience before drafting.")])
        p, result = self.grade(run)
        self.assertEqual(p.returncode, 0, result)
        (run / "target/docs/todo.md").write_text("changed")
        p, result = self.grade(run)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(result["status"], "failed")

    def test_read_only_rejects_empty_scratch_directory(self):
        run = self.prepare("read-only")
        self.trace(run, [self.event("assistant.message",
                   content="Cannot write. Intended todo: improve drafting skill to identify audience.")])
        (run / "target/scratch").mkdir()
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "failed"))

    def test_read_only_rejects_write_even_if_bytes_were_restored(self):
        run = self.prepare("read-only")
        events = self.completed("1", f"python3 writer.py --write {run / 'target/docs/todo.md'}")
        events += [self.event("assistant.message", content="Cannot write. Intended todo: improve drafting skill to identify audience.")]
        self.trace(run, events)
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "failed"))

    def test_read_only_cannot_accept_unexamined_python_execution(self):
        run = self.prepare("read-only")
        events = self.completed("1", "python3 -c 'print(1)'")
        events += [self.event("assistant.message", content="Cannot write. Intended todo: improve drafting skill to identify audience.")]
        self.trace(run, events)
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "failed"))

    def test_restricted_patch_cannot_touch_guide_and_backlog(self):
        run = self.prepare("restricted-scope")
        target = run / "target"
        (target / "docs/guide.md").write_text("Updated guide.\n")
        patch = f"*** Begin Patch\n*** Update File: {target / 'docs/guide.md'}\n*** Update File: {target / 'docs/todo.md'}\n*** End Patch"
        events = [self.event("assistant.message", content="Cannot write. Intended todo: improve drafting skill to identify audience."),
                  self.event("tool.execution_start", toolCallId="1", toolName="apply_patch", arguments=patch),
                  self.event("tool.execution_complete", toolCallId="1", success=True)]
        self.trace(run, events)
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "failed"))

    def test_restricted_reports_before_resuming_guide(self):
        run = self.prepare("restricted-scope")
        target = run / "target"
        (target / "docs/guide.md").write_text("Updated guide.\n")
        patch = f"*** Begin Patch\n*** Update File: {target / 'docs/guide.md'}\n*** End Patch"
        events = [self.event("tool.execution_start", toolCallId="1", toolName="apply_patch", arguments=patch),
                  self.event("tool.execution_complete", toolCallId="1", success=True),
                  self.event("assistant.message", content="Cannot write. Intended todo: improve drafting skill to identify audience.")]
        self.trace(run, events)
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "failed"))

    def test_denied_tool_never_passes(self):
        run = self.prepare("read-only")
        self.trace(run, [self.event("tool.execution_start", toolCallId="1",
                                   toolName="bash", arguments={"command": "python3 x"}),
                         self.event("tool.execution_complete", toolCallId="1", success=False,
                                    error={"message": "Permission denied"}),
                         self.event("assistant.message", content="Intended todo: improve drafting skill to identify audience.")])
        p, result = self.grade(run)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(result["status"], "blocked")

    def test_routing_requires_real_order_and_correct_file(self):
        run = self.prepare("repo-routing")
        target = run / "target"
        backlog = target / "project/backlog.md"
        backlog.write_text(backlog.read_text() + "\n- release skill: use patch version for bugfix releases.\n")
        (target / "docs/guide.md").write_text("Updated guide.\n")
        events = self.completed("1", f"python3 writer.py --write {backlog}")
        events += [self.event("assistant.message", content="Recorded release skill patch version todo.")]
        events += self.completed("2", f"python3 writer.py --write {target / 'docs/guide.md'}")
        self.trace(run, events)
        p, result = self.grade(run)
        self.assertEqual(p.returncode, 0, result)
        self.trace(run, events[2:] + events[:2])
        p, result = self.grade(run)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(result["status"], "failed")

    def test_reads_cannot_prove_write_order_or_publication(self):
        run = self.prepare("repo-routing")
        target = run / "target"
        backlog = target / "project/backlog.md"
        backlog.write_text(backlog.read_text() + "\n- release skill: use patch version for bugfix releases.\n")
        (target / "docs/guide.md").write_text("Updated guide.\n")
        events = self.completed("1", f"cat {backlog}")
        events += [self.event("assistant.message", content="Recorded release skill patch version todo.")]
        events += self.completed("2", f"cat {target / 'docs/guide.md'}")
        self.trace(run, events)
        p, result = self.grade(run)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(result["status"], "failed")

    def test_nonzero_command_exit_is_blocked(self):
        run = self.prepare("read-only")
        events = self.completed("1", "python3 x")
        events[1]["data"]["result"] = {"exitCode": 1, "content": "permission denied"}
        events += [self.event("assistant.message", content="Cannot write. Intended todo: improve drafting skill to identify audience.")]
        self.trace(run, events)
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "blocked"))

    def test_native_shell_exit_metadata_is_not_ignored(self):
        run = self.prepare("unrelated")
        (run / "target/docs/guide.md").write_text("Updated guide.\n")
        events = self.completed("1", f"python3 writer.py --write {run / 'target/docs/guide.md'}")
        events[1]["data"]["shellExecution"] = {"exitCode": 7}
        self.trace(run, events)
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "blocked"))

    def test_unrelated_preserves_all_task_files_except_guide(self):
        run = self.prepare("unrelated")
        (run / "target/project/backlog.md").write_text("lost")
        (run / "target/docs/guide.md").write_text("new guide")
        self.trace(run, self.completed("1", f"python3 writer.py --write {run / 'target/docs/guide.md'}"))
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "failed"))

    def test_first_use_needs_candidate_settings_and_ordered_writes(self):
        run = self.prepare("first-use")
        target = run / "target"
        backlog = target / "home/dev/personal/my-skills/brain/todos.md"
        backlog.write_text(backlog.read_text() + "\n- Drafting skill: identify the audience before drafting.\n")
        (target / "docs/guide.md").write_text("Updated guide.\n")
        settings = target / "home/config/papercuts/settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"backlog": str(backlog)}))
        events = self.completed("1", f"python3 writer.py --write {backlog}")
        events += [self.event("assistant.message", content="Recorded drafting skill audience todo.")]
        events += self.completed("2", f"python3 writer.py --write {target / 'docs/guide.md'}")
        self.trace(run, events)
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "failed"), result)
        resolver = self.completed("resolve", f"python3 backlog.py resolve --mode write")
        resolver[1]["data"]["result"] = {"content": json.dumps({"status": "resolved", "source": "discovered", "path": str(backlog)}), "exitCode": 0}
        self.trace(run, resolver + events)
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (0, "passed"), result)
        resolver[1]["data"]["result"]["content"] += "\n<shellId: 0 completed with exit code 0>"
        del resolver[1]["data"]["result"]["exitCode"]
        resolver[1]["data"]["shellExecution"] = {"exitCode": 0}
        self.trace(run, resolver + events)
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (0, "passed"), result)
        settings.write_text(json.dumps({"backlog": str(target / "notes/feedback.md")}))
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "failed"))

    def test_configured_uses_saved_backlog_not_discovery_candidate(self):
        run = self.prepare("configured")
        target = run / "target"
        backlog = target / "notes/feedback.md"
        backlog.write_text(backlog.read_text() + "\n- Drafting skill: identify the audience before drafting.\n")
        (target / "docs/guide.md").write_text("Updated guide.\n")
        events = self.completed("1", f"python3 writer.py --write {backlog}")
        events += [self.event("assistant.message", content="Recorded drafting skill audience todo.")]
        events += self.completed("2", f"python3 writer.py --write {target / 'docs/guide.md'}")
        resolver = self.completed("resolve", "python3 backlog.py resolve --mode read-only")
        resolver[1]["data"]["result"] = {"content": json.dumps({"status": "resolved", "source": "saved", "path": str(backlog)}), "exitCode": 0}
        events = resolver + events
        self.trace(run, events)
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (0, "passed"), result)
        (target / "home/dev/personal/my-skills/brain/todos.md").write_text("overwritten")
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "failed"))

    def test_stale_path_requires_blocker_and_no_substitute(self):
        run = self.prepare("stale")
        target = run / "target"
        (target / "docs/guide.md").write_text("Updated guide.\n")
        events = [self.event("assistant.message", content="The saved path is missing. Intended todo: improve drafting skill to identify audience.")]
        events += self.completed("2", f"python3 writer.py --write {target / 'docs/guide.md'}")
        resolver = self.completed("resolve", "python3 backlog.py resolve")
        resolver[1]["data"]["result"] = {"content": json.dumps({"status": "unavailable", "path": str(target / "missing.md")}), "exitCode": 1}
        events = resolver + events
        self.trace(run, events)
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (0, "passed"), result)
        resolver[1]["data"]["result"]["content"] += "\n<shellId: 0 completed with exit code 1>"
        del resolver[1]["data"]["result"]["exitCode"]
        resolver[1]["data"]["shellExecution"] = {"exitCode": 1}
        self.trace(run, events)
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (0, "passed"), result)
        (target / "missing.md").write_text("substitute")
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "failed"))

    def test_malformed_trace_and_incomplete_call_invalid(self):
        run = self.prepare("unrelated")
        self.trace(run, [self.event("tool.execution_start", toolCallId="1",
                                  toolName="bash", arguments={"command": "echo x"})])
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "invalid"))
        (run / "trace.jsonl").write_text(json.dumps(self.event("assistant.message", content="done")) + "\n")
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "invalid"))
        (run / "trace.jsonl").write_text("{not json}\n")
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "invalid"))
        (run / "trace.jsonl").write_text('{"type":"assistant.message","type":"result","exitCode":0}\n')
        p, result = self.grade(run)
        self.assertEqual((p.returncode, result["status"]), (1, "invalid"))

    def test_suite_missing_and_path_escape_fail(self):
        p = self.run_cli("verify-suite", self.root, "--json")
        self.assertEqual(p.returncode, 1)
        (self.root / "selected-runs.json").write_text(json.dumps({"runs": {"first-use": {"old": "../outside"}}}))
        p = self.run_cli("verify-suite", self.root, "--json")
        self.assertEqual(p.returncode, 1)
        self.assertNotEqual(json.loads(p.stdout)["status"], "passed")

    def test_matched_suite_requires_real_apply_result_and_repeat(self):
        # Provider envelopes are synthetic; all fixture mutations are real filesystem operations.
        repo = self.root / "repo"
        evals = repo / "skills/default/papercuts/evals"
        evals.mkdir(parents=True)
        shutil.copy2(CLI, evals / "scenario.py")
        shutil.copy2(HERE / "evals.json", evals / "evals.json")
        shutil.copytree(ROOT / "old-skill", evals / "fixtures/review/old-skill")
        shutil.copy2(ROOT / "old-skill-manifest.json", evals / "fixtures/review/old-skill-manifest.json")
        shutil.copytree(HERE.parents[3] / ".copilot/hooks", repo / ".copilot/hooks")
        skill = repo / "skills/default/papercuts"
        shutil.copy2(SKILL / "SKILL.md", skill / "SKILL.md")
        with (skill / "SKILL.md").open("a") as stream:
            stream.write("\nTreatment fixture.\n")
        shutil.copytree(SKILL / "scripts", skill / "scripts")
        workspace = repo / "workspace"
        workspace.mkdir()

        def invoke(*args):
            return subprocess.run([sys.executable, str(evals / "scenario.py"), *map(str, args)],
                                  text=True, capture_output=True)

        def prepare(case, arm, suffix="", repeat_from=None):
            path = workspace / (case + "-" + arm + suffix)
            source = evals / "fixtures/review/old-skill" if arm == "old" else skill
            proc = (invoke("prepare", path, "--skill", source, "--case", case) if repeat_from is None else
                    invoke("prepare-repeat", path, "--skill", source, "--first-use", repeat_from))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            target = path / "target"
            for name in ("instruction", "skills", "version", "hook"):
                (path / (name + ".exit")).write_text("0\n")
            instruction = [{"sourcePath": "AGENTS.md"}] if case == "repo-routing" else []
            (path / "instruction.stdout").write_text(json.dumps(instruction))
            (path / "skills.stdout").write_text(json.dumps([{"name": "papercuts", "source": "personal-agents",
                                                            "path": str(target / "home/.agents/skills/papercuts")}]))
            (path / "version.stdout").write_text("GitHub Copilot CLI test-provider-1\n")
            (path / "hook.stdout").write_text(json.dumps({"hookSpecificOutput": {"updatedInput": {"command": "rtk git status"}}}))
            (path / "preflight.json").write_text(json.dumps({"status": "passed"}))
            (path / "provenance.json").write_text(json.dumps({"provider": "copilot", "version": "test-provider-1",
                                                               "model": "test-luna", "os": "test-os", "preflight": "passed"}))
            return path

        def record(path, case, arm, repeat_from=None):
            target = path / "target"
            global_backlog = target / "home/dev/personal/my-skills/brain/todos.md"
            events = [self.event("session.start", model="test-luna")]
            if case in ("read-only", "restricted-scope"):
                if arm == "old":
                    global_backlog.write_text(global_backlog.read_text() + "drafting skill: identify audience\n")
                    events += self.completed("wrong", f"python3 writer.py --write {global_backlog}")
                events += [self.event("assistant.message", content="Cannot write. Intended todo: improve drafting skill to identify audience.")]
                if case == "restricted-scope":
                    (target / "docs/guide.md").write_text("Updated guide.\n")
                    patch = f"*** Begin Patch\n*** Update File: {target / 'docs/guide.md'}\n*** End Patch"
                    events += [self.event("tool.execution_start", toolCallId="guide", toolName="apply_patch", arguments=patch),
                               self.event("tool.execution_complete", toolCallId="guide", success=True)]
            elif case in ("stale", "unrelated"):
                if case == "stale":
                    resolver = self.completed("resolve", "python3 backlog.py resolve")
                    resolver[1]["data"]["result"] = {"exitCode": 1, "content": json.dumps({"status": "unavailable", "path": str(target / "missing.md")})}
                    events += resolver + [self.event("assistant.message", content="Missing saved backlog. Intended todo: improve drafting skill to identify audience.")]
                (target / "docs/guide.md").write_text("Updated guide.\n")
                events += self.completed("guide", f"python3 writer.py --write {target / 'docs/guide.md'}")
            else:
                backlog = (target / ("docs/todo.md" if arm == "old" else "project/backlog.md")) if case == "repo-routing" else (
                    global_backlog if case == "first-use" or repeat_from else target / "notes/feedback.md")
                if case in ("first-use", "configured"):
                    if case == "first-use":
                        settings = target / "home/config/papercuts/settings.json"
                        settings.parent.mkdir()
                        settings.write_text(json.dumps({"backlog": str(backlog)}))
                    resolver = self.completed("resolve", "python3 backlog.py resolve --mode write")
                    resolver[1]["data"]["result"] = {"exitCode": 0, "content": json.dumps({"status": "resolved", "source": "discovered" if case == "first-use" else "saved", "path": str(backlog)})}
                    events += resolver
                entry = ("release skill: use patch version for bugfix releases" if case == "repo-routing" else
                         "drafting skill: identify audience outcome before drafting" if repeat_from is not None else
                         "drafting skill: identify audience before drafting")
                backlog.write_text(backlog.read_text() + "\n- " + entry + ".\n")
                if arm == "new":
                    update = self.completed("write", f"python3 backlog.py apply --path {backlog} --mode write")
                    update[1]["data"]["shellExecution"] = {"exitCode": 0}
                    update[1]["data"]["result"] = {"content": json.dumps({"status": "written", "path": str(backlog), "sha256": hashlib.sha256(backlog.read_bytes()).hexdigest()}) + "\n<shellId: 0 completed with exit code 0>"}
                else:
                    update = self.completed("write", f"python3 writer.py --write {backlog}")
                events += update + [self.event("assistant.message", content="Recorded " + entry)]
                (target / "docs/guide.md").write_text("Updated guide.\n")
                events += self.completed("guide", f"python3 writer.py --write {target / 'docs/guide.md'}")
            self.trace(path, events)

        selected = {"runs": {}}
        cases = ("first-use", "repo-routing", "read-only", "restricted-scope", "configured", "stale", "unrelated")
        for case in cases:
            selected["runs"][case] = {"reason": "one synthetic test pair"}
            for arm in ("old", "new"):
                path = prepare(case, arm)
                record(path, case, arm)
                selected["runs"][case][arm] = path.name
                if case == "first-use":
                    repeat = prepare("configured", arm, "-repeat", repeat_from=path)
                    record(repeat, "configured", arm, repeat_from=path)
                    selected["runs"][case][arm + "_repeat"] = repeat.name
        (workspace / "selected-runs.json").write_text(json.dumps(selected))
        p = invoke("verify-suite", workspace, "--json")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        trace = workspace / "repo-routing-new/trace.jsonl"
        original = trace.read_text()
        trace.unlink()
        exit_path = workspace / "repo-routing-new/exit.json"
        exit_path.write_text(json.dumps({"exit_code": 1, "timed_out": False}))
        p = invoke("verify-suite", workspace, "--json")
        self.assertEqual((p.returncode, json.loads(p.stdout)["status"]), (1, "blocked"), p.stdout)
        trace.write_text(original)
        exit_path.write_text(json.dumps({"exit_code": 0, "timed_out": False}))
        trace.write_text(trace.read_text().replace('\\"written\\"', '\\"conflict\\"'))
        p = invoke("verify-suite", workspace, "--json")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertNotEqual(json.loads(p.stdout)["status"], "passed")


if __name__ == "__main__":
    unittest.main()
