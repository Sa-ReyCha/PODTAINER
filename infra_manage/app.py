from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import Footer, Header, TabbedContent, TabPane

from infra_manage.podman import PodmanClient
from infra_manage.screens import ContainersScreen, PodsScreen, VolumesScreen, ComposeScreen, StatsScreen
from infra_manage.screens.pods_screen import PodsScreen as _PodsScreen
from infra_manage.widgets import StatusBar


class InfraManageApp(App):
    CSS_PATH = "app.tcss"

    BINDINGS = [
        Binding("q", "quit", "Salir"),
        Binding("1", "show_tab('tab-pods')", "Pods"),
        Binding("2", "show_tab('tab-volumes')", "Volúmenes"),
        Binding("3", "show_tab('tab-containers')", "Containers"),
        Binding("4", "show_tab('tab-compose')", "Compose"),
        Binding("5", "show_tab('tab-stats')", "Stats"),
        Binding("r", "refresh_active", "Refresh", show=False),
    ]

    TITLE = "Infra Manager — Podman TUI"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.client = PodmanClient()

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with TabbedContent(id="main-tabs"):
            with TabPane("Pods [1]", id="tab-pods"):
                yield PodsScreen(id="pods-screen")
            with TabPane("Volúmenes [2]", id="tab-volumes"):
                yield VolumesScreen(id="volumes-screen")
            with TabPane("Containers [3]", id="tab-containers"):
                yield ContainersScreen(id="containers-screen")
            with TabPane("Compose [4]", id="tab-compose"):
                yield ComposeScreen(id="compose-screen")
            with TabPane("Stats [5]", id="tab-stats"):
                yield StatsScreen(id="stats-screen")
        yield StatusBar(id="status-bar")
        yield Footer()

    def on_mount(self) -> None:
        self._check_podman()
        self.set_interval(30, self.action_refresh_active)
        self.call_after_refresh(self._focus_active_table)

    def _check_podman(self) -> None:
        ok, msg = self.client.check_machine()
        if not ok:
            self.notify(msg, severity="error", timeout=15)

    def on_tabbed_content_tab_activated(self, event: TabbedContent.TabActivated) -> None:
        self._focus_active_table()

    def _focus_active_table(self) -> None:
        tab_to_table = {
            "tab-pods":       "#pods-table",
            "tab-volumes":    "#volumes-table",
            "tab-containers": "#containers-table",
            "tab-compose":    "#compose-table",
            "tab-stats":      "#stats-table",
        }
        active = self.query_one("#main-tabs", TabbedContent).active
        selector = tab_to_table.get(active)
        if selector:
            try:
                self.query_one(selector).focus()
            except Exception:
                pass

    def action_show_tab(self, tab_id: str) -> None:
        self.query_one("#main-tabs", TabbedContent).active = tab_id

    def action_refresh_active(self) -> None:
        tabs = self.query_one("#main-tabs", TabbedContent)
        active = tabs.active
        screen_map = {
            "tab-pods":       "#pods-screen",
            "tab-volumes":    "#volumes-screen",
            "tab-containers": "#containers-screen",
            "tab-compose":    "#compose-screen",
            "tab-stats":      "#stats-screen",
        }
        selector = screen_map.get(active)
        if selector:
            widget = self.query_one(selector)
            if hasattr(widget, "refresh_data"):
                widget.refresh_data()
        self.query_one("#status-bar", StatusBar).update_time()

    def on_pods_screen_switch_to_containers(self, message: _PodsScreen.SwitchToContainers) -> None:
        tabs = self.query_one("#main-tabs", TabbedContent)
        tabs.active = "tab-containers"
        containers_screen = self.query_one("#containers-screen", ContainersScreen)
        containers_screen.filter_by_pod(message.pod_name)
