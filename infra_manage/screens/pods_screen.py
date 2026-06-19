from textual.app import ComposeResult
from textual.binding import Binding
from textual.message import Message
from textual.widget import Widget
from textual.widgets import DataTable, Label
from textual._work_decorator import work

from infra_manage.modals import ConfirmModal, CreatePodModal, InspectModal
from infra_manage.podman import PodmanError
from infra_manage.kubernetes import KubeError

_ClientError = (PodmanError, KubeError)


class PodsScreen(Widget):
    BINDINGS = [
        Binding("s", "start_pod", "Start"),
        Binding("S", "stop_pod", "Stop"),
        Binding("r", "restart_pod", "Restart"),
        Binding("k", "kill_pod", "Kill"),
        Binding("p", "toggle_pause", "Pause/Resume"),
        Binding("c", "view_containers", "Containers"),
        Binding("n", "new_pod", "New pod"),
        Binding("delete", "remove_pod", "Delete"),
    ]

    class SwitchToContainers(Message):
        def __init__(self, pod_name: str):
            super().__init__()
            self.pod_name = pod_name

    def compose(self) -> ComposeResult:
        yield Label("Loading pods...", id="pods-status")
        yield DataTable(id="pods-table", cursor_type="row")

    def on_mount(self) -> None:
        t = self.query_one("#pods-table", DataTable)
        t.add_columns("Name", "State", "Containers", "Created", "ID")
        self.load_pods()

    def refresh_data(self) -> None:
        self.load_pods()

    @work(thread=True)
    def load_pods(self) -> None:
        try:
            pods = self.app.active_client.list_pods()
            self.app.call_from_thread(self._populate_table, pods, None)
        except _ClientError as e:
            self.app.call_from_thread(self._populate_table, [], str(e))

    def _populate_table(self, pods: list[dict], error: str | None) -> None:
        status = self.query_one("#pods-status", Label)
        t = self.query_one("#pods-table", DataTable)
        t.clear()

        if error:
            status.update(f"[red]Error: {error}[/red]")
            return

        status.update(f"[green]{len(pods)} pod(s)[/green]")
        for p in pods:
            name = p.get("Name", "")
            state = p.get("Status", "")
            num = str(p.get("NumContainers", 0))
            created = (p.get("Created") or "")[:10]
            pod_id = (p.get("Id") or "")[:12]
            t.add_row(name, state, num, created, pod_id, key=name)
        t.focus()

    def _selected_pod_name(self) -> str | None:
        t = self.query_one("#pods-table", DataTable)
        if t.cursor_row < 0 or t.row_count == 0:
            return None
        row_key = t.coordinate_to_cell_key(t.cursor_coordinate).row_key.value
        return row_key

    # ── actions ───────────────────────────────────────────────────────────

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        name = str(event.row_key.value)
        self._do_inspect(name)

    def action_inspect_pod(self) -> None:
        name = self._selected_pod_name()
        if not name:
            return
        self._do_inspect(name)

    @work(thread=True)
    def _do_inspect(self, name: str) -> None:
        try:
            data = self.app.active_client.inspect_pod(name)
            self.app.call_from_thread(
                self.app.push_screen,
                InspectModal(f"Pod: {name}", data),
            )
        except _ClientError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    def action_start_pod(self) -> None:
        name = self._selected_pod_name()
        if name:
            self._run_pod_action(name, "start")

    def action_stop_pod(self) -> None:
        name = self._selected_pod_name()
        if name:
            self._run_pod_action(name, "stop")

    def action_restart_pod(self) -> None:
        name = self._selected_pod_name()
        if name:
            self._run_pod_action(name, "restart")

    def action_kill_pod(self) -> None:
        name = self._selected_pod_name()
        if name:
            self._run_pod_action(name, "kill")

    def action_toggle_pause(self) -> None:
        name = self._selected_pod_name()
        if not name:
            return
        t = self.query_one("#pods-table", DataTable)
        try:
            status_cell = t.get_cell(name, t.columns[1].key)
            is_paused = "pause" in str(status_cell).lower()
        except Exception:
            is_paused = False
        action = "unpause" if is_paused else "pause"
        self._run_pod_action(name, action)

    @work(thread=True)
    def _run_pod_action(self, name: str, action: str) -> None:
        try:
            client = self.app.active_client
            fn = {
                "start": client.start_pod,
                "stop": client.stop_pod,
                "restart": client.restart_pod,
                "kill": client.kill_pod,
                "pause": client.pause_pod,
                "unpause": client.unpause_pod,
            }[action]
            fn(name)
            self.app.call_from_thread(
                self.app.notify, f"Pod '{name}': {action} OK", severity="information"
            )
            self.app.call_from_thread(self.load_pods)
        except _ClientError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    def action_view_containers(self) -> None:
        name = self._selected_pod_name()
        if name:
            self.post_message(self.SwitchToContainers(name))

    def action_new_pod(self) -> None:
        def handle_result(result: dict | None) -> None:
            if result:
                self._create_pod(result["name"], result["ports"])

        self.app.push_screen(CreatePodModal(), handle_result)

    @work(thread=True)
    def _create_pod(self, name: str, ports: list[str]) -> None:
        try:
            self.app.active_client.create_pod(name, ports)
            self.app.call_from_thread(
                self.app.notify, f"Pod '{name}' created", severity="information"
            )
            self.app.call_from_thread(self.load_pods)
        except _ClientError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    def action_remove_pod(self) -> None:
        name = self._selected_pod_name()
        if not name:
            return

        def handle_confirm(confirmed: bool) -> None:
            if confirmed:
                self._do_remove_pod(name)

        self.app.push_screen(
            ConfirmModal(f"Delete pod '{name}'?\nThis action cannot be undone."),
            handle_confirm,
        )

    @work(thread=True)
    def _do_remove_pod(self, name: str) -> None:
        try:
            self.app.active_client.remove_pod(name, force=True)
            self.app.call_from_thread(
                self.app.notify, f"Pod '{name}' deleted", severity="information"
            )
            self.app.call_from_thread(self.load_pods)
        except _ClientError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")
