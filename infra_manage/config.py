import json
import os
from dataclasses import dataclass, field
from pathlib import Path

_CONFIG_DIR = Path.home() / ".config" / "podtainer"
_CONFIG_FILE = _CONFIG_DIR / "config.json"


@dataclass
class Config:
    backend: str = "podman"
    kube_config_path: str = str(Path.home() / ".kube" / "config")
    kube_context: str = ""
    kube_namespace: str = "default"
    kube_auth_command: str = ""
    _first_run: bool = field(default=True, repr=False)

    @property
    def is_first_run(self) -> bool:
        return self._first_run

    @classmethod
    def load(cls) -> "Config":
        if not _CONFIG_FILE.exists():
            return cls(_first_run=True)
        try:
            data = json.loads(_CONFIG_FILE.read_text())
            return cls(
                backend=data.get("backend", "podman"),
                kube_config_path=data.get("kube_config_path", str(Path.home() / ".kube" / "config")),
                kube_context=data.get("kube_context", ""),
                kube_namespace=data.get("kube_namespace", "default"),
                kube_auth_command=data.get("kube_auth_command", ""),
                _first_run=False,
            )
        except Exception:
            return cls(_first_run=True)

    def save(self) -> None:
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        _CONFIG_FILE.write_text(json.dumps({
            "backend": self.backend,
            "kube_config_path": self.kube_config_path,
            "kube_context": self.kube_context,
            "kube_namespace": self.kube_namespace,
            "kube_auth_command": self.kube_auth_command,
        }, indent=2))
        self._first_run = False
