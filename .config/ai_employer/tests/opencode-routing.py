"""Check effective agent permissions: opencode api get /api/agent | python3 .config/ai_employer/tests/opencode-routing.py."""

import json
import sys
from fnmatch import fnmatchcase
from pathlib import Path


def effect(agent, action, resource="*"):
    result = "ask"
    for rule in agent["permissions"]:
        if fnmatchcase(action, rule["action"]) and fnmatchcase(resource, rule["resource"]):
            result = rule["effect"]
    return result


def check(agent, action, resource, expected):
    actual = effect(agent, action, resource)
    assert actual == expected, (agent["id"], action, resource, actual, expected)


agents = {agent["id"]: agent for agent in json.load(sys.stdin)["data"]}
reads = {
    "jira-reader": "atlassian_searchJiraIssuesUsingJql",
    "confluence-reader": "atlassian_searchConfluence",
    "datadog-reader": "datadog_search_datadog_monitors",
    "fellow-manager": "fellow_search_meetings",
    "github-reader": "github_search_repositories",
}
workflows = ("jira-manager", "confluence-manager", "github-manager", "delivery-manager", "databricks-manager")
writes = (
    "atlassian_createJiraIssue",
    "atlassian_updateConfluenceContent",
    "atlassian_executeWrite",
    "datadog_update_datadog_dashboard",
    "datadog_execute_code_write",
    "fellow_write_agenda",
    "github_create_pull_request",
)

for primary in ("research", "plan", "build"):
    agent = agents[primary]
    assert agent["mode"] == "primary", primary
    for reader in reads:
        check(agent, "subagent", reader, "allow")
    check(agent, "subagent", "databricks-reader", "allow")
    for specialist in workflows:
        check(agent, "subagent", specialist, "allow" if primary == "build" else "deny")
    check(agent, "subagent", "general", "deny")
    check(agent, "subagent", "build-worker", "ask" if primary == "plan" else "deny")

for reader, read in reads.items():
    agent = agents[reader]
    assert agent["mode"] == "subagent", reader
    check(agent, read, "*", "allow")
    for other_read in set(reads.values()) - {read}:
        check(agent, other_read, "*", "deny")
    check(agent, "edit", "draft.md", "deny")
    check(agent, "shell", "true", "deny")
    check(agent, "subagent", "jira-manager", "deny")

for profile in (*reads, "research", "plan", "build", "build-worker"):
    agent = agents[profile]
    for write in writes:
        check(agent, write, "*", "deny")
    check(agent, "opencode_list_mcp_resources", "atlassian", "deny")
    check(agent, "opencode_read_mcp_resource", "atlassian:example", "deny")

worker = agents["build-worker"]
assert worker["mode"] == "subagent"
check(worker, "edit", "src/example.py", "allow")
for target in (*reads, *workflows, "build"):
    check(worker, "subagent", target, "deny")
for read in reads.values():
    check(worker, read, "*", "deny")

check(worker, "subagent", "databricks-reader", "deny")
dbx_reader, dbx_manager = agents["databricks-reader"], agents["databricks-manager"]
for specialist in (dbx_reader, dbx_manager):
    assert specialist["mode"] == "subagent"
    check(specialist, "shell", "dbx-read dev identity", "allow")
    check(specialist, "shell", "databricks current-user me", "deny")
    check(specialist, "shell", "true", "deny")
    check(specialist, "edit", "draft.md", "deny")
    check(specialist, "subagent", "databricks-manager", "deny")

for name, agent in agents.items():
    if name != "databricks-manager":
        check(agent, "shell", "dbx-write dev PLAN delete-schema cat.foo", "deny")
    if name not in ("databricks-manager", "databricks-reader"):
        check(agent, "shell", "dbx-read dev identity", "deny")
check(dbx_manager, "shell", "dbx-write dev PLAN delete-schema cat.foo", "allow")

# The hard policy is not part of /api/agent's permission array.
config = json.loads((Path(__file__).resolve().parents[3] / ".config/ai_employer/opencode.json").read_text())
assert {"action": "tool.use", "resource": "shell:databricks *", "effect": "deny"} in config["policies"]
assert "permission" not in config
check(agents["build"], "shell", "git status", "allow")
check(agents["build"], "shell", "git push --force origin", "deny")

repo = Path(__file__).resolve().parents[3]
github_tools = (repo / ".config/ai_employer/mcp/github-read-tools.txt").read_text().splitlines()
github_namespaces = ("github", "github-personal")
for name, agent in agents.items():
    expected = "allow" if name in ("github-reader", "github-manager") else "deny"
    for namespace in github_namespaces:
        for tool in github_tools:
            check(agent, f"{namespace}_{tool}", "*", expected)
        for unsupported in ("list_notifications", "create_pull_request", "push_files", "issue_write"):
            check(agent, f"{namespace}_{unsupported}", "*", "deny")


def policy_effect(resource):
    result = None
    for rule in config["policies"]:
        if rule["action"] == "tool.use" and fnmatchcase(resource, rule["resource"]):
            result = rule["effect"]
    return result


for denied in ("shell:opencode api get /api/config", "shell:/usr/bin/security find-generic-password",
               "shell:/example/github-mcp-keychain org", "read:/example/.config/ai_employer/secrets.env"):
    assert policy_effect(denied) == "deny", denied
assert policy_effect("shell:opencode api get /api/agent") == "allow"

print("Effective OpenCode connector routing and read/write boundaries passed.")
