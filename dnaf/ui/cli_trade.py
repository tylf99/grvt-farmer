from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Label, Input, Button, Static
from textual.containers import Grid, Vertical, Horizontal

class TradeDialog(ModalScreen):
    CSS = """
    TradeDialog {
        align: center middle;
    }
    #dialog {
        padding: 1;
        width: 60;
        height: auto;
        border: solid green;
        background: $surface;
    }
    .input-label {
        margin-top: 1;
    }
    #btn_submit {
        margin-top: 2;
        width: 100%;
        background: green;
        color: black;
    }
    #btn_cancel {
        margin-top: 1;
        width: 100%;
        background: red;
        color: white;
    }
    """

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label("OPEN NEW POSITION", classes="title")
            
            yield Label("Asset (e.g. ETH):", classes="input-label")
            yield Input(placeholder="ETH", id="input_asset")
            
            yield Label("Size (USDT):", classes="input-label")
            yield Input(placeholder="100", id="input_size", type="number")
            
            yield Button("EXECUTE TRADE", id="btn_submit", variant="success")
            yield Button("Cancel", id="btn_cancel", variant="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn_cancel":
            self.dismiss(None)
        elif event.button.id == "btn_submit":
            asset = self.query_one("#input_asset", Input).value.upper()
            size_str = self.query_one("#input_size", Input).value
            try:
                size_usd = float(size_str)
                self.dismiss({"asset": asset, "size_usd": size_usd})
            except ValueError:
                self.notify("Invalid Size", severity="error")
