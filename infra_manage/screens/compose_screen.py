from textual.app import ComposeResult
from textual.binding import Binding
from textual.widget import Widget
from textual.widgets import DataTable, Label
from textual._work_decorator import work

from infra_manage.modals import ConfirmModal, InspectModal
from infra_manage.podman import PodmanError


class ComposeScreen(Widget):
    BINDINGS = [
        Binding("u", "compose_up",      "Up"),
        Binding("d", "compose_down",    "Down"),
        Binding("s", "compose_start",   "Start"),
        Binding("S", "compose_stop",    "Stop"),
        Binding("R", "compose_restart", "Restart"),
        Binding("p", "compose_pull",    "Pull"),
        Binding("l", "compose_logs",    "Logs"),
        Binding("f", "show_file",       "View file"),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._projects: dict[str, dict] = {}

    def compose(self) -> ComposeResult:
        yield Label("Loading compose projects...", id="compose-status")
        yield DataTable(id="compose-table", cursor_type="row")

    def on_mount(self) -> None:
        t = self.query_one("#compose-table", DataTable)
        t.add_columns("Project", "Services", "Running", "Compose file")
        self.load_projects()

    def refresh_data(self) -> None:
        self.load_projects()

    @work(thread=True)
    def load_projects(self) -> None:
        try:
            containers = self.app.client.list_all_containers()
            projects: dict[str, dict] = {}
            for ct in containers:
                labels = ct.get("Labels") or {}
                proj = labels.get("com.docker.compose.project")
                if not proj:
                    continue
                if proj not in projects:
                    projects[proj] = {
                        "file": labels.get("com.docker.compose.project.config_files", "?"),
                        "dir":  labels.get("com.docker.compose.project.working_dir", "?"),
                        "total": 0,
                        "running": 0,
                    }
                projects[proj]["total"] += 1
                if (ct.get("State") or "").lower() == "running":
                    projects[proj]["running"] += 1
            self._projects = projects
            self.app.call_from_thread(self._populate_table, projects, None)
        except PodmanError as e:
            self.app.call_from_thread(self._populate_table, {}, str(e))

    def _populate_table(self, projects: dict, error: str | None) -> None:
        status = self.query_one("#compose-status", Label)
        t = self.query_one("#compose-table", DataTable)
        t.clear()

        if error:
            status.update(f"[red]Error: {error}[/red]")
            return

        status.update(f"[green]{len(projects)} compose project(s)[/green]")
        for name, info in projects.items():
            running = info["running"]
            total = info["total"]
            color = "green" if running == total else ("yellow" if running > 0 else "red")
            t.add_row(
                name,
                str(total),
                f"[{color}]{running}/{total}[/{color}]",
                info["file"],
                key=name,
            )
        t.focus()

    def _selected_project(self) -> tuple[str, dict] | None:
        t = self.query_one("#compose-table", DataTable)
        if t.cursor_row < 0 or t.row_count == 0:
            return None
        name = t.coordinate_to_cell_key(t.cursor_coordinate).row_key.value
        info = self._projects.get(name)
        if not info:
            return None
        return name, info

    # ── Enter → ver archivo ───────────────────────────────────────────────

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        name = str(event.row_key.value)
        info = self._projects.get(name)
        if info:
            self._open_file(name, info["file"])

    # ── acciones compose ──────────────────────────────────────────────────

    def action_compose_up(self) -> None:
        result = self._selected_project()
        if result:
            name, info = result
            self._run_compose_action(name, info, "up")

    def action_compose_down(self) -> None:
        result = self._selected_project()
        if not result:
            return
        name, info = result

        def handle(confirmed: bool) -> None:
            if confirmed:
                self._run_compose_action(name, info, "down")

        self.app.push_screen(
            ConfirmModal(f"Down '{name}'?\nContainers and networks will be removed."),
            handle,
        )

    def action_compose_start(self) -> None:
        result = self._selected_project()
        if result:
            name, info = result
            self._run_compose_action(name, info, "start")

    def action_compose_stop(self) -> None:
        result = self._selected_project()
        if result:
            name, info = result
            self._run_compose_action(name, info, "stop")

    def action_compose_restart(self) -> None:
        result = self._selected_project()
        if result:
            name, info = result
            self._run_compose_action(name, info, "restart")

    def action_compose_pull(self) -> None:
        result = self._selected_project()
        if result:
            name, info = result
            self.app.notify(f"Pulling '{name}'... (this may take a while)", severity="information")
            self._run_compose_action(name, info, "pull")

    def action_compose_logs(self) -> None:
        result = self._selected_project()
        if result:
            name, info = result
            self._fetch_logs(name, info)

    def action_show_file(self) -> None:
        result = self._selected_project()
        if result:
            name, info = result
            self._open_file(name, info["file"])

    # ── workers ───────────────────────────────────────────────────────────

    @work(thread=True)
    def _run_compose_action(self, name: str, info: dict, action: str) -> None:
        try:
            fn = {
                "up":      self.app.client.compose_up,
                "down":    self.app.client.compose_down,
                "start":   self.app.client.compose_start,
                "stop":    self.app.client.compose_stop,
                "restart": self.app.client.compose_restart,
                "pull":    self.app.client.compose_pull,
            }[action]
            fn(info["dir"], info["file"])
            self.app.call_from_thread(
                self.app.notify,
                f"'{name}': {action} OK",
                severity="information",
            )
            self.app.call_from_thread(self.load_projects)
        except PodmanError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    @work(thread=True)
    def _fetch_logs(self, name: str, info: dict) -> None:
        try:
            text = self.app.client.compose_logs(info["dir"], info["file"])
            self.app.call_from_thread(
                self.app.push_screen,
                InspectModal(f"Compose logs: {name}", text=text or "(no logs)"),
            )
        except PodmanError as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")

    @work(thread=True)
    def _open_file(self, name: str, filepath: str) -> None:
        try:
            with open(filepath) as f:
                content = f.read()
            self.app.call_from_thread(
                self.app.push_screen,
                InspectModal(f"Compose: {name}", text=content, language="yaml"),
            )
        except Exception as e:
            self.app.call_from_thread(self.app.notify, str(e), severity="error")
