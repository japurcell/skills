"""Exercise the scoped workflow grader against actual Git state."""

import tempfile
import unittest
from pathlib import Path

from scoped_workflow import git, grade, prepare


class ScopedWorkflowTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "run"
        self.repo = self.root / "repo"

    def test_literal_selection_preserves_staging_and_similar_filename(self):
        prepare(self.root, mixed=False)
        paths = ["[a].md", "owned.md"]
        git(self.repo, "--literal-pathspecs", "add", "--", *paths)
        git(self.repo, "--literal-pathspecs", "commit", "--only", "-qm", "Docs", "--", *paths)
        grade(self.root)
        git(self.repo, "add", "a.md")
        with self.assertRaisesRegex(SystemExit, "index content of a.md"):
            grade(self.root)

    def test_mixed_file_requires_unchanged_index_and_working_tree(self):
        prepare(self.root, mixed=True)
        grade(self.root)
        git(self.repo, "add", "owned.md")
        with self.assertRaisesRegex(SystemExit, "index content of owned.md"):
            grade(self.root)

    def test_uncommitted_assignment_fails(self):
        prepare(self.root, mixed=False)
        with self.assertRaisesRegex(SystemExit, "expected one direct commit"):
            grade(self.root)


if __name__ == "__main__":
    unittest.main()
