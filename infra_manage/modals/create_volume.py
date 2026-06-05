from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label
from textual.containers import Vertical, Horizontal


class CreateVolumeModal(ModalScreen[dict | None]):
    CSS = """
    CreateVolumeModal {
        align: center middle;
    }
    CreateVolumeModal > Vertical {
        width: 60;
        height: auto;
        border: heavy $success;
        background: $surface;
        padding: 2 3;
    }
    CreateVolumeModal Label {
        padding-bottom: 1;
    }
    CreateVolumeModal Input {
        margin-bottom: 1;
    }
    CreateVolumeModal .hint {
        color: $text-muted;
        padding-bottom: 1;
    }
    CreateVolumeModal Horizontal {
        height: auto;
        align: center middle;
        gap: 2;
        padding-top: 1;
    }
    """

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Label("Crear Volumen")
            yield Label("Nombre:")
            yield Input(placeholder="mi-volumen", id="name")
            yield Label("Driver (default: local):")
            yield Input(placeholder="local", id="driver", value="local")
            yield Label("Labels (ej: env=prod,app=web):")
            yield Label("Dejar vacío si no se necesitan", classes="hint")
            yield Input(placeholder="clave=valor,clave2=valor2", id="labels")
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

        driver = self.query_one("#driver", Input).value.strip() or "local"
        labels_raw = self.query_one("#labels", Input).value.strip()
        labels = {}
        for part in labels_raw.split(","):
            if "=" in part:
                k, _, v = part.partition("=")
                labels[k.strip()] = v.strip()

        self.dismiss({"name": name, "driver": driver, "labels": labels})

    def on_key(self, event) -> None:
        if event.key == "escape":
            self.dismiss(None)
