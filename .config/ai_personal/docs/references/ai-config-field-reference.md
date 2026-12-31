# AI Config Field Reference

Use this reference when editing `.config/ai_personal/agents/*.md` and validating sync behavior.

## Canonical Source of Truth

- Author custom agents in `.config/ai_personal/agents/*.md`.
- Keep shared instructions in `.config/ai_personal/AGENTS.md`.
- Keep reusable procedures in `.config/ai_personal/skills/*/SKILL.md`.
- Run `sync-ai-config` to render tool-native outputs.

## Frontmatter Core Fields

- `name`: stable agent identifier.
- `description`: short purpose statement.
- `mode`: usually `subagent` for specialists.
- `model`: chosen model id.
- `maxTurns`: canonical turn budget.
- `skills`: explicit skill allowlist for the agent.
- `permissions`: ordered OpenCode V2 actions, resources, and effects. Prefer this for new OpenCode permissions. The legacy `permission` map remains supported for existing agents.
- `opencodeOnly: true`: do not generate this agent for Claude. Use this for profiles whose restrictions depend on OpenCode rules.
- `githubReadTools: true`: append the exact OpenCode read-tool allowlist from `mcp/github-read-tools.txt` (in any config root) for both GitHub connections. Only the GitHub specialists opt in; all other agents inherit the global deny.

`skills` is rendered for Claude. OpenCode discovers skills from configured paths; use `permission.skill` and the agent prompt to constrain and route its upstream skills.

## Field Mapping Behavior

`sync-ai-config` maps turn budget keys between targets:

- `maxTurns -> steps` for OpenCode output.
- `steps -> maxTurns` for Claude output.
- For agents with `permissions`, sync emits native OpenCode frontmatter, combines `model` and `variant`, and omits deprecated fields such as `tools` and `permission` from the OpenCode output. Those rules are not translated into Claude permissions.

## Generated Output Rules

- Generated files include the sync marker.
- Generated outputs are not source files.
- Drift should be fixed by sync, not by editing generated files.
