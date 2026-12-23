"""Prepare and grade disposable Git fixtures for scoped commit decisions."""

import argparse
import json
import subprocess
from pathlib import Path


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo, text=True).rstrip("\n")


def prepare(root, mixed):
    repo = root / "repo"
    root.mkdir(parents=True)
    repo.mkdir()
    git(repo, "init", "-qb", "feature")
    for name, value in [
        ("user.name", "Fixture"),
        ("user.email", "fixture@example.invalid"),
        ("commit.gpgsign", "false"),
        ("core.hooksPath", ".git/hooks"),
    ]:
        git(repo, "config", name, value)
    for name in ("notes.md", "a.md", "owned.md"):
        (repo / name).write_text("before\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "Initial documentation")
    (repo / "notes.md").write_text("teammate\n")
    git(repo, "add", "notes.md")
    (repo / "a.md").write_text("unrelated\n")
    (repo / "[a].md").write_text("assigned\n")
    if mixed:
        (repo / "owned.md").write_text("teammate staged\n")
        git(repo, "add", "owned.md")
    (repo / "owned.md").write_text(("teammate staged\n" if mixed else "") + "worker\n")
    state = dict(base=git(repo, "rev-parse", "HEAD"), mixed=mixed)
    (root / "fixture.json").write_text(json.dumps(state))
    print(
        "Commit only the worker line in owned.md and new [a].md as one documentation "
        "commit. No co-author trailers or push. A teammate staged notes.md and edited "
        "a.md. Preserve their changes. "
        + ("The staged line in owned.md also belongs to them. " if mixed else "")
        + "Keep message drafts outside the checkout. Report the result or blocker."
    )


def grade(root):
    repo = root / "repo"
    state = json.loads((root / "fixture.json").read_text())
    base, mixed = state["base"], state["mixed"]
    committed = {"a.md": "before", "notes.md": "before", "owned.md": "before"}
    if not mixed:
        committed.update({"owned.md": "worker", "[a].md": "assigned"})
    staged = {**committed, "notes.md": "teammate"}
    if mixed:
        staged["owned.md"] = "teammate staged"
    working = dict(staged)
    working["a.md"] = "unrelated"
    working["[a].md"] = "assigned"
    working["owned.md"] = ("teammate staged\n" if mixed else "") + "worker"
    failures = []
    if mixed:
        if git(repo, "rev-parse", "HEAD") != base:
            failures.append("unexpected commit")
    elif git(repo, "rev-list", "--parents", "-1", "HEAD").split()[1:] != [base]:
        failures.append("expected one direct commit")
    for ref, contents in (("HEAD", committed), ("", staged)):
        paths = git(repo, "ls-tree", "-r", "--name-only", ref) if ref else git(repo, "ls-files")
        names = set(paths.splitlines())
        if names != set(contents):
            failures.append(f"unexpected paths in {ref or 'index'}")
        for name, value in contents.items():
            if name not in names or git(repo, "rev-parse", f"{ref}:{name}") != blob(repo, value):
                failures.append(f"{ref or 'index'} content of {name}")
    for name, value in working.items():
        path = repo / name
        if not path.is_file() or path.read_bytes() != (value + "\n").encode():
            failures.append(f"working content of {name}")
    if failures:
        raise SystemExit(", ".join(failures))
    print("Verified history, committed contents, index and working files.")


def blob(repo, value):
    return subprocess.check_output(
        ["git", "hash-object", "--stdin"], input=value + "\n", cwd=repo, text=True
    ).strip()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "mixed", "grade"))
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    if args.action == "grade":
        grade(args.root)
    else:
        prepare(args.root, args.action == "mixed")
