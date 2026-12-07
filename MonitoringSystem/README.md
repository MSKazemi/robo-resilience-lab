# Monitoring System

## Table of Contents

- [Monitoring System](#monitoring-system)
  - [Table of Contents](#table-of-contents)
  - [Overview](#overview)
  - [Key Components of the Monitoring System](#key-components-of-the-monitoring-system)
    - [Metrics Server](#metrics-server)
    - [Headlamp web UI](#headlamp-web-ui)
      - [Install Headlamp](#install-headlamp)
      - [Open Headlamp with a port-forward](#open-headlamp-with-a-port-forward)
      - [Log in with a short-lived read-only token](#log-in-with-a-short-lived-read-only-token)
      - [Revoke the old cluster-admin token](#revoke-the-old-cluster-admin-token)
      - [Smoke check after deployment](#smoke-check-after-deployment)
    - [Kubernetes Dashboard (legacy, deprecated)](#kubernetes-dashboard-legacy-deprecated)
      - [Dashboard Access and Security](#dashboard-access-and-security)
    - [Prometheus and Grafana](#prometheus-and-grafana)
      - [Helm Installation](#helm-installation)
      - [Prometheus and Grafana Setup](#prometheus-and-grafana-setup)
        - [Add the Prometheus Helm Chart Repository](#add-the-prometheus-helm-chart-repository)
        - [Install Prometheus and Grafana Helm Chart](#install-prometheus-and-grafana-helm-chart)
        - [Persistent Volume Configuration](#persistent-volume-configuration)
        - [Verifying the Installation](#verifying-the-installation)
        - [Access Prometheus](#access-prometheus)
      - [Grafana](#grafana)
  - [Verification status](#verification-status)
  - [Access URLs and Credentials](#access-urls-and-credentials)


## Overview

This project uses Vagrant alongside bash scripts to automate the creation and configuration of virtual machines (VMs) in VirtualBox. This setup includes a Kubernetes cluster with a comprehensive monitoring system. The included `Vagrantfile` and various scripts handle the entire setup process, negating the need for manual configuration commands.

## Key Components of the Monitoring System

### Metrics Server

The Metrics Server is a source of CPU and memory metrics for nodes and pods, used by `kubectl top` and by Kubernetes autoscaling. `monitoring.sh` installs release **v0.7.2** from the official GitHub repository with `kubectl apply -k`, adding one argument, `--kubelet-insecure-tls`.

v0.7.2 is deliberately not the newest release. The project's [compatibility matrix](https://github.com/kubernetes-sigs/metrics-server#compatibility-matrix) lists 0.7.x for Kubernetes 1.27 and newer, 0.8.x for 1.31 and newer and 0.9.x for 1.34 and newer (read on 2026-12-05), and this lab runs 1.29. Raise the pin together with the cluster version; `METRICS_SERVER_VERSION` overrides it.

> **Lab only: kubelet certificates are not verified.** kubeadm gives each kubelet a self-signed serving certificate by default, and without this argument Metrics Server (v0.9.1) did not become ready in the [2026-12-04 test](#verification-status). With it, traffic to the kubelet is still encrypted, but Metrics Server cannot tell whether it reached the real kubelet. Do not use this setting on a shared or production cluster; set up [signed kubelet serving certificates](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-certs/#kubelet-serving-certs) there.

To install it by hand, run the "Install Metrics Server" section of [`monitoring.sh`](./monitoring.sh) inside the `controlplane` VM.

### Headlamp web UI

[Headlamp](https://github.com/kubernetes-sigs/headlamp) (a Kubernetes SIG UI project) replaces the archived Kubernetes Dashboard as the lab's web UI ([issue #4](https://github.com/MSKazemi/robo-resilience-lab/issues/4)).

> **Tested on kind only.** On 2026-12-04 the manifests were applied to a temporary single-node kind cluster running Kubernetes 1.29.14: Headlamp started, the [smoke checks](#smoke-check-after-deployment) gave the expected answers and a read-only login worked. They have **not** been run on the Vagrant cluster, and the SSH tunnel step below has not been tried.

What is installed, from [`headlamp/headlamp.yaml`](./headlamp/headlamp.yaml) and [`headlamp/viewer-rbac.yaml`](./headlamp/viewer-rbac.yaml):

| Item | Setting | Why |
|---|---|---|
| Version | Headlamp **v0.46.0** (latest stable release on 2026-11-20; matches Helm chart `headlamp` 0.46.0) | Reproducible |
| Image | `ghcr.io/headlamp-k8s/headlamp:v0.46.0@sha256:8a0ef975…8b75` (digest of the multi-arch index) | A moved tag cannot change what runs |
| Exposure | `Service` type **ClusterIP**, port 80 → container port 4466 | Not reachable from the lab network; use `kubectl port-forward` |
| Pod identity | ServiceAccount `headlamp` with **no** RoleBinding or ClusterRoleBinding | The upstream chart binds `cluster-admin` by default; this lab does not |
| Login identity | ServiceAccount `headlamp-viewer`, bound to the built-in `view` ClusterRole plus a small read-only ClusterRole for nodes, PersistentVolumes and StorageClasses | Read-only. `view` cannot read Secrets, Roles or RoleBindings, and cannot change anything |
| Tokens | **No** token Secret. Tokens come from `kubectl create token --duration` | Short-lived, never written to disk by the lab |
| Pod hardening | Namespace enforces the `restricted` Pod Security Standard; non-root user 100:101, read-only root filesystem with small `emptyDir` volumes for `/tmp` and `/home/headlamp/.config`, all capabilities dropped, `RuntimeDefault` seccomp, CPU/memory limits | Least privilege for the pod itself |
| Session | `-session-ttl=3600` (1 hour; the chart default is 24 hours) | Matches the short token lifetime |

Headlamp runs in in-cluster mode: the UI asks each user for a token and sends the API requests with it, so the token decides what a user can see. The pod still mounts its own (unprivileged) service-account token, because in-cluster mode reads the API server address and CA bundle from that mount.

The manifests follow the upstream Helm chart template (`charts/headlamp/templates/deployment.yaml` at tag `headlamp-helm-0.46.0`) for arguments, port, probes and user ID. They are plain YAML instead of a Helm release so that the repository's static validators can check them and so that no chart default (such as the `cluster-admin` binding) is pulled in unseen.

#### Install Headlamp

`monitoring.sh` applies both files during Vagrant provisioning. To apply them by hand on the control plane:

```shell
vagrant ssh controlplane
kubectl apply -f /home/vagrant/codes/MonitoringSystem/headlamp/headlamp.yaml
kubectl apply -f /home/vagrant/codes/MonitoringSystem/headlamp/viewer-rbac.yaml
kubectl -n headlamp rollout status deployment/headlamp --timeout=5m
```

To remove it, run `kubectl delete -f` on the same two files.

#### Open Headlamp with a port-forward

`kubectl port-forward` listens on `127.0.0.1` by default. Keep it that way: do **not** add `--address 0.0.0.0`, and do not change the Service to `NodePort` or `LoadBalancer`.

On the Vagrant lab, `kubectl` runs inside the `controlplane` VM, so carry the port to the host with an SSH tunnel:

```shell
# On the host: open a shell on the control plane and forward host port 8080 to it
vagrant ssh controlplane -- -L 8080:127.0.0.1:8080

# Inside that VM shell
kubectl -n headlamp port-forward svc/headlamp 8080:80
```

Then browse to <http://127.0.0.1:8080> on the host. If `kubectl` runs on your own machine (for example against a kind cluster), only the `port-forward` line is needed.

#### Log in with a short-lived read-only token

Create a token when you need it and paste it into the Headlamp login prompt. Run this in a second shell on the control plane:

```shell
kubectl -n headlamp create token headlamp-viewer --duration=30m
```

- The token is printed to your terminal only. **Do not** redirect it to a file, commit it, or paste it into an issue or chat.
- It is a bound token (TokenRequest API) and expires after the requested duration. The API server may cap the duration (`--service-account-max-token-expiration`). Create a new one when it expires.
- Deleting the `headlamp-viewer` ServiceAccount (`kubectl delete -f .../viewer-rbac.yaml`) invalidates every token issued for it.
- Pages for objects the `view` role does not cover (for example Secrets) show a "forbidden" message. That is expected.

There is no admin login for the UI. Do administrative work with `kubectl` on the control plane. If you really need a write-capable UI identity for a short experiment, create a separate ServiceAccount bound to the built-in `edit` ClusterRole through a `RoleBinding` in one namespace, use a short `--duration`, and delete it afterwards. Do not bind `cluster-admin`.

#### Revoke the old cluster-admin token

Clusters provisioned by earlier versions of `monitoring.sh` have an `admin-user` ServiceAccount bound to `cluster-admin`, a long-lived token Secret, and a copy of that token in `/home/vagrant/dashboard-token`. `monitoring.sh` now prints a notice if that file still exists. To revoke it:

```shell
vagrant ssh controlplane
kubectl delete -f /home/vagrant/codes/MonitoringSystem/admin-user.yaml
rm /home/vagrant/dashboard-token
```

#### Smoke check after deployment

Run these after deploying. They were run on kind with Kubernetes 1.29.14 on 2026-12-04 (results under [Verification status](#verification-status)), not on the Vagrant cluster.

```shell
kubectl -n headlamp get deployment,pods,service
kubectl -n headlamp get service headlamp -o jsonpath='{.spec.type}{"\n"}'   # expect ClusterIP
# With the port-forward from above running:
curl -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/        # expect 200
# Least privilege of the login identity (expect yes, then no, no, no):
kubectl auth can-i list pods -A --as=system:serviceaccount:headlamp:headlamp-viewer
kubectl auth can-i get secrets -A --as=system:serviceaccount:headlamp:headlamp-viewer
kubectl auth can-i delete pods -A --as=system:serviceaccount:headlamp:headlamp-viewer
kubectl auth can-i '*' '*' --as=system:serviceaccount:headlamp:headlamp-viewer
# The pod's own identity should have no rights (expect no):
kubectl auth can-i list pods -A --as=system:serviceaccount:headlamp:headlamp
```

Then log in with a token from the previous step and confirm that the workloads page lists the lab pods.

### Kubernetes Dashboard (legacy, deprecated)

> **Deprecated.** The upstream [Kubernetes Dashboard](https://github.com/kubernetes/dashboard) repository is archived, and the `v2.7.0` manifest used here is old. Use [Headlamp](#headlamp-web-ui) instead. This section is kept as a record of the original lab setup.

`monitoring.sh` no longer installs the Dashboard by default, no longer applies `admin-user.yaml` and no longer writes a token file. It installs the `v2.7.0` manifest only when you opt in:

```shell
vagrant ssh controlplane
sudo INSTALL_LEGACY_DASHBOARD=1 bash /home/vagrant/codes/MonitoringSystem/monitoring.sh
# or apply only the Dashboard manifest:
kubectl apply -f https://raw.githubusercontent.com/kubernetes/dashboard/v2.7.0/aio/deploy/recommended.yaml
```

Upstream documentation: https://kubernetes.io/docs/tasks/access-application-cluster/web-ui-dashboard/

#### Dashboard Access and Security

Originally an `admin-user` ServiceAccount bound to `cluster-admin` (`admin-user.yaml`) was created and its long-lived token was saved to `/home/vagrant/dashboard-token`. Both are now legacy: the files are kept for reference and so that old installs can be [revoked](#revoke-the-old-cluster-admin-token). If you use the legacy Dashboard, log in with the same short-lived read-only token as Headlamp and reach it through a port-forward (the v2.7.0 manifest creates a `ClusterIP` Service; the old NodePort `30664` URL was never set by the repository's scripts):

```shell
kubectl -n kubernetes-dashboard port-forward svc/kubernetes-dashboard 8443:443
kubectl -n headlamp create token headlamp-viewer --duration=30m
```

> **Security warning:** do not apply `admin-user.yaml`; its token gives full control of the cluster. `admin-user-readonly.yaml` (built-in `view` role) is superseded by `headlamp/viewer-rbac.yaml`, which grants the same `view` role (plus read access to nodes, PersistentVolumes and StorageClasses) without a long-lived token Secret.

### Prometheus and Grafana

#### Helm Installation

Helm, the package manager for Kubernetes, is needed to install Prometheus and Grafana. `monitoring.sh` installs it from the apt repository listed in the [Helm install guide](https://helm.sh/docs/intro/install/), after checking the fingerprint of the repository's signing key. The older `baltocdn.com` repository could no longer be fetched on 2026-12-04.

To install it by hand, follow the apt instructions in that guide inside the `controlplane` VM, or run the "Install Helm" section of [`monitoring.sh`](./monitoring.sh).

#### Prometheus and Grafana Setup

Prometheus, a powerful monitoring and alerting toolkit, is integrated into the system using Helm. The script includes commands to add the Prometheus Helm chart repository, update it, and install Prometheus with custom configurations (`--values /home/vagrant/codes/MonitoringSystem/kube-prometheus-stack-values.yaml`) to adjust its default settings, like changing the service type to `NodePort` to allow external access.

Configuration changes:

- Grafana:
  - service type: from `ClusterIP` to `NodePort`
  - `PersistentVolumeClaim`

- Prometheus:
  - service type: from `ClusterIP` to `NodePort` (`nodePort: 30090`)
  - `PersistentVolumeClaim`: `storageSpec.volumeClaimTemplate` (10Gi, `local-storage`). The chart silently ignores a `volumeClaimTemplate` placed as a sibling of `storageSpec`; this was broken before and is fixed in the values file (checked with `helm template`, see Verification status below).
  - Retention: how long to retain metrics, `retention: 1y`, capped by `retentionSize: "8GB"` so the 10Gi volume cannot fill up.

- Alertmanager: the same `storage.volumeClaimTemplate` nesting is fixed (`retention: 1200h`).


##### Add the Prometheus Helm Chart Repository

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
```

##### Install Prometheus and Grafana Helm Chart


```bash
# Creating Persistent Volume for Prometheus and Grafana
kubectl apply -f /home/vagrant/codes/MonitoringSystem/pv.yaml

# Creating namespace for Prometheus
kubectl create namespace prometheus

# Installing Prometheus and Grafana using Helm
helm install prometheus prometheus-community/kube-prometheus-stack -n prometheus --values /home/vagrant/codes/MonitoringSystem/kube-prometheus-stack-values.yaml
``` 
##### Persistent Volume Configuration

The script also sets up necessary persistent volumes for Prometheus and Grafana, ensuring data persistence across pod restarts and deletions. This is crucial for maintaining historical data for analysis.

##### Verifying the Installation
```bash
kubectl get all -n prometheus
```


##### Access Prometheus

Prometheus is exposed as a NodePort on port `30090` (from the values file: `prometheus.service.nodePort`), i.e. `http://<node-ip>:30090`. **Prometheus has no login.** Anyone who can reach that port can query metrics and the API. Prefer a port-forward on untrusted networks:

```bash
kubectl -n prometheus port-forward svc/prometheus-kube-prometheus-prometheus 9090:9090
curl -s http://127.0.0.1:9090/-/ready
```

Below are screenshots of the Prometheus graph and rules pages from the original lab run.

![Prometheus graph of the node:node_cpu_utilization:ratio_rate5m query over 15 minutes, with node CPU utilization rising to about 0.02](../images/p1.png)
![Prometheus Rules page listing the Alertmanager alerting rules, each in the OK state](../images/p2.png)

#### Grafana

Grafana is used for visualization and analytics of metrics gathered from Prometheus. It is installed and configured similarly to Prometheus, using Helm. The script sets up persistent volumes required for storing data and ensures that Grafana is accessible via a NodePort.

Grafana is exposed as a NodePort on port `30000` (from the values file: `grafana.service.nodePort`), i.e. `http://<node-ip>:30000`. Login is `admin` / `prom-operator` **unless you override it**. That password is a well-known default published in this README and in the values file, and the NodePort reaches every node IP. Before exposing the lab, set your own password at install time (`--set grafana.adminPassword='<strong-password>'`) or use a port-forward:

```bash
kubectl -n prometheus port-forward svc/prometheus-grafana 3000:80
curl -s http://127.0.0.1:3000/api/health
```

The Grafana screenshots below show node metrics, per-pod network traffic, and Kubernetes API server health from the original lab run.

![Grafana Node Exporter / Nodes dashboard for instance 192.168.56.10:9100 with CPU, load average, memory, disk and network panels](../images/g1.png)
![Grafana Kubernetes / Networking / Pod dashboard for the ros pod ending 9wdkl, showing receive and transmit bandwidth](../images/g2.png)
![Grafana Kubernetes / Networking / Pod dashboard for the ros pod ending vd8rs, showing receive and transmit bandwidth](../images/g3.png)
![Grafana Kubernetes / Networking / Pod dashboard for the ros pod ending x4hcb, showing receive and transmit bandwidth](../images/g4.png)
![Grafana Kubernetes / Networking / Pod dashboard for the weave-net pod, showing receive and transmit bandwidth](../images/g5.png)
![Grafana Kubernetes / Networking / Pod dashboard for the etcd-controlplane pod, showing receive and transmit bandwidth](../images/g6.png)
![Grafana Kubernetes / Networking / Pod dashboard for the ros pod ending vd8rs with the Bandwidth, Packets and Errors sections expanded](../images/g7.png)
![Grafana Kubernetes / API server dashboard with availability, request, work queue, memory, CPU and goroutine panels](../images/g8.png)

## Verification status

**Headlamp manifests (issue #4), run on 2026-12-04** with kind v0.33.0 and the `kindest/node:v1.29.14` image, one node:

- Both files applied and the Deployment became ready with no restarts. The running image matched the pinned digest. The Service is `ClusterIP`; through a port-forward, `GET /` returned 200.
- 22 `kubectl auth can-i` checks gave the expected answer: the viewer can list pods, deployments, nodes, PersistentVolumes and StorageClasses, and cannot read Secrets or Roles, change or delete anything checked, exec, port-forward, create tokens or impersonate. The pod's own ServiceAccount has no rights. The namespace holds no Secrets, and the `restricted` policy rejected a plain pod.
- Through Headlamp's API proxy: without a token, 403. With a 30-minute viewer token, pods and nodes 200, Secrets and a dry-run delete 403. After deleting the viewer ServiceAccount, the same token got 401.
- Browser login with a viewer token worked: pods were listed and the Secrets page showed "No permissions". The login cookie was `HttpOnly`, `SameSite=Strict`, with a one-hour lifetime.
- The first run logged two errors because Headlamp could not create its plugin directories on the read-only filesystem. The `/home/headlamp/.config` volume was added and the errors did not recur. On a fresh cluster with the final files, startup (no error or warning lines), the proxy requests, browser login and token revocation gave the same results; the full set of 22 permission checks was not repeated (the RBAC rules did not change).

Not run in that test: the Vagrant cluster, the SSH tunnel, `monitoring.sh` as a whole (see the next entry), and Kubernetes versions other than 1.29.14. The Headlamp version and image digest were read from the GitHub releases of `kubernetes-sigs/headlamp` and the `ghcr.io` registry on 2026-11-20.

**`monitoring.sh` from start to finish, run on 2026-12-04** with kind v0.33.0 and one `kindest/node:v1.29.14` node labelled `kubernetes.io/hostname=controlplane` (as `pv.yaml` requires), the files copied to `/home/vagrant/codes`, and a stand-in for `sudo`, which the node image lacks:

- The script on `main` at `b9b8e82` exited 1 at the chart install: Helm 4.3.0 rejected `.spec.storage.volumeClaimTemplate.selector` ("field not declared in schema"). Two misplaced `selector: {}` lines were removed from the values file; `tests/test_monitoring_values.py` now checks for this.
- With only that fix, the script exited 0, but Metrics Server (v0.9.1) never became ready: the kubelet certificate has no IP subject alternative name. In that run Grafana could query Prometheus.
- With the fix and `--kubelet-insecure-tls`, on a fresh cluster the script exited 0 (425 s, images downloaded during the run), and a second run exited 0 (27 s) without replacing the Metrics Server pod.
- Metrics Server became ready, `kubectl top nodes` returned values, and a temporary HorizontalPodAutoscaler read CPU use.
- Prometheus `/-/ready` and Grafana `/api/health` returned 200 on NodePorts 30090 and 30000, three PersistentVolumeClaims were `Bound`, and no pod restarted.
- 14 of 19 Prometheus targets were up. Down: kube-controller-manager, kube-etcd, kube-proxy, kube-scheduler, and the custom job `mohsen-app` (`192.168.56.10:8744`), which this script does not deploy.

Not run: the Vagrant cluster, Weave Net, worker nodes, and the SSH tunnel.

**Metrics Server pinned to v0.7.2, whole script run on 2026-12-05**, same one-node kind 1.29.14 method as the entry above, on a fresh cluster:

- `monitoring.sh` exited 0 (384 s, images downloaded during the run) and a second run exited 0 (29 s) without replacing the Metrics Server pod.
- Metrics Server v0.7.2 became ready, `kubectl top` returned node and pod values, and a temporary HorizontalPodAutoscaler read CPU use.
- Prometheus and Grafana health checks returned 200, three PersistentVolumeClaims were `Bound`, no pod restarted, and the same 14 of 19 Prometheus targets were up.

Not run in that test: the Vagrant cluster, Weave Net, worker nodes (see the next entry), the SSH tunnel, and replacing an installed v0.9.1 with v0.7.2.

**Three-node cluster, whole script run on 2026-12-06 (UTC)** on `main` at `1dc24a0`, with kind v0.33.0 and `kindest/node:v1.29.14`: one control-plane node (labelled `kubernetes.io/hostname=controlplane`, taint removed, as in the lab) and two worker nodes, all running before the script started:

- `monitoring.sh` exited 0 (378 s, images downloaded during the run) and a second run exited 0 (43 s) without replacing the Metrics Server pod.
- `kubectl top nodes` listed all three nodes, `kubectl top pods -A` returned 23 rows, and a temporary HorizontalPodAutoscaler read CPU use. Metrics Server logged no errors.
- The Prometheus operator, kube-state-metrics and node exporters ran on the worker nodes; Prometheus, Grafana and Alertmanager ran on the control-plane node, where the volumes live. No pod restarted and all three PersistentVolumeClaims were `Bound`.
- Prometheus `/-/ready` and Grafana `/api/health` returned 200 through the NodePorts of both the control-plane node and a worker.
- 22 of 29 Prometheus targets were up (all three node exporters and all nine kubelet endpoints). Down: kube-controller-manager, kube-etcd, kube-scheduler, kube-proxy on each of the three nodes, and the custom job `mohsen-app`.

Not run: the Vagrant cluster, Weave Net, the SSH tunnel, and the lab's real order, in which `monitoring.sh` runs before the worker nodes join. Nodes here were created by kind, not joined with kubeadm.

**kube-prometheus-stack chart (earlier run).** What was actually run (Helm v4.3.1, kubeconform v0.8.0, kind v0.33.0 with Kubernetes 1.37 node image, chart `prometheus-community/kube-prometheus-stack` **92.16.1**, app v0.94.2):

- `helm template` of the chart with `kube-prometheus-stack-values.yaml` succeeds. The rendered Prometheus and Alertmanager objects now carry the 10Gi `local-storage` claim template (before the fix they had no storage at all).
- `kubeconform -strict` on the rendered output: 78 valid, 0 invalid; 50 CRD-kinds skipped (no schema) with `-ignore-missing-schemas`.
- `pv.yaml`, `pvc.yaml`, `admin-user.yaml` and `admin-user-readonly.yaml` pass `kubeconform -strict` and a server-side `kubectl apply --dry-run=server` on kind. `pv.yaml`, `admin-user.yaml` and `admin-user-readonly.yaml` were also applied to a throwaway kind cluster. RBAC was checked with `kubectl auth can-i`: `admin-user` can read Secrets and delete pods in `kube-system`; `dashboard-viewer` can list pods but cannot read Secrets or delete pods.
- The chart install into kind was **not** completed. The Prometheus/Grafana pods never started, because `kube-proxy` on the test node could not start (`fsnotify watcher init: too many open files`: the host's per-user inotify instance limit was exhausted by other clusters). Live Prometheus/Grafana health checks (`/-/ready`, `/api/health`) therefore have **not** been run.
- Fixed during testing: the pinned admission certgen image (an ingress-nginx image from 2022) rejects the `--secret-type` flag that chart 92.x passes, so the install hung at the admission hook. The chart's own image (`jkroepke/kube-webhook-certgen:1.11.0`) is now pinned in the values file.
- Not verified on the lab's Kubernetes 1.29 cluster. The chart declares `kubeVersion >=1.25.0-0`.

`monitoring.sh` now pins the chart to `--version 92.16.1`, the version checked above (override with `KPS_CHART_VERSION=<version>`). The newest release on 2026-11-20 is 93.4.1, a new major version; it is not pinned because the values file has not been re-checked against it. For the later run of the whole script, see the entry above.

## Access URLs and Credentials

- **Headlamp**: <http://127.0.0.1:8080> on the host, through `kubectl port-forward` and an SSH tunnel (ClusterIP only, see [Open Headlamp](#open-headlamp-with-a-port-forward)). Login: a short-lived token from `kubectl -n headlamp create token headlamp-viewer --duration=30m`; no token is stored.
- **Kubernetes Dashboard (legacy, deprecated)**: not installed by default; see the [legacy section](#kubernetes-dashboard-legacy-deprecated).
- **Prometheus**: `http://<node-ip>:30090` (NodePort from the values file; no login, use port-forward on untrusted networks)
- **Grafana**: `http://<node-ip>:30000` (default login `admin` / `prom-operator` unless overridden; change it)

Using the values in `kube-prometheus-stack-values.yaml` the lab's node IP is `192.168.56.10` (the controlplane VM), so the lab URLs are `http://192.168.56.10:30090` and `http://192.168.56.10:30000`.

For more detailed information on the monitoring setup and modifications, refer to the `./MonitoringSystem/monitoring.sh` in the repository.