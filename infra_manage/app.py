from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import Footer, Header
from textual._work_decorator import work

from infra_manage.config import Config
from infra_manage.podman import PodmanClient
from infra_manage.kubernetes import KubeClient
from infra_manage.screens import (
    ContainersScreen, WelcomeScreen, BackendSelectScreen,
)
from infra_manage.screens.pods_screen import PodsScreen as _PodsScreen
from infra_manage.widgets import StatusBar, PodmanView, KubernetesView


class InfraManageApp(App):
    CSS_PATH = "app.tcss"

    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("1", "show_tab('1')", "Tab 1"),
        Binding("2", "show_tab('2')", "Tab 2"),
        Binding("3", "show_tab('3')", "Tab 3"),
        Binding("4", "show_tab('4')", "Tab 4"),
        Binding("5", "show_tab('5')", "Tab 5"),
        Binding("6", "show_tab('6')", "Tab 6"),
        Binding("r", "refresh_active", "Refresh", show=False),
        Binding("b", "change_backend", "Backend", show=True),
    ]

    TITLE = "Podtainer"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.config = Config.load()
        self.client = PodmanClient()
        self.kube_client = KubeClient(
            kubeconfig=self.config.kube_config_path,
            context=self.config.kube_context,
            namespace=self.config.kube_namespace,
        )

    @property
    def active_client(self):
        if self.config.backend == "kubernetes":
            return self.kube_client
        return self.client

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        if self.config.backend == "kubernetes":
            yield KubernetesView(id="main-view")
        else:
            yield PodmanView(id="main-view")
        yield StatusBar(id="status-bar")
        yield Footer()

    def on_mount(self) -> None:
        if self.config.is_first_run:
            self.push_screen(WelcomeScreen())
        else:
            self._post_mount_check()
        self.set_interval(30, self.action_refresh_active)
        self.call_after_refresh(self._focus_active_table)

    def _post_mount_check(self) -> None:
        if self.config.backend == "podman":
            ok, msg = self.client.check_machine()
            if not ok:
                self.notify(msg, severity="error", timeout=15)
            self._update_title()
        elif self.config.backend == "kubernetes":
            if self.config.kube_auth_command:
                self._run_auth_then_check()
            else:
                ok, msg = self.kube_client.check_connection()
                if not ok:
                    self.notify(msg, severity="error", timeout=15)
                self._update_title()

    @work(thread=True)
    def _run_auth_then_check(self) -> None:
        ok, msg = self.kube_client.run_auth_command(self.config.kube_auth_command)
        if not ok:
            self.call_from_thread(
                self.notify, f"Auth failed: {msg}", severity="error", timeout=15
            )
            self.call_from_thread(self._update_title)
            return
        ok2, msg2 = self.kube_client.check_connection()
        if not ok2:
            self.call_from_thread(self.notify, msg2, severity="warning", timeout=10)
        self.call_from_thread(self._update_title)

    def _update_title(self) -> None:
        if self.config.backend == "kubernetes":
            ctx = self.config.kube_context or "default"
            self.title = f"Podtainer — K8s: {ctx}"
        else:
            self.title = "Podtainer — Podman"

    def _active_view(self) -> PodmanView | KubernetesView | None:
        try:
            return self.query_one("#main-view")
        except Exception:
            return None

    def _focus_active_table(self) -> None:
        view = self._active_view()
        if view and hasattr(view, "focus_active_table"):
            view.focus_active_table()

    # ── called from onboarding screens ────────────────────────────────────

    def launch_main(self) -> None:
        """Pop all onboarding screens and refresh the main view."""
        while len(self.screen_stack) > 1:
            self.pop_screen()
        self._post_mount_check()
        self._focus_active_table()

    def switch_backend(self) -> None:
        """Rebuild the main view for the newly selected backend, then launch."""
        while len(self.screen_stack) > 1:
            self.pop_screen()
        self._rebuild_view()

    def _rebuild_view(self) -> None:
        try:
            old = self.query_one("#main-view")
            old.remove()
        except Exception:
            pass

        # Re-create KubeClient if backend switched to kubernetes
        if self.config.backend == "kubernetes":
            self.kube_client = KubeClient(
                kubeconfig=self.config.kube_config_path,
                context=self.config.kube_context,
                namespace=self.config.kube_namespace,
            )
            new_view = KubernetesView(id="main-view")
        else:
            new_view = PodmanView(id="main-view")

        status_bar = self.query_one("#status-bar")
        self.mount(new_view, before=status_bar)
        self._post_mount_check()
        self.call_after_refresh(self._focus_active_table)

    # ── tab navigation ─────────────────────────────────────────────────────

    def action_show_tab(self, number: str) -> None:
        view = self._active_view()
        if not view:
            return
        if isinstance(view, PodmanView):
            tab_map = {
                "1": "tab-pods", "2": "tab-volumes", "3": "tab-containers",
                "4": "tab-compose", "5": "tab-stats",
            }
        else:
            tab_map = {
                "1": "ktab-pods", "2": "ktab-deployments", "3": "ktab-services",
                "4": "ktab-ingress", "5": "ktab-secrets", "6": "ktab-configmaps",
            }
        tab_id = tab_map.get(number)
        if tab_id:
            view.show_tab(tab_id)

    def action_change_backend(self) -> None:
        self.push_screen(BackendSelectScreen(from_settings=True))

    def action_refresh_active(self) -> None:
        view = self._active_view()
        if view and hasattr(view, "refresh_active"):
            view.refresh_active()
        self.query_one("#status-bar", StatusBar).update_time()

    # ── Podman-specific message handler ────────────────────────────────────

    def on_pods_screen_switch_to_containers(self, message: _PodsScreen.SwitchToContainers) -> None:
        view = self._active_view()
        if isinstance(view, PodmanView):
            view.show_tab("tab-containers")
            containers_screen = self.query_one("#containers-screen", ContainersScreen)
            containers_screen.filter_by_pod(message.pod_name)
