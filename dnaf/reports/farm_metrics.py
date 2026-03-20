import asyncio
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from dnaf.connectors.extended_client import ExtendedClient
from dnaf.connectors.grvt_client import GRVTClient


STARTING_EQUITY = 2524.46
GRVT_POINT_MAP = {
    "Jan 13 - Jan 19": 0.10,
    "Jan 20 - Jan 26": 0.04,
    "Jan 27 - Feb 02": 0.30,
    "Feb 03 - Feb 09": 0.18,
    "Feb 10 - Feb 16": 0.52,
    "Feb 17 - Feb 23": 1.23,
    "Feb 24 - Mar 02": 0.88,
    "Mar 03 - Mar 09": 0.91,
    "Mar 10 - Mar 16": 0.66,
}
EXT_POINT_MAP = {
    "Jan 13 - Jan 19": 0.0,
    "Jan 20 - Jan 26": 0.0,
    "Jan 27 - Feb 02": 0.2,
    "Feb 03 - Feb 09": 2.2,
    "Feb 10 - Feb 16": 4.4,
    "Feb 17 - Feb 23": 8.3,
    "Feb 24 - Mar 02": 20.0,
    "Mar 03 - Mar 09": 15.9,
    "Mar 10 - Mar 16": 16.5,
}
FARM_START = datetime(2026, 1, 13, tzinfo=timezone.utc)


def _utc_dt(year: int, month: int, day: int, hour: int = 0, minute: int = 0, second: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)


def format_window_label(start: datetime, end: datetime) -> str:
    return f"{start.strftime('%b %d')} - {end.strftime('%b %d')}"


def build_unified_windows(now: datetime | None = None, include_partial: bool = True) -> list[tuple[str, datetime, datetime]]:
    now = now or datetime.now(timezone.utc)
    now = now.astimezone(timezone.utc)

    current_start = FARM_START
    windows: list[tuple[str, datetime, datetime]] = []
    while current_start <= now:
        current_end = current_start + timedelta(days=6, hours=23, minutes=59, seconds=59)
        if not include_partial and current_end > now:
            break
        windows.append((format_window_label(current_start, current_end), current_start, current_end))
        current_start += timedelta(days=7)
    return windows


def latest_completed_window_label(now: datetime | None = None) -> str | None:
    windows = build_unified_windows(now=now, include_partial=False)
    return windows[-1][0] if windows else None


def get_window_label(ts: datetime, windows: list[tuple[str, datetime, datetime]]) -> str | None:
    for label, start, end in windows:
        if start <= ts <= end:
            return label
    return None


async def fetch_grvt_history_backwards(
    g_client: GRVTClient, endpoint: str, since_dt: datetime, id_key: str | None = None
) -> list[dict]:
    current_end = datetime.now(timezone.utc)
    since_ns = int(since_dt.timestamp() * 1_000_000_000)
    seen = set()
    items: list[dict] = []

    while True:
        path = g_client.raw_client.td_rpc + endpoint
        body = {
            "sub_account_id": g_client.auth.account_id,
            "limit": 1000,
            "end_time": str(int(current_end.timestamp() * 1000) * 1_000_000),
        }
        resp = await g_client.raw_client._post(True, path, body)
        result = resp.get("result", [])
        if not result:
            break

        new_count = 0
        for item in result:
            if id_key:
                dedupe_key = item.get(id_key)
            else:
                dedupe_key = (item.get("event_time"), item.get("instrument"), item.get("amount"))
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            items.append(item)
            new_count += 1

        oldest_ns = int(result[-1]["event_time"])
        if oldest_ns < since_ns or new_count == 0:
            break

        oldest_dt = datetime.fromtimestamp(oldest_ns / 1e9, tz=timezone.utc)
        current_end = oldest_dt - timedelta(seconds=1)

    return items


async def fetch_ext_positions(e_client: ExtendedClient, since_dt: datetime) -> list:
    since_ts = int(since_dt.timestamp() * 1000)
    positions = []
    cursor = None

    while True:
        resp = await e_client.sdk_client.account.get_positions_history(limit=100, cursor=cursor)
        data = getattr(resp, "data", None)
        if not data:
            break

        for position in data:
            closed_time = int(getattr(position, "closed_time", 0) or 0)
            if closed_time >= since_ts:
                positions.append(position)

        if len(data) < 100:
            break

        cursor = getattr(resp, "cursor", None) or getattr(resp, "next_cursor", None)
        if not cursor:
            break

    return positions


async def fetch_ext_trades(e_client: ExtendedClient, since_dt: datetime) -> list[dict]:
    since_ts = int(since_dt.timestamp() * 1000)
    trades: list[dict] = []
    cursor = None

    while True:
        resp = await e_client.sdk_client.account.get_trades(
            market_names=[],
            cursor=cursor,
            limit=100,
        )
        data = getattr(resp, "data", None) or []
        if not data:
            break

        new_in_page = 0
        for trade in data:
            created_time = int(getattr(trade, "created_time", 0) or 0)
            if created_time >= since_ts:
                trades.append(trade.__dict__ if hasattr(trade, "__dict__") else trade)
                new_in_page += 1

        if len(data) < 100 or new_in_page == 0:
            break

        cursor = getattr(resp, "cursor", None) or getattr(resp, "next_cursor", None)
        if cursor is None:
            break

    return trades


def build_grvt_stats(
    fills: list[dict], funding_items: list[dict], windows: list[tuple[str, datetime, datetime]]
) -> tuple[list[tuple[str, dict]], list[dict]]:
    stats = defaultdict(lambda: {"vol": 0.0, "pnl": 0.0, "fund": 0.0, "fees": 0.0})
    rows: list[dict] = []

    for fill in fills:
        ts = datetime.fromtimestamp(int(fill["event_time"]) / 1_000_000_000, tz=timezone.utc)
        label = get_window_label(ts, windows)
        if not label:
            continue

        size = float(fill.get("size", 0) or 0)
        price = float(fill.get("price", 0) or 0)
        price_pnl = float(fill.get("realized_pnl", 0) or 0)
        fee = float(fill.get("fee", 0) or 0)

        stats[label]["vol"] += size * price
        stats[label]["pnl"] += price_pnl
        stats[label]["fees"] += fee
        rows.append(
            {
                "Timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
                "Platform": "GRVT",
                "Asset": fill.get("instrument", "").split("_")[0],
                "Type": "FILL",
                "Size": fill.get("size", ""),
                "Open Price": "",
                "Price": fill.get("price", ""),
                "Realized PnL": str(price_pnl),
                "Funding PnL": "0",
                "Fees": str(fee),
            }
        )

    for item in funding_items:
        ts = datetime.fromtimestamp(int(item["event_time"]) / 1_000_000_000, tz=timezone.utc)
        label = get_window_label(ts, windows)
        if not label:
            continue

        fund_val = float(item.get("amount", 0) or 0)
        stats[label]["fund"] += fund_val
        rows.append(
            {
                "Timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
                "Platform": "GRVT",
                "Asset": item.get("instrument", "").split("_")[0],
                "Type": "FUNDING",
                "Size": "",
                "Open Price": "",
                "Price": "",
                "Realized PnL": "0",
                "Funding PnL": str(fund_val),
                "Fees": "0",
            }
        )

    return [(label, stats[label]) for label, _, _ in windows], rows


def build_ext_stats(
    trades: list[dict], positions: list, windows: list[tuple[str, datetime, datetime]]
) -> tuple[list[tuple[str, dict]], list[dict]]:
    stats = defaultdict(lambda: {"vol": 0.0, "pnl": 0.0})
    rows: list[dict] = []

    for trade in trades:
        ts = datetime.fromtimestamp(int(trade.get("created_time", 0)) / 1000, tz=timezone.utc)
        label = get_window_label(ts, windows)
        if not label:
            continue

        size = float(trade.get("qty", 0) or trade.get("size", 0) or 0)
        price = float(trade.get("price", 0) or 0)
        value = float(trade.get("value", 0) or 0)
        stats[label]["vol"] += value if value > 0 else size * price
        rows.append(
            {
                "Timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
                "Platform": "EXT",
                "Asset": trade.get("market", "").split("-")[0],
                "Type": "TRADE",
                "Size": trade.get("qty", ""),
                "Open Price": "",
                "Price": trade.get("price", ""),
                "Realized PnL": "0",
                "Funding PnL": "INC",
                "Fees": str(float(trade.get("fee", 0) or 0)),
            }
        )

    for position in positions:
        ts = datetime.fromtimestamp(int(position.closed_time) / 1000, tz=timezone.utc)
        label = get_window_label(ts, windows)
        if not label:
            continue
        realized = float(getattr(position, "realised_pnl", 0) or 0)

        stats[label]["pnl"] += realized
        rows.append(
            {
                "Timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
                "Platform": "EXT",
                "Asset": getattr(position, "market", "").split("-")[0],
                "Type": "POSITION_CLOSE",
                "Size": getattr(position, "size", ""),
                "Open Price": getattr(position, "open_price", ""),
                "Price": getattr(position, "exit_price", ""),
                "Realized PnL": str(realized),
                "Funding PnL": "INC",
                "Fees": "INC",
            }
        )

    return [(label, stats[label]) for label, _, _ in windows], rows


def points_for_label(platform: str, label: str) -> float:
    if platform == "GRVT":
        return GRVT_POINT_MAP.get(label, 0.0)
    return EXT_POINT_MAP.get(label, 0.0)


def week_record(platform: str, label: str, stats: dict) -> dict[str, Any]:
    if platform == "GRVT":
        pnl = stats["pnl"] - stats["fund"] - stats["fees"]
    else:
        pnl = stats["pnl"]
    return {
        "platform": platform,
        "week": label,
        "volume": stats["vol"],
        "pnl": pnl,
        "points": points_for_label(platform, label),
        "stats": stats,
    }


def summarize_weekly(grvt_results: list[tuple[str, dict]], ext_results: list[tuple[str, dict]]) -> dict[str, Any]:
    grvt_weeks = [week_record("GRVT", label, stats) for label, stats in grvt_results]
    ext_weeks = [week_record("EXT", label, stats) for label, stats in ext_results]
    latest_grvt = grvt_weeks[-1]
    latest_ext = ext_weeks[-1]
    return {
        "grvt_weeks": grvt_weeks,
        "ext_weeks": ext_weeks,
        "latest": {
            "week": latest_grvt["week"],
            "grvt": latest_grvt,
            "ext": latest_ext,
            "combined_volume": latest_grvt["volume"] + latest_ext["volume"],
            "combined_pnl": latest_grvt["pnl"] + latest_ext["pnl"],
        },
        "totals": {
            "grvt_volume": sum(item["volume"] for item in grvt_weeks),
            "grvt_pnl": sum(item["pnl"] for item in grvt_weeks),
            "grvt_points": sum(item["points"] for item in grvt_weeks),
            "ext_volume": sum(item["volume"] for item in ext_weeks),
            "ext_pnl": sum(item["pnl"] for item in ext_weeks),
            "ext_points": sum(item["points"] for item in ext_weeks),
        },
    }


async def collect_farm_metrics(
    g_client: GRVTClient, e_client: ExtendedClient, now: datetime | None = None, include_partial: bool = True
) -> dict[str, Any]:
    windows = build_unified_windows(now=now, include_partial=include_partial)
    since_dt = windows[0][1]
    fills, funding_items, positions, ext_trades, grvt_summary, ext_balance = await asyncio.gather(
        fetch_grvt_history_backwards(g_client, "/full/v1/fill_history", since_dt, id_key="trade_id"),
        fetch_grvt_history_backwards(g_client, "/full/v1/funding_payment_history", since_dt),
        fetch_ext_positions(e_client, since_dt),
        fetch_ext_trades(e_client, since_dt),
        g_client.get_account_summary(),
        e_client.get_balances(),
    )
    grvt_results, grvt_rows = build_grvt_stats(fills, funding_items, windows)
    ext_results, ext_rows = build_ext_stats(ext_trades, positions, windows)
    summary = summarize_weekly(grvt_results, ext_results)
    summary["rows"] = grvt_rows + ext_rows
    summary["windows"] = windows
    summary["balances"] = {
        "grvt_equity": float(grvt_summary.get("total_equity", 0) or 0),
        "ext_equity": float(ext_balance.get("total_equity", 0) or 0),
        "total_equity": float(grvt_summary.get("total_equity", 0) or 0) + float(ext_balance.get("total_equity", 0) or 0),
    }
    return summary
