#!/usr/bin/env python3
"""Public-CLI checks for the portable todo audit workflow."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PORTABLE_CLI = ROOT / "skills/default/brain-install/assets/skills/todo/scripts/check_todos.py"
INSTALLED_CLI = ROOT / ".agents/skills/todo/scripts/check_todos.py"
TEST_CLI = Path(os.environ.get("TODO_CHECKER_CLI", str(PORTABLE_CLI))).resolve()


def write_project(root: Path, active: str, archive: str | None = None) -> None:
    (root / "brain").mkdir(parents=True, exist_ok=True)
    (root / "brain/todos.md").write_bytes(active.encode("utf-8"))
    if archive is not None:
        path = root / "brain/archive/todos.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(archive.encode("utf-8"))


def invoke(script: Path, root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), "--root", str(root), *args],
        cwd=Path.cwd(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=5,
    )


def tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        if path.is_symlink():
            digest.update(b"L")
            digest.update(os.readlink(path).encode("utf-8"))
        elif path.is_file():
            digest.update(b"F")
            digest.update(path.read_bytes())
        elif path.is_dir():
            digest.update(b"D")
    return digest.hexdigest()


class TodoCliTests(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="todo cli project ")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)

    def assert_json(self, result: subprocess.CompletedProcess[str]) -> dict:
        self.assertTrue(result.stdout.endswith("\n"), result.stdout)
        value = json.loads(result.stdout)
        self.assertEqual("", result.stderr)
        return value

    def test_clean_scan_accepts_missing_archive_and_empty_starter(self) -> None:
        root = self.base / "empty project"
        write_project(root, "# Todos\n\n<!-- next-id: 1 -->\n")
        result = invoke(TEST_CLI, root)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(
            {"complete": True, "next_id": 1, "max_id": None, "issues": [], "lookup": None, "matches": []},
            self.assert_json(result),
        )

    def test_record_without_a_section_heading_has_no_section(self) -> None:
        root = self.base / "unsectioned"
        write_project(root, "# Todos\n<!-- next-id: 2 -->\n1. [ ] Unsectioned item\n")
        result = invoke(TEST_CLI, root, "--id", "1")
        self.assertEqual(0, result.returncode)
        self.assertIsNone(self.assert_json(result)["matches"][0]["section"])

    def test_gaps_are_not_used_to_infer_the_next_id(self) -> None:
        root = self.base / "id gap"
        write_project(root, "# Todos\n<!-- next-id: 5 -->\n\n## Work\n1. [ ] first\n3. [x] third\n")
        full = invoke(TEST_CLI, root)
        self.assertEqual(0, full.returncode)
        self.assertEqual(5, self.assert_json(full)["next_id"])
        missing = invoke(TEST_CLI, root, "--id", "2")
        self.assertEqual(1, missing.returncode)
        self.assertEqual("missing", self.assert_json(missing)["lookup"])

    def test_duplicate_id_across_active_and_archive_is_ambiguous(self) -> None:
        root = self.base / "cross file duplicate"
        write_project(root, "# Todos\n<!-- next-id: 2 -->\n\n## Active\n1. [ ] current\n", "## Archive\n1. [x] historical\n")
        result = invoke(TEST_CLI, root, "--id", "1")
        self.assertEqual(1, result.returncode)
        summary = self.assert_json(result)
        self.assertEqual("ambiguous", summary["lookup"])
        issue = next(item for item in summary["issues"] if item["code"] == "duplicate_id")
        self.assertEqual(["brain/todos.md", "brain/archive/todos.md"], [item["path"] for item in issue["locations"]])

    def test_duplicates_stale_marker_and_unique_lookup(self) -> None:
        root = self.base / "duplicate project"
        active = "# Todos\n\n<!-- next-id: 41 -->\n\n## Active work\n\n41. [ ] First\n41. [x] Second\n17. [ ] Unique\n\n## Examples\n\n```markdown\n41. [ ] Example\n```\n"
        archive = "# Archived\n\n## Old work\n\n1. [x] First\n1. [x] Second\n9. [x] First\n9. [ ] Second\n"
        write_project(root, active, archive)
        full = invoke(TEST_CLI, root)
        self.assertEqual(1, full.returncode)
        summary = self.assert_json(full)
        self.assertTrue(summary["complete"])
        self.assertEqual(41, summary["next_id"])
        self.assertEqual(41, summary["max_id"])
        duplicate_ids = [issue["id"] for issue in summary["issues"] if issue["code"] == "duplicate_id"]
        self.assertEqual([41, 1, 9], duplicate_ids)
        duplicates = {issue["id"]: issue["locations"] for issue in summary["issues"] if issue["code"] == "duplicate_id"}
        self.assertEqual([7, 8], [location["line"] for location in duplicates[41]])
        self.assertEqual(["brain/todos.md"] * 2, [location["path"] for location in duplicates[41]])
        self.assertEqual([5, 6], [location["line"] for location in duplicates[1]])
        self.assertEqual([7, 8], [location["line"] for location in duplicates[9]])
        self.assertIn("stale_marker", [issue["code"] for issue in summary["issues"]])
        self.assertNotIn(41, [item["id"] for item in summary["matches"] if item["line"] == 14])

        unique = invoke(TEST_CLI, root, "--id", "17")
        self.assertEqual(0, unique.returncode)
        found = self.assert_json(unique)
        self.assertEqual("unique", found["lookup"])
        self.assertEqual([{"path": "brain/todos.md", "section": "Active work", "line": 9, "id": 17, "checked": False}], found["matches"])
        ambiguous = invoke(TEST_CLI, root, "--id", "41")
        self.assertEqual(1, ambiguous.returncode)
        self.assertEqual("ambiguous", self.assert_json(ambiguous)["lookup"])

    def test_records_in_archive_must_be_below_the_active_marker(self) -> None:
        root = self.base / "archive max"
        write_project(root, "# Todos\n<!-- next-id: 10 -->\n\n## Active\n1. [ ] one\n", "## Archive\n\n41. [x] history\n")
        result = invoke(TEST_CLI, root)
        self.assertEqual(1, result.returncode)
        summary = self.assert_json(result)
        self.assertEqual(41, summary["max_id"])
        stale = next(issue for issue in summary["issues"] if issue["code"] == "stale_marker")
        self.assertEqual({"next_id": 10, "max_id": 41}, {key: stale[key] for key in ("next_id", "max_id")})

    def test_crlf_multiline_comments_and_fences_are_ignored(self) -> None:
        root = self.base / "line endings"
        active = (
            "# Todos\r\n<!-- next-id: 5 -->\r\n\r\n## Work\r\n"
            "2. [ ] Real item\r\n  77. [ ] continuation text\r\n\r\n```md\r\n99. [ ] Example\r\n```\r\n"
            "<!--\r\n88. [ ] hidden\r\n-->\r\n3. [x] After comment\r\n"
        )
        write_project(root, active)
        result = invoke(TEST_CLI, root)
        self.assertEqual(0, result.returncode, result.stderr)
        summary = self.assert_json(result)
        self.assertEqual([2, 3], [item["id"] for item in summary["matches"]])
        self.assertEqual([5, 14], [item["line"] for item in summary["matches"]])

    def test_heading_closing_hash_does_not_strip_csharp(self) -> None:
        root = self.base / "csharp section"
        write_project(root, "# Todos\n<!-- next-id: 2 -->\n\n## C#\n1. [ ] language section\n")
        result = invoke(TEST_CLI, root, "--id", "1")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("C#", self.assert_json(result)["matches"][0]["section"])

    def test_malformed_record_makes_lookup_unknown(self) -> None:
        root = self.base / "malformed record"
        write_project(root, "# Todos\n<!-- next-id: 18 -->\n\n## Work\n17. [ ] Real\n18. missing checkbox\n")
        result = invoke(TEST_CLI, root, "--id", "17")
        self.assertEqual(1, result.returncode)
        summary = self.assert_json(result)
        self.assertFalse(summary["complete"])
        self.assertEqual("unknown", summary["lookup"])
        self.assertIn("malformed_record", [issue["code"] for issue in summary["issues"]])

    def test_unterminated_comment_and_fence_make_scan_incomplete(self) -> None:
        for name, tail, expected in (
            ("comment", "<!-- hidden task\n", "unterminated_comment"),
            ("fence", "```md\n17. [ ] concealed\n", "unterminated_fence"),
        ):
            with self.subTest(name=name):
                root = self.base / name
                write_project(root, "# Todos\n<!-- next-id: 18 -->\n\n## Work\n17. [ ] Real\n" + tail)
                result = invoke(TEST_CLI, root, "--id", "17")
                self.assertEqual(1, result.returncode)
                summary = self.assert_json(result)
                self.assertFalse(summary["complete"])
                self.assertEqual("unknown", summary["lookup"])
                self.assertIn(expected, [issue["code"] for issue in summary["issues"]])

    def test_marker_must_be_unique_positive_decimal_and_current(self) -> None:
        cases = (
            ("missing", "# Todos\n\n## Work\n1. [ ] item\n", "missing_marker"),
            ("duplicate", "# Todos\n<!-- next-id: 2 -->\n<!-- next-id: 3 -->\n1. [ ] item\n", "marker_count"),
            ("zero", "# Todos\n<!-- next-id: 0 -->\n1. [ ] item\n", "invalid_marker"),
            ("malformed", "# Todos\n<!-- next-id: 2 extra -->\n1. [ ] item\n", "invalid_marker"),
        )
        for name, active, issue_code in cases:
            with self.subTest(name=name):
                root = self.base / name
                write_project(root, active)
                result = invoke(TEST_CLI, root)
                self.assertEqual(1, result.returncode)
                summary = self.assert_json(result)
                self.assertIn(issue_code, [issue["code"] for issue in summary["issues"]])

    @unittest.skipIf(os.name == "nt", "symlink creation may require Windows developer mode")
    def test_linked_inputs_and_roots_are_rejected(self) -> None:
        external = self.base / "outside.md"
        external.write_text("<!-- next-id: 2 -->\n1. [ ] external\n", encoding="utf-8")
        linked_root = self.base / "linked root"
        linked_root.symlink_to(self.base, target_is_directory=True)
        root_result = invoke(TEST_CLI, linked_root)
        self.assertEqual(1, root_result.returncode)
        self.assertIn("linked_root", [issue["code"] for issue in self.assert_json(root_result)["issues"]])

        root = self.base / "linked parent"
        (root / "brain").parent.mkdir(parents=True)
        (root / "brain").symlink_to(self.base, target_is_directory=True)
        parent_result = invoke(TEST_CLI, root)
        self.assertEqual(1, parent_result.returncode)
        self.assertIn("linked_input", [issue["code"] for issue in self.assert_json(parent_result)["issues"]])

        root = self.base / "linked input"
        (root / "brain").mkdir(parents=True)
        (root / "brain/todos.md").symlink_to(external)
        active_result = invoke(TEST_CLI, root)
        self.assertEqual(1, active_result.returncode)
        self.assertIn("linked_input", [issue["code"] for issue in self.assert_json(active_result)["issues"]])

        root = self.base / "linked archive"
        (root / "brain").mkdir(parents=True)
        (root / "brain/todos.md").write_text("<!-- next-id: 2 -->\n1. [ ] local\n", encoding="utf-8")
        (root / "brain/archive").symlink_to(self.base, target_is_directory=True)
        archive_result = invoke(TEST_CLI, root)
        self.assertEqual(1, archive_result.returncode)
        self.assertIn("linked_input", [issue["code"] for issue in self.assert_json(archive_result)["issues"]])

    @unittest.skipUnless(os.name == "nt", "Windows directory junctions require Windows")
    def test_windows_junction_roots_and_inputs_are_rejected(self) -> None:
        outside = self.base / "outside project"
        write_project(outside, "<!-- next-id: 50 -->\n41. [ ] external\n", "42. [x] archived\n")
        external_digest = tree_digest(outside)
        for todo_id in ("41", "42"):
            direct = invoke(TEST_CLI, outside, "--id", todo_id)
            self.assertEqual(0, direct.returncode)
            self.assertEqual("unique", self.assert_json(direct)["lookup"])
        root_link = self.base / "junction root"
        brain_link = self.base / "brain junction" / "brain"
        archive_link = self.base / "archive junction" / "brain" / "archive"
        brain_link.parent.mkdir()
        write_project(archive_link.parents[1], "<!-- next-id: 50 -->\n41. [ ] local\n")

        for link, target, project, todo_id in (
            (root_link, outside, root_link, "41"),
            (brain_link, outside / "brain", brain_link.parent, "41"),
            (archive_link, outside / "brain/archive", archive_link.parents[1], "42"),
        ):
            with self.subTest(link=link):
                subprocess.run(
                    ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(target)],
                    check=True,
                    capture_output=True,
                    timeout=10,
                )
                self.addCleanup(link.rmdir)
                self.assertTrue(link.is_junction())
                result = invoke(TEST_CLI, project, "--id", todo_id)
                self.assertEqual(1, result.returncode)
                summary = self.assert_json(result)
                self.assertFalse(summary["complete"])
                self.assertEqual("unknown", summary["lookup"])
                self.assertEqual([], summary["matches"])
                self.assertEqual(external_digest, tree_digest(outside))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO creation is not available on this platform")
    def test_fifo_input_is_rejected_without_blocking(self) -> None:
        root = self.base / "fifo input"
        (root / "brain").mkdir(parents=True)
        os.mkfifo(root / "brain/todos.md")
        result = invoke(TEST_CLI, root)
        self.assertEqual(1, result.returncode)
        self.assertIn("non_regular_input", [issue["code"] for issue in self.assert_json(result)["issues"]])

    def test_missing_required_file_and_non_regular_archive_fail(self) -> None:
        root = self.base / "missing active"
        root.mkdir()
        missing = invoke(TEST_CLI, root)
        self.assertEqual(1, missing.returncode)
        self.assertFalse(self.assert_json(missing)["complete"])

        root = self.base / "directory archive"
        write_project(root, "<!-- next-id: 2 -->\n1. [ ] item\n")
        (root / "brain/archive/todos.md").mkdir(parents=True)
        result = invoke(TEST_CLI, root)
        self.assertEqual(1, result.returncode)
        self.assertIn("non_regular_input", [issue["code"] for issue in self.assert_json(result)["issues"]])

    def test_invalid_utf8_and_bad_arguments_are_distinct(self) -> None:
        root = self.base / "bad utf8"
        (root / "brain").mkdir(parents=True)
        (root / "brain/todos.md").write_bytes(b"\xff")
        result = invoke(TEST_CLI, root)
        self.assertEqual(1, result.returncode)
        self.assertIn("invalid_utf8", [issue["code"] for issue in self.assert_json(result)["issues"]])

        bad_id = invoke(TEST_CLI, root, "--id", "0")
        self.assertEqual(2, bad_id.returncode)
        self.assertEqual("", bad_id.stdout)
        self.assertTrue(bad_id.stderr)
        abbreviated = subprocess.run([sys.executable, str(PORTABLE_CLI), "--ro", str(root)], capture_output=True, text=True)
        self.assertEqual(2, abbreviated.returncode)
        self.assertEqual("", abbreviated.stdout)

    def test_oversized_decimal_input_is_a_domain_error_without_traceback(self) -> None:
        root = self.base / "oversized decimal"
        huge = "9" * 5000
        write_project(root, f"# Todos\n<!-- next-id: 2 -->\n\n## Work\n{huge}. [ ] too large\n")
        result = invoke(TEST_CLI, root)
        self.assertEqual(1, result.returncode)
        self.assertIn("malformed_record", [issue["code"] for issue in self.assert_json(result)["issues"]])
        bad_id = invoke(TEST_CLI, root, "--id", huge)
        self.assertEqual(2, bad_id.returncode)
        self.assertEqual("", bad_id.stdout)
        self.assertNotIn("Traceback", bad_id.stderr)
        marker_root = self.base / "oversized marker"
        write_project(marker_root, f"# Todos\n<!-- next-id: {huge} -->\n1. [ ] item\n")
        marker = invoke(TEST_CLI, marker_root)
        self.assertEqual(1, marker.returncode)
        self.assertIn("invalid_marker", [issue["code"] for issue in self.assert_json(marker)["issues"]])

    def test_signal_exits_are_130_and_143_without_traceback(self) -> None:
        if os.name != "posix":
            self.skipTest("signal status assertions target the supported POSIX CLI environments")
        root = self.base / "signal input"
        payload = "# Todos\n<!-- next-id: 2 -->\n\n## Work\n" + "ordinary text\n" * 700000
        write_project(root, payload)
        command = [sys.executable, str(TEST_CLI), "--root", str(root)]
        for signum, expected_status in ((signal.SIGINT, 130), (signal.SIGTERM, 143)):
            with self.subTest(signal=signum):
                process = subprocess.Popen(command, cwd=Path.cwd(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    time.sleep(0.1)
                    if process.poll() is not None:
                        stdout, stderr = process.communicate()
                        self.fail(f"signal fixture completed before delivery: {process.returncode}; {stderr}")
                    process.send_signal(signum)
                    stdout, stderr = process.communicate(timeout=15)
                    self.assertEqual(expected_status, process.returncode, stderr)
                    self.assertEqual("", stdout)
                    self.assertNotIn("Traceback", stderr)
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.communicate()

    def test_repeated_scans_are_stable_and_read_only_with_positive_hash_control(self) -> None:
        root = self.base / "read only space"
        write_project(root, "# Todos\n<!-- next-id: 18 -->\n\n## Work\n17. [ ] item\n", "## History\n1. [x] old\n")
        before = tree_digest(root)
        first = invoke(TEST_CLI, root)
        second = invoke(TEST_CLI, root)
        lookup_first = invoke(TEST_CLI, root, "--id", "17")
        lookup_second = invoke(TEST_CLI, root, "--id", "17")
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(lookup_first.stdout, lookup_second.stdout)
        self.assertEqual(before, tree_digest(root))

        control = self.base / "positive change control"
        shutil.copytree(root, control)
        control_before = tree_digest(control)
        (control / "brain/todos.md").write_text((control / "brain/todos.md").read_text() + "\n", encoding="utf-8")
        self.assertNotEqual(control_before, tree_digest(control))

    def test_portable_and_installed_entry_points_match(self) -> None:
        self.assertTrue(PORTABLE_CLI.is_file())
        self.assertTrue(INSTALLED_CLI.is_file())
        self.assertEqual(PORTABLE_CLI.read_bytes(), INSTALLED_CLI.read_bytes())
        root = self.base / "two entry points"
        write_project(root, "# Todos\n<!-- next-id: 2 -->\n\n## Work\n1. [ ] item\n")
        for script in dict.fromkeys((PORTABLE_CLI, INSTALLED_CLI, TEST_CLI)):
            with self.subTest(script=script):
                result = invoke(script, root)
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertTrue(self.assert_json(result)["complete"])


if __name__ == "__main__":
    unittest.main()
