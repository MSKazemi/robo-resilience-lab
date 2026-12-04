# kind cross-worker run: `main` at `9802366`, 2026-12-04

**Measured, one run, one host.** This folder records `make demo`, `make verify`, `make verify-negative` and `make clean` of the kind talker/listener demo ([`docs/KIND-DEMO.md`](../../../docs/KIND-DEMO.md)) on the `main` commit `9802366`. Issue [#138](https://github.com/MSKazemi/robo-resilience-lab/issues/138). The [2026-11-20 record](../2026-11-20-main-e45de7a/README.md) could not use `make demo`; this run used it unchanged, with no build arguments. It does **not** cover other CNIs, other hosts, the Vagrant/kubeadm profile, a multi-machine cluster, latency or throughput.

## Result

| Command | Exit code | Wall time | Decisive line |
|---|---|---|---|
| `docker build --no-cache --file ROS2/Dockerfile --tag ros2k8s-demo-ros:local .` | **0** | 109 s | The pinned apt versions in `ROS2/Dockerfile` resolved on this date |
| `make demo` | **0** | 138 s | `demo ready in 137 s. Next: make verify` |
| `make verify` | **0** | 8 s | `PASS: ROS 2 messages crossed from ros2k8s-demo-worker to ros2k8s-demo-worker2` |
| `make verify-negative` | **0** | 72 s | `PASS: negative test (broken delivery was detected with exit status 1, then recovered)` |
| `make clean` | 0 | 9 s | `kind get clusters` afterwards printed `No kind clusters found.` |

`make verify`: the listener heard `Hello World: 6` .. `Hello World: 10` (counter advanced by 4) and the script confirmed that the talker pod logged publishing the newest one. In the negative test, pointing the listener at a dead discovery server (`127.0.0.1:11811`) made verification fail at the delivery check with exit 1. After the restore it passed again (`Hello World: 87` .. `91`). Full output: [`demo.txt`](demo.txt), [`verify.txt`](verify.txt), [`verify-negative.txt`](verify-negative.txt).

## Caching

The image was first built with `--no-cache`, so its package layers were installed on this date. The build step of `make demo` then reused those layers. The `ros:jazzy-ros-base-noble` base image and the `kindest/node` image were already on the host, so the times above are **not** cold-start times.

## Environment

| Item | Value |
|---|---|
| Commit | `9802366bec708a37bbb7bfd3191dc89796dcb137` (`origin/main`), clean tree during the run |
| Date (UTC) | no-cache build started 2026-12-04T01:21:49Z; `make demo` started 2026-12-04T01:23:43Z; `make clean` ended 2026-12-04T01:27:42Z |
| Host | AMD Ryzen 5 PRO 4650U, 12 logical CPUs, 30.6 GiB RAM, Ubuntu 24.04.5 LTS, kernel 7.0.0-44-generic, amd64 |
| Tools | Docker 29.10.1 (client and server), kind v0.33.0 (go1.26.7), kubectl client v1.37.1 |
| Cluster | Kubernetes server v1.37.0, containerd 2.3.4, node image `kindest/node:v1.37.0@sha256:a1ed56cf...` (pinned in `kind/ros2k8s-demo.yaml`), CNI kindnetd (`docker.io/kindest/kindnetd:v20260820-69b56db7`) |
| Demo image | `ros2k8s-demo-ros:local`, local image ID `sha256:ce5702764d8a...` (never pushed). Installed: `ros-jazzy-demo-nodes-cpp 0.33.11-1noble.20261105.092654`, `ros-jazzy-rmw-fastrtps-cpp 8.4.4-1noble.20260911.100940`, `ros-jazzy-fastrtps 2.14.7-1noble.20260911.035053`, `ros-jazzy-ros2-pulse 0.7.0-1noble.20261105.090619`, `stress-ng 0.17.06-1build1` |
| DDS setup | As in `ROS2/jazzy/talker-listener.yaml`: Fast DDS (`rmw_fastrtps_cpp`), `ROS_DOMAIN_ID=42`, Fast DDS Discovery Server through a ClusterIP Service |

## Placement

The talker and the discovery server ran on `ros2k8s-demo-worker`; the listener ran on `ros2k8s-demo-worker2`, including the replacement listener pods of the negative test. All three nodes were Ready. A separate kubeconfig file was used for the cluster.

## Run manifest

[`run-manifest.json`](run-manifest.json) records this run in the [`run-manifest/v1`](../../../examples/run-manifest/README.md) format with `data_kind: measured`. Check it from the repository root:

```sh
python3 examples/run-manifest/rm_validate.py --verify-hashes . kind/runs/2026-12-04-main-9802366/run-manifest.json
```

A valid manifest checks shape and consistency only; it does not prove the values. The `x_notes` block explains fields that do not apply to a chatter demo.

## Negative results and limits

- No command failed in this run, apart from the failure that `make verify-negative` causes on purpose.
- **n = 1.** One run on one host. No statistical claim, no latency or throughput.
- The discovery server again ran on the talker's worker. Other placements were not tried.
- QoS settings were **not** observed in this run; the manifest carries the values from the 2026-11-20 record.
- The GitHub Actions workflow for the kind demo was not run for this record.
