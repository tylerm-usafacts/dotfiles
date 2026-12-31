# Sync and Bootstrap Runbook

Use this runbook for machine setup failures, AI-config drift, and sync validation.

## Common Failure Classes

- Missing dependency (`jq`, `yq`, `stow`, package manager).
- Wrong dependency variant (`yq` not mikefarah build).
- Symlink conflicts or stale stow state.
- Shell path mismatch (`~/.local/bin` not first in `PATH`).
- Package install mismatch across macOS and Linux.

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

## yq Variant Check

- Expected signal: `yq --version` contains `mikefarah`.
- If variant is wrong, install mikefarah `yq` and rerun `sync-ai-config --check`.

## Generated File Rules

- Canonical source is `.config/ai_personal/*`.
- Generated outputs under `~/.config/opencode/agents/*.md` and `~/.claude/agents/*.md` are derived artifacts.
- Never patch generated output directly.

## GitHub Access

Agents use the GitHub CLI for pull request and repository context. Authenticate per machine with `gh auth login`; account state in `~/.config/gh/hosts.yml` is not tracked or managed by Stow. No token, secrets file, or launcher wrapper is required. `sync-ai-config` runs locally and offline.

To add remote MCP servers later, create `.config/ai_personal/mcp/servers.json` (see `docs/references/mcp-config-reference.md`). Sync then writes an `mcp` block into the generated, untracked `~/.config/opencode/opencode.jsonc`, which OpenCode loads alongside the tracked `opencode.json`.

## Optional Employer Layer

If `.config/ai_employer/` exists, sync layers it over `.config/ai_personal/`:

- `agents/`, `skills/`, and `mcp/servers.json` are merged with the personal ones; a same-named employer agent or skill overrides the personal one.
- `AGENTS.md` is appended to the personal `AGENTS.md`; `claude-settings.json` is deep-merged into `~/.claude/settings.json`.
- Files in `bin/` are symlinked into `~/.local/bin`.
- An executable `sync-hook` runs on every sync (and with `AI_SYNC_CHECK=1` on `--check`, when it must not mutate anything and should exit 3 to report drift). It may write a JSON object to `$AI_SYNC_OPENCODE_FRAGMENT` that is deep-merged into the generated `opencode.jsonc`, for example extra `skills.paths`. Fragments apply only when MCP servers are configured.
- Merged instructions and skills are generated under `~/.local/share/ai-config`; do not edit them.

Without that directory, only the personal layer is used.

## Leftovers From Earlier Revisions

Machines set up from revisions before this cleanup may still have generated or linked state. Inspect before removing anything:

- Launchers: `command -v opencode claude` should resolve to the real binaries, not `~/.local/bin` wrappers that run sync and source `~/.config/ai_personal/secrets.env`.
- Old plugin state: `~/.local/share/ai-plugins/` and `~/.local/share/ai-skills/` are runtime-only and safe to delete once nothing references them. `skills.paths` or `mcp` entries in `~/.config/opencode/opencode.json` and generated files under `~/.config/opencode/agents/` or `~/.claude/agents/` that no longer have a source in `.config/ai_personal/agents/` come from the old setup; `sync-ai-config` rewrites agents and prunes unmanaged generated ones.
- Marketplace entries: check `~/.claude/settings.json` for marketplace or plugin entries you did not choose.
- Git hooks: `.git/hooks/post-checkout` and `post-merge` may contain the managed sync block; it is harmless but can be removed.

## Post-Repair Verification

- `sync-ai-config --check` exits cleanly.
- `git status` shows only expected changes.
- Generated agent files reflect canonical source and include generated marker.
