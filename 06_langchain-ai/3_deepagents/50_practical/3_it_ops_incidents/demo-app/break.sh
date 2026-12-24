#!/usr/bin/env bash
# Break the demo app - as a person or a CI pipeline would, with YOUR kubectl.
# The agent cannot do this: its ServiceAccount may only read, and roll back.
#
#   ./demo-app/break.sh bad-config   a release sets PAYMENT_TIMEOUT_MS=3s - the new pods crash
#   ./demo-app/break.sh bad-image    a release asks for checkout:1.1 - it does not exist
#   ./demo-app/break.sh status       the revisions and the pods
#   ./demo-app/break.sh reset        back to the first release, without the agent
#
# Each release gets a change-cause, as a CI system writes it. It says WHO
# deployed, not WHAT is wrong - finding that is the agent's work.
set -euo pipefail
CLUSTER=${CLUSTER:-langchain-agents}
K=(kubectl --context "k3d-$CLUSTER" -n sre-demo)
release() { "${K[@]}" annotate deploy/checkout kubernetes.io/change-cause="$1" --overwrite >/dev/null; }

case "${1:-}" in
  bad-config)
    "${K[@]}" set env deploy/checkout PAYMENT_TIMEOUT_MS=3s
    release "deploy #$((RANDOM % 900 + 100)) by ci: tune payment timeout" ;;
  bad-image)
    "${K[@]}" set image deploy/checkout app=localhost/checkout:1.1
    release "deploy #$((RANDOM % 900 + 100)) by ci: checkout 1.1" ;;
  status)
    "${K[@]}" rollout history deploy/checkout
    "${K[@]}" get pods -l app=checkout ;;
  reset)
    "${K[@]}" set env deploy/checkout PAYMENT_TIMEOUT_MS=3000
    "${K[@]}" set image deploy/checkout app=localhost/checkout:1.0
    release "reset by break.sh"
    "${K[@]}" rollout status deploy/checkout --timeout=120s ;;
  *) echo "usage: $0 bad-config | bad-image | status | reset" >&2; exit 2 ;;
esac
