# Shared Harness

Use one engineering workflow across **Codex, Claude Code, and Antigravity**. Install it once for your user account, open any project, and describe the task in your own words. No launcher or per-project setup is required.

The [shared policy](policy.md) separates review, implementation, and delivery. It asks agents to find the existing owner of a behavior, use declarative architecture and implementation, bound resource usage, and verify the result. Each project keeps its own specifications, architecture decisions, tasks, and tools.

| Client | How the workflow loads |
| --- | --- |
| Codex | Reads `~/.codex/AGENTS.md`. User hooks in `~/.codex/hooks.json` check supervised tool calls and restore the assignment on new prompts after trust review. |
| Claude Code | Reads `~/.claude/CLAUDE.md`. User hooks supply project context and check supported tool calls. |
| Antigravity | Reads `~/.gemini/AGENTS.md`. A user plugin handles startup, tool events, and file signals. |

## Quick start

Use macOS or Linux with Python 3.10+, Git, and the default client configuration directories. The harness uses only the Python standard library. The installer configures all three clients, including clients you have yet to install.

```sh
git clone https://github.com/luzanovdm/shared-harness.git
cd shared-harness
python3 install.py --check
```

The preview lists pending changes and exits with status 1 when changes are needed. Review [the installer](install.py), [event handlers](events.py), and [command checks](checks.py). Back up your existing configuration. The installer stops on conflicting user instructions, unmanaged links, or disabled Claude hooks. Resolve any conflicts before continuing.

```sh
python3 install.py
python3 install.py --check
```

An empty `pending` list and exit status 0 confirm that the managed files match the installation. Keep the checkout in place. The installed links point to it. Make sure `~/.local/bin` is on the clients' PATH. If you extracted an archive that dropped executable permissions, run `chmod +x agent-slot` before installing.

Review [the Codex adapter](codex_hooks.py) and [shell limits](shell_scope.py). In Codex CLI open `/hooks` and review the Shared Harness entries for `PreToolUse` and `UserPromptSubmit`. [Codex skips untrusted hooks](https://developers.openai.com/codex/hooks/). An empty installer diff only verifies configuration files. Start a fresh session to pick up new settings.

## What belongs where

| Source | Responsibility |
| --- | --- |
| [policy.md](policy.md) | Common engineering principles, scope, and verification requirements |
| [plan-change](skills/plan-change/SKILL.md) | Locate the owner and choose a pattern, cost bounds, and a regression check |
| [inspect-change](skills/inspect-change/SKILL.md) | Review the actual change, its consumers, and observed results |
| [coordinate-work](skills/coordinate-work/SKILL.md) | Supervise ordered work, independent reviews, handoffs, and resumed sessions |
| `~/.config/shared-harness/local.md` | Optional personal preferences, appended when you run the installer |
| Project `AGENTS.md` | Product contracts, tools, constraints, and links to decisions and tasks |

Keep personal preferences outside the checkout. Never put credentials in instructions. After changing the policy or your preferences, rerun the installer to refresh generated files.

## How supervision works

Suppose a team requests reports for three regions. A handoff lists two and the delivered files match that handoff. The agent compares both with the original request, identifies the missing region, and checks the corrected report. If the owner approved a pilot for only two regions, those two can move forward while the third stays visible in the original scope.

The agent applies this procedure when coordinating work. It uses the project's existing records and checks actual outcomes. It does not grant itself authority to contact another session, start more agents, or publish a result. No background monitor runs after installation.

When one session supervises another, the reviewer registers the assignment internally. The reviewer can inspect the result and report delays. The session responsible for delivery presents it and asks for the user's decision. A status request leaves those responsibilities unchanged.

The private record in `~/.cache/shared-harness/supervision` contains source and owner references and any separately assigned process paths. The session key is derived from the client and session ID. Ending supervision removes the record. The agent follows [coordinate-work](skills/coordinate-work/SKILL.md) to register and check it. Ordinary sessions need no setup.

For a registered reviewer, the context lookup defaults to an edit check. Status 3 means the action belongs outside the review assignment. Inspection uses `--action inspect`. On the first Codex app read of another thread, the hook places an unclassified session in read-only mode. The agent checks the assignment, confirms supervision or releases the provisional restriction for ordinary reference work. Reading the current thread does not activate it.

All three adapters check supported edits and reject unwrapped shell commands during supervision. The agent uses the internal shell prefix supplied by the hook. On macOS the runner uses `sandbox-exec`. On Linux it requires `/usr/bin/bwrap` and usable namespaces. It permits writes to registered paths and a disposable temporary directory. Without a supported sandbox it refuses to launch. Ordinary sessions keep their usual shell.

## How requested scope stays complete

In Claude Code an agent can register the items of a named source, for example stories or a list of pages.

```sh
python3 scope_list.py start --source stories.ts --pattern "task\('(.+?)'\)"
python3 scope_list.py postpone 2 --quote "the owner's exact words"
python3 scope_list.py review --result src/pages/start
```

- Items can be added, never removed. Postponing requires a quote found in the messages a person typed in this session.
- `review` prepares a brief for a separate read-only agent. It contains the person's words, the source, and the result. Only that agent's verdict marks an item as done.
- A handoff that omits an open item is refused, with the full list to include.
- After compaction the hook returns the person's own words and the list.
- The reader also lists choices that contradict the source or have no basis. They become open items.
- Before a question reaches the person, the agent sees their latest words once and checks whether the source already answers it.
- A turn that claims completion with open items is reopened once per state, unless the answer admits that work remains or a reader received the brief in the last 15 minutes.
- The first long handoff in a session without a list is refused once, with a reminder to register one.

The hooks cannot judge whether a list is needed or its pattern is too narrow. They do not see a claim made in the middle of a turn. Codex and Antigravity have no lists.

## What the command check covers

The check refuses forced recursive deletion, a hard reset, a forced clean, broad staging, a forced push, skipped Git hooks, new worktrees made directly, and heavy tasks started outside `agent-slot`. [guards.py](guards.py) declares these operations. Option order and grouping do not matter. The check looks inside `bash -c`, `eval`, `xargs`, `find -exec`, loops, and scripts that the same command saves and starts.

It prevents mistakes and is not a sandbox. It does not open a script saved by an earlier command, or read variables, aliases, and substitutions inside quoted text.

## Optional project routing

Add `.agents/context-map.json` at the repository root when different areas need different source files. All fields are optional. For example, a storage change in this project requires both the engineering guide and the storage guide.

```json
{
  "product": "Inventory",
  "read": ["AGENTS.md"],
  "areas": {
    "src": ["docs/engineering.md"],
    "src/storage": ["docs/engineering.md", "docs/storage.md"]
  },
  "topics": {"release": ["docs/runbook.md"]},
  "avoid_direct": ["tsc"],
  "self_locked": ["package-check.sh"]
}
```

Use repository-relative paths. The longest matching directory wins. Include all required files for that scope. A leading ../ refers to the primary checkout's sibling, for example ../specs/PRODUCT.md. Topics are references to read only for the named activity. The map is data and cannot specify a command to execute. The optional checks list supports no-deep for CSS. Worktrees use their own map first and fall back to the primary map. Code rules come from the assigned tree. Avoid storing sensitive information in paths or instructions.

For a multi-repository product keep common topic definitions in one map. Set `"topics_from": "../docs"` in a consumer map to import topics from a sibling named docs, or use `"topics_from": "docs"` for a direct child. The imported map lives at .agents/context-map.json there and uses paths inside that repository. Imports are one level deep. Duplicate topic names cause an error. Other settings stay local to each repository.

## Verification and maintenance

From the harness checkout, run the tests or inspect the context selected for a file, including a file that does not exist yet.

```sh
python3 -m unittest discover -s tests
python3 context.py /path/to/project/src/storage/new.py
```

The lookup returns JSON. Exit status 1 indicates a missing required source or unavailable Git metadata. Status 2 indicates an invalid context. Repair the map before editing code.

To update, review upstream changes before pulling them into the installed checkout. Hook code and skills are linked directly to that checkout. Run `python3 install.py` and then `python3 install.py --check` to refresh generated files and the installation manifest.

### Resource limits

Use `agent-slot general 60 -- COMMAND` for a bounded job. The other labels are `platform`, `ios`, and `android`. All labels share one lock per OS user. Queue and command deadlines apply separately. Cancellation targets the child process group. Detached processes are outside its scope.

### Limits and local data

Hooks cover only events the host delivers. They cannot verify intent, filter chat replies, constrain existing processes, or govern writes through unrelated tools and services. An unregistered review outside the Codex cross-thread trigger still relies on the agent registering the assignment. The runner limits local file writes. It does not isolate network access or replace client permissions. Use repository permissions and CI for enforcement.

Timing logs in `~/.cache/agent-slots` omit command arguments. Read and edit entries in `~/.cache/shared-harness/events.db` expire after seven days. Supervision records persist until the assignment ends. Scope lists in `~/.cache/shared-harness/scope` persist until deleted. They hold item names and quotes. A review brief also holds the person's messages and is deleted after the verdict. Keep configuration, caches, and session records private.
