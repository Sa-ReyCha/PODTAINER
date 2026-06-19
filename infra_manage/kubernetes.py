import json
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)


class KubeError(Exception):
    pass


class KubeClient:
    def __init__(self, kubeconfig: str = "", context: str = "", namespace: str = "default"):
        self.kubectl = shutil.which("kubectl") or "/usr/local/bin/kubectl"
        self.kubeconfig = kubeconfig or str(Path.home() / ".kube" / "config")
        self.context = context
        self.namespace = namespace

    # ── availability ──────────────────────────────────────────────────────

    def is_available(self) -> bool:
        try:
            self._run(["version", "--client"], timeout=3)
            return True
        except Exception:
            return False

    def check_connection(self) -> tuple[bool, str]:
        try:
            self._run(["cluster-info"], timeout=5)
            return True, ""
        except FileNotFoundError:
            return False, "kubectl not found. Install with: brew install kubectl"
        except KubeError as e:
            return False, str(e)
        except subprocess.TimeoutExpired:
            return False, "Timeout connecting to cluster. Check kubeconfig and credentials."

    def run_auth_command(self, command: str) -> tuple[bool, str]:
        """Run an external auth command (e.g. kubernikusctl auth init ...). Returns (success, output)."""
        if not command.strip():
            return False, "No auth command configured."
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=60,
                env=self._env(),
            )
            output = (result.stdout + result.stderr).strip()
            if result.returncode != 0:
                return False, output or f"Auth command exited with code {result.returncode}"
            return True, output or "Auth succeeded."
        except subprocess.TimeoutExpired:
            return False, "Auth command timed out (60s)."
        except Exception as e:
            return False, str(e)

    # ── kubeconfig helpers ────────────────────────────────────────────────

    def list_contexts(self) -> list[str]:
        """Parse available contexts from kubeconfig file."""
        kubeconfig_path = Path(self.kubeconfig).expanduser()
        if not kubeconfig_path.exists():
            return []
        try:
            import yaml  # optional dep
            data = yaml.safe_load(kubeconfig_path.read_text())
        except ImportError:
            # Fallback: parse with kubectl
            try:
                raw = self._run(["config", "get-contexts", "-o", "name"], timeout=5)
                return [line.strip() for line in raw.splitlines() if line.strip()]
            except Exception:
                return []
        except Exception:
            return []

        contexts = data.get("contexts") or []
        return [c["name"] for c in contexts if isinstance(c, dict) and "name" in c]

    def current_context(self) -> str:
        try:
            return self._run(["config", "current-context"], timeout=3).strip()
        except Exception:
            return ""

    # ── pods ──────────────────────────────────────────────────────────────

    def list_pods(self) -> list[dict]:
        """Return pods in Podman-compatible shape. Uses all-namespaces if namespace is 'default' or empty."""
        if not self.namespace or self.namespace == "default":
            args = ["get", "pods", "--all-namespaces", "--output", "json"]
        else:
            args = ["get", "pods", "--output", "json"]
        raw = self._run_json(args, timeout=60)
        items = raw.get("items", []) if isinstance(raw, dict) else raw
        result = []
        for item in items:
            meta = item.get("metadata", {})
            status = item.get("status", {})
            spec = item.get("spec", {})
            containers = spec.get("containers", [])
            ns = meta.get("namespace", "")
            name = meta.get("name", "")
            result.append({
                "Name": f"{ns}/{name}" if ns else name,
                "Status": status.get("phase", "Unknown"),
                "NumContainers": len(containers),
                "Created": meta.get("creationTimestamp", "")[:10],
                "Id": meta.get("uid", "")[:12],
                "_namespace": ns,
                "_bare_name": name,
            })
        return result

    def inspect_pod(self, name: str) -> dict:
        bare = name.split("/", 1)[-1] if "/" in name else name
        ns = name.split("/", 1)[0] if "/" in name else self.namespace
        return self._run_json(["get", "pod", bare, "-n", ns, "--output", "json"])

    def delete_pod(self, name: str) -> str:
        bare = name.split("/", 1)[-1] if "/" in name else name
        ns = name.split("/", 1)[0] if "/" in name else self.namespace
        return self._run(["-n", ns, "delete", "pod", bare])

    # ── containers (via pods) ──────────────────────────────────────────────

    def list_all_containers(self) -> list[dict]:
        """Return all containers across all pods in Podman-compatible shape."""
        if not self.namespace or self.namespace == "default":
            args = ["get", "pods", "--all-namespaces", "--output", "json"]
        else:
            args = ["get", "pods", "--output", "json"]
        raw = self._run_json(args, timeout=60)
        items = raw.get("items", []) if isinstance(raw, dict) else raw
        result = []
        for pod in items:
            pod_name = pod.get("metadata", {}).get("name", "")
            spec_containers = pod.get("spec", {}).get("containers", [])
            statuses = {
                c["name"]: c
                for c in pod.get("status", {}).get("containerStatuses", [])
                if isinstance(c, dict)
            }
            for c in spec_containers:
                cname = c.get("name", "")
                cs = statuses.get(cname, {})
                state_obj = cs.get("state", {})
                if "running" in state_obj:
                    state = "running"
                elif "terminated" in state_obj:
                    reason = state_obj["terminated"].get("reason", "Terminated")
                    state = f"terminated ({reason})"
                elif "waiting" in state_obj:
                    reason = state_obj["waiting"].get("reason", "Waiting")
                    state = f"waiting ({reason})"
                else:
                    state = "unknown"
                uid = pod.get("metadata", {}).get("uid", "")
                result.append({
                    "Names": [cname],
                    "Pod": pod_name,
                    "PodName": pod_name,
                    "State": state,
                    "Image": c.get("image", ""),
                    "Id": f"{uid[:8]}-{cname}",
                })
        return result

    def list_containers_in_pod(self, pod_name: str) -> list[dict]:
        pod = self.inspect_pod(pod_name)
        containers = pod.get("spec", {}).get("containers", [])
        statuses = {
            c["name"]: c
            for c in pod.get("status", {}).get("containerStatuses", [])
        }
        return [
            {
                "name": c["name"],
                "image": c.get("image", ""),
                "status": statuses.get(c["name"], {}).get("state", {}),
                "ready": statuses.get(c["name"], {}).get("ready", False),
            }
            for c in containers
        ]

    def container_logs(self, cid: str, tail: int = 200) -> str:
        """cid may be 'uid-containername' or just a pod/container name."""
        if "-" in cid:
            parts = cid.split("-", 1)
            container = parts[1]
        else:
            container = cid
        pod = self._find_pod_for_container(container)
        args = ["logs", pod or container, f"--tail={tail}"]
        if pod and container:
            args += ["-c", container]
        try:
            result = subprocess.run(
                self._build_cmd(args),
                capture_output=True, text=True, timeout=15, env=self._env(),
            )
            return result.stdout + result.stderr
        except subprocess.TimeoutExpired:
            raise KubeError("Timeout fetching logs")
        except Exception as e:
            log.error("container_logs error: %s", e)
            raise KubeError(str(e))

    def _find_pod_for_container(self, container_name: str) -> str:
        try:
            raw = self._run_json(["get", "pods", "--output", "json"])
            items = raw.get("items", []) if isinstance(raw, dict) else raw
            for pod in items:
                for c in pod.get("spec", {}).get("containers", []):
                    if c.get("name") == container_name:
                        return pod.get("metadata", {}).get("name", "")
        except Exception:
            pass
        return ""

    # ── stats (not supported in Kubernetes, return empty) ─────────────────

    def container_stats(self) -> list[dict]:
        return []

    # ── volumes / compose (not applicable for Kubernetes) ─────────────────

    def list_volumes(self) -> list[dict]:
        try:
            raw = self._run_json(["get", "pvc", "--output", "json"])
            items = raw.get("items", []) if isinstance(raw, dict) else raw
            result = []
            for item in items:
                meta = item.get("metadata", {})
                spec = item.get("spec", {})
                status = item.get("status", {})
                result.append({
                    "Name": meta.get("name", ""),
                    "Driver": spec.get("storageClassName", "kubernetes"),
                    "Mountpoint": spec.get("volumeName", ""),
                    "CreatedAt": meta.get("creationTimestamp", ""),
                })
            return result
        except KubeError:
            return []

    def inspect_volume(self, name: str) -> dict:
        return self._run_json(["get", "pvc", name, "--output", "json"])

    def create_volume(self, *args, **kwargs) -> str:
        raise KubeError("Volume creation not supported via Podtainer for Kubernetes.")

    def remove_volume(self, name: str) -> str:
        return self._run(["delete", "pvc", name])

    def prune_volumes(self) -> str:
        raise KubeError("Volume pruning not supported for Kubernetes.")

    # ── container lifecycle (limited in Kubernetes) ───────────────────────

    def start_container(self, cid: str) -> str:
        raise KubeError("Individual container start not supported in Kubernetes.")

    def stop_container(self, cid: str) -> str:
        raise KubeError("Individual container stop not supported. Delete the pod to stop containers.")

    def restart_container(self, cid: str) -> str:
        raise KubeError("Individual container restart not supported in Kubernetes.")

    def remove_container(self, cid: str, force: bool = False) -> str:
        raise KubeError("To remove a container, delete its pod.")

    def exec_container(self, cid: str) -> None:
        raise KubeError("Exec not yet supported for Kubernetes in Podtainer.")

    # ── pod lifecycle ──────────────────────────────────────────────────────

    def start_pod(self, name: str) -> str:
        raise KubeError("Pod start not applicable in Kubernetes (pods restart automatically).")

    def stop_pod(self, name: str) -> str:
        bare = name.split("/", 1)[-1] if "/" in name else name
        ns = name.split("/", 1)[0] if "/" in name else self.namespace
        return self._run(["-n", ns, "delete", "pod", bare, "--grace-period=0"])

    def restart_pod(self, name: str) -> str:
        bare = name.split("/", 1)[-1] if "/" in name else name
        ns = name.split("/", 1)[0] if "/" in name else self.namespace
        return self._run(["-n", ns, "delete", "pod", bare])

    def kill_pod(self, name: str) -> str:
        bare = name.split("/", 1)[-1] if "/" in name else name
        ns = name.split("/", 1)[0] if "/" in name else self.namespace
        return self._run(["-n", ns, "delete", "pod", bare, "--grace-period=0", "--force"])

    def pause_pod(self, name: str) -> str:
        raise KubeError("Pod pause not supported in Kubernetes.")

    def unpause_pod(self, name: str) -> str:
        raise KubeError("Pod unpause not supported in Kubernetes.")

    def create_pod(self, name: str, ports: list[str]) -> str:
        raise KubeError("Pod creation via Podtainer not yet supported for Kubernetes.")

    def remove_pod(self, name: str, force: bool = False) -> str:
        bare = name.split("/", 1)[-1] if "/" in name else name
        ns = name.split("/", 1)[0] if "/" in name else self.namespace
        args = ["-n", ns, "delete", "pod", bare]
        if force:
            args += ["--grace-period=0", "--force"]
        return self._run(args)

    # ── internal ──────────────────────────────────────────────────────────

    def _env(self) -> dict:
        env = os.environ.copy()
        env["KUBECONFIG"] = str(Path(self.kubeconfig).expanduser())
        return env

    def _build_cmd(self, args: list[str]) -> list[str]:
        cmd = [self.kubectl]
        if self.context:
            cmd += ["--context", self.context]
        # Only inject --namespace if args don't already contain -n / --namespace / --all-namespaces
        if not any(a in args for a in ("-n", "--namespace", "--all-namespaces")):
            cmd += ["--namespace", self.namespace]
        return cmd + args

    def _ns_args(self, ns: str) -> list[str]:
        return ["-n", ns] if ns else []

    def _age(self, timestamp: str) -> str:
        return timestamp[:10] if timestamp else ""

    def _run(self, args: list[str], timeout: int = 30) -> str:
        try:
            result = subprocess.run(
                self._build_cmd(args),
                capture_output=True,
                text=True,
                timeout=timeout,
                env=self._env(),
            )
            if result.returncode != 0:
                raise KubeError(result.stderr.strip() or result.stdout.strip())
            return result.stdout.strip()
        except KubeError:
            raise
        except subprocess.TimeoutExpired:
            raise KubeError(f"Timeout running: {' '.join(args)}")
        except FileNotFoundError:
            raise KubeError(f"kubectl not found at: {self.kubectl}")
        except Exception as e:
            log.error("_run error args=%s: %s", args, e)
            raise KubeError(str(e))

    def _run_json(self, args: list[str], timeout: int = 30) -> Any:
        raw = self._run(args, timeout=timeout)
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            raise KubeError(f"Invalid JSON from kubectl: {e}")

    # ── deployments ───────────────────────────────────────────────────────

    def list_deployments(self) -> list[dict]:
        raw = self._run_json(["get", "deployments", "--all-namespaces", "--output", "json"], timeout=60)
        items = raw.get("items", []) if isinstance(raw, dict) else raw
        result = []
        for item in items:
            meta = item.get("metadata", {})
            spec = item.get("spec", {})
            status = item.get("status", {})
            replicas = spec.get("replicas", 0)
            ready = status.get("readyReplicas", 0)
            updated = status.get("updatedReplicas", 0)
            available = status.get("availableReplicas", 0)
            result.append({
                "namespace": meta.get("namespace", ""),
                "name": meta.get("name", ""),
                "ready": f"{ready}/{replicas}",
                "up_to_date": str(updated),
                "available": str(available),
                "age": self._age(meta.get("creationTimestamp", "")),
            })
        return result

    def inspect_deployment(self, name: str, ns: str) -> dict:
        return self._run_json(["-n", ns, "get", "deployment", name, "--output", "json"])

    def rollout_restart(self, name: str, ns: str) -> str:
        return self._run(["-n", ns, "rollout", "restart", f"deployment/{name}"])

    def delete_deployment(self, name: str, ns: str) -> str:
        return self._run(["-n", ns, "delete", "deployment", name])

    # ── services ──────────────────────────────────────────────────────────

    def list_services(self) -> list[dict]:
        raw = self._run_json(["get", "services", "--all-namespaces", "--output", "json"], timeout=60)
        items = raw.get("items", []) if isinstance(raw, dict) else raw
        result = []
        for item in items:
            meta = item.get("metadata", {})
            spec = item.get("spec", {})
            status = item.get("status", {})
            ports = ", ".join(
                f"{p.get('port')}/{p.get('protocol', 'TCP')}" for p in spec.get("ports", [])
            )
            lb_ingress = status.get("loadBalancer", {}).get("ingress", [])
            external = ", ".join(
                i.get("ip") or i.get("hostname", "") for i in lb_ingress
            ) or "<none>"
            result.append({
                "namespace": meta.get("namespace", ""),
                "name": meta.get("name", ""),
                "type": spec.get("type", ""),
                "cluster_ip": spec.get("clusterIP", ""),
                "external_ip": external,
                "ports": ports,
                "age": self._age(meta.get("creationTimestamp", "")),
            })
        return result

    def inspect_service(self, name: str, ns: str) -> dict:
        return self._run_json(["-n", ns, "get", "service", name, "--output", "json"])

    # ── ingress ───────────────────────────────────────────────────────────

    def list_ingresses(self) -> list[dict]:
        raw = self._run_json(["get", "ingress", "--all-namespaces", "--output", "json"], timeout=60)
        items = raw.get("items", []) if isinstance(raw, dict) else raw
        result = []
        for item in items:
            meta = item.get("metadata", {})
            spec = item.get("spec", {})
            status = item.get("status", {})
            hosts = ", ".join(r.get("host", "*") for r in spec.get("rules", []))
            lb_ingress = status.get("loadBalancer", {}).get("ingress", [])
            address = ", ".join(i.get("ip") or i.get("hostname", "") for i in lb_ingress) or "<pending>"
            ingress_class = spec.get("ingressClassName") or meta.get("annotations", {}).get(
                "kubernetes.io/ingress.class", ""
            )
            ports_list = []
            for rule in spec.get("rules", []):
                for path in rule.get("http", {}).get("paths", []):
                    svc = path.get("backend", {}).get("service", {})
                    port = svc.get("port", {}).get("number", "")
                    if port:
                        ports_list.append(str(port))
            result.append({
                "namespace": meta.get("namespace", ""),
                "name": meta.get("name", ""),
                "class": ingress_class or "",
                "hosts": hosts or "*",
                "address": address,
                "ports": ", ".join(sorted(set(ports_list))) or "80",
                "age": self._age(meta.get("creationTimestamp", "")),
            })
        return result

    def inspect_ingress(self, name: str, ns: str) -> dict:
        return self._run_json(["-n", ns, "get", "ingress", name, "--output", "json"])

    # ── secrets ───────────────────────────────────────────────────────────

    def list_secrets(self) -> list[dict]:
        raw = self._run_json(["get", "secrets", "--all-namespaces", "--output", "json"], timeout=60)
        items = raw.get("items", []) if isinstance(raw, dict) else raw
        result = []
        for item in items:
            meta = item.get("metadata", {})
            data = item.get("data") or {}
            result.append({
                "namespace": meta.get("namespace", ""),
                "name": meta.get("name", ""),
                "type": item.get("type", ""),
                "keys": str(len(data)),
                "age": self._age(meta.get("creationTimestamp", "")),
            })
        return result

    def inspect_secret(self, name: str, ns: str) -> dict:
        raw = self._run_json(["-n", ns, "get", "secret", name, "--output", "json"])
        # Redact base64 values for display
        if "data" in raw and raw["data"]:
            raw["data"] = {k: "<redacted>" for k in raw["data"]}
        return raw

    def delete_secret(self, name: str, ns: str) -> str:
        return self._run(["-n", ns, "delete", "secret", name])

    # ── configmaps ────────────────────────────────────────────────────────

    def list_configmaps(self) -> list[dict]:
        raw = self._run_json(["get", "configmaps", "--all-namespaces", "--output", "json"], timeout=60)
        items = raw.get("items", []) if isinstance(raw, dict) else raw
        result = []
        for item in items:
            meta = item.get("metadata", {})
            data = item.get("data") or {}
            result.append({
                "namespace": meta.get("namespace", ""),
                "name": meta.get("name", ""),
                "keys": str(len(data)),
                "age": self._age(meta.get("creationTimestamp", "")),
            })
        return result

    def inspect_configmap(self, name: str, ns: str) -> dict:
        return self._run_json(["-n", ns, "get", "configmap", name, "--output", "json"])

    def delete_configmap(self, name: str, ns: str) -> str:
        return self._run(["-n", ns, "delete", "configmap", name])
