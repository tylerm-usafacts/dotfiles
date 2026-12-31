"""Verify the launcher with fake credentials and check both rendered MCP entries."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[3]
MCP = ".config/ai_employer/mcp"
TOOLS = (REPO / MCP / "github-read-tools.txt").read_text().splitlines()
LAUNCHER_NAME = "github-mcp-keychain"
CASES = {"github": "org", "github-personal": "personal"}


class LauncherTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        binaries = root / ".config/ai_employer/bin"
        binaries.mkdir(parents=True)
        (root / MCP).mkdir(parents=True)
        shutil.copyfile(REPO / MCP / "github-read-tools.txt", root / MCP / "github-read-tools.txt")
        self.audit = root / "child-result"
        self.environment = dict(os.environ, GH_HOST="wrong.invalid", GH_TOKEN="must_not_be_forwarded",
                                GITHUB_PERSONAL_ACCESS_TOKEN="must_not_be_reused", AUDIT=str(self.audit))
        self.launcher = binaries / LAUNCHER_NAME
        # Change OS-specific executable paths in this disposable copy only.
        body = (REPO / ".config/ai_employer/bin" / LAUNCHER_NAME).read_text().replace(
            "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin", f"{binaries}:/usr/bin:/bin"
        ).replace("/usr/bin/security", str(binaries / "security")).replace(
            '[[ $OSTYPE == darwin* ]] || fail "macOS Keychain is required"', ":"
        )
        self.launcher.write_text(body)
        self.launcher.chmod(0o700)
        keychain = binaries / "security"
        keychain.write_text("""#!/bin/sh
set -eu
test "$#" -eq 6
test "$1" = "find-generic-password"
test "$2" = "-a"
test "$3" = "$(/usr/bin/id -un)"
test "$4" = "-s"
test "$6" = "-w"
test -z "${GITHUB_PERSONAL_ACCESS_TOKEN:-}${GH_TOKEN:-}${GH_HOST:-}"
case "${TEST_KEYCHAIN:-}" in
    empty) exit 0 ;;
    failed) echo must_not_leak >&2; exit 1 ;;
    wrong_kind) echo ghp_wrong_kind; exit 0 ;;
esac
case "$5" in
    gh-mcp-work-machine-org) echo github_pat_fake_org ;;
    gh-mcp-work-machine-personal) echo github_pat_fake_personal ;;
    *) exit 1 ;;
esac
""")
        keychain.chmod(0o700)
        server = binaries / "github-mcp-server"
        server.write_text("""#!/bin/sh
set -eu
test -z "${GH_TOKEN:-}${GH_HOST:-}"
test "$#" -eq 4
case "$GITHUB_PERSONAL_ACCESS_TOKEN" in
    github_pat_fake_org) mode=org ;;
    github_pat_fake_personal) mode=personal ;;
    *) exit 1 ;;
esac
printf '%s\\n' "$mode" "$@" > "$AUDIT"
""")
        server.chmod(0o700)

    def test_modes_have_identical_read_tools(self):
        for mode in CASES.values():
            with self.subTest(mode=mode):
                result = subprocess.run([self.launcher, mode], env=self.environment, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((result.stdout, result.stderr), ("", ""))
                self.assertEqual(self.audit.read_text().splitlines(),
                                 [mode, "stdio", "--gh-host=https://github.com", "--read-only",
                                  "--tools=" + ",".join(TOOLS)])

    def test_bad_args_and_credentials_never_start_server(self):
        for arguments, behavior in [((), ""), (("unknown",), ""), (("org", "--write"), ""),
                                    (("org",), "empty"), (("org",), "failed"), (("org",), "wrong_kind")]:
            with self.subTest(arguments=arguments, behavior=behavior):
                result = subprocess.run([self.launcher, *arguments], env=dict(self.environment, TEST_KEYCHAIN=behavior),
                                        capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("must_not_leak", result.stderr)
                self.assertNotIn("ghp_", result.stderr)
                self.assertFalse(self.audit.exists())

    def test_connector_config_has_no_credential_fields(self):
        canonical = json.loads((REPO / MCP / "servers.json").read_text())["mcpServers"]
        # Generated files are untracked; point these at sync-ai-config output to compare them too.
        generated_opencode = os.environ.get("AI_TEST_OPENCODE_JSONC")
        generated_claude = os.environ.get("AI_TEST_MCP_JSON")
        opencode = json.loads(Path(generated_opencode).read_text())["mcp"] if generated_opencode else None
        claude = json.loads(Path(generated_claude).read_text())["mcpServers"] if generated_claude else None
        for name, mode in CASES.items():
            with self.subTest(name=name):
                command = ["/bin/sh", "-c", f'exec "$HOME/.local/bin/{LAUNCHER_NAME}" {mode}']
                # Compare as booleans so a regression cannot print credential values.
                self.assertTrue(canonical[name] == {"type": "stdio", "command": command})
                if opencode is not None:
                    self.assertTrue(opencode[name] == {"type": "local", "command": command})
                if claude is not None:
                    self.assertTrue(claude[name] == {"type": "stdio", "command": command[0], "args": command[1:]})


if __name__ == "__main__":
    unittest.main()
