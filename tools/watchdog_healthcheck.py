#!/usr/bin/env python3
import argparse
import asyncio
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dnaf.alerts.telegram import TelegramAlerts
from dnaf.ops.watchdog_health import format_watchdog_health, wait_for_watchdog_health


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Restart and verify DNAF manual watchdog health.")
    parser.add_argument("--service", default="dnaf-watchdog.service")
    parser.add_argument("--restart", action="store_true", help="Restart the watchdog before checking health.")
    parser.add_argument("--timeout", type=float, default=20.0, help="Health-check timeout in seconds.")
    parser.add_argument("--notify-success", action="store_true", help="Send Telegram when the watchdog passes.")
    parser.add_argument("--notify-failure", action="store_true", help="Send Telegram when the watchdog fails.")
    return parser.parse_args()


async def maybe_notify(should_notify: bool, text: str) -> None:
    if not should_notify:
        return
    alerts = TelegramAlerts()
    await alerts.send_message(text)


def main() -> int:
    args = parse_args()
    health = wait_for_watchdog_health(
        service=args.service,
        timeout_seconds=args.timeout,
        restart=args.restart,
    )

    status_line = health.summary
    print(status_line)
    print(format_watchdog_health(health))

    if health.ok:
        asyncio.run(
            maybe_notify(
                args.notify_success,
                f"✅ {status_line}\n\n{format_watchdog_health(health)}",
            )
        )
        return 0

    asyncio.run(
        maybe_notify(
            args.notify_failure,
            f"🚨 {status_line}\n\n{format_watchdog_health(health)}",
        )
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
