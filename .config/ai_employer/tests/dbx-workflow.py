"""Exercise the real adapters against a fake CLI; no Databricks network calls."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
HOST = "https://adb-4697992341782695.15.azuredatabricks.net"
SCHEMA = {"name": "cat.typo", "data_object_type": "SCHEMA"}
KEEP = {"name": "cat.keep", "data_object_type": "SCHEMA"}
FAKE_DATABRICKS = """\
#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
assert {k for k in os.environ if k.startswith("DATABRICKS_")} == {"DATABRICKS_AUTH_TYPE"}
assert os.environ["DATABRICKS_AUTH_TYPE"] == "databricks-cli"
assert sys.argv[-4:] == ["--profile", "tylerm-dev-oauth", "--output", "json"]
state_file = Path.home() / "state.json"
state = json.loads(state_file.read_text())
command, *args = sys.argv[1:-4]
with (Path.home() / "calls").open("a") as log:
    log.write(json.dumps([command, *args]) + "\\n")
pair = command, args[0]
if pair == ("current-user", "me"):
    result = {"userName": "test@example.com"}
elif pair == ("shares", "get"):
    assert args == ["get", "share", "--include-shared-data"]
    result = {"name": "share", "owner": state["share_owner"], "objects": state["objects"]}
elif pair == ("shares", "share-permissions"):
    result = {"privilege_assignments": [{"principal": "consumer", "privileges": ["SELECT"]}]}
elif pair == ("groups", "list"):
    result = [{"id": "20", "displayName": "Data Product", "meta": {"resourceType": "Group"}},
              {"id": "21", "displayName": "Local", "meta": {"resourceType": "WorkspaceGroup"}}]
elif pair == ("shares", "list-shares"):
    result = [{"name": "share"}]
elif pair == ("schemas", "get"):
    if not state["schema_exists"]:
        sys.exit("Error: Schema 'cat.typo' does not exist.")
    result = {"full_name": "cat.typo", "owner": "schema-owner"}
elif pair == ("catalogs", "get"):
    result = {"name": "cat", "owner": "Data Product"}
elif pair == ("grants", "get"):
    result = {"privilege_assignments": []}
elif pair in {("tables", "list"), ("volumes", "list"), ("functions", "list"), ("registered-models", "list")}:
    result = [{"name": "child"}] if command in state.get("nonempty", []) else []
elif pair == ("shares", "update"):
    assert args[1] == "share"
    if args[2] == "--owner":
        state["share_owner"] = args[3]
    else:
        assert args[2] == "--json"
        operation, = json.loads(args[3])["updates"]
        assert operation["action"] == "REMOVE"
        state["objects"].remove(operation["data_object"])
        if state.get("bad_verification"):
            state["objects"].clear()
    result = {}
elif pair == ("schemas", "delete"):
    assert args == ["delete", "cat.typo"]
    state["schema_exists"] = False
    result = None
else:
    raise AssertionError(pair)
state_file.write_text(json.dumps(state))
print(json.dumps(result))
"""


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        cli = self.home / "databricks"
        cli.write_text(FAKE_DATABRICKS)
        cli.chmod(0o700)
        self.state = self.home / "state.json"
        self.state.write_text(json.dumps({"share_owner": "pieter", "objects": [SCHEMA, KEEP], "schema_exists": True}))
        self.profile = self.home / ".databrickscfg"
        self.profile.write_text(f"[tylerm-dev-oauth]\nhost = {HOST}\nauth_type = databricks-cli\n")
        self.env = dict(os.environ, HOME=temp.name, PATH=f"{temp.name}{os.pathsep}{os.environ['PATH']}",
                        DATABRICKS_HOST="https://untrusted.invalid", DATABRICKS_CONFIG_PROFILE="prod",
                        DATABRICKS_CONFIG_FILE="/must-not-be-read", DATABRICKS_TOKEN="must-not-be-used")
        self.log = self.home / ".local/state/dbx/audit.log"

    def dbx(self, mode, *arguments, error=None):
        result = subprocess.run([ROOT / f".config/ai_employer/bin/dbx-{mode}", *arguments], cwd=ROOT, env=self.env,
                                capture_output=True, text=True, timeout=15)
        if error:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn(error, result.stderr)
            return None
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def plan(self, *operation):
        return self.dbx("read", "dev", "plan", *operation)["plan_id"]

    def update_state(self, **changes):
        self.state.write_text(json.dumps(dict(json.loads(self.state.read_text()), **changes)))

    def test_refuses_raw_commands_flags_and_wrong_workspace(self):
        self.dbx("read", "dev", "api", "post", error="unsupported")
        self.dbx("read", "dev", "share", "--debug", error="invalid arguments")
        self.dbx("read", "dev", "share", "share", "-p", "prod", error="invalid arguments")
        self.dbx("read", "dev", "delete-schema", "cat.typo", error="unsupported")
        self.dbx("write", "prod", "0" * 64, "delete-schema", "cat.typo", error="not enabled for write")
        self.dbx("write", "dev", "0" * 64, "delete-schema", "cat.typo", "--force", error="invalid arguments")
        self.dbx("write", "dev", "APPLY", "delete-schema", "cat.typo", error="expected plan ID")
        self.assertFalse((self.home / "calls").exists())
        self.assertFalse(self.log.exists())

    def test_rejects_profile_host_mismatch_before_cli(self):
        self.profile.write_text("[tylerm-dev-oauth]\nhost = https://wrong.invalid\nauth_type = databricks-cli\n")
        self.dbx("read", "dev", "identity", error="expected OAuth profile")
        self.assertFalse((self.home / "calls").exists())

    def test_stale_plan_blocks_mutation(self):
        operation = ("transfer-share", "share", "Data Product")
        plan_id = self.plan(*operation)
        self.update_state(share_owner="another-owner")
        self.dbx("write", "dev", plan_id, *operation, error="no longer matches")
        self.assertFalse(self.log.exists())
        self.assertNotIn('"update"', (self.home / "calls").read_text())

    def test_refuses_local_group_shared_schema_and_nonempty_schema(self):
        self.dbx("read", "dev", "plan", "transfer-share", "share", "Local", error="account-level group")
        self.dbx("read", "dev", "plan", "delete-schema", "cat.typo", error="still referenced")
        self.update_state(objects=[KEEP], nonempty=["functions"])
        self.dbx("read", "dev", "plan", "delete-schema", "cat.typo", error="contains functions")
        self.assertFalse(self.log.exists())

    def test_transfer_remove_and_delete_verify_and_audit(self):
        operations = (("transfer-share", "share", "Data Product"),
                      ("remove-schema", "share", "cat.typo"), ("delete-schema", "cat.typo"))
        for operation in operations:
            self.assertEqual(self.dbx("write", "dev", self.plan(*operation), *operation)["status"], "verified")
        state = json.loads(self.state.read_text())
        self.assertEqual(state, {"share_owner": "Data Product", "objects": [KEEP], "schema_exists": False})
        entries = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual([item["status"] for item in entries], ["attempted", "verified"] * 3)
        self.assertEqual(self.log.stat().st_mode & 0o777, 0o600)

    def test_unexpected_side_effect_is_logged_as_unverified(self):
        self.update_state(bad_verification=True)
        operation = ("remove-schema", "share", "cat.typo")
        self.dbx("write", "dev", self.plan(*operation), *operation, error="did not verify")
        self.assertEqual(json.loads(self.log.read_text().splitlines()[-1])["status"], "failed_or_unverified")


if __name__ == "__main__":
    unittest.main()
