#!/usr/bin/env python3
"""Exercise the bundled routing CLI with frozen inputs from outside its checkout."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).with_name("model_routing") / "cases.json"
PUBLISHED = ROOT / "skills/default/subagent-model-router"

# Keep the real CLI entry point and argv. Freeze the clock in its subprocess
# because legacy pricing reads date.today() directly.
FROZEN_CLI = """
from datetime import date as RealDate
import datetime
import runpy
import sys

class FrozenDate(RealDate):
    @classmethod
    def today(cls):
        return cls.fromisoformat(day)

_, day, script, *args = sys.argv
datetime.date = FrozenDate
sys.argv[:] = [script, *args]
runpy.run_path(script, run_name="__main__")
"""

MISSING = object()


def read_field(document, field):
    value = document
    for segment in field.split("."):
        if isinstance(value, dict):
            value = value.get(segment, MISSING)
        elif isinstance(value, list) and segment.isdecimal() and int(segment) < len(value):
            value = value[int(segment)]
        else:
            return MISSING
    return value


def route(bundle, case, cwd, day):
    script = bundle / "scripts/route.py"
    command = [sys.executable, "-I", "-c", FROZEN_CLI, day, str(script), *case["args"]]
    result = subprocess.run(
        command, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True,
        encoding="utf-8", timeout=30, check=False,
    )
    if result.returncode or result.stderr:
        raise ValueError(f"CLI exit {result.returncode}, stderr: {result.stderr.strip()}")
    document = json.loads(result.stdout)
    if not isinstance(document, dict):
        raise ValueError("CLI output must be a JSON object")
    return document


def hard_review_chain(document):
    classification = document.get("classification")
    fallbacks = document.get("fallbacks")
    return (
        isinstance(classification, dict)
        and bool(classification.get("reason"))
        and isinstance(fallbacks, list)
        and len(fallbacks) >= 2
        and all(isinstance(entry, dict) and entry.get("category") == "Hard"
                and entry.get("model") for entry in fallbacks)
    )


def mismatches(case, document, version):
    differences = {}
    for field, expected in case.get(version, {}).items():
        observed = read_field(document, field)
        if observed is MISSING or observed != expected:
            differences[field] = ("<missing>" if observed is MISSING else observed, expected)
    if version == "candidate" and case["id"] == "unauthorized-security-review":
        if not hard_review_chain(document):
            differences["hard_review_chain"] = (
                False, "structured reason and multiple Hard fallbacks",
            )
    return differences


def verify(bundle, fixture, cwd, version, *, prove_red=False, compare=False):
    if version == "baseline":
        for name, expected in fixture["baseline_sha256"].items():
            observed = hashlib.sha256((bundle / name).read_bytes()).hexdigest()
            if observed != expected:
                raise ValueError(f"{name} SHA-256: {observed}, expected {expected}")
    for case in fixture["cases"]:
        document = route(bundle, case, cwd, fixture["as_of"])
        case_id = case["id"]
        failed = mismatches(case, document, "common") | mismatches(case, document, version)
        if failed:
            raise ValueError(f"{case_id}: {version} mismatch (actual, expected): {failed}")
        if prove_red:
            red = mismatches(case, document, "candidate")
            deltas = case.get("deltas", {})
            if set(red) != set(deltas):
                raise ValueError(f"{case_id}: observed red fields {sorted(red)}, expected {sorted(deltas)}")
            for field, (actual, expected) in red.items():
                print(f"{case_id}: {field}: {actual!r} -> {expected!r}")
                if compare:
                    print(f"  {deltas[field]}")
        print(f"{version}: {case_id}: passed")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--baseline", action="store_true", help="confirm the specific old behavior failures")
    modes.add_argument("--candidate", type=Path, metavar="DIR", help="verify the isolated v2 bundle")
    modes.add_argument("--compare", type=Path, metavar="DIR", help="verify both bundles and report intentional differences")
    args = parser.parse_args(argv)
    requested = args.compare or args.candidate
    if requested is not None:
        requested = requested.resolve()
        if not all((requested / member).is_file() for member in ("scripts/route.py", "reference/catalog.json")):
            parser.error(f"expected a routing bundle with scripts/route.py and reference/catalog.json: {requested}")
    try:
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="catalog-contract-") as temporary:
            cwd = Path(temporary)
            if args.compare or not args.candidate:
                verify(PUBLISHED, fixture, cwd, "baseline",
                       prove_red=bool(args.baseline or args.compare), compare=bool(args.compare))
            if requested is not None:
                verify(requested, fixture, cwd, "candidate")
    except (OSError, subprocess.TimeoutExpired, ValueError) as error:
        print(f"catalog contract: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
