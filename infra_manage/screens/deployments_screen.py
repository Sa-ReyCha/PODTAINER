from textual.app import ComposeResult
from textual.binding import Binding
from textual.widget import Widget
from textual.widgets import DataTable, Label
from textual._work_decorator import work

from infra_manage.modals import ConfirmModal, InspectModal
from infra_manage.kubernetes import KubeError


class DeploymentsScreen(Widget):
    BINDINGS = [
        Binding("i", "inspect", "Inspect"),
        Binding("R", "restart", "Rollout restart"),
        Binding("delete", "delete", "Delete"),
    ]

    def compose(self) -> ComposeResult:
        yield Label("Loading deployments...", id="deploy-status")
        yield DataTable(id="deploy-table", cursor_type="row")

    def on_mount(self) -> None:
        t = self.query_one("#deploy-table", DataTable)
        t.add_columns("Namespace", "Name", "Ready", "Up-to-date", "Available", "Age")
        self.load()

    def refresh_data(self) -> None:
        self.load()

    @work(thread=True)
    def load(self) -> None:
        try:
            items = self.app.active_client.list_deployments()
            self.app.call_from_thread(self._populate, items, None)
        except KubeError as e:
            self.app.call_from_thread(self._populate, [], str(e))

    def _populate(self, items: list[dict], error: str | None) -> None:
        status = self.query_one("#deploy-status", Label)
        t = self.query_one("#deploy-table", DataTable)
        t.clear()
        if error:
            status.update(f"[red]Error: {error}[/red]")
            return
        status.update(f"[green]{len(items)} deployment(s)[/green]")
        for d in items:
            t.add_row(
                d.get("namespace", ""),
                d.get("name", ""),
                d.get("ready", ""),
                d.get("up_to_date", ""),
                d.get("available", ""),
                d.get("age", ""),
                key=f"{d.get('namespace')}/{d.get('name')}",
            )
        t.focus()

    def _selected(self) -> str | None:
        t = self.query_one("#deploy-table", DataTable)
        if t.cursor_row < 0 or t.row_count == 0:
            return None
        return t.coordinate_to_cell_key(t.cursor_coordinate).row_key.value

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        self._do_inspect(str(event.row_key.value))

    def action_inspect(self) -> None:
        key = self._selected()
        if key:
            self._do_inspect(key)

    @work(thread=True)
    def _do_inspect(self, key: str) -> None:
        ns, _, name = key.partition("/")
        try:
            data = self.app.active_client.inspect_deployment(name, ns)
            self.app.call_from_thread(self.app.push_screen, InspectModal(f"Deployment: {name}", data))
        except KubeError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    def action_restart(self) -> None:
        key = self._selected()
        if key:
            self._do_rollout_restart(key)

    @work(thread=True)
    def _do_rollout_restart(self, key: str) -> None:
        ns, _, name = key.partition("/")
        try:
            self.app.active_client.rollout_restart(name, ns)
            self.app.call_from_thread(self.app.notify, f"Rollout restart: {name}", severity="information")
            self.app.call_from_thread(self.load)
        except KubeError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    def action_delete(self) -> None:
        key = self._selected()
        if not key:
            return
        _, _, name = key.partition("/")

        def confirm(ok: bool) -> None:
            if ok:
                self._do_delete(key)

        self.app.push_screen(ConfirmModal(f"Delete deployment '{name}'?"), confirm)

    @work(thread=True)
    def _do_delete(self, key: str) -> None:
        ns, _, name = key.partition("/")
        try:
            self.app.active_client.delete_deployment(name, ns)
            self.app.call_from_thread(self.app.notify, f"Deployment '{name}' deleted", severity="information")
            self.app.call_from_thread(self.load)
        except KubeError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")
