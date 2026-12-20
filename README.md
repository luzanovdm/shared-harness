# Shared Harness

Use one engineering workflow across **Codex, Claude Code, and Antigravity**. Install it once for your user account, open any project, and describe the task in your own words. No launcher or per-project setup is required.

The [shared policy](policy.md) separates review, implementation, and delivery. It asks agents to find the existing owner of a behavior, use declarative architecture and implementation, bound resource usage, and verify the result. Each project keeps its own specifications, architecture decisions, tasks, and tools.

| Client | How the workflow loads |
| --- | --- |
| Codex | Reads `~/.codex/AGENTS.md`. The agent runs the context lookup. This installation does not register Codex hooks. |
| Claude Code | Reads `~/.claude/CLAUDE.md`. User hooks supply project context and check supported tool calls. |
| Antigravity | Reads `~/.gemini/AGENTS.md`. A user plugin handles startup, tool events, and review reminders. |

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

Start a fresh session in a project. Try asking “Which project rules apply to a change in src/storage, and which files define them?” The project lookup is automatic during normal work.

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

For a registered reviewer, the context lookup defaults to an edit check. Status 3 means the action belongs outside the review assignment. Inspection uses `--action inspect`. The Claude Code and Antigravity adapters also check supported file edits before execution. Codex relies on the agent running the lookup. These checks cannot intercept chat replies or arbitrary shell writes, verify the meaning of a source reference, or protect against an agent that skips registration.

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

The hooks can check supported file reads, edits, and common shell commands. A review reminder records that an edit happened. It cannot prove that a check passed. Shell edits, delegated tools, and events a client omits can bypass these checks. Use repository permissions and CI for enforcement.

Timing logs in `~/.cache/agent-slots` omit command arguments. Hook state in `~/.cache/shared-harness` contains session digests and paths. Entries older than seven days are removed on use. Keep configuration, caches, and session records private.
