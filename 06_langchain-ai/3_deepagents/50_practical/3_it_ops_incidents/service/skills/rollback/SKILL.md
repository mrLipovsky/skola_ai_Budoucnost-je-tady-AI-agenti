---
name: rollback
description: When and how to roll a Deployment back to an earlier revision, and what to check after
---

# Runbook: roll back a Deployment

Roll back ONLY when all three are true:

- the fault started with a release (the new revision fails, an older one worked)
- `revision_diff` shows the change that explains the error
- the target revision had ready pods before

How:

1. Call `rollback_deployment` with the last GOOD revision - not simply
   "the one before": after an earlier rollback, the one before can be bad too.
   Give a `reason` of one sentence: the error, and the change that caused it.
2. A person approves or rejects the call. If they reject it, do not try
   again: report what you found, with the action "escalate".
3. After an approved rollback, call `wait_for_rollout`. Done means: all pods
   of the new rollout are ready.

A rollback undoes the release, not the bug. Say in your report which change
the team must fix before they release again.
