from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import Screen
from textual.widgets import Button, Input, Label, Select, Static
from textual._work_decorator import work

from infra_manage.config import Config


class KubeSetupScreen(Screen):
    BINDINGS = [
        Binding("escape", "go_back", "Back", show=False),
    ]

    def compose(self) -> ComposeResult:
        yield Static("Kubernetes Setup", id="kube-title")
        yield Label("Kubeconfig path:", classes="kube-label")
        yield Input(
            value=str(Path.home() / ".kube" / "config"),
            placeholder="~/.kube/config",
            id="kube-config-path",
        )
        yield Button("Use default path", id="btn-default-path", variant="default")
        yield Label("Auth command (optional):", classes="kube-label")
        yield Input(
            placeholder="e.g. kubernikusctl auth init --username you …",
            id="kube-auth-command",
        )
        yield Label(
            "Runs before connecting. Required for clusters that use an external auth tool.",
            id="kube-auth-hint",
        )
        yield Button("Run auth now", id="btn-run-auth", variant="default")
        yield Label("", id="kube-auth-status")
        yield Label("Context:", classes="kube-label")
        yield Select([], id="kube-context-select", prompt="Loading contexts…")
        yield Label("Namespace:", classes="kube-label")
        yield Input(value="default", placeholder="default", id="kube-namespace")
        yield Button("Save and continue →", id="btn-save", variant="primary")
        yield Label("", id="kube-status")

    def on_mount(self) -> None:
        config: Config = self.app.config  # type: ignore[attr-defined]
        self.query_one("#kube-auth-command", Input).value = config.kube_auth_command
        self._load_contexts()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "kube-config-path":
            self._load_contexts()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-default-path":
            self.query_one("#kube-config-path", Input).value = str(Path.home() / ".kube" / "config")
        elif event.button.id == "btn-run-auth":
            self._run_auth()
        elif event.button.id == "btn-save":
            self._save_and_continue()

    @work(thread=True)
    def _run_auth(self) -> None:
        from infra_manage.kubernetes import KubeClient
        command = self.query_one("#kube-auth-command", Input).value.strip()
        if not command:
            self.app.call_from_thread(
                self.query_one("#kube-auth-status", Label).update,
                "No auth command entered.",
            )
            return
        self.app.call_from_thread(
            self.query_one("#kube-auth-status", Label).update,
            "Running auth…",
        )
        client = KubeClient()
        ok, msg = client.run_auth_command(command)
        status = f"Auth OK — {msg[:80]}" if ok else f"Auth failed: {msg[:120]}"
        self.app.call_from_thread(self.query_one("#kube-auth-status", Label).update, status)
        if ok:
            path = self.query_one("#kube-config-path", Input).value.strip()
            client2 = KubeClient(kubeconfig=path)
            contexts = client2.list_contexts()
            self.app.call_from_thread(self._populate_contexts, contexts)

    @work(thread=True)
    def _load_contexts(self) -> None:
        from infra_manage.kubernetes import KubeClient
        path = self.query_one("#kube-config-path", Input).value.strip()
        client = KubeClient(kubeconfig=path)
        contexts = client.list_contexts()
        self.app.call_from_thread(self._populate_contexts, contexts)

    def _populate_contexts(self, contexts: list[str]) -> None:
        select = self.query_one("#kube-context-select", Select)
        if contexts:
            select.set_options([(c, c) for c in contexts])
        else:
            select.set_options([("(no contexts found)", "")])
        self.query_one("#kube-status", Label).update(
            f"{len(contexts)} context(s) found" if contexts else "No contexts found"
        )

    def _save_and_continue(self) -> None:
        path = self.query_one("#kube-config-path", Input).value.strip()
        select = self.query_one("#kube-context-select", Select)
        namespace = self.query_one("#kube-namespace", Input).value.strip() or "default"
        auth_command = self.query_one("#kube-auth-command", Input).value.strip()

        context = str(select.value) if select.value != Select.BLANK else ""

        if not path:
            self.app.notify("Kubeconfig path cannot be empty.", severity="error")
            return

        config: Config = self.app.config  # type: ignore[attr-defined]
        config.backend = "kubernetes"
        config.kube_config_path = path
        config.kube_context = context
        config.kube_namespace = namespace
        config.kube_auth_command = auth_command
        config.save()

        from infra_manage.kubernetes import KubeClient
        self.app.kube_client = KubeClient(  # type: ignore[attr-defined]
            kubeconfig=path,
            context=context,
            namespace=namespace,
        )
        self._launch_main()

    def _launch_main(self) -> None:
        from_settings = getattr(self, "_from_settings", False)
        if from_settings:
            self.app.switch_backend()  # type: ignore[attr-defined]
        else:
            self.app.launch_main()  # type: ignore[attr-defined]

    def action_go_back(self) -> None:
        self.app.pop_screen()
