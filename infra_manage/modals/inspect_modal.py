import json

from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Button, TextArea, Label
from textual.containers import Vertical, Horizontal


class InspectModal(ModalScreen):
    CSS = """
    InspectModal {
        align: center middle;
    }
    InspectModal > Vertical {
        width: 80%;
        height: 80%;
        border: heavy $primary;
        background: $surface;
        padding: 1 2;
    }
    InspectModal TextArea {
        height: 1fr;
    }
    InspectModal Label {
        padding-bottom: 1;
        text-style: bold;
    }
    InspectModal Horizontal {
        height: auto;
        align: center middle;
        padding-top: 1;
    }
    """

    def __init__(self, title: str, data: dict | None = None, text: str | None = None, language: str = "json"):
        super().__init__()
        self._title = title
        self._text = text if text is not None else json.dumps(data, indent=2, default=str)
        self._language = language

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label(self._title)
            yield TextArea(
                self._text,
                read_only=True,
                language=self._language,
            )
            with Horizontal():
                yield Button("Cerrar", id="close", variant="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss()

    def on_key(self, event) -> None:
        if event.key == "escape":
            self.dismiss()
