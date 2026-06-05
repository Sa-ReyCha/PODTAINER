import json
import logging
import os
import shutil
import subprocess
from typing import Any

logging.basicConfig(
    filename=os.path.expanduser("~/.infra_manage.log"),
    level=logging.ERROR,
    format="%(asctime)s %(levelname)s %(message)s",
)


class PodmanError(Exception):
    pass


class PodmanClient:
    def __init__(self):
        self.podman = shutil.which("podman") or "/opt/podman/bin/podman"

    # ── availability ──────────────────────────────────────────────────────

    def is_available(self) -> bool:
        try:
            self._run(["version"], timeout=3)
            return True
        except Exception:
            return False

    def check_machine(self) -> tuple[bool, str]:
        try:
            self._run(["system", "info"], timeout=5)
            return True, ""
        except FileNotFoundError:
            return False, "Podman no encontrado. Instalar con: brew install podman"
        except PodmanError as e:
            return False, str(e)
        except subprocess.TimeoutExpired:
            return False, "Timeout conectando a Podman. ¿Está corriendo? podman machine start"

    # ── pods ──────────────────────────────────────────────────────────────

    def list_pods(self) -> list[dict]:
        return self._run_json(["pod", "ps", "--format", "json"])

    def inspect_pod(self, name: str) -> dict:
        result = self._run_json(["pod", "inspect", name])
        return result[0] if isinstance(result, list) and result else result

    def start_pod(self, name: str) -> str:
        return self._run(["pod", "start", name])

    def stop_pod(self, name: str) -> str:
        return self._run(["pod", "stop", name])

    def restart_pod(self, name: str) -> str:
        return self._run(["pod", "restart", name])

    def kill_pod(self, name: str) -> str:
        return self._run(["pod", "kill", name])

    def pause_pod(self, name: str) -> str:
        return self._run(["pod", "pause", name])

    def unpause_pod(self, name: str) -> str:
        return self._run(["pod", "unpause", name])

    def remove_pod(self, name: str, force: bool = False) -> str:
        args = ["pod", "rm", name]
        if force:
            args.append("--force")
        return self._run(args)

    def create_pod(self, name: str, ports: list[str]) -> str:
        args = ["pod", "create", "-n", name]
        for port in ports:
            if port.strip():
                args += ["-p", port.strip()]
        return self._run(args)

    # ── volumes ───────────────────────────────────────────────────────────

    def list_volumes(self) -> list[dict]:
        return self._run_json(["volume", "ls", "--format", "json"])

    def inspect_volume(self, name: str) -> dict:
        result = self._run_json(["volume", "inspect", name])
        return result[0] if isinstance(result, list) and result else result

    def create_volume(self, name: str, driver: str = "local", labels: dict | None = None) -> str:
        args = ["volume", "create", "--driver", driver]
        for k, v in (labels or {}).items():
            args += ["--label", f"{k}={v}"]
        args.append(name)
        return self._run(args)

    def remove_volume(self, name: str) -> str:
        return self._run(["volume", "rm", name])

    def prune_volumes(self) -> str:
        return self._run(["volume", "prune", "--force"])

    # ── containers ────────────────────────────────────────────────────────

    def list_containers_in_pod(self, pod_name: str) -> list[dict]:
        data = self.inspect_pod(pod_name)
        return data.get("Containers", []) if data else []

    def list_all_containers(self) -> list[dict]:
        return self._run_json(["ps", "-a", "--format", "json"])

    def start_container(self, cid: str) -> str:
        return self._run(["start", cid])

    def stop_container(self, cid: str) -> str:
        return self._run(["stop", cid])

    def restart_container(self, cid: str) -> str:
        return self._run(["restart", cid])

    def remove_container(self, cid: str, force: bool = False) -> str:
        args = ["rm", cid]
        if force:
            args.append("--force")
        return self._run(args)

    def container_stats(self) -> list[dict]:
        """Returns stats for all running containers. Stopped containers return zeros."""
        return self._run_json(["stats", "--no-stream", "--all", "--format", "json"])

    def container_logs(self, cid: str, tail: int = 200) -> str:
        try:
            result = subprocess.run(
                [self.podman, "logs", f"--tail={tail}", cid],
                capture_output=True,
                text=True,
                timeout=15,
            )
            return result.stdout + result.stderr
        except subprocess.TimeoutExpired:
            raise PodmanError("Timeout obteniendo logs")
        except Exception as e:
            logging.error("container_logs error: %s", e)
            raise PodmanError(str(e))

    def exec_container(self, cid: str) -> None:
        import platform
        if platform.system() == "Darwin":
            subprocess.Popen(
                ["osascript", "-e",
                 f'tell application "Terminal" to do script "{self.podman} exec -it {cid} /bin/sh"']
            )
        else:
            # On Linux/server: print the command for the user to run manually
            raise PodmanError(
                f"Exec en servidor: corre manualmente →  podman exec -it {cid} /bin/sh"
            )

    # ── compose ───────────────────────────────────────────────────────────

    def compose_up(self, project_dir: str, compose_file: str) -> str:
        return self._run_compose(project_dir, compose_file, ["up", "--detach"], timeout=120)

    def compose_down(self, project_dir: str, compose_file: str) -> str:
        return self._run_compose(project_dir, compose_file, ["down"], timeout=60)

    def compose_start(self, project_dir: str, compose_file: str) -> str:
        return self._run_compose(project_dir, compose_file, ["start"], timeout=60)

    def compose_stop(self, project_dir: str, compose_file: str) -> str:
        return self._run_compose(project_dir, compose_file, ["stop"], timeout=60)

    def compose_restart(self, project_dir: str, compose_file: str) -> str:
        return self._run_compose(project_dir, compose_file, ["restart"], timeout=60)

    def compose_pull(self, project_dir: str, compose_file: str) -> str:
        return self._run_compose(project_dir, compose_file, ["pull"], timeout=300)

    def compose_logs(self, project_dir: str, compose_file: str, tail: int = 200) -> str:
        return self._run_compose(
            project_dir, compose_file,
            ["logs", f"--tail={tail}", "--no-color"],
            timeout=15,
        )

    def _run_compose(self, project_dir: str, compose_file: str, args: list[str], timeout: int = 60) -> str:
        compose_bin = shutil.which("docker-compose") or "/opt/homebrew/bin/docker-compose"
        cmd = [compose_bin, "-f", compose_file] + args
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=project_dir,
            )
            if result.returncode != 0:
                raise PodmanError(result.stderr.strip() or result.stdout.strip())
            return (result.stdout + result.stderr).strip()
        except PodmanError:
            raise
        except subprocess.TimeoutExpired:
            raise PodmanError(f"Timeout ejecutando: {' '.join(args)}")
        except FileNotFoundError:
            raise PodmanError(f"docker-compose no encontrado en: {compose_bin}")
        except Exception as e:
            logging.error("_run_compose error: %s", e)
            raise PodmanError(str(e))

    # ── internal ──────────────────────────────────────────────────────────

    def _run(self, args: list[str], timeout: int = 30) -> str:
        try:
            result = subprocess.run(
                [self.podman] + args,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if result.returncode != 0:
                raise PodmanError(result.stderr.strip() or result.stdout.strip())
            return result.stdout.strip()
        except PodmanError:
            raise
        except subprocess.TimeoutExpired:
            raise PodmanError(f"Timeout ejecutando: {' '.join(args)}")
        except FileNotFoundError:
            raise PodmanError(f"Podman no encontrado en: {self.podman}")
        except Exception as e:
            logging.error("_run error args=%s: %s", args, e)
            raise PodmanError(str(e))

    def _run_json(self, args: list[str]) -> Any:
        raw = self._run(args, timeout=10)
        if not raw:
            return []
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            raise PodmanError(f"JSON inválido de podman: {e}")
