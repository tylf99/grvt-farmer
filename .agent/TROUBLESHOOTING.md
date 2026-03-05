# Troubleshooting Guide

## Bot Crashes with TypeError (Funding)
**Symptoms**: The bot stops with a Traceback mentioning `float() argument must be a string or a real number, not 'dict'`.
**Cause**: GRVT Lite API integration returned a dictionary for funding rates, but legacy logic expected a float.
**Resolution**: Ensure `get_funding_rate` result is handled as a dict: `rate = f.get('rate')`.

## Missing Hedges on Partial Fills
**Symptoms**: A GRVT order fills partially, but the corresponding hedge on Extended (X10) is not sent, or is sent only once.
**Cause**: Internal `filled_size` counter was advancing before the hedge was confirmed.
**Resolution**: Check `cli_terminal.py`. The `filled_size = current_filled` line must be *after* the `COMPLETE` status update in the database.

## 401 Unauthorized in Logs
**Symptoms**: `Error 401: You need to authenticate prior to using this functionality`.
**Cause**: SDK HTTP session has lost or not yet acquired valid authentication cookies (Gravity cookie).
**Resolution**: Call `get_account_summary()` or another authenticated endpoint once initially to populate cookies. The bot has an `_ensure_stream_auth` mechanism for this.

## "err" Log for EXT Orders
**Symptoms**: Logs show `EXT Hedge Order Sent: err` despite the trade working.
**Cause**: X10 returns `id` for market orders, while SDK/Bot logic was looking for `order_id`.
**Resolution**: Logic now uses `res.get('order_id') or res.get('id')`.

## History Table Empty / Formatter Error
**Symptoms**: History tab shows "Failed to load history" or crashes.
**Cause**: `net_delta` in the `trades` table being `NULL` for legacy trades.
**Resolution**: Use safe formatting: `t.get('net_delta') or 0.0` before passing to a f-string formatter.
