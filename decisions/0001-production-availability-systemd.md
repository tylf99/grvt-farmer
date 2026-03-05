# ADR-0001: Production Availability via systemd
Date: 2026-02-27
Status: ACCEPTED

## Context
The trading bot was previously run in manual `tmux` sessions. This proved unstable because:
1. SSH session disconnects or server maintenance could trigger `SIGHUP` and kill the bot (as seen in the 9h downtime event on 2026-02-26).
2. Human error (running outside of tmux) leads to fragile processes.
3. No automatic recovery on crash.

## Decision
Migrate from `tmux` to `systemd` managed services.
- `dnaf-bot.service`: Manages the main headless service `bot_service.py`.
- `dnaf-watchdog.service`: Manages the passive auditor.

## Consequences
### Makes easier:
- **100% Uptime**: Bot automatically restarts within 5 seconds of a crash.
- **Boot Persistence**: Bot starts automatically if the VPS is rebooted.
- **Standard Logging**: Logs are managed via `journalctl`.

### Makes harder:
- Requires root/sudo access to modify service files.
- Less "interactive" than a TUI (though logs and Telegram compensate).

### Trade-offs accepted:
- Loss of the interactive TUI as the primary production interface in favor of the headless service + Telegram Operator.
