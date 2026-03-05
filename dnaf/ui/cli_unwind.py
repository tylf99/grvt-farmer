from textual.app import ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Label, Button, Static, LoadingIndicator, Checkbox
from textual.containers import Vertical, Horizontal
import asyncio

class UnwindVerifyDialog(ModalScreen):
    CSS = """
    UnwindVerifyDialog {
        align: center middle;
    }
    #dialog {
        padding: 1;
        width: 60;
        height: auto;
        border: solid yellow;
        background: $surface;
    }
    .check-row {
        height: 1;
        margin-top: 1;
    }
    .status-ok { color: green; }
    .status-fail { color: red; }
    .status-pending { color: yellow; }
    
    #btn_confirm {
        margin-top: 2;
        width: 100%;
        background: green;
        color: black;
        display: none;
    }
    #btn_force {
        margin-top: 2;
        width: 100%;
        background: red;
        color: white;
        display: none;
    }
    #btn_cancel {
        margin-top: 1;
        width: 100%;
    }
    """

    def __init__(self, asset: str, grvt_client, ext_client):
        super().__init__()
        self.asset = asset
        self.grvt = grvt_client
        self.ext = ext_client
        self.grvt_status = "PENDING"
        self.ext_status = "PENDING"

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label(f"PRE-FLIGHT CHECK: {self.asset}", classes="title")
            
            with Horizontal(classes="check-row"):
                yield Label("GRVT API: ")
                yield Static("Checking...", id="grvt_health", classes="status-pending")
            
            with Horizontal(classes="check-row"):
                yield Label("Extended API: ")
                yield Static("Checking...", id="ext_health", classes="status-pending")
                
            yield LoadingIndicator(id="loading")
            
            with Horizontal(id="mode_selector"):
                yield Checkbox("Maker Only (FREE / Earn Rebates)", id="chk_maker", value=True)
            
            yield Button("CONFIRM UNWIND", id="btn_confirm", variant="success")
            yield Button("FORCE CLOSE (RISKY)", id="btn_force", variant="error")
            yield Button("Cancel", id="btn_cancel")

    async def on_mount(self) -> None:
        asyncio.create_task(self.run_checks())

    async def run_checks(self):
        # 1. Check GRVT
        try:
            # Simple probe: fetch ticker
            await self.grvt.get_ticker(f"{self.asset}_USDT_Perp")
            self.grvt_status = "OK"
            label = self.query_one("#grvt_health", Static)
            label.update("✅ ONLINE")
            label.set_class(True, "status-ok")
        except Exception as e:
            self.grvt_status = f"FAIL: {str(e)[:20]}"
            label = self.query_one("#grvt_health", Static)
            label.update(f"❌ OFFLINE")
            label.set_class(True, "status-fail")

        # 2. Check Extended
        try:
            # Simple probe: fetch ticker
            await self.ext.get_ticker(f"{self.asset}-USD")
            self.ext_status = "OK"
            label = self.query_one("#ext_health", Static)
            label.update("✅ ONLINE")
            label.set_class(True, "status-ok")
        except Exception as e:
            self.ext_status = f"FAIL: {str(e)[:20]}"
            label = self.query_one("#ext_health", Static)
            label.update(f"❌ OFFLINE")
            label.set_class(True, "status-fail")

        # Update Buttons
        self.query_one("#loading").display = False
        if self.grvt_status == "OK" and self.ext_status == "OK":
            self.query_one("#btn_confirm").display = True
        else:
            self.query_one("#btn_force").display = True

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn_cancel":
            self.dismiss(None)
        elif event.button.id in ["btn_confirm", "btn_force"]:
            # Return a dict instead of bool to pass options
            maker_mode = self.query_one("#chk_maker", Checkbox).value
            force = event.button.id == "btn_force"
            self.dismiss({
                "confirmed": True,
                "maker_mode": maker_mode,
                "force": force
            })

