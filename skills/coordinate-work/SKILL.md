---
name: coordinate-work
description: Control ordered work, supervision, independent review, handoffs and recovery using the original request and observable results.
---

## Establish the scope independently

Read the original messages and current corrections. Separate requirements, rejected attempts, proposals, choices, permissions and stops. Identify the user outcome and the condition that would disprove it. For example, an export may contain the right number of rows but omit one customer and repeat another.

### When the owner asks this session to supervise another one

Sessions and agents that you start yourself are delegation, not supervision. For them go to the next part.

Codex may already have set provisional read-only limits when you opened another thread. Check the original request first. For actual supervision use the assignment control prefix from the hook with `start` and the supplied `--replace-source pending-…`. For ordinary reference reading, release only that provisional record with `end`. Never release an active review for convenience.

Before working, the supervising agent runs `python3 ~/.config/shared-harness/current/supervision.py start --source MESSAGE_ID --owner RESPONSIBLE_SESSION`. Repeat `--write ABSOLUTE_PATH` only for process files or directories this agent was separately assigned to change. Default to read-only. Use stable references, never message text. Codex supplies its thread ID. For clients with a session_key from SessionStart, pass `--key KEY` before the subcommand and to context.py. If no identity or shell is available, preserve the assignment in the private recovery note and check manually.

Run the normal context lookup with `--action inspect` for observation only. Before a write check its actual destination with the default edit action. For preparing another session's deliverable, presenting it or asking for a choice, use `--action prepare`, `--action present` or `--action request-choice` even if no file is involved. A blocked action stays with the responsible session. A successful check confers no authority. Only replace the limits when the assignment changes. Run `supervision.py end` when supervision ends. A status question, delay or compaction does not end it.

On resume, compare the registered limits with the latest human instructions. An explicit change to the assignment requires the new source and `--replace-source PREVIOUS_MESSAGE_ID`. Keep the source, speaker, addressee and requested action distinct when forwarding corrections. Tell the recipient what to fix. Do not forward an unqualified “you” that could switch the two sessions' responsibilities.

While registered, use the shell prefix from the hook followed by the entire command as one shell-quoted argument. Put any pipelines or redirections inside the argument. Use the separate assignment control prefix only for the lifecycle changes above. If the hook is unavailable, run `python3 ~/.config/shared-harness/current/shell_scope.py` with no arguments to obtain the current prefixes. Keep the user out of these internal steps. Use native inspection or scoped file edits if a sandbox is unavailable.

### For any delegated or reviewed work

Before delegating or producing alternatives, preserve a reference to the original scope and the revision being assessed. Reuse the project's existing records. Derive expected cases from the request, behavior and contracts independently of the delivery list. Record later changes with their source and scope. Keep earlier decisions for unaffected cases.

Match each decision or comment by stable identity to its original object and revision. List order, a shared heading or a repeated version label can point to the wrong artifact. Resolve ambiguity from source history first. If it persists, show only the conflicting originals and ask which one was meant. Preserve the distinction between unselected and rejected.

When reusing an approved design, give each author and reviewer the actual reference. Distinguish what must stay the same from what may vary. Keep the chosen part intact across alternatives. Apply later corrections only to the properties they address. If the original is missing, label any reconstruction and keep it out of transfers that require an exact match.

## Control the sequence

Follow only the stages the user requested. For each one identify who acts, what result the next stage needs, which observation allows progress and where to return on failure. Start with the first unmet condition. If asked to establish a process, demonstrate it on a past failure and a valid case, then use it on real work in the same assignment.

When a decision is required, identify which session will present the work, where the user will see it and what must be ready for that specific choice. Preserve the requested grouping and review rounds. As soon as those conditions hold, the responsible session shows the exact alternatives and asks for the decision in the agreed place. Verify that the request reached the user. A saved artifact or internal handoff alone does not complete this step.

Give authorized delegates the source, corrections, constraints, exact stage and acceptance cases. Parallel work needs explicit authority and disjoint ownership. No nested delegation or independent heavy jobs. When independent alternatives are requested, let their authors solve the same problem without seeing a preferred solution first.

## Challenge the result

A review can show that a result departs from its sources. Its own suggestions are not decisions: adopt one only when a named source or the owner supports it.

Open the actual deliverable alongside the original. Follow a real user action across a boundary where the outcome changes, including failure or return when relevant. Explain what the user can see or do differently. Check every requested case before claiming full coverage. A sample can disprove a claim but cannot establish unobserved cases.

Compare the original scope, assignment and result in both directions. If a required case disappeared from both downstream lists, restore it from the original. A digest computed from a reduced list only identifies that list. For a partial transfer retain the full scope and compare the authorized subset separately.

For each requested independent round verify who inspected which revision, what they observed, which decision followed and how it was rechecked. Distinguish an independent author from a critic. A repeated report, a renamed artifact or a changed file hash cannot demonstrate a new judgment. Keep a strong result unchanged when a fresh comparison supports it. Never introduce cosmetic churn to count rounds.

## Correct and resume

When supervising another session, answer status questions with the verified stage, the reason for any delay and who acts next. If a decision is overdue, use the authorized channel to correct the handoff and verify delivery. Leave preparation, presentation and collection of the choice with the assigned session unless the user explicitly reassigns them. Do not create a parallel deliverable or ask for the same choice twice.

When supervising, compare reported progress with actual work. If authorized to intervene, send a reproducible discrepancy to the responsible person or session. Check the response against the next result. Keep it open until verified. A new correction reopens the affected cases and dependent checks. Propagate the correction to active assignments within your authority and confirm it changed the work where needed. Preserve evidence that still applies.

Before transfer verify that the receiver has the selected revision, exact scope and authority. A component choice cannot approve its surrounding composition. A successful dispatch proves only dispatch. Report the last verified outcome, remaining uncertainty and any decision only the owner can make.

Keep one private recovery entry per task and checkout. Resolve `git rev-parse --git-path agent/RESUME.md` and update only that entry after compaction and on completion. Without Git keep private notes outside the product. Link to the source, current revision, evidence, outstanding discrepancies and next permitted action.
