from textual.app import ComposeResult
from textual.widget import Widget
from textual.widgets import TabbedContent, TabPane

from infra_manage.screens.pods_screen import PodsScreen
from infra_manage.screens.volumes_screen import VolumesScreen
from infra_manage.screens.containers_screen import ContainersScreen
from infra_manage.screens.compose_screen import ComposeScreen
from infra_manage.screens.stats_screen import StatsScreen


class PodmanView(Widget):
    DEFAULT_CSS = """
    PodmanView {
        height: 1fr;
    }
    """

    def compose(self) -> ComposeResult:
        with TabbedContent(id="podman-tabs"):
            with TabPane("Pods [1]", id="tab-pods"):
                yield PodsScreen(id="pods-screen")
            with TabPane("Volumes [2]", id="tab-volumes"):
                yield VolumesScreen(id="volumes-screen")
            with TabPane("Containers [3]", id="tab-containers"):
                yield ContainersScreen(id="containers-screen")
            with TabPane("Compose [4]", id="tab-compose"):
                yield ComposeScreen(id="compose-screen")
            with TabPane("Stats [5]", id="tab-stats"):
                yield StatsScreen(id="stats-screen")

    def show_tab(self, tab_id: str) -> None:
        self.query_one("#podman-tabs", TabbedContent).active = tab_id

    def refresh_active(self) -> None:
        tabs = self.query_one("#podman-tabs", TabbedContent)
        screen_map = {
            "tab-pods":       "#pods-screen",
            "tab-volumes":    "#volumes-screen",
            "tab-containers": "#containers-screen",
            "tab-compose":    "#compose-screen",
            "tab-stats":      "#stats-screen",
        }
        selector = screen_map.get(tabs.active)
        if selector:
            widget = self.query_one(selector)
            if hasattr(widget, "refresh_data"):
                widget.refresh_data()

    def focus_active_table(self) -> None:
        tabs = self.query_one("#podman-tabs", TabbedContent)
        table_map = {
            "tab-pods":       "#pods-table",
            "tab-volumes":    "#volumes-table",
            "tab-containers": "#containers-table",
            "tab-compose":    "#compose-table",
            "tab-stats":      "#stats-table",
        }
        selector = table_map.get(tabs.active)
        if selector:
            try:
                self.query_one(selector).focus()
            except Exception:
                pass
