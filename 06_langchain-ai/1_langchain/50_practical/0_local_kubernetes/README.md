# 0 · Your own Kubernetes on the laptop

Every example in this lesson, and in `../../2_langgraph/50_practical`, ends in
Kubernetes. This folder gives you the cluster for all of them, end to end:
create it, check it, put your images in, watch it, stop it. One cluster serves
every example, each in its own namespace.

| File | What |
|---|---|
| `cluster.yaml` | the cluster as code: name, a fixed subnet, 3 nodes, the Ingress on port 8088 |
| `hello/whoami.yaml` | a first app to check the cluster: 3 pods, a Service, an Ingress |
| `traefik-dashboard.yaml` | publishes the Traefik dashboard on port 8080 of the Traefik pod |

## Why k3d

[K3s](https://docs.k3s.io/) is a small Kubernetes distribution. It runs only
on Linux ([requirements](https://docs.k3s.io/installation/requirements)).
[k3d](https://k3d.io/) runs K3s nodes as **containers** on Docker or Podman, so
the same cluster runs on macOS, Windows and Linux. A node is a container, so
a cluster with 3 nodes starts in seconds and is gone in seconds.

K3s comes with the parts a cluster on a laptop is missing
([packaged components](https://docs.k3s.io/installation/packaged-components)):

| Part | What it gives you here |
|---|---|
| Traefik | an Ingress: `http://hello.localhost:8088` reaches your app, no `port-forward` |
| ServiceLB | `type: LoadBalancer` Services work |
| local-path storage | a `PersistentVolumeClaim` gets a disk (Postgres, Redis) |
| metrics-server | `kubectl top`, and CPU and memory in Headlamp |

The other ways, and why not here:

| Tool | What it is | Why not here |
|---|---|---|
| [kind](https://kind.sigs.k8s.io/) | Kubernetes nodes as containers | no Ingress, no LoadBalancer, no metrics out of the box |
| [minikube](https://minikube.sigs.k8s.io/) | a cluster in a VM or a container | heavier; the Podman driver is "experimental" ([docs](https://minikube.sigs.k8s.io/docs/drivers/podman/)) |
| [Rancher Desktop](https://rancherdesktop.io/) | K3s in its own VM, with its own container engine | a second engine; it "cannot be run at the same time" as Docker Desktop ([FAQ](https://docs.rancherdesktop.io/faq/)) |
| K3s itself | the real thing | Linux only; on a Mac it needs a Linux VM |

## What you need

| Tool | Why | macOS | Other systems |
|---|---|---|---|
| Docker or Podman | runs the nodes, builds the images | Docker Desktop or Podman Desktop | [Docker](https://docs.docker.com/get-started/get-docker/) · [Podman](https://podman.io/docs/installation) |
| kubectl | talks to the cluster | `brew install kubectl` | [install](https://kubernetes.io/docs/tasks/tools/) |
| k3d | creates the cluster | `brew install k3d` | [install](https://k3d.io/stable/#installation) |
| Headlamp | watches the cluster in a window | `brew install --cask headlamp` | [install](https://headlamp.dev/docs/latest/installation/) |

**On Podman (macOS)**, k3d talks to Podman as if it were Docker. k3d calls its
Podman support "experimental" ([k3d docs](https://k3d.io/stable/usage/advanced/podman/)).
It works with no extra setup when two things are true:

```bash
podman machine inspect --format '{{.Rootful}}'    # true
ls -l /var/run/docker.sock                        # → …/podman/machine/podman.sock
```

If the first is `false`: `podman machine stop`, `podman machine set --rootful`,
`podman machine start`. If the second is missing:
`sudo /opt/podman/bin/podman-mac-helper install` (the helper ships with
Podman Desktop), then stop and start the machine.
A rootless machine needs more steps — see the k3d docs.

## 1 · Create the cluster, or start it

You create the cluster once. After that it is already there. First look:

```bash
k3d cluster list
```

| `k3d cluster list` shows | It is | Do |
|---|---|---|
| no `langchain-agents` | not there | `k3d cluster create --config cluster.yaml` |
| `langchain-agents   0/1   0/2   true` | there, stopped | `k3d cluster start langchain-agents` |
| `langchain-agents   1/1   2/2   true` | there, running | nothing — go to the checks below |

A create on a cluster that is already there stops at once, and changes
nothing:

```text
FATA[0000] Failed to create cluster 'langchain-agents' because a cluster with that name already exists
```

Do not delete the cluster to get past this error. A start brings back every
namespace, image and database in it. A delete and a new create lose them all,
and you import the images and apply each `k8s/` folder again. The cluster is
stopped after a restart of the Podman machine or of the Mac, also when you did
not stop it: Podman does not start the nodes again by itself.

A create starts 4 containers: `k3d-langchain-agents-server-0` (the control
plane), `-agent-0` and `-agent-1` (the workers) and `-serverlb` (the load
balancer in front, which owns `localhost:8088`). It also adds the context
`k3d-langchain-agents` to `~/.kube/config` and makes it the current one. A
start runs the same 4 containers again, on the same ports.

`cluster.yaml` sets `subnet: "10.89.100.0/24"`. With a subnet, k3d gives the
server node a fixed IP. Without one, Podman can give the server a new IP at a
start, and K3s then stops with
`failed to find interface with specified node ip` — the start hangs. If
`10.89.100.0/24` is already used on your machine, pick another free subnet.
A cluster created before this line was in `cluster.yaml` has no fixed IP.
Check it:

```bash
podman network inspect k3d-langchain-agents --format '{{range .Subnets}}{{.Subnet}}{{end}}'
# 10.89.100.0/24 → fixed IP · anything else → create the cluster once again (see 6)
```

On Docker: `docker network inspect k3d-langchain-agents --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}'`.

`cluster.yaml` also puts the label
`com.docker.compose.project=langchain-agents` on all 4 containers. Podman
Desktop then lists them as one group, not as 4 loose containers. Stop and
start the cluster with `k3d`, not with the buttons of that group: k3d keeps
its own record of the cluster.

After a create or a start:

```bash
kubectl config current-context        # k3d-langchain-agents
kubectl get nodes                     # 3 nodes, Ready
kubectl get pods -A                   # CoreDNS, Traefik, local-path, metrics-server
kubectl top nodes                     # CPU and memory per node
```

If `current-context` names another cluster, run
`kubectl config use-context k3d-langchain-agents`. If
`kubectl config get-contexts` does not list `k3d-langchain-agents` at all (the
cluster was created with another kubeconfig), add it:
`k3d kubeconfig merge langchain-agents --kubeconfig-merge-default`.

Traefik is ready about a minute after a create. After a start with all 8
examples in the cluster, the Ingress answered after about 2 minutes.

## 2 · A first app

```bash
kubectl apply -f hello/
kubectl -n hello get pods -o wide     # 3 pods, one on each node
curl hello.localhost:8088             # "Hostname: whoami-…" — the pod that answered
for i in $(seq 1 30); do curl -s hello.localhost:8088 | grep Hostname; done | sort | uniq -c
curl -i localhost:8088                # 404: no app owns the bare name
```

The 30 calls spread over the 3 pods. The path of one call:

```text
curl ──► hello.localhost:8088 ──► serverlb ──► Traefik ──► Service whoami ──► one of 3 pods
         (your laptop)            (container)  (Ingress: host hello.localhost)
```

**One host name per app.** `localhost:8088` is the door into the whole
cluster. Traefik reads the host name of each request and picks the app:
`hello.localhost` goes to `whoami`, and a name that no Ingress claims gets a
404. Every `*.localhost` name points to your own machine
([RFC 6761](https://www.rfc-editor.org/rfc/rfc6761#section-6.3)), so a new
app needs no `/etc/hosts` line, only a `host:` in its Ingress.

**Where `hello.localhost:8088` comes from.** Two parts, and you can see both:

| Part | Set in | See it with |
|---|---|---|
| port 8088 on the laptop → port 80 of the load balancer | `cluster.yaml`, `ports: 8088:80` | `podman port k3d-langchain-agents-serverlb` → `80/tcp -> 0.0.0.0:8088` · Podman Desktop: `PORTS` of `-serverlb` |
| host `hello.localhost` on port 80 → the `whoami` Service | `hello/whoami.yaml`, the `Ingress`: `host: hello.localhost`, path `/` | `kubectl get ingress -A` → `HOSTS hello.localhost`, `PORTS 80` · Headlamp: Network → Ingresses · the Traefik dashboard: HTTP routers |

`kubectl get ingress` shows port 80, not 8088: the Ingress lives inside the
cluster and does not know the laptop port. The laptop port is in `cluster.yaml`
only. So the full URL is the `HOSTS` column plus the laptop port:
`http://hello.localhost:8088`.

## 3 · Your images in the cluster

There is no registry. You build the image, then copy it into every node:

```bash
docker build -t localhost/claims-backend:1.0 backend      # Podman: podman build …
k3d image import localhost/claims-backend:1.0 -c langchain-agents
```

The manifests say `imagePullPolicy: IfNotPresent`, so a node uses its copy
and never asks a registry. A new build with the same tag needs a new
`k3d image import` and `kubectl rollout restart`. Public images (Postgres,
Redis) need no import: the nodes pull them from Docker Hub on first use. So
on the first `kubectl apply -k` a backend restarts a few times until Postgres
is pulled and ready — that is normal.

**The model runs on the laptop, not in the cluster.** From a pod, the laptop
is `host.containers.internal` (k3d on Podman). Every `k8s/` folder in the
examples calls the AI gateway at `http://host.containers.internal:24000/v1`,
and the gateway calls the model. On Docker Desktop
write `host.docker.internal`. The name `host.k3d.internal` that k3d adds
points to the Podman VM, not to the Mac — on Podman it does not reach the
model.

## 4 · Watch it: Headlamp

[Headlamp](https://headlamp.dev/) is the desktop UI of Kubernetes SIG UI. It
replaces the Kubernetes Dashboard, which is archived
([Kubernetes blog, 2026-06-01](https://kubernetes.io/blog/2026/06/01/dashboard-to-headlamp/)).
It runs on your laptop and installs nothing into the cluster.

1. Open Headlamp. It reads `~/.kube/config` and lists every context in it.
2. Click `k3d-langchain-agents`.
3. Open the namespace `hello`, then a pod: logs, the YAML, CPU and memory.

A shell in a pod needs a shell in its image. The `whoami` image has none, so
there the shell fails with `"sh": executable file not found in $PATH`. The
backend pods of the examples have one.

Try it: delete one `whoami` pod with `kubectl -n hello delete pod <name>`,
and watch Headlamp show the new pod that the Deployment starts, about a
second later.

**The Traefik dashboard** shows every route that Traefik serves: which rule,
which Service, and errors. K3s turns the dashboard on but does not publish it.
`traefik-dashboard.yaml` publishes it on Traefik's own port 8080, not on
`localhost:8088`:

```bash
kubectl apply -f traefik-dashboard.yaml
kubectl -n kube-system port-forward deploy/traefik 9000:8080
open http://localhost:9000/dashboard/          # HTTP → Routers: hello-whoami, PathPrefix("/")
```

A kubeconfig in another file: start Headlamp with
`KUBECONFIG=~/.kube/config:/path/to/other` — the files are joined with `:`
([Headlamp docs](https://headlamp.dev/docs/latest/installation/desktop/)).

## 5 · More than one cluster

Each k3d cluster is its own set of containers, so several run at the same
time. Give each one its own Ingress port:

```bash
k3d cluster create sandbox -p "8188:80@loadbalancer"
k3d cluster list
kubectl config get-contexts                     # k3d-langchain-agents, k3d-sandbox, …
kubectl config use-context k3d-langchain-agents
```

Headlamp lists both clusters on its home page.

> **Check the context before you apply or delete.** `k3d cluster create`
> makes the new cluster the current context, so every `kubectl` after it goes
> there. `kubectl config current-context` shows which one it is.

## 6 · Stop, start, delete

```bash
k3d cluster stop langchain-agents      # frees the memory, keeps everything
k3d cluster start langchain-agents     # back, with all namespaces and data
k3d cluster delete langchain-agents    # gone, and its context too
```

Stop the cluster when you are done for the day. Next time, start it — do not
create it again (see [1](#1--create-the-cluster-or-start-it)).

A stop and a start are safe only with a fixed server IP: the `subnet` line in
`cluster.yaml`. If a start hangs and `podman logs k3d-langchain-agents-server-0`
shows `failed to find interface with specified node ip`, the server got a new
IP. Then stop the hung start with `Ctrl-C`, delete the cluster, and create it
again with this `cluster.yaml`. After that, import the images and apply each
`k8s/` folder again, as in the README of each example.

A CronJob catches up after a start. If its time came while the cluster was
stopped, it runs right after the start
([Kubernetes docs](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/#job-creation)).
So a start can start the `fraud` night run at once, and that run calls the
model on the laptop.

## What we saw

Measured on 2026-10-24, and the start rows on 2026-10-25, on this Mac (Podman
6.0.2, rootful machine, k3d v5.9.0, K3s v1.36.4, kubectl v1.36.1, Headlamp
0.46.0):

| Test | Result |
|---|---|
| `k3d cluster create --config cluster.yaml` (images already pulled) | 22 s; the first time ever, with the pulls: 40 s for 2 nodes |
| Traefik ready | 59 s after the create |
| `kubectl apply -f hello/` | 3 pods on 3 nodes, ready after 6 s |
| 30 calls to `localhost:8088` (before `host:`) | 10 · 10 · 10 per pod |
| `host: hello.localhost` in the Ingress (2026-10-25) | `hello.localhost:8088` → 200, 30 calls 10 · 11 · 9 · `localhost:8088` and `shop.localhost:8088` → 404 |
| the first 6 calls, right after the rollout | only 2 pods answered: the third joined Traefik a few seconds later |
| delete one `whoami` pod | a new pod ready after 0.8 s, on the same node |
| a shell in a pod | `whoami`: fails, the image has no `sh` · a backend pod (`claims`): works |
| a second cluster next to the first | ready after 13 s, both ran at the same time |
| memory, idle | server 627 MB · agents 120 and 160 MB · load balancer 13 MB |
| `k3d image import` of all 19 images of both practical lessons (5.5 GB) | 59 s |
| all 8 examples applied at once | all Deployments ready after 121 s; each backend restarted 4 times, while the nodes pulled Postgres from Docker Hub |
| one test per example (the READMEs' **k3d** rows) | 8 of 8 passed |
| all 8 examples running | 46 pods · server 2.0 GB · agents 1.6 and 1.7 GB |
| a pod calls the model on the Mac | `host.containers.internal:8888` → 401 without the key, so it reaches it · `host.k3d.internal:8888` → connection refused |
| a restart of the Podman machine | the cluster stayed stopped: `0/1` servers, `0/2` agents |
| `k3d cluster create --config cluster.yaml` on that stopped cluster | `FATA[0000] … already exists`; the cluster stayed as it was |
| `k3d cluster start langchain-agents`, all 8 examples in it | 18 s; 3 nodes Ready, every namespace and pod back, the same API port in `~/.kube/config` |
| `localhost:8088` after that start | no answer at about 70 s, an answer at about 2 min; 30 calls: 9 · 11 · 10 per pod |
| the `fraud` CronJob at that start | it started one night run that it counted as missed |
| stop → start of a test cluster **without** `subnet` | the server got a new IP (`.3` → `.6`), K3s stopped with `failed to find interface with specified node ip`, the start hung for more than 4 min |
| stop → start of a test cluster **with** `subnet`, 3 times | stop 13–21 s · start 20–22 s · the server kept its IP · the agent got a new IP and was `Ready` again |

## Clean up

```bash
kubectl delete namespace hello
k3d cluster delete langchain-agents    # only when you are done with all examples
```
