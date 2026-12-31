"""Bounded Databricks CLI operations; never forward caller-provided flags or JSON."""

import configparser
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


REGISTRY = Path(__file__).with_name("workspaces.json")
MISSING = object()
NAME = r"\w[\w-]*"
SCHEMA = rf"{NAME}\.{NAME}"
PRINCIPAL = r"[\w][\w .@+-]*"
READS = {
    "identity": (("current-user", "me"), (), ("userName",)),
    "metastore": (("metastores", "current"), (), ("metastore_id",)),
    "share": (("shares", "get"), (NAME,), ("name", "owner", "objects")),
    "share-permissions": (("shares", "share-permissions"), (NAME,), None),
    "shares": (("shares", "list-shares"), (), None),
    "recipient": (("recipients", "get"), (NAME,), ("name", "owner", "authentication_type")),
    "catalog": (("catalogs", "get"), (NAME,), ("name", "owner")),
    "schema": (("schemas", "get"), (SCHEMA,), ("full_name", "owner")),
    "catalog-grants": (("grants", "get", "catalog"), (NAME,), None),
    "schema-grants": (("grants", "get", "schema"), (SCHEMA,), None),
    "groups": (("groups", "list", "--attributes", "id,displayName,meta"), (), None),
    "group": (("groups", "get"), (r"[0-9]+",), ("id", "displayName", "meta", "members")),
}
WRITES = {
    "transfer-share": (NAME, PRINCIPAL),
    "remove-schema": (NAME, SCHEMA),
    "delete-schema": (SCHEMA,),
}


class Error(Exception):
    pass


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def validate(arguments, patterns):
    if len(arguments) != len(patterns) or not all(
        len(value) <= 256 and re.fullmatch(pattern, value, re.ASCII)
        for value, pattern in zip(arguments, patterns)
    ):
        raise Error("invalid arguments; raw CLI flags and payloads are not accepted")


def workspace(name, access):
    entry = json.loads(REGISTRY.read_text()).get(name)
    if not entry or entry.get(access) is not True:
        raise Error(f"workspace {name!r} is not enabled for {access}")
    return entry


def rows(result, key):
    # CLI iterator outputs are arrays; single-page commands may return an envelope.
    if result is None:
        return []
    if isinstance(result, dict) and not result.get("next_page_token") and (key in result or not result):
        result = result.get(key, [])
    if not isinstance(result, list) or any(not isinstance(row, dict) for row in result):
        raise Error(f"incomplete or unexpected {key} inventory")
    return result


def sorted_rows(value, key):
    return sorted(rows(value, key), key=encode)


class Client:
    def __init__(self, entry, cwd):
        self.profile = entry["profile"]
        self.host = entry["host"]
        self.cwd = cwd
        config = configparser.ConfigParser(interpolation=None)
        config.read(Path.home() / ".databrickscfg")
        if not config.has_section(self.profile) or (
            config.get(self.profile, "host", fallback="").rstrip("/") != self.host
            or config.get(self.profile, "auth_type", fallback="") != "databricks-cli"
        ):
            raise Error(f"expected OAuth profile {self.profile!r} for {self.host}; see the Databricks runbook")
        self.executable = shutil.which("databricks")
        if not self.executable:
            raise Error("Databricks CLI is not installed or not on PATH")
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("DATABRICKS_")}
        self.env["DATABRICKS_AUTH_TYPE"] = "databricks-cli"

    def run(self, *arguments, missing_schema=False):
        result = subprocess.run(
            [self.executable, *arguments, "--profile", self.profile, "--output", "json"],
            env=self.env, cwd=self.cwd, capture_output=True, text=True, timeout=60,
        )
        if result.returncode != 0:
            message = next((line for line in result.stderr.splitlines() if line.startswith("Error:")), "")
            if missing_schema and re.match(
                r"Error: (?:\[SCHEMA_(?:NOT_FOUND|DOES_NOT_EXIST)\]|Schema .+ (?:does not exist|not found))",
                message, re.IGNORECASE,
            ):
                return MISSING
            raise Error(f"{' '.join(arguments[:2])} failed (exit {result.returncode}): {message or 'no CLI error message'}")
        return json.loads(result.stdout) if result.stdout.strip() else None

    def read(self, operation, arguments):
        command, patterns, fields = READS[operation]
        validate(arguments, patterns)
        flags = ("--include-shared-data",) if operation == "share" else ()
        value = self.run(*command, *arguments, *flags)
        return {key: value[key] for key in fields if key in value} if fields and isinstance(value, dict) else value

    def share(self, name):
        share = self.read("share", [name])
        if not isinstance(share, dict) or not share.get("owner"):
            raise Error(f"could not verify owner for {name}")
        # Databricks may omit an empty collection.
        return share["owner"], sorted_rows(share.get("objects"), "objects")

    def recipient_grants(self, share):
        grants = self.read("share-permissions", [share])
        return sorted_rows(grants, "privilege_assignments")

    def plan(self, workspace_name, operation, arguments):
        validate(arguments, WRITES[operation])
        identity = (self.read("identity", []) or {}).get("userName")
        if not identity:
            raise Error("could not verify caller identity")
        plan = {"workspace": workspace_name, "host": self.host, "actor": identity,
                "operation": operation, "arguments": arguments}
        if operation == "delete-schema":
            full_name, = arguments
            catalog, schema = full_name.split(".")
            info = self.read("schema", arguments)
            if not info or info.get("full_name") != full_name or not info.get("owner"):
                raise Error("could not verify target schema")
            for kind in ("tables", "volumes", "functions", "registered_models"):
                command = (
                    ("registered-models", "list", "--catalog-name", catalog, "--schema-name", schema)
                    if kind == "registered_models" else (kind, "list", catalog, schema)
                )
                if rows(self.run(*command), kind):
                    raise Error(f"schema contains {kind}; forced/cascading deletes are not supported")
            for share in rows(self.read("shares", []), "shares"):
                _, objects = self.share(share["name"])
                if any(item["name"] == full_name or item["name"].startswith(full_name + ".") for item in objects):
                    raise Error(f"schema is still referenced by share {share['name']!r}; remove it separately")
            plan.update(schema_owner=info["owner"], catalog_owner=self.read("catalog", [catalog])["owner"],
                        direct_grants=self.read("schema-grants", arguments), visible_contents="empty",
                        visible_share_references=[])
        else:
            share, target = arguments
            owner, objects = self.share(share)
            grants = self.recipient_grants(share)
            plan.update(current_owner=owner, entry_count=len(objects), entries_digest=digest(objects),
                        recipient_grants=grants)
            if operation == "transfer-share":
                if owner == target:
                    raise Error("share already has the proposed owner")
                groups = rows(self.read("groups", []), "Resources")
                ids = [
                    group["id"] for group in groups
                    if group.get("displayName") == target and (group.get("meta") or {}).get("resourceType") == "Group"
                ]
                if len(ids) != 1:
                    raise Error("could not verify one matching account-level group in this workspace")
                plan["target_group_id"] = ids[0]
            elif sum(item.get("name") == target and item.get("data_object_type") == "SCHEMA" for item in objects) != 1:
                raise Error("could not verify a single matching shared schema entry")
        return plan

    def apply(self, plan):
        operation = plan["operation"]
        arguments = plan["arguments"]
        if operation == "delete-schema":
            self.run("schemas", "delete", *arguments)
            if self.run("schemas", "get", *arguments, missing_schema=True) is not MISSING:
                raise Error("schema deletion was not verified")
            return
        share, target = arguments
        if operation == "transfer-share":
            self.run("shares", "update", share, "--owner", target)
        else:
            _, before = self.share(share)
            if digest(before) != plan["entries_digest"]:
                raise Error("share changed after approval; prepare a new plan")
            data = {"name": target, "data_object_type": "SCHEMA"}
            self.run("shares", "update", share, "--json", encode({"updates": [{"action": "REMOVE", "data_object": data}]}))
        owner, after = self.share(share)
        if operation == "transfer-share":
            expected = owner == target and digest(after) == plan["entries_digest"]
        else:
            remaining = [obj for obj in before if not all(obj.get(key) == value for key, value in data.items())]
            expected = owner == plan["current_owner"] and after == remaining
        if not expected or self.recipient_grants(share) != plan["recipient_grants"]:
            raise Error("write response received, but owner, share entries or grants did not verify; inspect before retrying")


def audit(plan, plan_id, status):
    directory = Path.home() / ".local/state/dbx"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(directory / "audit.log", os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a") as log:
        entry = {key: plan[key] for key in ("workspace", "host", "actor", "operation", "arguments")}
        log.write(encode(dict(entry, plan_id=plan_id, status=status, time=datetime.now(timezone.utc).isoformat())) + "\n")


def main(mode):
    try:
        arguments = sys.argv[1:]
        if mode == "read" and len(arguments) >= 2:
            name, operation, *args = arguments
            access = "read"
            if operation == "plan" and args and args[0] in WRITES:
                access = "write"
                operation, *args = args
            elif operation not in READS:
                raise Error("unsupported read or plan operation")
            supplied_id = None
        elif mode == "write" and len(arguments) >= 3:
            name, supplied_id, operation, *args = arguments
            access = "write"
            if operation not in WRITES or not re.fullmatch(r"[a-f0-9]{64}", supplied_id):
                raise Error("expected plan ID and supported write operation")
        else:
            raise Error("usage: dbx-read ENV OP [ARGS] | dbx-read ENV plan OP [ARGS] | dbx-write ENV PLAN_ID OP [ARGS]")
        validate([name], [NAME])
        entry = workspace(name, access)
        with tempfile.TemporaryDirectory(prefix="dbx-") as cwd:
            client = Client(entry, cwd)
            if operation in READS:
                result = client.read(operation, args)
            else:
                plan = client.plan(name, operation, args)
                plan_id = digest(plan)
                result = dict(plan, plan_id=plan_id)
                if supplied_id:
                    if supplied_id != plan_id:
                        raise Error("plan no longer matches live preflight; review a fresh plan and obtain new approval")
                    audit(plan, plan_id, "attempted")
                    try:
                        client.apply(plan)
                    except Exception:
                        audit(plan, plan_id, "failed_or_unverified")
                        raise
                    audit(plan, plan_id, "verified")
                    result.update(status="verified", audit_log=str(Path.home() / ".local/state/dbx/audit.log"))
            print(json.dumps(result, indent=2))
    except (Error, OSError, subprocess.TimeoutExpired, ValueError, KeyError, configparser.Error) as error:
        sys.exit(f"dbx-{mode}: {error}")
