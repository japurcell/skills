#!/usr/bin/env python3
"""Serve the repository model catalog editor on IPv4 loopback."""
import argparse
from contextlib import contextmanager
from datetime import date, datetime, timezone
import hashlib
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
from tempfile import NamedTemporaryFile
from threading import Event, Thread
import webbrowser

SCRIPTS = Path(__file__).resolve().parent
ROUTER = SCRIPTS.parent / "skills/default/subagent-model-router"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/editor.js": ("editor.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
}
for icon in ("anthropic", "google", "microsoft", "openai", "xai"):
    ASSETS[f"/icons/{icon}.svg"] = (f"icons/{icon}.svg", "image/svg+xml")
MAX_BODY = 2 * 1024 * 1024
MAINTENANCE_DAYS = 30
TOKEN_HEADER = "X-Catalog-Token"
DEFAULT_PREFERENCES = {
    "theme": "system", "comparison_mode": "rates",
    "workload": {"input_tokens": 50_000, "output_tokens": 5_000},
}


class RequestError(Exception):
    def __init__(self, status, message, **details):
        self.status = status
        self.body = {"error": message, **details}
        super().__init__(message)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_router():
    return load_module("catalog_router", ROUTER / "scripts/route.py")


def state_directory():
    checkout = hashlib.sha256(os.fsencode(SCRIPTS.parent)).hexdigest()
    if sys.platform == "darwin":
        home = Path.home() / "Library/Application Support"
    elif os.name == "nt":
        home = Path.home() / "AppData/Local"
    else:
        home = Path.home() / ".local/state"
    return home / "model-catalog-editor" / checkout


def revision(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value, *, sort_keys=False):
    text = json.dumps(value, indent=2, ensure_ascii=False, sort_keys=sort_keys, allow_nan=False)
    return (text + "\n").encode("utf-8", errors="backslashreplace")


@contextmanager
def save_lock(state):
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = state / "save.lock"
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(lock, flags, 0o600), "r+b") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise OSError("Expected a regular save lock file.")
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
        # Closing the descriptor releases the OS lock even on interruption.
        yield


def file_identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def read_regular(path):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise OSError("Expected a regular catalog file without additional links.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if file_identity(info) != file_identity(before):
            raise RequestError(409, "The catalog changed while it was being read. Reload and reconcile.")
        raw = stream.read(MAX_BODY + 1)
        if file_identity(os.fstat(stream.fileno())) != file_identity(info):
            raise RequestError(409, "The catalog changed while it was being read. Reload and reconcile.")
    if len(raw) > MAX_BODY:
        raise OSError("The catalog exceeds the size limit.")
    return raw, info


def sync_directory(parent):
    if os.name != "nt":
        with_directory = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(with_directory)
        finally:
            os.close(with_directory)


def write_atomic(path, raw, mode, before_replace=None):
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.chmod(temporary, mode)
            os.fsync(stream.fileno())
        if before_replace is not None:
            before_replace()
        os.replace(temporary, path)
        temporary = None
        sync_directory(path.parent)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def check_fields(body, required, optional=()):
    if not required <= body.keys() or body.keys() - required - set(optional):
        raise RequestError(400, "Unexpected or missing request fields.")


def invalid(issues):
    return any(issue["severity"] == "error" for issue in issues)


class Editor:
    def __init__(self, router, state, offline):
        self.router = router
        self.catalog = router.DATA
        self.state = state
        self.offline = offline
        self.token = secrets.token_urlsafe(32)
        self.discovery = load_module("catalog_updates", SCRIPTS / "catalog_updates.py")
        self.update_cache = state / "updates"
        self.update_stop = Event()
        self.update_thread = None
        self.update_error = None

    def start_updates(self, force=False):
        if self.offline or (self.update_thread and self.update_thread.is_alive()):
            return

        def work():
            self.update_error = None
            try:
                self.discovery.refresh(self.update_cache, datetime.now(timezone.utc), force,
                                       stop=self.update_stop)
            except (OSError, ValueError) as error:
                self.update_error = str(error)

        self.update_thread = Thread(target=work, name="catalog-sources", daemon=True)
        self.update_thread.start()

    def updates(self, today, body=None):
        dismissal_path = self.update_cache / "dismissed.json"
        stored = self.discovery.read_local(dismissal_path, [])
        dismissed = set(stored) if isinstance(stored, list) and all(isinstance(x, str) for x in stored) else set()
        action = None
        suggestions = []
        if body is not None:
            action = body.get("action")
            if action == "refresh":
                check_fields(body, {"action"}, ("force",))
                force = body.get("force", True)
                if not isinstance(force, bool):
                    raise RequestError(400, "force must be a boolean.")
                self.start_updates(force)
            elif action in ("dismiss", "revisit"):
                check_fields(body, {"action", "fingerprints"})
                fingerprints = body["fingerprints"]
                if not isinstance(fingerprints, list) or not all(
                        isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value)
                        for value in fingerprints):
                    raise RequestError(400, "Expected update fingerprints.")
                if action == "dismiss":
                    dismissed.update(fingerprints)
                else:
                    dismissed.difference_update(fingerprints)
                self.discovery.write_local(dismissal_path, sorted(dismissed))
            elif action == "compare":
                check_fields(body, {"action", "base", "draft"})
                base, base_issues = self.inspect(encode(body["base"]), today)
                draft, draft_issues = self.inspect(encode(body["draft"]), today)
                if invalid([*base_issues, *draft_issues]):
                    raise RequestError(422, "Correct catalog errors before comparing official updates.")
            else:
                raise RequestError(400, "Unknown update action.")

        checking = bool(self.update_thread and self.update_thread.is_alive())
        sources = self.discovery.source_status(self.update_cache)
        now = datetime.now(timezone.utc)
        for source in sources.values():
            verified = source.get("verified_at")
            if verified and now - datetime.fromisoformat(verified) > self.discovery.CHECK_INTERVAL:
                source["stale"] = True
        if action == "compare":
            suggestions = self.discovery.propose(base, draft, sources, today)
            for suggestion in suggestions:
                suggestion["dismissed"] = suggestion["fingerprint"] in dismissed
        checking = checking or bool(self.update_thread and self.update_thread.is_alive())
        public = ("url", "checked_at", "verified_at", "status", "stale", "content_hash", "error")
        return {"offline": self.offline, "checking": checking, "error": self.update_error,
                "sources": {name: {key: data.get(key) for key in public} for name, data in sources.items()},
                "suggestions": suggestions}

    def inspect(self, raw, today):
        try:
            return self.router.parse_catalog(raw, today)
        except self.router.CatalogInputError as error:
            return None, [{"severity": "error", "code": "invalid_json",
                           "path": "", "message": str(error)}]

    def catalog_response(self, raw, today):
        catalog, issues = self.inspect(raw, today)
        return {"catalog": catalog, "revision": revision(raw), "issues": issues,
                "rubric": self.router.rubric(), "read_only": invalid(issues),
                "failure_options": self.router.FAILURE_CHOICES}

    def draft_review(self, catalog, parsed_issues, today):
        issues = list(parsed_issues)
        if invalid(issues):
            return issues, {}, {}
        routes = {}
        for name in self.router.CATEGORIES:
            task = {"selected_category": name, "premium_authorized": name == "Premium"}
            if name == "Simple":
                task["work"] = "bounded"
            decision = self.router.decide(catalog, {"task": task}, today)
            entries = [decision, *decision["fallbacks"]] if decision["route_available"] else []
            routes[name] = [{key: entry[key] for key in ("model", "category", "reasoning_effort")}
                            for entry in entries]
            if not catalog["categories"][name]["models"] and name != "Hard":
                issues.append({"severity": "warning", "code": "empty_category",
                               "path": f"categories.{name}", "message": f"{name} has no assigned models."})
        if not routes["Hard"]:
            issues.append({"severity": "error", "code": "no_automatic_hard_path", "path": "categories.Hard",
                           "message": "Hard needs at least one usable automatic model."})
        policies = {}
        for model_id, model in catalog["models"].items():
            policies[model_id] = self.router._policy(catalog, model_id, model)
            path = f"models.{model_id}.rates"
            verified = model["verification"].get("pricing")
            quote = self.router.quote(model, DEFAULT_PREFERENCES["workload"], today)["rate"]
            if quote is None or quote["input"] is None or quote["output"] is None:
                issues.append({"severity": "warning", "code": "missing_rates", "path": path,
                               "message": "Current input or output rates are unknown."})
            if verified is None or (today - date.fromisoformat(verified)).days >= MAINTENANCE_DAYS:
                issues.append({"severity": "warning", "code": "stale_rates", "path": path,
                               "message": (f"Pricing last verified {verified}." if verified
                                           else "Pricing has no verification date.")})
            cutoff = model["eligibility"].get("retired_for_most_users_on")
            if cutoff and (date.fromisoformat(cutoff) - today).days <= MAINTENANCE_DAYS:
                issues.append({"severity": "warning", "code": "retirement_window",
                               "path": f"models.{model_id}.eligibility.retired_for_most_users_on",
                               "message": f"Retirement for most users: {cutoff}."})
        return issues, routes, policies

    def preview(self, body, today):
        check_fields(body, {"draft"}, ("request", "usage"))
        request = body.get("request", {})
        if not isinstance(request, dict):
            raise RequestError(400, "request must be an object.")
        if "usage" in body:
            if "usage" in request and request["usage"] != body["usage"]:
                raise RequestError(400, "Supply one consistent usage estimate.")
            request = {**request, "usage": body["usage"]}
        self.router._validate_request(request)
        catalog, issues = self.inspect(encode(body["draft"]), today)
        issues, routes, policies = self.draft_review(catalog, issues, today)
        if not routes:
            return {"issues": issues, "prices": {}, "decision": None, "date": today.isoformat()}
        usage = request.get("usage", {})
        prices = {key: self.router.quote(model, usage, today)
                  for key, model in catalog["models"].items()}
        decision = self.router.decide(catalog, request, today) if "request" in body else None
        baseline = self.router.decide(catalog, {"task": {"work": "bounded"}, "usage": usage}, today)
        comparable = {}
        for entry in [baseline, *baseline["fallbacks"]]:
            model_id = entry["model"]
            cost = entry["estimated_cost_usd"]
            if model_id and policies[model_id] == "automatic" and cost is not None and not entry["catalog_restrictions"]:
                comparable[model_id] = cost
        rejections = self.simulation_rejections(catalog, request, decision, today) if decision else []
        return {"issues": issues, "prices": prices, "decision": decision, "date": today.isoformat(),
                "routes": routes, "policies": policies, "comparable": comparable, "rejections": rejections}

    def simulation_rejections(self, catalog, request, decision, today):
        if not decision["route_available"]:
            return decision["diagnostics"]["rejections"]
        constraints = request.get("constraints", {})
        if constraints.get("model_source") == "exact":
            return []
        start = self.router.CATEGORIES.index(decision["effective_minimum"])
        categories = self.router.CATEGORIES[start:]
        if request.get("task", {}).get("exact_category") or categories[0] == "Premium":
            categories = categories[:1]
        else:
            categories = [name for name in categories if name != "Premium"]
        tried = {entry["model"] for entry in [decision, *decision["fallbacks"]]}
        allowed = constraints.get("models")
        rejections = []
        for model_id in dict.fromkeys(chip["id"] for name in categories
                                      for chip in catalog["categories"][name]["models"]):
            if model_id in tried:
                continue
            if allowed is not None and model_id not in allowed:
                rejections.append({"model": model_id, "codes": ["outside_allowlist"]})
                continue
            narrowed = {**constraints, "models": [model_id]}
            probe = self.router.decide(catalog, {**request, "constraints": narrowed}, today)
            rejections.extend(probe.get("diagnostics", {}).get("rejections", []))
        return rejections

    def save(self, body, today):
        check_fields(body, {"draft", "revision"})
        expected = body["revision"]
        if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
            raise RequestError(400, "Expected a SHA-256 catalog revision.")
        new_raw = encode(body["draft"])
        if len(new_raw) > MAX_BODY:
            raise RequestError(413, "The formatted catalog exceeds the size limit.")
        result = self.catalog_response(new_raw, today)
        issues, _, _ = self.draft_review(result["catalog"], result["issues"], today)
        if invalid(issues):
            raise RequestError(422, "Correct the catalog errors before saving.", issues=issues)
        result["issues"] = issues

        with save_lock(self.state):
            current, info = read_regular(self.catalog)
            previous = self.catalog_response(current, today)
            if previous["revision"] != expected:
                raise RequestError(409, "The catalog changed on disk. Reload and reconcile.", **previous)
            if previous["read_only"]:
                raise RequestError(422, "Repair the source catalog on disk and reload.", **previous)

            def recheck():
                latest, latest_info = read_regular(self.catalog)
                if latest != current or file_identity(latest_info) != file_identity(info):
                    raise RequestError(409, "The catalog changed on disk. Reload and reconcile.",
                                       **self.catalog_response(latest, today))

            if encode(previous["catalog"], sort_keys=True) == encode(result["catalog"], sort_keys=True):
                recheck()
                return previous

            try:
                write_atomic(self.catalog, new_raw, stat.S_IMODE(info.st_mode), recheck)
            except OSError as error:
                # Errors after replacement can leave the new revision visible.
                print(f"Catalog save failed: {error}", file=sys.stderr)
                try:
                    observed, _ = read_regular(self.catalog)
                except (OSError, RequestError):
                    raise RequestError(500, "Save failed and the current catalog could not be reread. Reload before retrying.") from None
                raise RequestError(500, "Save failed. Review the current catalog before retrying.",
                                   **self.catalog_response(observed, today)) from None
            return result

    def preferences(self, body=None):
        path = self.state / "preferences.json"
        if body is None:
            try:
                body = self.router._json(path.read_text(encoding="utf-8"))
                return self.normalize_preferences(body)
            except (FileNotFoundError, ValueError, RecursionError, RequestError):
                return DEFAULT_PREFERENCES

        result = self.normalize_preferences(body)
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        write_atomic(path, encode(result), 0o600)
        return result

    def normalize_preferences(self, body):
        if not isinstance(body, dict):
            raise RequestError(400, "Preferences must be an object.")
        check_fields(body, set(), DEFAULT_PREFERENCES)
        result = {**DEFAULT_PREFERENCES, **body}
        if result["theme"] not in ("system", "light", "dark"):
            raise RequestError(400, "Unknown theme.")
        if result["comparison_mode"] not in ("rates", "estimate", "relative"):
            raise RequestError(400, "Unknown comparison mode.")
        self.router.quote({}, result["workload"], date.today())
        result["workload"] = {**DEFAULT_PREFERENCES["workload"], **result["workload"]}
        return result


class Handler(BaseHTTPRequestHandler):
    # Close each connection so rejected request bodies cannot be reused.
    protocol_version = "HTTP/1.0"

    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def log_message(self, *args):
        # The request line can contain arbitrary user-provided data.
        pass

    def send_bytes(self, status, raw, content_type, token=None, nonce=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        script_nonce = f" 'nonce-{nonce}'" if nonce else ""
        self.send_header("Content-Security-Policy",
                         f"default-src 'none'; script-src 'self'{script_nonce}; style-src 'self'; img-src 'self'; "
                         "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if token is not None:
            self.send_header(TOKEN_HEADER, token)
        self.end_headers()
        self.wfile.write(raw)

    def send_json(self, value, status=200, token=None):
        self.send_bytes(status, encode(value), "application/json; charset=utf-8", token)

    def guard(self, mutation):
        if self.headers.get_all("Host") != [self.server.authority]:
            raise RequestError(403, "Unexpected Host.")
        origins = self.headers.get_all("Origin")
        if (mutation or origins is not None) and origins != [self.server.origin]:
            raise RequestError(403, "Unexpected Origin.")
        if mutation:
            tokens = self.headers.get_all(TOKEN_HEADER, [])
            if len(tokens) != 1 or not secrets.compare_digest(
                    tokens[0].encode("latin-1"), self.server.editor.token.encode("ascii")):
                raise RequestError(403, "Invalid editor token.")

    def read_json(self):
        if self.headers.get_all("Transfer-Encoding") is not None:
            raise RequestError(400, "Transfer encoding is unsupported.")
        if (len(self.headers.get_all("Content-Type", [])) != 1
                or self.headers.get_content_type() != "application/json"):
            raise RequestError(400, "Expected application/json.")
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]+", lengths[0]):
            raise RequestError(400, "Expected a valid Content-Length.")
        digits = lengths[0].lstrip("0") or "0"
        if len(digits) > len(str(MAX_BODY)) or int(digits) > MAX_BODY:
            raise RequestError(413, "Request body exceeds the size limit.")
        length = int(digits)
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("Incomplete body.")
            body = self.server.editor.router._json(raw.decode("utf-8"))
        except (ValueError, RecursionError, TimeoutError):
            raise RequestError(400, "Expected a complete, strict UTF-8 JSON object.") from None
        if not isinstance(body, dict):
            raise RequestError(400, "Expected a JSON object.")
        return body

    def dispatch(self, mutation):
        editor = self.server.editor
        self.guard(mutation)
        today = date.today()
        if mutation:
            if self.path not in ("/api/preview", "/api/save", "/api/preferences", "/api/updates"):
                raise RequestError(404, "Unknown editor endpoint.")
            body = self.read_json()
            if self.path == "/api/preview":
                self.send_json(editor.preview(body, today))
            elif self.path == "/api/save":
                self.send_json(editor.save(body, today))
            elif self.path == "/api/updates":
                self.send_json(editor.updates(today, body))
            else:
                self.send_json(editor.preferences(body))
        elif self.path == "/api/catalog":
            raw, _ = read_regular(editor.catalog)
            self.send_json(editor.catalog_response(raw, today), token=editor.token)
        elif self.path == "/api/updates":
            self.send_json(editor.updates(today))
        elif self.path == "/api/preferences":
            self.send_json(editor.preferences())
        elif self.path in ASSETS:
            name, content_type = ASSETS[self.path]
            source = SCRIPTS / "model-catalog-editor" / name
            if not source.is_file():
                raise RequestError(404, "Editor asset is unavailable.")
            raw = source.read_bytes()
            nonce = None
            if self.path == "/":
                nonce = secrets.token_urlsafe(18)
                raw = raw.replace(b"__EDITOR_SCRIPT_NONCE__", nonce.encode("ascii"))
            self.send_bytes(200, raw, content_type, nonce=nonce)
        else:
            raise RequestError(404, "Unknown editor endpoint.")

    def handle_request(self, mutation):
        try:
            self.dispatch(mutation)
        except RequestError as error:
            self.send_json(error.body, error.status)
        except self.server.editor.router.RouteError as error:
            self.send_json({"error": str(error)}, 400)
        except RecursionError:
            self.send_json({"error": "The JSON structure is too deeply nested."}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except OSError as error:
            print(f"Editor request failed: {error}", file=sys.stderr)
            self.send_json({"error": "The editor could not access its local files."},
                           HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_GET(self):
        self.handle_request(False)

    def do_POST(self):
        self.handle_request(True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-open", action="store_true", help="print the editor URL without opening a browser")
    parser.add_argument("--offline", action="store_true", help="disable remote source checks")
    args = parser.parse_args(argv)
    try:
        editor = Editor(load_router(), state_directory(), args.offline)
        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            server.editor = editor
            server.authority = f"127.0.0.1:{server.server_port}"
            server.origin = f"http://{server.authority}"
            print(server.origin, flush=True)
            if not args.no_open and not webbrowser.open(server.origin):
                print("Could not open the browser. Open the printed URL manually.", file=sys.stderr)
                return 1
            editor.start_updates()
            try:
                server.serve_forever()
            finally:
                editor.update_stop.set()
    except KeyboardInterrupt:
        return 130
    except (OSError, ImportError, webbrowser.Error) as error:
        print(f"Cannot start the catalog editor: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
