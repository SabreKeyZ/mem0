"""Validate Codex hook commands quote ${PLUGIN_ROOT}.

Codex runs hook commands through a shell. An unquoted
`${PLUGIN_ROOT}/scripts/foo.sh` splits when the plugin is installed under a
path with spaces (macOS Application Support) and every hook exits 127.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS_PATH = os.path.join(PLUGIN_DIR, "hooks", "codex-hooks.json")
SCRIPTS_DIR = os.path.join(PLUGIN_DIR, "scripts")

EXPECTED_EVENTS = {
    "PreToolUse",
    "SessionStart",
    "UserPromptSubmit",
    "PostToolUse",
    "Stop",
    "PreCompact",
}


def _load_commands():
    with open(HOOKS_PATH) as fh:
        config = json.load(fh)
    commands = [
        hook["command"]
        for entries in config["hooks"].values()
        for entry in entries
        for hook in entry.get("hooks", [])
    ]
    return config, commands


def test_codex_hooks_quote_plugin_root():
    config, commands = _load_commands()
    assert set(config["hooks"]) == EXPECTED_EVENTS
    assert len(commands) == 9
    for cmd in commands:
        assert '"${PLUGIN_ROOT}/scripts/' in cmd, (
            f"hook command must quote ${{PLUGIN_ROOT}} so paths with spaces work: {cmd}"
        )
        script = cmd.rsplit("/scripts/", 1)[-1].rstrip('"')
        assert os.path.isfile(os.path.join(SCRIPTS_DIR, script)), (
            f"hook target script missing: {script}"
        )


def test_quoted_plugin_root_runs_under_path_with_spaces(tmp_path):
    """Unquoted PLUGIN_ROOT splits on spaces and the shell exits 127."""
    _, commands = _load_commands()
    plugin_root = tmp_path / "Application Support" / "mem0-plugin"
    scripts = plugin_root / "scripts"
    scripts.mkdir(parents=True)

    seen = set()
    for cmd in commands:
        script = cmd.rsplit("/scripts/", 1)[-1].rstrip('"')
        if script in seen:
            continue
        seen.add(script)
        path = scripts / script
        path.write_text("#!/bin/sh\nexit 0\n")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    for cmd in commands:
        expanded = cmd.replace("${PLUGIN_ROOT}", str(plugin_root))
        result = subprocess.run(["sh", "-c", expanded], capture_output=True, text=True)
        assert result.returncode == 0, (
            f"quoted hook command failed under a path with spaces: {expanded}\n"
            f"stderr: {result.stderr}"
        )
