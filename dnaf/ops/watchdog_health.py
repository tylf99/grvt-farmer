import subprocess
import time
from dataclasses import dataclass
from typing import Callable, List, Sequence


READY_LOG_LINE = "Watchdog connected and listening for GRVT fills."
FATAL_PATTERNS = (
    "Traceback",
    "NameError:",
    "Main process exited, code=exited",
    "Failed with result",
    "Watchdog Loop Error",
)


@dataclass
class WatchdogHealth:
    service: str
    active_state: str
    sub_state: str
    result: str
    exec_main_pid: str
    active_enter_timestamp: str
    ready_seen: bool
    ready_line: str | None
    fatal_lines: List[str]

    @property
    def ok(self) -> bool:
        return self.active_state == "active" and self.sub_state == "running" and self.ready_seen and not self.fatal_lines

    @property
    def summary(self) -> str:
        if self.ok:
            return "PASS: watchdog active and subscribed to GRVT fills"
        if self.active_state != "active" or self.sub_state != "running":
            return (
                "FAIL: watchdog service is not healthy "
                f"(active_state={self.active_state}, sub_state={self.sub_state}, result={self.result or 'unknown'})"
            )
        if not self.ready_seen:
            return "FAIL: watchdog never reached GRVT fill subscription readiness"
        return "FAIL: watchdog emitted fatal errors after startup"


CommandRunner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


def _run_command(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=False, text=True, capture_output=True)


def _systemctl_show(service: str, runner: CommandRunner) -> dict[str, str]:
    resp = runner(
        [
            "systemctl",
            "show",
            service,
            "--property=ActiveState,SubState,Result,ExecMainPID,ActiveEnterTimestamp",
        ]
    )
    if resp.returncode != 0:
        raise RuntimeError(f"systemctl show failed for {service}: {resp.stderr.strip() or resp.stdout.strip()}")

    data: dict[str, str] = {}
    for line in resp.stdout.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        data[key] = value
    return data


def _journal_since(service: str, since: str, runner: CommandRunner) -> list[str]:
    cmd = ["journalctl", "-u", service, "--no-pager"]
    if since:
        cmd.extend(["--since", since])
    resp = runner(cmd)
    if resp.returncode != 0:
        raise RuntimeError(f"journalctl failed for {service}: {resp.stderr.strip() or resp.stdout.strip()}")
    return resp.stdout.splitlines()


def collect_watchdog_health(
    service: str = "dnaf-watchdog.service",
    runner: CommandRunner | None = None,
) -> WatchdogHealth:
    runner = runner or _run_command
    status = _systemctl_show(service, runner)
    since = status.get("ActiveEnterTimestamp", "")
    journal_lines = _journal_since(service, since, runner)

    ready_line = next((line for line in journal_lines if READY_LOG_LINE in line), None)
    fatal_lines = [line for line in journal_lines if any(pattern in line for pattern in FATAL_PATTERNS)]

    return WatchdogHealth(
        service=service,
        active_state=status.get("ActiveState", "unknown"),
        sub_state=status.get("SubState", "unknown"),
        result=status.get("Result", ""),
        exec_main_pid=status.get("ExecMainPID", ""),
        active_enter_timestamp=status.get("ActiveEnterTimestamp", ""),
        ready_seen=ready_line is not None,
        ready_line=ready_line,
        fatal_lines=fatal_lines[-5:],
    )


def restart_watchdog(service: str = "dnaf-watchdog.service", runner: CommandRunner | None = None) -> None:
    runner = runner or _run_command
    resp = runner(["systemctl", "restart", service])
    if resp.returncode != 0:
        raise RuntimeError(f"systemctl restart failed for {service}: {resp.stderr.strip() or resp.stdout.strip()}")


def wait_for_watchdog_health(
    service: str = "dnaf-watchdog.service",
    timeout_seconds: float = 20.0,
    interval_seconds: float = 1.0,
    restart: bool = False,
    runner: CommandRunner | None = None,
) -> WatchdogHealth:
    runner = runner or _run_command
    if restart:
        restart_watchdog(service=service, runner=runner)

    deadline = time.time() + timeout_seconds
    last_health: WatchdogHealth | None = None

    while time.time() < deadline:
        last_health = collect_watchdog_health(service=service, runner=runner)
        if last_health.ok:
            return last_health
        time.sleep(interval_seconds)

    if last_health is None:
        raise RuntimeError(f"Failed to collect watchdog health for {service}")
    return last_health


def format_watchdog_health(health: WatchdogHealth) -> str:
    lines = [
        "🩺 *Watchdog Health*",
        f"Service: `{health.service}`",
        f"State: `{health.active_state}/{health.sub_state}`",
        f"PID: `{health.exec_main_pid or 'n/a'}`",
        f"Started: `{health.active_enter_timestamp or 'unknown'}`",
        f"Ready: `{'yes' if health.ready_seen else 'no'}`",
        f"Result: `{health.summary}`",
    ]
    if health.fatal_lines:
        lines.append("")
        lines.append("*Recent Fatal Lines:*")
        lines.extend(f"`{line[-120:]}`" for line in health.fatal_lines[-3:])
    return "\n".join(lines)
