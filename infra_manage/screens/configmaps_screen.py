from textual.app import ComposeResult
from textual.binding import Binding
from textual.widget import Widget
from textual.widgets import DataTable, Label
from textual._work_decorator import work

from infra_manage.modals import ConfirmModal, InspectModal
from infra_manage.kubernetes import KubeError


class ConfigMapsScreen(Widget):
    BINDINGS = [
        Binding("i", "inspect", "Inspect"),
        Binding("delete", "delete_cm", "Delete"),
    ]

    def compose(self) -> ComposeResult:
        yield Label("Loading configmaps...", id="cm-status")
        yield DataTable(id="cm-table", cursor_type="row")

    def on_mount(self) -> None:
        t = self.query_one("#cm-table", DataTable)
        t.add_columns("Namespace", "Name", "Keys", "Age")
        self.load()

    def refresh_data(self) -> None:
        self.load()

    @work(thread=True)
    def load(self) -> None:
        try:
            items = self.app.active_client.list_configmaps()
            self.app.call_from_thread(self._populate, items, None)
        except KubeError as e:
            self.app.call_from_thread(self._populate, [], str(e))

    def _populate(self, items: list[dict], error: str | None) -> None:
        status = self.query_one("#cm-status", Label)
        t = self.query_one("#cm-table", DataTable)
        t.clear()
        if error:
            status.update(f"[red]Error: {error}[/red]")
            return
        status.update(f"[green]{len(items)} configmap(s)[/green]")
        for cm in items:
            t.add_row(
                cm.get("namespace", ""),
                cm.get("name", ""),
                cm.get("keys", ""),
                cm.get("age", ""),
                key=f"{cm.get('namespace')}/{cm.get('name')}",
            )
        t.focus()

    def _selected(self) -> str | None:
        t = self.query_one("#cm-table", DataTable)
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
            data = self.app.active_client.inspect_configmap(name, ns)
            self.app.call_from_thread(self.app.push_screen, InspectModal(f"ConfigMap: {name}", data))
        except KubeError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    def action_delete_cm(self) -> None:
        key = self._selected()
        if not key:
            return
        _, _, name = key.partition("/")

        def confirm(ok: bool) -> None:
            if ok:
                self._do_delete(key)

        self.app.push_screen(ConfirmModal(f"Delete configmap '{name}'?"), confirm)

    @work(thread=True)
    def _do_delete(self, key: str) -> None:
        ns, _, name = key.partition("/")
        try:
            self.app.active_client.delete_configmap(name, ns)
            self.app.call_from_thread(self.app.notify, f"ConfigMap '{name}' deleted", severity="information")
            self.app.call_from_thread(self.load)
        except KubeError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")
