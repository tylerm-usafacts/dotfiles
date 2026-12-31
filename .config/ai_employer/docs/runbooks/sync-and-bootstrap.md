# Sync and Bootstrap Runbook

Use this runbook for machine setup failures, AI-config drift, and sync validation.

## Common Failure Classes

- Missing dependency (`jq`, `yq`, `stow`, package manager).
- Wrong dependency variant (`yq` not mikefarah build).
- Symlink conflicts or stale stow state.
- Shell path mismatch (`~/.local/bin` not first in `PATH`).
- Package install mismatch across macOS and Linux.
- USAFacts runtime checkout is missing, has local changes, or cannot fast-forward from `main`.

## Triage Steps

1. Check working tree and scope.
   - `git status`
   - `git diff`
2. Verify required binaries.
   - `python3 --version`
   - `jq --version`
   - `yq --version`
3. Verify tool wiring.
   - `dotfiles sync`
   - `sync-ai-config --check`
4. If drift remains, reconcile and re-check.
   - `sync-ai-config`
    - `sync-ai-config --check`

## USAFacts Adopted Skills

`sync-ai-config` maintains `~/.local/share/ai-plugins/usafacts-claude-plugins` as a runtime-only checkout of the branch selected in `.config/ai_employer/plugins.json`. Do not use that checkout for contributions or local edits.

- Use a separate contributor clone for feature branches and upstream pull requests.
- The adoption list controls which upstream skills OpenCode discovers.
- Claude enables the marketplace plugins as a whole and consequently discovers all skills in those plugins.
- If sync reports a dirty managed checkout, discard only changes made in the managed runtime path, or remove that runtime checkout and rerun sync. Do not remove a contributor workspace.

## yq Variant Check

- Expected signal: `yq --version` contains `mikefarah`.
- If variant is wrong, install mikefarah `yq` and rerun `sync-ai-config --check`.

## Generated File Rules

- Canonical source is `.config/ai_personal/*` and `.config/ai_employer/*`.
- Generated outputs under `~/.config/opencode/agents/*.md` and `~/.claude/agents/*.md` are derived artifacts.
- Never patch generated output directly.

## GitHub MCP Keychain

On macOS, install `github-mcp-server` through Homebrew and link
`~/.local/bin/github-mcp-keychain` through the normal dotfiles/Stow setup. The
dependency is skipped by the Linux dotfiles installer; this launcher requires
macOS Keychain.

Create one fine-grained PAT for USAFacts and one for personal repositories.
Select only the necessary repos under each owner. Set **Metadata, Contents,
Issues, Pull requests, Actions, and Commit statuses** to **Read-only** on both.
If you use check runs or suites, set **Checks: Read-only** on both too;
combined commit status is a separate endpoint. Leave everything else unset.
Use matching expiration policies if your organization allows it. Org tokens
may require org owner approval.

In your own terminal, run each command and paste the matching value **at the
prompt**, not as an argument. Never paste a token into an agent session.

```sh
security add-generic-password -U -a "$(id -un)" \
  -s gh-mcp-work-machine-org -l gh-mcp-work-machine-org -w
security add-generic-password -U -a "$(id -un)" \
  -s gh-mcp-work-machine-personal -l gh-mcp-work-machine-personal -w
pbcopy < /dev/null
```

Run `sync-ai-config`, then `sync-ai-config --check`. Use `opencode mcp list`
and, from the dotfiles project, `claude mcp list` to check both connections.
Approve a Keychain access prompt only if you expect it and recognize the
launcher. A connected status verifies startup, not repository access. Ask for
an owner-scoped read from each connector; a public repo does not prove private
repo access. Use `python3 tests/github-keychain.py` and the effective OpenCode
routing test to verify the credential-free config and identical tool exposure.

To rotate, replace the matching Keychain entry using the same service name and
reconnect the MCP server or reopen the client to spawn a new child. On first
migration from the legacy environment-variable setup, start fresh Claude
processes and restart the OpenCode background service once from a clean
terminal so the old token is no longer inherited. Coordinate before restarting
an active service. Retire the old PAT in GitHub; remove the unused
`~/.config/ai_employer/secrets.env` yourself only after confirming it contains nothing
else you need. Do not put either new token in the file.

Do not dump live `/api/config`, the environment, or raw Keychain values for
diagnostics. Use allowlisted fields or assertions with no secret output.
OpenCode policies block common diagnostic and credential commands, but do not
sandbox arbitrary code running under your macOS account.

## Post-Repair Verification

- `sync-ai-config --check` exits cleanly.
- `git status` shows only expected changes.
- Generated agent files reflect canonical source and include generated marker.
