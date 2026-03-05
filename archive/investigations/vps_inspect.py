from textual.widgets import DataTable
import inspect

def diag():
    print(f"Textual DataTable Diagnostic")
    print(f"DataTable members: {[m[0] for m in inspect.getmembers(DataTable) if not m[0].startswith('_')]}")
    
    # Try to see if get_row exists and what it returns conceptually
    # (We can't easily instantiate a Widget without an App but we can check the signature)
    try:
        sig = inspect.signature(DataTable.get_row)
        print(f"DataTable.get_row signature: {sig}")
    except Exception as e:
        print(f"Error checking get_row: {e}")

if __name__ == "__main__":
    diag()
