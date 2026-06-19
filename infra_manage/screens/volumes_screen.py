from textual.app import ComposeResult
from textual.binding import Binding
from textual.widget import Widget
from textual.widgets import DataTable, Label
from textual._work_decorator import work

from infra_manage.modals import ConfirmModal, CreateVolumeModal, InspectModal
from infra_manage.podman import PodmanError
from infra_manage.kubernetes import KubeError

_ClientError = (PodmanError, KubeError)


class VolumesScreen(Widget):
    BINDINGS = [
        Binding("n", "new_volume", "New volume"),
        Binding("delete", "remove_volume", "Delete"),
        Binding("P", "prune_volumes", "Prune unused"),
    ]

    def compose(self) -> ComposeResult:
        yield Label("Loading volumes...", id="volumes-status")
        yield DataTable(id="volumes-table", cursor_type="row")

    def on_mount(self) -> None:
        t = self.query_one("#volumes-table", DataTable)
        t.add_columns("Name", "Driver", "Mount point", "Created")
        self.load_volumes()

    def refresh_data(self) -> None:
        self.load_volumes()

    @work(thread=True)
    def load_volumes(self) -> None:
        try:
            volumes = self.app.active_client.list_volumes()
            self.app.call_from_thread(self._populate_table, volumes, None)
        except _ClientError as e:
            self.app.call_from_thread(self._populate_table, [], str(e))

    def _populate_table(self, volumes: list[dict], error: str | None) -> None:
        status = self.query_one("#volumes-status", Label)
        t = self.query_one("#volumes-table", DataTable)
        t.clear()

        if error:
            status.update(f"[red]Error: {error}[/red]")
            return

        status.update(f"[green]{len(volumes)} volume(s)[/green]")
        for v in volumes:
            name = v.get("Name", "")
            driver = v.get("Driver", "local")
            mountpoint = v.get("Mountpoint", "")
            if len(mountpoint) > 50:
                mountpoint = "..." + mountpoint[-47:]
            created = (v.get("CreatedAt") or "")[:10]
            t.add_row(name, driver, mountpoint, created, key=name)
        t.focus()

    def _selected_volume_name(self) -> str | None:
        t = self.query_one("#volumes-table", DataTable)
        if t.cursor_row < 0 or t.row_count == 0:
            return None
        row_key = t.coordinate_to_cell_key(t.cursor_coordinate).row_key.value
        return row_key

    # ── actions ───────────────────────────────────────────────────────────

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        name = str(event.row_key.value)
        self._do_inspect(name)

    def action_inspect_volume(self) -> None:
        name = self._selected_volume_name()
        if not name:
            return
        self._do_inspect(name)

    @work(thread=True)
    def _do_inspect(self, name: str) -> None:
        try:
            data = self.app.active_client.inspect_volume(name)
            self.app.call_from_thread(
                self.app.push_screen,
                InspectModal(f"Volume: {name}", data),
            )
        except _ClientError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    def action_new_volume(self) -> None:
        def handle_result(result: dict | None) -> None:
            if result:
                self._create_volume(result["name"], result["driver"], result["labels"])

        self.app.push_screen(CreateVolumeModal(), handle_result)

    @work(thread=True)
    def _create_volume(self, name: str, driver: str, labels: dict) -> None:
        try:
            self.app.active_client.create_volume(name, driver, labels)
            self.app.call_from_thread(
                self.app.notify, f"Volume '{name}' created", severity="information"
            )
            self.app.call_from_thread(self.load_volumes)
        except _ClientError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    def action_remove_volume(self) -> None:
        name = self._selected_volume_name()
        if not name:
            return

        def handle_confirm(confirmed: bool) -> None:
            if confirmed:
                self._do_remove_volume(name)

        self.app.push_screen(
            ConfirmModal(f"Delete volume '{name}'?\nAll data will be lost."),
            handle_confirm,
        )

    @work(thread=True)
    def _do_remove_volume(self, name: str) -> None:
        try:
            self.app.active_client.remove_volume(name)
            self.app.call_from_thread(
                self.app.notify, f"Volume '{name}' deleted", severity="information"
            )
            self.app.call_from_thread(self.load_volumes)
        except _ClientError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    def action_prune_volumes(self) -> None:
        def handle_confirm(confirmed: bool) -> None:
            if confirmed:
                self._do_prune()

        self.app.push_screen(
            ConfirmModal("Prune ALL unused volumes?\nThis action cannot be undone."),
            handle_confirm,
        )

    @work(thread=True)
    def _do_prune(self) -> None:
        try:
            out = self.app.active_client.prune_volumes()
            msg = out if out else "Prune complete (nothing to remove)"
            self.app.call_from_thread(self.app.notify, msg, severity="information")
            self.app.call_from_thread(self.load_volumes)
        except _ClientError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")
