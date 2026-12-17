"""Rerun a historical gate after promotion removes the comparison bundle."""

import argparse
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile


PLAN = Path("brain/plans/model-catalog-editor/plan.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("milestone", choices=("m1", "m2"))
    parser.add_argument("check")
    args = parser.parse_args()
    archive = subprocess.check_output([
        "git", "archive", "--format=tar", args.revision, str(PLAN),
        "skills/default/subagent-model-router", "scripts/tests/tooling",
    ])
    with tempfile.TemporaryDirectory(prefix="catalog-replay-") as directory:
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            bundle.extractall(directory, filter="data")
        plan = json.loads((Path(directory) / PLAN).read_text(encoding="utf-8"))
        for milestone in plan["milestones"]:
            if milestone["id"] != args.milestone:
                continue
            for check in milestone["required_checks"]:
                if check["id"] == args.check and check["runner"] == "local":
                    print("Historical replay", args.revision, check["cmd"], flush=True)
                    return subprocess.run(
                        check["cmd"], cwd=Path(directory) / check.get("cwd", "."),
                        timeout=check.get("timeout_seconds", 300),
                    ).returncode
        parser.error("local check missing from the pinned plan")


if __name__ == "__main__":
    raise SystemExit(main())
