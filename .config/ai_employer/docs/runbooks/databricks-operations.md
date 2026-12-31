# Databricks operations in OpenCode

## Setup

Install the Databricks CLI and Python 3. Link `dbx-read` and `dbx-write` onto the
OpenCode service's `PATH` using the normal dotfiles/Stow install. Run
`sync-ai-config` to render the OpenCode-only specialists. Use `/reload` if the
updated agents don't appear automatically.

From your own terminal, use the exact host and profile from
[`workspaces.json`](../../databricks/workspaces.json). Example:

```sh
databricks auth login \
  --host https://adb-4697992341782695.15.azuredatabricks.net \
  --profile tylerm-dev-oauth
dbx-read dev identity
dbx-read dev metastore
```

Do not paste tokens into chat or commit the CLI profile or OAuth cache. Repair
expired OAuth sessions by signing in again to the same profile. Old PAT profiles
can stay in place; the adapters don't use them. Verify dependencies before
retiring profiles, especially service principals.

## Approve and verify a change

1. Ask OpenCode to inspect the exact workspace and target. Research, Plan and
   Build can all ask the reader. Have the reader determine the current owner,
   sharing grants, target group and relevant membership. Check recipient impact
   with the consumer before unsharing. For deletion, review contents, grants,
   share dependencies, schema/catalog owner and recovery expectations.
2. Preview **one** operation using the reader:
   - `dbx-read ENV plan transfer-share SHARE GROUP`
   - `dbx-read ENV plan remove-schema SHARE CATALOG.SCHEMA`
   - `dbx-read ENV plan delete-schema CATALOG.SCHEMA`
3. Build shows the workspace, scope, expected change, plan ID and verification.
   Reply exactly `APPLY` to approve that preview. Build passes the approved
   plan and verbatim evidence to the manager. The manager invokes
   `dbx-write ENV PLAN_ID OP [ARGS]`, which recomputes the plan before writing
   and verifies the result after writing. Plan the next dependent operation
   only after the previous one verifies, and obtain a new `APPLY`.
4. Compare the result to the preview. Share transfer verifies the owner,
   contents and grants. Unsharing verifies that only the exact schema entry
   was removed. A schema delete requires a non-forced delete and an explicit
   not-found result. An incomplete lookup, changed plan or uncertain write
   never authorizes a retry. Reconcile live state first.

`~/.local/state/dbx/audit.log` contains JSON Lines with the time, actor, host,
operation, target, plan ID and status. `attempted` without `verified` does not
mean the mutation didn't happen. The log is local, not tamper-proof. Use
Databricks audit logs for an authoritative record.

## Add a workspace

Add an alias with its exact Azure workspace host and named OAuth profile.
Start with `read: true` and `write: false`. Sign in from your own terminal and
verify identity and metastore before proposing a separately reviewed registry
change to enable writes. No specialist changes are needed. Only `dev` has
writes enabled initially; the `prod` read route requires a separate OAuth login.

**The workspace gate pins the endpoint, not the Unity Catalog metastore.** If
workspaces share a metastore, writes through the enabled endpoint can affect
objects used by the other workspace. Check both metastore IDs before assuming
isolation. The wrappers and OpenCode permissions constrain the intended
agent workflow, but are not a sandbox for arbitrary host code. A local plan ID
checks freshness and scope; it is not a cryptographic proof of user approval.
`APPLY` is checked by the agents, independently of tool auto-accept prompts.

Raw Databricks CLI, SQL, arbitrary JSON, schema `--force`, and unrelated
permission changes aren't supported through the agents. Do those manually
under the relevant owner process or add a separate reviewed workflow.
