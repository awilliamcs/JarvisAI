#!/usr/bin/env python3
"""
gate_signal.py - a gate tells the statistics it ran, when no hook of the tool does.

The dashboard learns the stage from the hooks, which watch the gate commands the session runs. A harness without
hooks (GitHub Copilot), a tool whose hooks were not trusted yet (Codex, Antigravity) or a hook command that fails
leaves the dashboard without stages. So each gate script (validate_*.py, check_commit.py, run_gate.py) and
jarvis_paths.py report their own run here, at the end:

    if __name__ == "__main__":
        raise SystemExit(gate_signal.run("validate_spec", main))

The report is the same record the hook would write (stats.self_report), marked `src: self`. It is used only while the
session has no event from a real hook: the first one that arrives makes the consolidation ignore the self-reports, so
nothing is counted twice. When the hooks of the tool are already registering the session (its state file carries the
transcript path or the tool name), nothing is written and stats.py is not even imported.

Golden rule of the statistics: this never gets in the way of the gate. Any error is swallowed, nothing is printed and
the exit code of the gate is returned untouched. JARVIS_STATS=0 turns it off.
"""

import json
import os
import sys

OFF = ("0", "false", "no", "nao", "não")


def _hooks_registered():
    """Are the hooks of the tool already recording this session? (its state carries the transcript or the tool name)"""
    import jarvis_paths
    sid = jarvis_paths.env_session_id()
    if not sid:
        return False
    directory = jarvis_paths.stats_dir()
    if not directory:
        return False
    try:
        with open(os.path.join(directory, "sessions", f"{sid}.json"), encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        return False
    return bool(isinstance(state, dict) and (state.get("tp") or state.get("tool")))


def report(script, code, argv=None):
    """Records the run of `script` (exit code `code`) in the statistics of the session. Never raises, never prints."""
    try:
        if os.environ.get("JARVIS_STATS", "1").strip().lower() in OFF:
            return
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        if _hooks_registered():
            return
        import stats
        stats.self_report(script, list(sys.argv[1:] if argv is None else argv), code)
    except BaseException:  # noqa: BLE001 - statistics never get in the way of a gate
        pass


def exit_code(value):
    """The process exit code of what main() returned or SystemExit carried: None = 0, a number as it is, the rest 1."""
    if value is None:
        return 0
    if isinstance(value, bool):
        return int(not value) if value is False else 0
    return value if isinstance(value, int) else 1


def run(script, main, argv=None):
    """Runs main() and reports its result; returns (or re-raises) exactly what main() gave."""
    try:
        code = main()
    except SystemExit as e:
        report(script, exit_code(e.code), argv)
        raise
    report(script, exit_code(code), argv)
    return code
