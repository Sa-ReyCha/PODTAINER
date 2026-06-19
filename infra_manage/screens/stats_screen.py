from textual.app import ComposeResult
from textual.binding import Binding
from textual.widget import Widget
from textual.widgets import DataTable, Label
from textual._work_decorator import work

from infra_manage.podman import PodmanError
from infra_manage.kubernetes import KubeError

_ClientError = (PodmanError, KubeError)


class StatsScreen(Widget):
    BINDINGS = [
        Binding("r", "refresh_stats", "Refresh", show=False),
    ]

    def compose(self) -> ComposeResult:
        yield Label("Loading stats... (auto-refresh 5s)", id="stats-status")
        yield DataTable(id="stats-table", cursor_type="row")

    def on_mount(self) -> None:
        t = self.query_one("#stats-table", DataTable)
        t.add_columns("Container", "CPU %", "Mem usage", "Mem %", "Net I/O", "Block I/O", "PIDs")
        self.load_stats()
        self.set_interval(5, self.load_stats)

    def refresh_data(self) -> None:
        self.load_stats()

    def action_refresh_stats(self) -> None:
        self.load_stats()

    @work(thread=True)
    def load_stats(self) -> None:
        try:
            stats = self.app.active_client.container_stats()
            self.app.call_from_thread(self._populate_table, stats, None)
        except _ClientError as e:
            self.app.call_from_thread(self._populate_table, [], str(e))

    def _populate_table(self, stats: list[dict], error: str | None) -> None:
        status = self.query_one("#stats-status", Label)
        t = self.query_one("#stats-table", DataTable)

        from datetime import datetime
        ts = datetime.now().strftime("%H:%M:%S")

        if error:
            status.update(f"[red]Error: {error}[/red]")
            return

        # preserve cursor position
        cursor_row = t.cursor_row
        t.clear()

        running = [s for s in stats if s.get("cpu_percent", "0.00%") != "0.00%"
                   or s.get("pids", "0") not in ("0", "")]

        status.update(
            f"[green]{len(running)} running[/green] / {len(stats)} total"
            f"  —  updated {ts}  (auto 5s)"
        )

        for s in stats:
            name = s.get("name", s.get("id", "?"))
            cpu = s.get("cpu_percent", "—")
            mem_usage = s.get("mem_usage", "—")
            mem_pct = s.get("mem_percent", "—")
            net = s.get("net_io", "—")
            block = s.get("block_io", "—")
            pids = s.get("pids", "—")

            # color cpu: green <5%, yellow <50%, red >=50%
            try:
                cpu_val = float(cpu.rstrip("%"))
                if cpu_val >= 50:
                    cpu_display = f"[red]{cpu}[/red]"
                elif cpu_val >= 5:
                    cpu_display = f"[yellow]{cpu}[/yellow]"
                else:
                    cpu_display = cpu
            except ValueError:
                cpu_display = cpu

            # color mem: green <50%, yellow <80%, red >=80%
            try:
                mem_val = float(mem_pct.rstrip("%"))
                if mem_val >= 80:
                    mem_pct_display = f"[red]{mem_pct}[/red]"
                elif mem_val >= 50:
                    mem_pct_display = f"[yellow]{mem_pct}[/yellow]"
                else:
                    mem_pct_display = mem_pct
            except ValueError:
                mem_pct_display = mem_pct

            t.add_row(name, cpu_display, mem_usage, mem_pct_display, net, block, pids)

        # restore cursor
        if t.row_count > 0:
            t.move_cursor(row=min(cursor_row, t.row_count - 1))
            t.focus()
