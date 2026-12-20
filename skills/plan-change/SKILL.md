---
name: plan-change
description: Resolve architectural ownership, dependencies, patterns and cost before editing code, tests, scripts or generator inputs.
---

Trace one action from input to policy, derived state, effects and recovery. Identify the existing public owner by searching callers and sibling implementations. Check a framework primitive before adding code. Define failure, cancellation and concurrent transitions alongside success.

Select the pattern by the variation. A selector projects derived state. A transition table represents constrained state. A strategy selects a policy. An adapter isolates external effects. A repository isolates persistence. Use existing abstractions with narrow contracts, substitutable behavior and dependencies pointing toward policy. Reuse facts that change together. Keep coincidental matches independent.

Estimate work per successful action at representative and growing size. Set bounds on batch size, page size, I/O, retries, allocations and billed operations. Plan deduplication and idempotency where applicable. Choose one observable metric and the smallest meaningful regression check. Avoid a planning ceremony for a small edit.
