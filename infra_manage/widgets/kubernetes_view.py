from textual.app import ComposeResult
from textual.widget import Widget
from textual.widgets import TabbedContent, TabPane

from infra_manage.screens.kube_pods_screen import KubePodsScreen
from infra_manage.screens.deployments_screen import DeploymentsScreen
from infra_manage.screens.services_screen import ServicesScreen
from infra_manage.screens.ingress_screen import IngressScreen
from infra_manage.screens.secrets_screen import SecretsScreen
from infra_manage.screens.configmaps_screen import ConfigMapsScreen


class KubernetesView(Widget):
    DEFAULT_CSS = """
    KubernetesView {
        height: 1fr;
    }
    """

    def compose(self) -> ComposeResult:
        with TabbedContent(id="kube-tabs"):
            with TabPane("Pods [1]", id="ktab-pods"):
                yield KubePodsScreen(id="kube-pods-screen")
            with TabPane("Deployments [2]", id="ktab-deployments"):
                yield DeploymentsScreen(id="deployments-screen")
            with TabPane("Services [3]", id="ktab-services"):
                yield ServicesScreen(id="services-screen")
            with TabPane("Ingress [4]", id="ktab-ingress"):
                yield IngressScreen(id="ingress-screen")
            with TabPane("Secrets [5]", id="ktab-secrets"):
                yield SecretsScreen(id="secrets-screen")
            with TabPane("ConfigMaps [6]", id="ktab-configmaps"):
                yield ConfigMapsScreen(id="configmaps-screen")

    def show_tab(self, tab_id: str) -> None:
        self.query_one("#kube-tabs", TabbedContent).active = tab_id

    def refresh_active(self) -> None:
        tabs = self.query_one("#kube-tabs", TabbedContent)
        screen_map = {
            "ktab-pods":        "#kube-pods-screen",
            "ktab-deployments": "#deployments-screen",
            "ktab-services":    "#services-screen",
            "ktab-ingress":     "#ingress-screen",
            "ktab-secrets":     "#secrets-screen",
            "ktab-configmaps":  "#configmaps-screen",
        }
        selector = screen_map.get(tabs.active)
        if selector:
            widget = self.query_one(selector)
            if hasattr(widget, "refresh_data"):
                widget.refresh_data()

    def focus_active_table(self) -> None:
        tabs = self.query_one("#kube-tabs", TabbedContent)
        table_map = {
            "ktab-pods":        "#kube-pods-table",
            "ktab-deployments": "#deploy-table",
            "ktab-services":    "#svc-table",
            "ktab-ingress":     "#ingress-table",
            "ktab-secrets":     "#secrets-table",
            "ktab-configmaps":  "#cm-table",
        }
        selector = table_map.get(tabs.active)
        if selector:
            try:
                self.query_one(selector).focus()
            except Exception:
                pass
