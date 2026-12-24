#!/usr/bin/env bash
# Build, deploy and open this example in the k3d cluster - "3 · In Kubernetes" in ../README.md.
#   ./k8s/deploy.sh                build the images, deploy, restart the pods, port-forward
#   ./k8s/deploy.sh --no-forward   the same, without the port-forward at the end
# Run it again after every code change: it rebuilds and restarts.
set -euo pipefail
cd "$(dirname "$0")/.."                 # the example's folder: the build folders are relative to it

NAMESPACE=energy
PORT=8095                               # http://localhost:8095
CLUSTER=${CLUSTER:-langchain-agents}    # k3d, created once in 1_langchain/50_practical/0_local_kubernetes
IMAGES=(                                # "image  build folder"
  "localhost/grid-sandbox:1.0   sandbox"
  "localhost/grid-analyst:1.0   agent"
  "localhost/grid-backend:1.0   backend"
  "localhost/grid-frontend:1.0  frontend"
)

case "${1:-}" in
  "" | --no-forward) ;;
  *) echo "usage: $0 [--no-forward]" >&2; exit 2 ;;
esac

# the docker CLI reaches Podman through its "podman" context, when there is one
# every kubectl call names this cluster: the current context can point to another one
KUBECTL=(kubectl --context "k3d-$CLUSTER")

if docker context inspect podman >/dev/null 2>&1; then DOCKER=(docker --context podman); else DOCKER=(docker); fi

# 1. the cluster - after a Podman restart its nodes are stopped
if ! k3d cluster get "$CLUSTER" >/dev/null 2>&1; then
  echo "no k3d cluster '$CLUSTER' - create it first, see 0_local_kubernetes/README.md" >&2
  exit 1
fi
k3d cluster start "$CLUSTER" >/dev/null

# 1b. repair an agent node that restarts in a loop. On Podman an agent gets a new IP
#     when its container restarts, but its Node object keeps the old one. K3s then stops
#     with "failed to find interface with specified node ip", Podman starts it again, and
#     this repeats every few seconds at full CPU. A new Node object with the IP the agent
#     has now ends the loop. A missing Node object gets the same repair: the kubelet
#     registers its node only when it starts.
for node in $("${DOCKER[@]}" ps -a --filter "label=k3d.cluster=$CLUSTER" --filter label=k3d.role=agent --format '{{.Names}}'); do
  now=$("${DOCKER[@]}" inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$node")
  known=$("${KUBECTL[@]}" get node "$node" -o jsonpath='{.status.addresses[?(@.type=="InternalIP")].address}' 2>/dev/null || true)
  [[ -n "$now" && "$known" == "$now" ]] && continue
  echo "==> repair $node: the cluster knows it as ${known:-nothing}, it has ${now:-no IP} now"
  "${KUBECTL[@]}" delete node "$node" --ignore-not-found >/dev/null
  "${DOCKER[@]}" restart "$node" >/dev/null
  for _ in {1..60}; do "${KUBECTL[@]}" get node "$node" >/dev/null 2>&1 && break; sleep 2; done
  "${KUBECTL[@]}" wait --for=condition=Ready "node/$node" --timeout=120s >/dev/null
done

# 2. build - --load puts the image in the local store; a buildx builder
#    without it keeps the image in its cache, and the OLD image gets imported
#    The builder is a BuildKit server that keeps running after the build, so stop it
#    at the end, also when a build fails. Its cache stays in a volume for next time.
trap '"${DOCKER[@]}" buildx stop' EXIT
names=()
for entry in "${IMAGES[@]}"; do
  read -r image folder <<<"$entry"
  echo "==> build $image ($folder/)"
  "${DOCKER[@]}" build --load -q -t "$image" "$folder"
  names+=("$image")
done
"${DOCKER[@]}" buildx stop
trap - EXIT

# 3. copy the images into the nodes - no registry
echo "==> import into k3d"
k3d image import "${names[@]}" -c "$CLUSTER"

# 4. deploy
echo "==> apply k8s/"
"${KUBECTL[@]}" apply -k k8s/

# 5. restart - the tag stays 1.0, so apply alone does not change a running pod.
#    Jobs, CronJobs and Pods the backend starts get the new image on their next start.
deployments=$("${KUBECTL[@]}" -n "$NAMESPACE" get deploy \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.spec.template.spec.containers[*].image}{"\n"}{end}' |
  awk '/localhost\//{print "deploy/" $1}')
echo "==> restart" $deployments
"${KUBECTL[@]}" -n "$NAMESPACE" rollout restart $deployments
for deployment in $deployments; do
  "${KUBECTL[@]}" -n "$NAMESPACE" rollout status "$deployment" --timeout=300s
done

[[ "${1:-}" == "--no-forward" ]] && exit 0

# 6. open the UI. A port-forward ends when its pod is replaced, so the loop starts it again.
if pid=$(lsof -t -iTCP:"$PORT" -sTCP:LISTEN 2>/dev/null | head -1) && [[ -n "$pid" ]]; then
  echo "port $PORT is taken by: $(ps -p "$pid" -o args=)" >&2
  echo "stop it (kill $pid) and run this again, or use --no-forward" >&2
  exit 1
fi
trap 'exit 0' INT
echo "==> http://localhost:$PORT   (Ctrl-C to stop)"
while true; do
  "${KUBECTL[@]}" -n "$NAMESPACE" port-forward svc/frontend "$PORT:80" || true
  sleep 1
done
