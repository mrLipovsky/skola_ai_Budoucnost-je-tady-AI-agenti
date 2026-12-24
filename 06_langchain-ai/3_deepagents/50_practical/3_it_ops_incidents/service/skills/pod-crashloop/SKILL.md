---
name: pod-crashloop
description: Runbook for pods in CrashLoopBackOff - the container starts and exits again and again
---

# Runbook: a pod in CrashLoopBackOff

The container starts, exits, and Kubernetes starts it again with a longer
wait each time. The cause is almost always in the container's own output.

1. `list_pods`: which pods crash, which revision they belong to, and if the
   pods of an OLDER revision still run. Old pods that run + new pods that
   crash = the new release brought the fault.
2. `pod_details` of one crashing pod: the exit code of the last run.
   - exit code 1, 2: the program stopped itself - read the logs
   - exit code 137: killed, usually out of memory (`OOMKilled`)
3. `pod_logs` with `previous=true`: the log of the run that crashed. The
   last ERROR line usually names the setting or the file.
4. `rollout_history`, then `revision_diff` between the last good revision
   and the current one. Match the diff to the error line: an env value, an
   image, or the arguments.
5. If the diff explains the error: follow the `rollback` skill.
   If it does not: do not roll back. Write what you found and escalate.
