# dotfiles

Personal dotfiles managed with [GNU Stow](https://www.gnu.org/software/stow/). One repo, one install script, works on both macOS and Linux (Ubuntu/Debian).

## Install

```bash
git clone <repo-url> ~/dotfiles
cd ~/dotfiles
chmod +x install.sh
./install.sh
```

Restart your terminal after installation.

The script detects your OS and handles everything automatically:
- **macOS** — installs Homebrew if needed, then installs all packages via `brew`
- **Linux (Ubuntu/Debian)** — installs packages via `apt` where available, with standalone installers for tools that need them (neovim, lazygit, starship, etc.)
- Skips GUI tools (wezterm) in headless environments like devcontainers
- Runs `stow --no-folding --restow .` to symlink configs into place, then `sync-ai-config`

## Structure

```
~/dotfiles/
├── install.sh                 # Cross-platform installer
├── packages.json              # Single source of truth for all tools
├── .zshrc                     # Shell configuration
│
├── .config/
│   ├── ai/                    # Shared AI agent instructions
│   │   ├── AGENTS.md          # Instructions used by both Claude Code and OpenCode
│   │   ├── skills/            # Shared skills (both systems pick these up)
│   │   ├── agents/            # Shared custom agent definitions (single source)
│   │   └── docs/              # Policies, runbooks, and references
│   ├── opencode/              # OpenCode configuration
│   │   ├── opencode.json      # Built-in Plan agent
│   │   ├── cli.json           # OpenCode V2 theme selection
│   │   ├── themes/            # Theme palette
│   │   ├── AGENTS.md          # -> ../ai/AGENTS.md (symlink)
│   │   ├── skills             # -> ../ai/skills (symlink)
│   │   └── agents/            # Runtime-generated from ../ai/agents via sync-ai-config
│   ├── git/                   # Global git config (includes global gitignore)
│   ├── gh/                    # GitHub CLI config
│   ├── nvim/                  # Neovim configuration
│   ├── starship/              # Starship prompt config
│   ├── wezterm/               # Wezterm terminal config
│   └── ...                    # Other tool configs
│
├── .claude/                   # Claude Code configuration
│   ├── settings.json          # Permissions, model, and official plugin settings
│   ├── CLAUDE.md              # Imports shared instructions from .config/ai/AGENTS.md
│   └── plugins/local/         # Local plugin providing shared skills
│
└── .local/bin/                # Custom scripts
```

## How it works

**Stow** mirrors the repo structure into `$HOME` via symlinks. For example, `.config/nvim/` becomes `~/.config/nvim/` and `.zshrc` becomes `~/.zshrc`.

Directories that mix stow-managed config with runtime data (`~/.config`, `~/.claude`) are pre-created before stow runs. This prevents stow from folding the entire directory into a single symlink, keeping runtime files (history, sessions, cache) out of the repo. GitHub CLI account state (`~/.config/gh/hosts.yml`) is not managed by Stow; sign in on each machine with `gh auth login`.

## Packages

All desired tools are listed in `packages.json`. Each package declares an explicit installer strategy per OS:

- `type: "native"` uses a native install script with a required `detect` command
- `type: "custom"` calls a function in `install.sh` (for packages with special logic)
- `type: "brew"` / `type: "apt"` use package-manager defaults (with optional formula/package override)
- `type: "skip"` skips install on that OS
- `jq` and `yq` are installed at the start of `install.sh` before package parsing/install

To add a new tool, use the CLI:

```bash
dotfiles add <package>
dotfiles add <package> --native "<install script>" --detect "<detect command>"
dotfiles sync
dotfiles upgrade
```

Native package metadata lives with the package entry in `packages.json`.

Command behavior:

- `dotfiles sync`: install missing packages, then stow dotfiles and run `sync-ai-config`
- `dotfiles upgrade`: upgrade only packages declared in `packages.json` (managed-only), without stow or AI config sync

Managed-only upgrade strategy by installer type:

- `brew`: `brew update` once, then `brew upgrade <formula>` for managed formulae that are already installed
- `apt`: `apt update` once, then `apt install --only-upgrade` for managed packages that are already installed
- `native`: run `installer.<os>.upgrade` when defined; otherwise fallback to `install`
- `custom`: run `installer.<os>.upgrade_function` when defined; otherwise fallback to `function`
- `skip`: no-op

## AI agent config

AI instructions, skills, and custom agents use `.config/ai/` as the source of truth.

- Shared instructions: `.config/ai/AGENTS.md`
- Shared skills: `.config/ai/skills/`
- Shared custom agents: `.config/ai/agents/*.md` (canonical YAML frontmatter + markdown prompt)
- Shared documentation: `.config/ai/docs/` (`policies/`, `runbooks/`, `references/`)
- Optional MCP server definitions: `.config/ai/mcp/servers.json` (none shipped by default)

Sync lifecycle:

- `sync-ai-config` publishes custom agents to tool-native locations:
  - `~/.claude/agents/*.md`
  - `~/.config/opencode/agents/*.md`
- If `.config/ai/mcp/servers.json` exists, `sync-ai-config` also publishes it to `~/.config/opencode/opencode.json` (`mcp` block) and `~/dotfiles/.mcp.json`. Without that file, MCP settings are left alone.
- MCP DSL mapping reference: `.config/ai/docs/references/mcp-dsl-mapping.md`
- `sync-ai-config` runs locally and offline; it does not fetch plugins or read credentials. Run it after editing agents, and use `sync-ai-config --check` to detect drift. `install-ai-hooks` optionally runs it after checkout and merge.
- `sync-ai-config` depends on `yq` and `jq`.
- OpenCode and Claude launch directly; there are no wrapper scripts.

Agents pin a model in their frontmatter. Change the `model` field to one available to your account.

For agent authoring rules, supported frontmatter, and troubleshooting, see `.config/ai/README.md`.

Existing machine set up from an earlier revision? See `.config/ai/docs/runbooks/sync-and-bootstrap.md` ("Leftovers From Earlier Revisions").
