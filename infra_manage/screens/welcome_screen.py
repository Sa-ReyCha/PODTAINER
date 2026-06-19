from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import Screen
from textual.widgets import Button, Label, Static
from textual.containers import Center


_LOGO = """\
 ██████╗  ██████╗ ██████╗ ████████╗ █████╗ ██╗███╗   ██╗███████╗██████╗
 ██╔══██╗██╔═══██╗██╔══██╗╚══██╔══╝██╔══██╗██║████╗  ██║██╔════╝██╔══██╗
 ██████╔╝██║   ██║██║  ██║   ██║   ███████║██║██╔██╗ ██║█████╗  ██████╔╝
 ██╔═══╝ ██║   ██║██║  ██║   ██║   ██╔══██║██║██║╚██╗██║██╔══╝  ██╔══██╗
 ██║     ╚██████╔╝██████╔╝   ██║   ██║  ██║██║██║ ╚████║███████╗██║  ██║
 ╚═╝      ╚═════╝ ╚═════╝    ╚═╝   ╚═╝  ╚═╝╚═╝╚═╝  ╚═══╝╚══════╝╚═╝  ╚═╝"""


class WelcomeScreen(Screen):
    BINDINGS = [
        Binding("enter", "continue", "Continue"),
        Binding("q", "quit_app", "Quit"),
    ]

    def compose(self) -> ComposeResult:
        yield Static(_LOGO, id="welcome-logo")
        yield Label("Terminal UI for container infrastructure management", id="welcome-subtitle")
        yield Label("v0.1.0", id="welcome-version")
        with Center():
            yield Button("Get started →", id="btn-start", variant="primary")
        yield Label("Enter to continue  ·  q to quit", id="welcome-hint")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-start":
            self.action_continue()

    def action_continue(self) -> None:
        from infra_manage.screens.backend_select_screen import BackendSelectScreen
        self.app.push_screen(BackendSelectScreen())

    def action_quit_app(self) -> None:
        self.app.exit()
