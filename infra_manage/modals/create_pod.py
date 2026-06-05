from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label
from textual.containers import Vertical, Horizontal


class CreatePodModal(ModalScreen[dict | None]):
    CSS = """
    CreatePodModal {
        align: center middle;
    }
    CreatePodModal > Vertical {
        width: 60;
        height: auto;
        border: heavy $success;
        background: $surface;
        padding: 2 3;
    }
    CreatePodModal Label {
        padding-bottom: 1;
    }
    CreatePodModal Input {
        margin-bottom: 1;
    }
    CreatePodModal .hint {
        color: $text-muted;
        padding-bottom: 1;
    }
    CreatePodModal Horizontal {
        height: auto;
        align: center middle;
        gap: 2;
        padding-top: 1;
    }
    """

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("Crear Pod", id="title")
            yield Label("Nombre:")
            yield Input(placeholder="mi-pod", id="name")
            yield Label("Puertos (uno por línea, ej: 8080:80):")
            yield Label("Dejar vacío si no se necesitan puertos", classes="hint")
            yield Input(placeholder="8080:80", id="ports")
            with Horizontal():
                yield Button("Crear", id="create", variant="success")
                yield Button("Cancelar", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.dismiss(None)
            return

        name = self.query_one("#name", Input).value.strip()
        if not name:
            self.query_one("#name", Input).border_title = "¡Nombre requerido!"
            return

        ports_raw = self.query_one("#ports", Input).value.strip()
        ports = [p.strip() for p in ports_raw.replace(",", "\n").splitlines() if p.strip()]

        self.dismiss({"name": name, "ports": ports})

    def on_key(self, event) -> None:
        if event.key == "escape":
            self.dismiss(None)
