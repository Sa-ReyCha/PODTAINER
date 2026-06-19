from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import Screen
from textual.widgets import Button, Label, Static
from textual.containers import Center
from textual._work_decorator import work

from infra_manage.config import Config


class BackendSelectScreen(Screen):
    BINDINGS = [
        Binding("escape", "go_back", "Back", show=False),
    ]

    def __init__(self, from_settings: bool = False) -> None:
        super().__init__()
        self._from_settings = from_settings

    def compose(self) -> ComposeResult:
        yield Static("Select a backend", id="backend-title")
        yield Label("Which tool do you want to use to manage your containers?", id="backend-subtitle")
        with Center():
            yield Button("🐋  Podman", id="btn-podman", variant="primary")
        yield Label("Local container and pod management", id="label-podman")
        with Center():
            yield Button("☸  Kubernetes", id="btn-kube", variant="default")
        yield Label("Cluster management with kubeconfig", id="label-kube")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-podman":
            self._select_podman()
        elif event.button.id == "btn-kube":
            self._select_kubernetes()

    @work(thread=True)
    def _select_podman(self) -> None:
        from infra_manage.podman import PodmanClient
        client = PodmanClient()
        available = client.is_available()
        self.app.call_from_thread(self._on_podman_checked, available)

    def _on_podman_checked(self, available: bool) -> None:
        if not available:
            self.app.notify(
                "Podman not found. Install Podman and make sure it's in your PATH.",
                severity="error",
                timeout=8,
            )
            return
        config: Config = self.app.config  # type: ignore[attr-defined]
        config.backend = "podman"
        config.save()
        self._launch_main()

    def _select_kubernetes(self) -> None:
        from infra_manage.screens.kube_setup_screen import KubeSetupScreen
        self.app.push_screen(KubeSetupScreen())

    def _launch_main(self) -> None:
        if self._from_settings:
            self.app.switch_backend()  # type: ignore[attr-defined]
        else:
            self.app.launch_main()  # type: ignore[attr-defined]

    def action_go_back(self) -> None:
        if self._from_settings:
            self.app.pop_screen()
