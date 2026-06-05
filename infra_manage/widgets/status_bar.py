from datetime import datetime

from textual.reactive import reactive
from textual.widgets import Static


class StatusBar(Static):
    last_refresh: reactive[str] = reactive("—")

    def render(self) -> str:
        return f" Último refresh: {self.last_refresh}   r=Refresh  q=Salir  1-3=Tabs  ?=Ayuda"

    def update_time(self) -> None:
        self.last_refresh = datetime.now().strftime("%H:%M:%S")
