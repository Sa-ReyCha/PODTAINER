from textual.app import ComposeResult
from textual.binding import Binding
from textual.widget import Widget
from textual.widgets import DataTable, Label
from textual._work_decorator import work

from infra_manage.modals import InspectModal
from infra_manage.kubernetes import KubeError


class IngressScreen(Widget):
    BINDINGS = [
        Binding("i", "inspect", "Inspect"),
    ]

    def compose(self) -> ComposeResult:
        yield Label("Loading ingress...", id="ingress-status")
        yield DataTable(id="ingress-table", cursor_type="row")

    def on_mount(self) -> None:
        t = self.query_one("#ingress-table", DataTable)
        t.add_columns("Namespace", "Name", "Class", "Hosts", "Address", "Ports", "Age")
        self.load()

    def refresh_data(self) -> None:
        self.load()

    @work(thread=True)
    def load(self) -> None:
        try:
            items = self.app.active_client.list_ingresses()
            self.app.call_from_thread(self._populate, items, None)
        except KubeError as e:
            self.app.call_from_thread(self._populate, [], str(e))

    def _populate(self, items: list[dict], error: str | None) -> None:
        status = self.query_one("#ingress-status", Label)
        t = self.query_one("#ingress-table", DataTable)
        t.clear()
        if error:
            status.update(f"[red]Error: {error}[/red]")
            return
        status.update(f"[green]{len(items)} ingress(es)[/green]")
        for ing in items:
            t.add_row(
                ing.get("namespace", ""),
                ing.get("name", ""),
                ing.get("class", ""),
                ing.get("hosts", ""),
                ing.get("address", ""),
                ing.get("ports", ""),
                ing.get("age", ""),
                key=f"{ing.get('namespace')}/{ing.get('name')}",
            )
        t.focus()

    def _selected(self) -> str | None:
        t = self.query_one("#ingress-table", DataTable)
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
            data = self.app.active_client.inspect_ingress(name, ns)
            self.app.call_from_thread(self.app.push_screen, InspectModal(f"Ingress: {name}", data))
        except KubeError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")
