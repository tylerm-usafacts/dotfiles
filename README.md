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
- Runs `stow --no-folding --restow .` to symlink configs into place

## Structure

```
~/dotfiles/
├── install.sh                 # Cross-platform installer
├── packages.json              # Single source of truth for all tools
├── .zshrc                     # Shell configuration
│
├── .config/
│   ├── opencode/              # OpenCode configuration
│   │   ├── opencode.json      # Built-in Plan agent
│   │   ├── cli.json           # OpenCode V2 theme selection
│   │   └── themes/            # Theme palette
│   ├── git/                   # Global git config (includes global gitignore)
│   ├── gh/                    # GitHub CLI config
│   ├── nvim/                  # Neovim configuration
│   ├── starship/              # Starship prompt config
│   ├── wezterm/               # Wezterm terminal config
│   └── ...                    # Other tool configs
│
└── .local/bin/                # Custom scripts
```

## How it works

**Stow** links files into `$HOME`. For example, `.config/nvim/init.lua` is linked to `~/.config/nvim/init.lua`.

Use `stow --no-folding --restow .` for a manual refresh so runtime files stay outside the repo. GitHub CLI account state (`~/.config/gh/hosts.yml`) is not managed by Stow. Sign in on each machine with `gh auth login`.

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

- `dotfiles sync`: install missing packages, then stow dotfiles
- `dotfiles upgrade`: upgrade only packages declared in `packages.json` (managed-only), without Stow

Managed-only upgrade strategy by installer type:

- `brew`: `brew update` once, then `brew upgrade <formula>` for managed formulae that are already installed
- `apt`: `apt update` once, then `apt install --only-upgrade` for managed packages that are already installed
- `native`: run `installer.<os>.upgrade` when defined; otherwise fallback to `install`
- `custom`: run `installer.<os>.upgrade_function` when defined; otherwise fallback to `function`
- `skip`: no-op

## OpenCode

The standalone configuration selects the built-in Plan agent and Catppuccin Macchiato. Launch your installed OpenCode binary directly. This repo does not configure custom agents, skills, providers, or MCP servers.

If you installed from revision `31faa57` or earlier, refresh Stow links in this checkout and check `command -v opencode` and `command -v claude`. If an old launcher, generated config, or Git hook remains, inspect its source before moving it aside. This update does not delete existing per-user configuration or touch another dotfiles checkout.
