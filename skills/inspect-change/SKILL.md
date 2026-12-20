---
name: inspect-change
description: Review actual changes for regressions, canonical reuse, declarative behavior, scale, cost and verification before completion.
---

Read git diff --stat, the patch, staged changes and untracked files in each affected checkout. Outside Git compare against the saved baseline. Separate pre-existing edits. Confirm every changed path belongs to the task.

Trace an affected consumer and a failure case. For a reported defect, reproduce the original failure conditions and check the corrected behavior in context. Pair this with a nearby case that must still work. If the test and implementation share the same assumptions, verify the expected outcome from a separate source. State any remaining gap.

For an approved design, compare the original and result at the same size, state and data. Check content placement, hierarchy and actions even when outer dimensions match. Trace each difference to a requested change or report it as unresolved. A shared component's defaults cannot override the selected design.

Search for surviving copies, hidden state synchronization, bypasses, duplicated requests, compatibility breakage and expensive work per item. Verify the chosen pattern removes an actual source of variation. Check that the domain can run independently of effects. Check deletion against deployed versions and rollback. Remove obsolete paths within scope.

For significant hot or paid operations compare the same metric on ordinary and larger inputs. Report counts, sizes or latency with conditions. Distinguish measurements, complexity estimates and unverified savings. Inspect command outcomes and the final revision. A hook or a submitted command alone proves no success.
