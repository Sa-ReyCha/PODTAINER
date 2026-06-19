from textual.app import ComposeResult
from textual.binding import Binding
from textual.widget import Widget
from textual.widgets import DataTable, Input, Label
from textual._work_decorator import work

from infra_manage.modals import ConfirmModal, ContainerLogsModal
from infra_manage.podman import PodmanError
from infra_manage.kubernetes import KubeError

_ClientError = (PodmanError, KubeError)


class ContainersScreen(Widget):
    BINDINGS = [
        Binding("s", "start_container", "Start"),
        Binding("S", "stop_container", "Stop"),
        Binding("R", "restart_container", "Restart"),
        Binding("delete", "remove_container", "Delete"),
        Binding("e", "exec_container", "Exec"),
        Binding("f", "focus_filter", "Filter"),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._all_containers: list[dict] = []
        self._filter_pod: str = ""

    def compose(self) -> ComposeResult:
        yield Input(placeholder="Filter by pod (Enter to apply, Esc to clear)...", id="pod-filter")
        yield Label("Loading containers...", id="containers-status")
        yield DataTable(id="containers-table", cursor_type="row")

    def on_mount(self) -> None:
        t = self.query_one("#containers-table", DataTable)
        t.add_columns("Name", "Pod", "State", "Image", "ID")
        self.load_containers()

    def refresh_data(self) -> None:
        self.load_containers()

    def filter_by_pod(self, pod_name: str) -> None:
        self._filter_pod = pod_name
        self.query_one("#pod-filter", Input).value = pod_name
        self._apply_filter()

    @work(thread=True)
    def load_containers(self) -> None:
        try:
            containers = self.app.active_client.list_all_containers()
            self._all_containers = containers
            self.app.call_from_thread(self._populate_table, containers, None)
        except _ClientError as e:
            self.app.call_from_thread(self._populate_table, [], str(e))

    def _apply_filter(self) -> None:
        if self._filter_pod:
            filtered = [
                c for c in self._all_containers
                if self._filter_pod.lower() in (c.get("PodName") or c.get("Pod") or "").lower()
            ]
        else:
            filtered = self._all_containers
        self._populate_table(filtered, None)

    def _populate_table(self, containers: list[dict], error: str | None) -> None:
        status = self.query_one("#containers-status", Label)
        t = self.query_one("#containers-table", DataTable)
        t.clear()

        if error:
            status.update(f"[red]Error: {error}[/red]")
            return

        status.update(f"[green]{len(containers)} container(s)[/green]")
        for c in containers:
            names = c.get("Names", [""])
            name = names[0] if isinstance(names, list) and names else str(names)
            name = name.lstrip("/")
            pod = c.get("PodName") or c.get("Pod") or "—"
            state = c.get("State") or c.get("Status") or ""
            image = c.get("Image", "")
            if len(image) > 40:
                image = image[-37:] + "..."
            cid = (c.get("Id") or "")[:12]
            t.add_row(name, pod, state, image, cid, key=c.get("Id", name))
        t.focus()

    def _selected_container(self) -> tuple[str, str] | None:
        t = self.query_one("#containers-table", DataTable)
        if t.cursor_row < 0 or t.row_count == 0:
            return None
        row_key = t.coordinate_to_cell_key(t.cursor_coordinate).row_key.value
        try:
            name_cell = t.get_row(row_key)[0]
            return row_key, str(name_cell)
        except Exception:
            return row_key, row_key

    # ── actions ───────────────────────────────────────────────────────────

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        cid = str(event.row_key.value)
        try:
            name_cell = event.data_table.get_row(event.row_key)[0]
            name = str(name_cell)
        except Exception:
            name = cid
        self._fetch_logs(cid, name)

    @work(thread=True)
    def _fetch_logs(self, cid: str, name: str) -> None:
        self.app.call_from_thread(
            self.app.push_screen,
            ContainerLogsModal(name, cid),
        )

    def action_start_container(self) -> None:
        result = self._selected_container()
        if result:
            cid, name = result
            self._run_action(cid, name, "start")

    def action_stop_container(self) -> None:
        result = self._selected_container()
        if result:
            cid, name = result
            self._run_action(cid, name, "stop")

    def action_restart_container(self) -> None:
        result = self._selected_container()
        if result:
            cid, name = result
            self._run_action(cid, name, "restart")

    @work(thread=True)
    def _run_action(self, cid: str, name: str, action: str) -> None:
        try:
            fn = {
                "start":   self.app.active_client.start_container,
                "stop":    self.app.active_client.stop_container,
                "restart": self.app.active_client.restart_container,
            }[action]
            fn(cid)
            self.app.call_from_thread(
                self.app.notify, f"'{name}': {action} OK", severity="information"
            )
            self.app.call_from_thread(self.load_containers)
        except _ClientError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    def action_remove_container(self) -> None:
        result = self._selected_container()
        if not result:
            return
        cid, name = result

        def handle_confirm(confirmed: bool) -> None:
            if confirmed:
                self._do_remove(cid, name)

        self.app.push_screen(
            ConfirmModal(f"Delete container '{name}'?"),
            handle_confirm,
        )

    @work(thread=True)
    def _do_remove(self, cid: str, name: str) -> None:
        try:
            self.app.active_client.remove_container(cid, force=True)
            self.app.call_from_thread(
                self.app.notify, f"'{name}' deleted", severity="information"
            )
            self.app.call_from_thread(self.load_containers)
        except _ClientError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    def action_exec_container(self) -> None:
        result = self._selected_container()
        if result:
            cid, name = result
            try:
                self.app.active_client.exec_container(cid)
                self.app.notify(f"Opening terminal for '{name}'", severity="information")
            except Exception as e:
                self.app.notify(str(e), severity="error")

    def action_focus_filter(self) -> None:
        self.query_one("#pod-filter", Input).focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._filter_pod = event.value.strip()
        self._apply_filter()
        self.query_one("#containers-table", DataTable).focus()

    def on_key(self, event) -> None:
        inp = self.query_one("#pod-filter", Input)
        if event.key == "escape" and inp.has_focus:
            inp.value = ""
            self._filter_pod = ""
            self._apply_filter()
            self.query_one("#containers-table", DataTable).focus()
