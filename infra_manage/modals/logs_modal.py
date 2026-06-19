from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Button, Label, Log
from textual.containers import Vertical, Horizontal
from textual._work_decorator import work

from infra_manage.podman import PodmanError
from infra_manage.kubernetes import KubeError

_ClientError = (PodmanError, KubeError)


class ContainerLogsModal(ModalScreen):
    CSS = """
    ContainerLogsModal {
        align: center middle;
    }
    ContainerLogsModal > Vertical {
        width: 90%;
        height: 85%;
        border: heavy $primary;
        background: $surface;
        padding: 1 2;
    }
    ContainerLogsModal Log {
        height: 1fr;
    }
    ContainerLogsModal Label {
        padding-bottom: 1;
        text-style: bold;
    }
    ContainerLogsModal .footer-row {
        height: auto;
        align: center middle;
        padding-top: 1;
    }
    ContainerLogsModal .refresh-label {
        color: $text-muted;
        padding-right: 2;
        text-style: italic;
    }
    """

    def __init__(self, container_name: str, cid: str):
        super().__init__()
        self._container_name = container_name
        self._cid = cid
        self._last_lines: list[str] = []

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label(f"Logs: {self._container_name}  [dim](auto-refresh 3s)[/dim]")
            yield Log(id="log-view", highlight=True)
            with Horizontal(classes="footer-row"):
                yield Label("", id="refresh-status", classes="refresh-label")
                yield Button("Close", id="close", variant="primary")

    def on_mount(self) -> None:
        self._fetch_logs()
        self.set_interval(3, self._fetch_logs)

    @work(thread=True)
    def _fetch_logs(self) -> None:
        try:
            text = self.app.active_client.container_logs(self._cid, tail=200)
            new_lines = text.splitlines() if text else []
            self.app.call_from_thread(self._update_log, new_lines, None)
        except _ClientError as e:
            self.app.call_from_thread(self._update_log, None, str(e))

    def _update_log(self, lines: list[str] | None, error: str | None) -> None:
        from datetime import datetime
        status = self.query_one("#refresh-status", Label)

        if error:
            status.update(f"[red]Error: {error}[/red]")
            return

        # only re-render if content changed
        if lines == self._last_lines:
            status.update(f"[dim]no changes — {datetime.now().strftime('%H:%M:%S')}[/dim]")
            return

        log = self.query_one("#log-view", Log)
        log.clear()
        for line in (lines or []):
            log.write_line(line)

        self._last_lines = lines or []
        status.update(f"[green]updated — {datetime.now().strftime('%H:%M:%S')}[/green]")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss()

    def on_key(self, event) -> None:
        if event.key == "escape":
            self.dismiss()
