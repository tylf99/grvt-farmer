from types import SimpleNamespace

from dnaf.ops.watchdog_health import collect_watchdog_health, format_watchdog_health


def test_collect_watchdog_health_passes_when_active_and_ready():
    responses = {
        ("systemctl", "show", "dnaf-watchdog.service", "--property=ActiveState,SubState,Result,ExecMainPID,ActiveEnterTimestamp"): SimpleNamespace(
            returncode=0,
            stdout="\n".join(
                [
                    "ActiveState=active",
                    "SubState=running",
                    "Result=success",
                    "ExecMainPID=1234",
                    "ActiveEnterTimestamp=2026-03-27 20:24:35",
                ]
            ),
            stderr="",
        ),
        ("journalctl", "-u", "dnaf-watchdog.service", "--no-pager", "--since", "2026-03-27 20:24:35"): SimpleNamespace(
            returncode=0,
            stdout="\n".join(
                [
                    "2026-03-27 20:24:35 ManualHedgeWatchdog starting in ACTIVE mode.",
                    "2026-03-27 20:24:36 Watchdog connected and listening for GRVT fills.",
                ]
            ),
            stderr="",
        ),
    }

    def runner(cmd):
        return responses[tuple(cmd)]

    health = collect_watchdog_health(runner=runner)
    assert health.ok is True
    assert "PASS" in health.summary


def test_collect_watchdog_health_fails_without_ready_line():
    responses = {
        ("systemctl", "show", "dnaf-watchdog.service", "--property=ActiveState,SubState,Result,ExecMainPID,ActiveEnterTimestamp"): SimpleNamespace(
            returncode=0,
            stdout="\n".join(
                [
                    "ActiveState=active",
                    "SubState=running",
                    "Result=success",
                    "ExecMainPID=1234",
                    "ActiveEnterTimestamp=2026-03-27 20:24:35",
                ]
            ),
            stderr="",
        ),
        ("journalctl", "-u", "dnaf-watchdog.service", "--no-pager", "--since", "2026-03-27 20:24:35"): SimpleNamespace(
            returncode=0,
            stdout="2026-03-27 20:24:35 ManualHedgeWatchdog starting in ACTIVE mode.",
            stderr="",
        ),
    }

    def runner(cmd):
        return responses[tuple(cmd)]

    health = collect_watchdog_health(runner=runner)
    assert health.ok is False
    assert "never reached" in health.summary


def test_collect_watchdog_health_surfaces_fatal_lines():
    responses = {
        ("systemctl", "show", "dnaf-watchdog.service", "--property=ActiveState,SubState,Result,ExecMainPID,ActiveEnterTimestamp"): SimpleNamespace(
            returncode=0,
            stdout="\n".join(
                [
                    "ActiveState=active",
                    "SubState=running",
                    "Result=success",
                    "ExecMainPID=1234",
                    "ActiveEnterTimestamp=2026-03-27 20:24:35",
                ]
            ),
            stderr="",
        ),
        ("journalctl", "-u", "dnaf-watchdog.service", "--no-pager", "--since", "2026-03-27 20:24:35"): SimpleNamespace(
            returncode=0,
            stdout="\n".join(
                [
                    "2026-03-27 20:24:35 Watchdog connected and listening for GRVT fills.",
                    "2026-03-27 20:24:36 Traceback (most recent call last):",
                ]
            ),
            stderr="",
        ),
    }

    def runner(cmd):
        return responses[tuple(cmd)]

    health = collect_watchdog_health(runner=runner)
    assert health.ok is False
    assert health.fatal_lines
    rendered = format_watchdog_health(health)
    assert "Recent Fatal Lines" in rendered
