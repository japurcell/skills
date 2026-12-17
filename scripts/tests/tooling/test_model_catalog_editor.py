#!/usr/bin/env python3
"""Offline tests of the catalog editor against disposable checkout copies."""
import concurrent.futures
from contextlib import contextmanager
import hashlib
from http.client import HTTPConnection
import importlib.util
import json
import os
from pathlib import Path
import select
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[3]
LAUNCHER = Path("scripts/edit-model-catalog.py")
ROUTER = Path("skills/default/subagent-model-router")
CATALOG = ROUTER / "reference/catalog.json"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def exchange(url, path, method="GET", body=None, headers=None, from_json=True):
    address = urlsplit(url)
    with_connection = HTTPConnection(address.hostname, address.port, timeout=5)
    try:
        if body is not None and from_json:
            body = json.dumps(body).encode("utf-8")
        with_connection.request(method, path, body, headers or {})
        response = with_connection.getresponse()
        raw = response.read()
        response_headers = dict(response.getheaders())
        if response_headers.get("Content-Type", "").startswith("application/json"):
            raw = json.loads(raw)
        return response.status, response_headers, raw
    finally:
        with_connection.close()


def get_catalog(url):
    status, headers, data = exchange(url, "/api/catalog")
    if status != 200:
        raise AssertionError((status, data))
    return headers["X-Catalog-Token"], data


def post(url, token, name, body):
    return exchange(url, f"/api/{name}", "POST", body, {
        "Origin": url, "X-Catalog-Token": token, "Content-Type": "application/json",
    })


class EditorTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home"
        self.home.mkdir()
        self.checkout = Path(temporary.name) / "checkout"
        self.env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home),
                    "PYTHONDONTWRITEBYTECODE": "1"}
        for relative in (
            LAUNCHER, ROUTER / "scripts/route.py", CATALOG, Path("scripts/catalog_updates.py"),
            *(path.relative_to(ROOT) for path in (ROOT / "scripts/model-catalog-editor").rglob("*")
              if path.is_file()),
        ):
            target = self.checkout / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / relative, target)
        self.catalog = self.checkout / CATALOG
        self.original = self.catalog.read_bytes()

    def load_editor(self):
        spec = importlib.util.spec_from_file_location("test_editor", self.checkout / LAUNCHER)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def install_routing_fixture(self, **categories):
        catalog = json.loads(self.original)
        for category, memberships in categories.items():
            catalog["categories"][category]["models"] = [
                {"id": model_id, "effort": effort} for model_id, effort in memberships
            ]
            for model_id, _ in memberships:
                catalog["models"][model_id] = {
                    "display_name": model_id,
                    "provider": "Test provider",
                    "family": "editor-test",
                    "availability": "GA",
                    "eligibility": {},
                    "effort_eligibility": {},
                    "efforts": ["medium", "high"],
                    "routing_policy": "automatic",
                    "rates": [],
                    "verification": {},
                }
        self.catalog.write_text(json.dumps(catalog), encoding="utf-8")
        self.original = self.catalog.read_bytes()

    def install_simple_pair(self):
        self.install_routing_fixture(
            Simple=[("editor-test-first", "medium"), ("editor-test-second", "medium")],
        )

    @contextmanager
    def launch(self):
        args = [sys.executable, str(self.checkout / LAUNCHER), "--no-open", "--offline"]
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              cwd=self.home, env=self.env) as process:
            try:
                if os.name != "nt":
                    ready, _, _ = select.select([process.stdout], [], [], 10)
                    self.assertTrue(ready, "Timed out waiting for the editor URL.")
                url = process.stdout.readline().strip()
                if not url:
                    self.fail(process.stderr.read())
                self.assertRegex(url, r"^http://127\.0\.0\.1:[1-9][0-9]*$")
                yield url
            finally:
                if process.poll() is None:
                    if os.name == "nt":
                        process.terminate()
                    else:
                        process.send_signal(signal.SIGINT)
                try:
                    _, stderr = process.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
                    raise
                if os.name != "nt":
                    self.assertEqual(process.returncode, 130, stderr)

    def test_offline_updates_compare_dismiss_revisit_and_never_save(self):
        import copy
        from datetime import datetime, timezone

        model_id = "editor-update-model"
        catalog = json.loads(self.original)
        catalog["models"][model_id] = {
            "display_name": "Editor Update Model",
            "provider": "OpenAI",
            "family": "editor-test",
            "availability": "GA",
            "eligibility": {},
            "effort_eligibility": {},
            "efforts": [],
            "routing_policy": "automatic",
            "rates": [{"condition": "default", "input": 1, "cached_input": 0.1, "cache_write": 0.5, "output": 1}],
            "verification": {},
        }
        self.catalog.write_text(json.dumps(catalog), encoding="utf-8")
        self.original = self.catalog.read_bytes()
        pricing = """## How model pricing works

All rates are USD.

## Pricing tables

All prices are **per 1 million tokens**.

### OpenAI

| Model | Release status | Category | Input | Cached input | Cache write | Output |
| --- | --- | --- | --- | --- | --- | --- |
| Editor Update Model | GA | Lightweight | $1.00 | $0.10 | $0.50 | $2.00 |
"""
        module = self.load_editor()
        editor = module.Editor(module.load_router(), self.checkout / "state", True)
        editor.discovery.write_local(editor.update_cache / "pricing.json", {
            "markdown": pricing, "content_hash": digest(pricing.encode()),
            "status": "current", "stale": False, "verified_at": datetime.now(timezone.utc).isoformat(),
        })
        with self.launch() as url:
            token, data = get_catalog(url)
            status, _, cached = exchange(url, "/api/updates")
            self.assertEqual(status, 200)
            self.assertTrue(cached["offline"])
            self.assertFalse(cached["checking"])
            self.assertEqual(cached["sources"]["pricing"]["status"], "unchecked")
            self.assertEqual(post(url, token, "updates", {"action": "refresh"})[0], 200)
            arguments = {"action": "compare", "base": data["catalog"], "draft": copy.deepcopy(data["catalog"])}
            self.assertEqual(post(url, token, "updates", arguments)[2]["suggestions"], [])

            # The child server hashes its checkout path for local state.
            checkout_key = hashlib.sha256(os.fsencode(editor.catalog.parents[4])).hexdigest()
            state = self.home / ("Library/Application Support" if sys.platform == "darwin" else
                                 "AppData/Local" if os.name == "nt" else ".local/state")
            state = state / "model-catalog-editor" / checkout_key / "updates"
            state.mkdir(parents=True)
            shutil.copy2(editor.update_cache / "pricing.json", state / "pricing.json")
            status, _, result = post(url, token, "updates", arguments)
            self.assertEqual(status, 200)
            self.assertEqual(result["profiles"][model_id]["pricing_class"], "Lightweight")
            update = next(item for item in result["suggestions"] if item["model_id"] == model_id)
            self.assertTrue(update["preselected"])
            action = {"fingerprints": [update["fingerprint"]]}
            self.assertEqual(post(url, token, "updates", {"action": "dismiss", **action})[0], 200)
            self.assertTrue(post(url, token, "updates", arguments)[2]["suggestions"][0]["dismissed"])
            self.assertEqual(post(url, token, "updates", {"action": "revisit", **action})[0], 200)
            arguments["draft"]["models"][model_id]["rates"][0]["output"] = 9
            conflict = post(url, token, "updates", arguments)[2]["suggestions"][0]
            self.assertEqual(conflict["confidence"], "conflict")
            self.assertIsNone(conflict["action"])
        self.assertEqual(self.catalog.read_bytes(), self.original)

    def test_dismiss_and_revisit_lock_the_entire_read_modify_write(self):
        from datetime import date

        module = self.load_editor()
        editor = module.Editor(module.load_router(), self.checkout / "state", True)
        path = editor.update_cache / "dismissed.json"
        events = []
        save_lock = module.save_lock
        read_local = editor.discovery.read_local
        write_local = editor.discovery.write_local

        @contextmanager
        def record_lock(state):
            with save_lock(state):
                events.append("lock")
                yield
            events.append("unlock")

        def read(file, default):
            if file == path:
                events.append("read")
            return read_local(file, default)

        def write(file, data):
            if file == path:
                events.append("write")
            write_local(file, data)

        first, second = "a" * 64, "b" * 64
        with (patch.object(module, "save_lock", record_lock),
              patch.object(editor.discovery, "read_local", read),
              patch.object(editor.discovery, "write_local", write)):
            editor.updates(date.today(), {"action": "dismiss", "fingerprints": [first, second]})
            editor.updates(date.today(), {"action": "revisit", "fingerprints": [first]})
        self.assertEqual(events, ["lock", "read", "write", "unlock"] * 2)
        self.assertEqual(read_local(path, []), [second])

    def test_browser_failure_instructs_manual_relaunch(self):
        self.env["PYTHONPATH"] = str(self.home)
        for behavior, detail in (("return False", None), ('raise Error("browser offline")', "browser offline")):
            for flags in ([], ["--offline"]):
                with self.subTest(behavior=behavior, flags=flags):
                    (self.home / "webbrowser.py").write_text(
                        f"class Error(Exception): pass\ndef open(url): {behavior}\n",
                        encoding="utf-8",
                    )
                    result = subprocess.run(
                        [sys.executable, str(self.checkout / LAUNCHER), *flags],
                        cwd=self.home, env=self.env, capture_output=True, text=True, timeout=5,
                    )
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertEqual(result.stdout, "")
                    command = "python3 scripts/edit-model-catalog.py --no-open"
                    self.assertIn(" ".join([command, *flags]) + "\n", result.stderr)
                    if detail:
                        self.assertIn(detail, result.stderr)
        with self.launch() as url:
            self.assertEqual(exchange(url, "/")[0], 200)

    def test_help_without_router_and_exit_on_misuse(self):
        (self.checkout / ROUTER / "scripts/route.py").unlink()
        for flag, status in (("--help", 0), ("--unexpected", 2)):
            with self.subTest(flag=flag):
                result = subprocess.run([sys.executable, str(self.checkout / LAUNCHER), flag],
                                        cwd=self.home, env=self.env, capture_output=True,
                                        text=True, timeout=5)
                self.assertEqual(result.returncode, status)
                if status == 0:
                    self.assertIn("--no-open", result.stdout)
                    self.assertIn("--offline", result.stdout)
                    self.assertEqual(result.stderr, "")
        self.assertEqual(list(self.home.iterdir()), [])

    def test_static_and_request_guards(self):
        with self.launch() as url:
            status, headers, raw = exchange(url, "/")
            self.assertEqual(status, 200)
            self.assertIn(b"Model catalog", raw)
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
            self.assertEqual(headers["Cache-Control"], "no-store")
            token, _ = get_catalog(url)
            for path in ("/scripts/", "/%2e%2e/catalog.json", "/api/catalog?extra=1"):
                self.assertEqual(exchange(url, path)[0], 404)
            for bad in ({"Host": "attacker.example"}, {"Origin": "https://attacker.example"},
                        {"Origin": "null"}):
                status, headers, _ = exchange(url, "/api/catalog", headers=bad)
                self.assertEqual(status, 403)
                self.assertNotIn("X-Catalog-Token", headers)
                self.assertNotIn("Access-Control-Allow-Origin", headers)
            headers = {"Origin": url, "X-Catalog-Token": token, "Content-Type": "application/json"}
            for bad in ({"Origin": "https://attacker.example"}, {"X-Catalog-Token": "incorrect"},
                        {"Origin": ""}, {"X-Catalog-Token": ""}):
                self.assertEqual(exchange(url, "/api/save", "POST", {}, headers | bad)[0], 403)
            for raw in (b'{"draft": NaN}', b'{"draft":{},"draft":{}}', b'[]', b'{', b'{"x":1e900}',
                        b'{"x":"\xff"}'):
                self.assertEqual(exchange(url, "/api/save", "POST", raw, headers, False)[0], 400)
            self.assertEqual(exchange(url, "/api/save", "POST", b'{}',
                                      headers | {"Content-Length": str(3 * 1024 * 1024)}, False)[0], 413)
            self.assertEqual(exchange(url, "/api/save", "POST", {},
                                      headers | {"Content-Type": "text/plain"})[0], 400)
            self.assertEqual(exchange(url, "/api/save", "POST", {},
                                      headers | {"Transfer-Encoding": "chunked"})[0], 400)
            self.assertEqual(self.catalog.read_bytes(), self.original)

    def test_preview_routes_the_draft_and_save_matches_public_cli(self):
        self.install_simple_pair()
        with self.launch() as url:
            token, saved = get_catalog(url)
            self.assertEqual(saved["revision"], digest(self.original))
            self.assertFalse(saved["read_only"])
            self.assertTrue(saved["rubric"])
            data = saved["catalog"]
            request = {"task": {"work": "bounded"}}
            usage = {"input_tokens": 50_000, "output_tokens": 5_000}
            supplied = {"usage": usage, "request": request}
            status, _, before = post(url, token, "preview", {"draft": data, **supplied})
            self.assertEqual(status, 200)
            chips = data["categories"]["Simple"]["models"]
            old_primary = before["decision"]["model"]
            chips.append(chips.pop(next(i for i, chip in enumerate(chips) if chip["id"] == old_primary)))
            status, _, preview = post(url, token, "preview", {"draft": data, **supplied})
            self.assertEqual(status, 200)
            self.assertNotEqual(preview["decision"]["model"], old_primary)
            self.assertEqual(self.catalog.read_bytes(), self.original)
            self.assertEqual(set(preview["prices"]), set(data["models"]))
            status, _, result = post(url, token, "save", {"draft": data, "revision": saved["revision"]})
            self.assertEqual(status, 200, result)
            self.assertEqual(result["revision"], digest(self.catalog.read_bytes()))
            self.assertEqual(result["catalog"], data)
            cli = subprocess.run([sys.executable, str(self.checkout / ROUTER / "scripts/route.py"),
                                  "--input", "-"], input=json.dumps({**request, "usage": usage}),
                                 capture_output=True, text=True, cwd=self.home, timeout=5, check=True)
            self.assertEqual(json.loads(cli.stdout), preview["decision"])

    def test_simulator_quotes_thresholds_and_explains_ineligible_candidates(self):
        self.install_simple_pair()
        with self.launch() as url:
            token, saved = get_catalog(url)
            draft = saved["catalog"]
            chips = draft["categories"]["Simple"]["models"]
            unavailable, available = (chip["id"] for chip in chips[:2])
            draft["models"][available]["rates"] = [
                {"condition": "≤100K", "input": 1, "cached_input": 0.25, "cache_write": 2, "output": 5},
                {"condition": ">100K", "input": 2, "cached_input": 0.5, "cache_write": 3, "output": 10},
            ]
            request = {
                "task": {"work": "bounded", "failure": {"model_unavailable": True}, "failed_model": unavailable},
                "usage": {"input_tokens": 98_000, "cached_input_tokens": 1001,
                          "cache_write_tokens": 1000, "output_tokens": 500},
            }
            status, _, preview = post(url, token, "preview", {"draft": draft, "request": request})
            self.assertEqual(status, 200, preview)
            self.assertEqual(preview["decision"]["model"], available)
            self.assertEqual(preview["prices"][available]["rate"]["condition"], ">100K")
            self.assertAlmostEqual(preview["decision"]["estimated_cost_usd"], 0.206002)
            self.assertIn(available, preview["comparable"])
            self.assertTrue(any(item["model"] == unavailable and "model_unavailable" in item["codes"]
                                for item in preview["rejections"]))
            self.assertEqual(self.catalog.read_bytes(), self.original)
            self.catalog.write_text(json.dumps(draft), encoding="utf-8")
            cli = subprocess.run([sys.executable, str(self.checkout / ROUTER / "scripts/route.py"),
                                  "--input", "-"], input=json.dumps(request),
                                 capture_output=True, text=True, cwd=self.home, timeout=5, check=True)
            self.assertEqual(json.loads(cli.stdout), preview["decision"])

    def test_simulator_reports_rejected_effort_for_a_model_eligible_in_another_category(self):
        model = "editor-test-retry"
        self.install_routing_fixture(Normal=[(model, "medium")], Hard=[(model, "high")])
        with self.launch() as url:
            token, saved = get_catalog(url)
            request = {"task": {"previous_category": "Normal", "failed_model": model,
                                "failed_effort": "medium", "failure": {"unsupported_effort": True}}}
            status, _, preview = post(url, token, "preview", {"draft": saved["catalog"], "request": request})
            self.assertEqual(status, 200, preview)
            decision = preview["decision"]
            self.assertTrue(any(entry["model"] == model and entry["category"] == "Hard"
                                and entry["reasoning_effort"] == "high"
                                for entry in [decision, *decision["fallbacks"]]))
            self.assertIn({"model": model, "codes": ["failed_effort"], "category": "Normal",
                           "efforts": ["medium"]}, preview["rejections"])
            cli = subprocess.run([sys.executable, str(self.checkout / ROUTER / "scripts/route.py"),
                                  "--input", "-"], input=json.dumps(request),
                                 capture_output=True, text=True, cwd=self.home, timeout=5, check=True)
            self.assertEqual(json.loads(cli.stdout), decision)

            request["task"]["failure"] = {"environment_error": True}
            status, _, blocked = post(url, token, "preview", {"draft": saved["catalog"], "request": request})
            self.assertEqual(status, 200, blocked)
            self.assertFalse(blocked["decision"]["route_available"])
            self.assertEqual(blocked["rejections"], blocked["decision"]["diagnostics"]["rejections"])
            self.assertEqual(blocked["rejections"][0]["codes"], ["environment_repair_required"])

    def test_board_assets_are_served_from_the_allowlist(self):
        with self.launch() as url:
            for path, mime in (("/editor.js", "text/javascript"), ("/styles.css", "text/css"),
                               ("/icons/openai.svg", "image/svg+xml")):
                status, headers, raw = exchange(url, path)
                self.assertEqual(status, 200, path)
                self.assertTrue(headers["Content-Type"].startswith(mime))
                self.assertTrue(raw)
            self.assertEqual(exchange(url, "/icons/unlisted.svg")[0], 404)

    def run_editor_js(self, source):
        node = shutil.which("node")
        self.assertIsNotNone(node, "Install Node.js to run the editor test suite. The editor itself uses no Node.js.")
        module = self.checkout / "editor.mjs"
        shutil.copyfile(self.checkout / "scripts/model-catalog-editor/editor.js", module)
        result = subprocess.run(
            [node, "--input-type=module", "-", str(module), str(self.catalog)],
            input=source, text=True, capture_output=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_pending_validation_keeps_only_unchanged_policy_inputs(self):
        self.run_editor_js(r"""
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
const {reusablePolicies} = await import(pathToFileURL(process.argv[2]));
const catalog = {family_policies: {"a*": "prohibited"}, models: {
  a: {routing_policy: "automatic"}, b: {routing_policy: "explicit_only"}
}};
const verified = {catalog, policies: {a: "prohibited", b: "explicit_only"}};
const next = structuredClone(catalog);
next.models.a.display_name = "Renamed";
next.models.b.routing_policy = "automatic";
assert.deepEqual(reusablePolicies(verified, next), {a: "prohibited"});
delete next.models.a;
assert.deepEqual(reusablePolicies(verified, next), {});
next.models = catalog.models;
next.family_policies = {};
assert.deepEqual(reusablePolicies(verified, next), {});
""")

    def test_simulator_displays_retirement_cutoffs_with_their_exceptions(self):
        self.run_editor_js(r"""
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";

const {routeRestrictionText} = await import(pathToFileURL(process.argv[2]));
const restrictions = {
  plan_any_of: ["copilot-pro-plus", "copilot-max"],
  retired_for_most_users_on: "2090-01-01",
  retirement_exception_plans: ["copilot-max"],
  additional_retirement_cutoffs: [{
    retired_for_most_users_on: "2091-01-01",
    retirement_exception_plans: ["copilot-pro-plus", "copilot-enterprise"],
  }],
};
const original = structuredClone(restrictions);
assert.deepEqual(routeRestrictionText(restrictions), [
  "Plan any of: copilot-pro-plus, copilot-max",
  "Retired for most users on: 2090-01-01 (except copilot-max)",
  "Retired for most users on: 2091-01-01 (except copilot-pro-plus, copilot-enterprise)",
]);
assert.deepEqual(restrictions, original);
assert.deepEqual(routeRestrictionText({retired_for_most_users_on: "2090-01-01"}), [
  "Retired for most users on: 2090-01-01",
]);
""")

    def test_reconcile_keeps_independent_edits_and_requires_overlap_decisions(self):
        self.run_editor_js(r"""
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
const {reconcile} = await import(pathToFileURL(process.argv[2]));
const base = {models: {a: {name: "A"}, b: {}}, order: ["a", "b"], effort: "medium"};
const local = {models: {a: {name: "New"}}, order: ["a"], effort: "medium"};
const disk = {models: {a: {name: "A"}, b: {note: "edited"}, c: {}}, order: ["b", "a"], effort: "high"};
const snapshots = structuredClone([base, local, disk]);
const conflicts = [];
const result = reconcile(base, local, disk, (path, left, right) => {
  conflicts.push(path);
  return path[0] === "order" ? left : right;
});
assert.deepEqual(conflicts, [["models", "b"], ["order"]]);
assert.deepEqual(result, {models: {a: {name: "New"}, b: {note: "edited"}, c: {}}, order: ["a"], effort: "high"});
assert.deepEqual([base, local, disk], snapshots);
const special = JSON.parse('{"__proto__":{"name":"A"}}');
assert.deepEqual(reconcile({}, special, {effort: "high"}, assert.fail), {...special, effort: "high"});
const catalog = {models: {a: {}}, categories: Object.fromEntries(
  ["Premium", "Hard", "Normal", "Simple"].map(lane => [lane, {models: []}]))};
const renamed = {...catalog, models: {b: {}}};
const addLeft = {...renamed, models: {b: {}, left: {}}};
const addRight = {...renamed, models: {b: {}, right: {}}};
assert.deepEqual(reconcile(catalog, addLeft, addRight, assert.fail).models, {b: {}, left: {}, right: {}});
const assigned = structuredClone(catalog);
assigned.categories.Normal.models.push({id: "a"});
for (const [left, right] of [[renamed, assigned], [assigned, renamed]]) {
  assert.equal(reconcile(catalog, left, right, (_, local) => local), left);
  assert.equal(reconcile(catalog, left, right, (_, local, disk) => disk), right);
}
const original = {...catalog, models: {a: {name: "Alpha"}, b: {name: "Beta"}}};
const alpha = {...catalog, models: {c: original.models.a, b: original.models.b}};
const beta = {...assigned, models: {c: original.models.b, a: original.models.a}};
assert.equal(reconcile(original, alpha, beta, (_, local) => local), alpha);
const retired = {...catalog, models: {}, retired_models: {former: {display_name: "Former"}}};
const corrected = {...retired, retired_models: {former: {display_name: "Corrected"}}};
assert.equal(reconcile(retired, renamed, corrected, (_, local, disk) => disk), corrected);
assert.equal(reconcile(retired, corrected, renamed, (_, local) => local), corrected);
assert.equal(reconcile(retired, catalog, renamed, (_, local) => local), catalog);
assert.deepEqual(reconcile(catalog, {...retired, local: true}, {...retired, disk: true}, assert.fail),
  {...retired, local: true, disk: true});
const separate = {...retired, retired_models: {...retired.retired_models, other: {display_name: "Other"}}};
assert.deepEqual(reconcile(separate, {...catalog, retired_models: {other: separate.retired_models.other}},
  {...renamed, retired_models: retired.retired_models}, assert.fail).models, {a: {}, b: {}});
""")

    def test_assignment_declares_explicit_effort_without_changing_other_assignments(self):
        self.run_editor_js(r"""
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
const {edit} = await import(pathToFileURL(process.argv[2]));
const id = "luna";
const original = {models: {luna: {efforts: ["medium"]}}, categories: {
  Hard: {default_effort: "high", models: []},
  Normal: {default_effort: "medium", models: [{id: "first"}, {id}]},
  Simple: {default_effort: "medium", models: [{id}]}
}};
for (const effort of ["low", "high", "xhigh", "max", "ultra", "host_default"]) {
  const change = {type: "membership", id, lane: "Normal", assigned: true, rank: 2, effort};
  const result = edit(original, change);
  assert.deepEqual(result.models.luna.efforts, ["medium", effort]);
  assert.deepEqual(result.categories.Normal.models, [{id: "first"}, {id, effort}]);
  assert.deepEqual(result.categories.Simple, original.categories.Simple);
  assert.deepEqual(edit(result, change), result);
  assert.deepEqual(edit(original, {...change, assigned: false}).models, original.models);
  const placed = edit(original, {type: "place", id, lane: "Hard", effort});
  assert.deepEqual(placed.models.luna.efforts, ["medium", effort]);
  assert.deepEqual(placed.categories.Hard.models, [{id, effort}]);
  assert.deepEqual(placed.categories.Simple, original.categories.Simple);
}
assert.deepEqual(original.models.luna.efforts, ["medium"]);
""")

    def test_retirement_keeps_restoration_facts_and_drops_live_state(self):
        self.install_routing_fixture(Hard=[("editor-test-hard", "high")])
        self.run_editor_js(r"""
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {pathToFileURL} from "node:url";

const [editorPath, catalogPath] = process.argv.slice(2);
const {edit} = await import(pathToFileURL(editorPath));
const original = JSON.parse(readFileSync(catalogPath, "utf8"));
const id = original.categories.Hard.models[0].id;
const model = original.models[id];
model.routing_policy = "explicit_only";
model.aliases = [{name: "GPT-6.2 Sol", from: "2026-12-01"}];
model.eligibility = {admin_only: true};
model.effort_eligibility = {high: {admin_only: true}};
const retired = edit(original, {type: "retire", id, date: "2026-12-16"});
const history = retired.retired_models[id];
for (const key of ["display_name", "provider", "family", "efforts",
                   "effort_eligibility", "eligibility", "routing_policy", "rates", "aliases"]) {
  assert.deepEqual(history[key], model[key], key);
}
assert.equal(history.retired_on, "2026-12-16");
assert.equal(history.availability, undefined);
assert.equal(history.verification, undefined);
assert.equal(retired.models[id], undefined);
assert(Object.values(retired.categories).every(category => category.models.every(chip => chip.id !== id)));
assert(original.models[id]);
""")

    def test_automatic_hard_guard_allows_repair_and_warns_about_empty_normal(self):
        self.install_routing_fixture(Hard=[("editor-test-hard", "high")])
        with self.launch() as url:
            token, initial = get_catalog(url)
            draft = initial["catalog"]
            hard = draft["categories"]["Hard"]
            first = hard["models"][0]
            hard["models"] = [first]
            model = draft["models"][first["id"]]
            policy = model["routing_policy"]
            model["routing_policy"] = "explicit_only"
            draft["categories"]["Normal"]["models"] = []
            payload = {"draft": draft, "revision": initial["revision"]}
            _, _, preview = post(url, token, "preview", {"draft": draft})
            codes = {issue["code"] for issue in preview["issues"]}
            self.assertIn("no_automatic_hard_path", codes)
            self.assertIn("empty_category", codes)
            self.assertEqual(post(url, token, "save", payload)[0], 422)
            self.assertEqual(self.catalog.read_bytes(), self.original)
            model["routing_policy"] = policy
            _, _, preview = post(url, token, "preview", {"draft": draft})
            self.assertEqual(preview["routes"]["Hard"][0]["model"], first["id"])
            self.assertEqual(post(url, token, "save", payload)[0], 200)

    def test_invalid_assignment_preserves_policy_and_price_display(self):
        self.install_routing_fixture(Hard=[("editor-test-hard", "high")])
        with self.launch() as url:
            token, initial = get_catalog(url)
            draft = initial["catalog"]
            draft["family_policies"]["editor-test-*"] = "prohibited"
            draft["categories"]["Hard"]["models"][0]["effort"] = "ultra"
            _, _, preview = post(url, token, "preview", {"draft": draft})
            self.assertIn("unsupported_effort", [issue["code"] for issue in preview["issues"]])
            self.assertIsNone(preview["decision"])
            self.assertEqual(preview["policies"]["editor-test-hard"], "prohibited")
            self.assertEqual(set(preview["prices"]), set(draft["models"]))

            draft["categories"]["Hard"]["models"][0]["effort"] = "high"
            draft["models"]["editor-test-hard"]["rates"] = [
                {"condition": "invalid", "input": 1, "cached_input": None, "cache_write": None, "output": 2}
            ]
            _, _, preview = post(url, token, "preview", {"draft": draft, "request": {}})
            self.assertTrue(any(".rates" in issue["path"] for issue in preview["issues"]))
            self.assertIsNone(preview["decision"])
            self.assertEqual(preview["policies"]["editor-test-hard"], "prohibited")
            self.assertEqual(post(url, token, "save", {"draft": draft, "revision": initial["revision"]})[0], 422)

    def test_two_tabs_stale_save_outside_edit_and_identical_retry(self):
        self.catalog.chmod(0o640)
        with self.launch() as url:
            token, tab_a = get_catalog(url)
            other_token, tab_b = get_catalog(url)
            self.assertEqual(token, other_token)
            data = tab_a["catalog"]
            model = next(iter(data["models"].values()))
            model["display_name"] = "Edited"
            status, _, saved = post(url, token, "save", {"draft": data, "revision": tab_a["revision"]})
            self.assertEqual(status, 200)
            self.assertEqual(stat.S_IMODE(self.catalog.stat().st_mode), 0o640)
            info = self.catalog.stat()
            self.assertEqual(post(url, token, "save", {"draft": data, "revision": saved["revision"]})[0], 200)
            self.assertEqual(self.catalog.stat().st_mtime_ns, info.st_mtime_ns)
            self.assertEqual(self.catalog.stat().st_ino, info.st_ino)
            changed = self.catalog.read_bytes() + b"\n"
            self.catalog.write_bytes(changed)
            for base in (tab_b, saved):
                status, _, conflict = post(url, token, "save", {"draft": data, "revision": base["revision"]})
                self.assertEqual(status, 409)
                self.assertEqual(conflict["revision"], digest(changed))
                self.assertEqual(conflict["catalog"], data)
                self.assertEqual(self.catalog.read_bytes(), changed)

    def test_two_processes_have_one_winner(self):
        with self.launch() as first, self.launch() as second:
            tokens = [get_catalog(url) for url in (first, second)]
            self.assertNotEqual(tokens[0][0], tokens[1][0])
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                def save(index, url):
                    token, snapshot = tokens[index]
                    next(iter(snapshot["catalog"]["models"].values()))["display_name"] = f"Writer {index}"
                    return post(url, token, "save", {
                        "draft": snapshot["catalog"], "revision": snapshot["revision"],
                    })
                results = [pool.submit(save, index, url) for index, url in enumerate((first, second))]
                results = [future.result() for future in results]
            self.assertCountEqual([result[0] for result in results], [200, 409])
            self.assertEqual(results[0][2]["revision"], results[1][2]["revision"])
            self.assertEqual(results[0][2]["revision"], digest(self.catalog.read_bytes()))

    def test_invalid_drafts_and_source_are_read_only(self):
        with self.launch() as url:
            token, initial = get_catalog(url)
            invalid = {**initial["catalog"], "categories": {}}
            status, _, preview = post(url, token, "preview", {"draft": invalid, "request": {}})
            self.assertEqual(status, 200)
            self.assertIsNone(preview["decision"])
            self.assertIn("categories", [issue["path"] for issue in preview["issues"]])
            status, _, error = post(url, token, "save", {"draft": invalid, "revision": initial["revision"]})
            self.assertEqual(status, 422)
            self.assertEqual(error["issues"], preview["issues"])
            self.assertEqual(self.catalog.read_bytes(), self.original)
            self.catalog.write_bytes(b'{"partial":')
            _, current = get_catalog(url)
            self.assertTrue(current["read_only"])
            self.assertIsNone(current["catalog"])
            self.assertEqual(current["revision"], digest(b'{"partial":'))
            self.assertEqual(post(url, token, "save", {"draft": initial["catalog"],
                                                      "revision": current["revision"]})[0], 422)
            self.assertEqual(self.catalog.read_bytes(), b'{"partial":')
            self.catalog.write_bytes(self.original)
            self.assertFalse(get_catalog(url)[1]["read_only"])

    @unittest.skipIf(os.name == "nt", "Symlink fixtures require a POSIX host")
    def test_symlink_and_nonregular_targets_are_rejected(self):
        backup = self.home / "original"
        backup.write_bytes(self.original)
        with self.launch() as url:
            token, saved = get_catalog(url)
            self.catalog.unlink()
            self.catalog.symlink_to(backup)
            body = {"draft": saved["catalog"], "revision": saved["revision"]}
            self.assertEqual(post(url, token, "save", body)[0], 500)
            self.assertTrue(self.catalog.is_symlink())
            self.assertEqual(backup.read_bytes(), self.original)
            self.catalog.unlink()
            os.mkfifo(self.catalog)
            self.assertEqual(post(url, token, "save", body)[0], 500)
            self.assertTrue(stat.S_ISFIFO(self.catalog.lstat().st_mode))

    def test_preferences_are_persistent_and_isolated_from_catalog(self):
        with self.launch() as url:
            token, _ = get_catalog(url)
            status, _, defaults = exchange(url, "/api/preferences")
            self.assertEqual(status, 200)
            self.assertEqual(defaults["theme"], "system")
            prefs = {"theme": "dark", "comparison_mode": "relative", "workload": {"input_tokens": 10}}
            status, _, saved = post(url, token, "preferences", prefs)
            self.assertEqual(status, 200)
            self.assertEqual(saved["workload"], {"input_tokens": 10, "output_tokens": 5_000})
            self.assertEqual(post(url, token, "preferences", {"catalog": {}})[0], 400)
            self.assertEqual(post(url, token, "preferences", {"workload": {"input_tokens": -1}})[0], 400)
        with self.launch() as url:
            self.assertEqual(exchange(url, "/api/preferences")[2], saved)
            self.assertEqual(self.catalog.read_bytes(), self.original)
            self.assertNotIn(token, next(self.home.rglob("preferences.json")).read_text())

    def test_atomic_interruption_and_uncertain_post_replace_state(self):
        module = self.load_editor()
        editor = module.Editor(module.load_router(), self.home / "state", True)
        catalog, _ = editor.inspect(self.original, module.date.today())
        next(iter(catalog["models"].values()))["display_name"] = "Replacement"
        body = {"draft": catalog, "revision": digest(self.original)}
        with patch.object(module.os, "fsync", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                editor.save(body, module.date.today())
        self.assertEqual(self.catalog.read_bytes(), self.original)
        self.assertEqual(list(self.catalog.parent.glob(".catalog.json.*")), [])
        with patch.object(module, "sync_directory", side_effect=OSError("simulated sync failure")):
            with self.assertRaises(module.RequestError) as failure:
                editor.save(body, module.date.today())
        self.assertEqual(failure.exception.status, 500)
        self.assertEqual(failure.exception.body["catalog"], catalog)
        current = self.catalog.read_bytes()
        self.assertEqual(failure.exception.body["revision"], digest(current))
        body["revision"] = digest(current)
        self.assertEqual(editor.save(body, module.date.today())["revision"], digest(current))
        self.assertEqual(list(self.catalog.parent.glob(".catalog.json.*")), [])


if __name__ == "__main__":
    unittest.main()
