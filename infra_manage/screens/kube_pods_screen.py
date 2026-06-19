from textual.app import ComposeResult
from textual.binding import Binding
from textual.widget import Widget
from textual.widgets import DataTable, Label
from textual._work_decorator import work

from infra_manage.modals import ConfirmModal, InspectModal
from infra_manage.kubernetes import KubeError


class KubePodsScreen(Widget):
    BINDINGS = [
        Binding("R", "restart_pod", "Restart"),
        Binding("k", "kill_pod", "Force delete"),
        Binding("delete", "remove_pod", "Delete"),
        Binding("i", "inspect_pod", "Inspect"),
    ]

    def compose(self) -> ComposeResult:
        yield Label("Loading pods...", id="kube-pods-status")
        yield DataTable(id="kube-pods-table", cursor_type="row")

    def on_mount(self) -> None:
        t = self.query_one("#kube-pods-table", DataTable)
        t.add_columns("Namespace", "Name", "Status", "Containers", "Age", "Node")
        self.load_pods()

    def refresh_data(self) -> None:
        self.load_pods()

    @work(thread=True)
    def load_pods(self) -> None:
        try:
            pods = self.app.active_client.list_pods()
            self.app.call_from_thread(self._populate, pods, None)
        except KubeError as e:
            self.app.call_from_thread(self._populate, [], str(e))

    def _populate(self, pods: list[dict], error: str | None) -> None:
        status = self.query_one("#kube-pods-status", Label)
        t = self.query_one("#kube-pods-table", DataTable)
        t.clear()
        if error:
            status.update(f"[red]Error: {error}[/red]")
            return
        running = sum(1 for p in pods if p.get("Status") == "Running")
        status.update(f"[green]{running} running[/green] / {len(pods)} total")
        for p in pods:
            ns = p.get("_namespace", "")
            name = p.get("_bare_name", p.get("Name", ""))
            phase = p.get("Status", "")
            phase_color = {
                "Running": "[green]Running[/green]",
                "Pending": "[yellow]Pending[/yellow]",
                "Succeeded": "[dim]Succeeded[/dim]",
            }.get(phase, f"[red]{phase}[/red]")
            containers = str(p.get("NumContainers", ""))
            age = p.get("Created", "")
            node = p.get("Node", "")
            t.add_row(ns, name, phase_color, containers, age, node, key=p.get("Name", name))
        t.focus()

    def _selected(self) -> str | None:
        t = self.query_one("#kube-pods-table", DataTable)
        if t.cursor_row < 0 or t.row_count == 0:
            return None
        return t.coordinate_to_cell_key(t.cursor_coordinate).row_key.value

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        name = str(event.row_key.value)
        self._do_inspect(name)

    def action_inspect_pod(self) -> None:
        name = self._selected()
        if name:
            self._do_inspect(name)

    @work(thread=True)
    def _do_inspect(self, name: str) -> None:
        try:
            data = self.app.active_client.inspect_pod(name)
            self.app.call_from_thread(self.app.push_screen, InspectModal(f"Pod: {name}", data))
        except KubeError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    def action_restart_pod(self) -> None:
        name = self._selected()
        if name:
            self._pod_action(name, "restart")

    def action_kill_pod(self) -> None:
        name = self._selected()
        if name:
            self._pod_action(name, "kill")

    def action_remove_pod(self) -> None:
        name = self._selected()
        if not name:
            return

        def confirm(ok: bool) -> None:
            if ok:
                self._pod_action(name, "delete")

        self.app.push_screen(ConfirmModal(f"Delete pod '{name}'?"), confirm)

    @work(thread=True)
    def _pod_action(self, name: str, action: str) -> None:
        try:
            client = self.app.active_client
            {"restart": client.restart_pod, "kill": client.kill_pod, "delete": client.remove_pod}[action](name)
            self.app.call_from_thread(self.app.notify, f"Pod '{name}': {action} OK", severity="information")
            self.app.call_from_thread(self.load_pods)
        except KubeError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")
