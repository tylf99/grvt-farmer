# Production Debugging Log - Jan 19, 2026

## Issue: Funding Rate TypeError (Dictionary vs Float)
- **Status**: Fixed
- **Detection**: Bot crashed with `TypeError: float() argument must be a string or a real number, not 'dict'` in `cli_terminal.py` and `optimizer.py`.
- **Root Cause**: Transition to GRVT "Lite" Comparison API changed `get_funding_rate` return type from a simple float to a dictionary containing `rate` and `interval`.
- **Fix**: Updated all consumers (TUI display, Market Optimizer, Trade Analysis) to extract `rate` and `interval` from the dictionary and normalize to 1-hour equivalent.

## Issue: History Table NoneType Formatting Error
- **Status**: Fixed
- **Detection**: `Failed to load history: unsupported format string passed to NoneType.__format__`
- **Root Cause**: Older trades in the database had `net_delta` as `NULL`. The TUI was attempting to format this `None` value as a float (`:.4f`).
- **Fix**: Implemented safe dictionary access with defaults in `cli_terminal.py`: `net_delta = t.get('net_delta') or 0.0`.

## Issue: Hedge Synchronization Failure (Skipped Fills)
- **Status**: Fixed
- **Detection**: Partial fill (1900) hedged, but subsequent full fill (43100) was not hedged despite GRVT order completing.
- **Root Cause**: `filled_size` tracking variable was updated *before* the hedge confirmation. If an error occurred or the loop terminated early (misinterpreting order status), the bot "forgot" the missing delta.
- **Fix**: Moved `filled_size` update to *after* successful hedge confirmation. If hedge fails, the delta remains "unhedged" in the tracker and is retried on the next poll.

## Issue: TradeLogger Context Manager Error
- **Status**: Fixed
- **Detection**: `Unwind Logic Failed: 'TradeLogger' object does not support the asynchronous context manager protocol`
- **Root Cause**: Attempted to use `async with self.db as conn:` in `cli_terminal.py` for a manual SQL update, but `TradeLogger` is not designed as a context manager.
- **Fix**: Added `finalize_unwind` method to `TradeLogger` in `dnaf/storage/db.py` to encapsulate the SQL logic safely.

## Issue: Confusing "err" Log for X10 IDs
- **Status**: Fixed
- **Detection**: `EXT Hedge Order Sent: err` even though order was successful.
- **Root Cause**: X10 market orders use `id` in the JSON response instead of `order_id`.
- **Fix**: Updated logging to check both fields: `res_e.get('order_id') or res_e.get('id', 'unknown')`.
