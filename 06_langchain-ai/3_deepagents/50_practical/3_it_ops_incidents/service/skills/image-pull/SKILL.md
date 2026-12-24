---
name: image-pull
description: Runbook for ErrImagePull and ImagePullBackOff - Kubernetes cannot get the container image
---

# Runbook: the image cannot be pulled

The pod never starts: the node cannot get the image. There are no logs,
because no container ever ran - do not wait for them.

1. `list_pods`: which pods wait in `ErrImagePull` or `ImagePullBackOff`, and
   which revision they belong to.
2. `pod_details`: the waiting message names the image and the reason:
   - "not found", "manifest unknown": the tag does not exist
   - "unauthorized", "denied": the node may not pull from that registry
3. `events`: the `Failed` events of the pod say the same, with a count.
4. `rollout_history` and `revision_diff`: which release changed the image.
5. A tag that does not exist will not appear by itself. If the old revision
   used an image that works, follow the `rollback` skill.
