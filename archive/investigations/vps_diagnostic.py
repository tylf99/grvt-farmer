from textual.app import App, ComposeResult
from textual.widgets import DataTable
import asyncio

class DiagnosticApp(App):
    async def on_mount(self) -> None:
        table = self.query_one(DataTable)
        table.add_columns("Asset", "Status")
        row_key = table.add_row("BTC", "Safe", key="btc_row")
        
        # Test 1: Faulty logic (Expect AttributeError if it fails)
        print("\n--- TEST 1: Current Faulty Logic ---")
        try:
            row = table.get_row("btc_row")
            print(f"get_row('btc_row') returned type: {type(row)}")
            # Try to access .styles (The bug)
            row.styles.color = "green"
            print("❌ TEST 1 Unexpectedly Passed (Styles exists?)")
        except AttributeError as e:
            print(f"✅ TEST 1 Failed as expected: {e}")
        except Exception as e:
            print(f"⚠️ TEST 1 Unknown Error: {e}")

        # Test 2: Proposed Fix (Rich Markup)
        print("\n--- TEST 2: Proposed Fix (Markup) ---")
        try:
            table.update_cell("btc_row", "Asset", "[green]BTC[/green]")
            print("✅ TEST 2 Passed (Markup used)")
        except Exception as e:
            print(f"❌ TEST 2 Failed: {e}")

        # Test 3: Alternative (Row Styling if possible)
        print("\n--- TEST 3: Row Index Styling ---")
        try:
            # Some versions use direct index access on rows proxy
            # But update_cell is the safest.
            pass
        except:
             pass

        print("\nDIAGNOSTIC COMPLETE. Exiting in 1s...")
        await asyncio.sleep(1)
        self.exit()

    def compose(self) -> ComposeResult:
        yield DataTable()

if __name__ == "__main__":
    DiagnosticApp().run()
