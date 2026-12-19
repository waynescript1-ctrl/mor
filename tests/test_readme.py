"""README.md: the quickstart copies and runs as written, and the numbers it states are the files' own."""

import re
import shlex
from pathlib import Path

from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
CLONE = "git clone https://github.com/waynescript1-ctrl/mor.git"


def _quickstart() -> str:
    return README.split("## Quickstart", 1)[1].split("\n## ", 1)[0]


def test_clone_url_is_real_everywhere():
    for doc in (README, (ROOT / "docs" / "SEAL_YOURSELF.md").read_text(encoding="utf-8")):
        assert "<this repository>" not in doc
        assert CLONE in doc


def test_quickstart_shows_venv_for_ubuntu_and_windows():
    q = _quickstart()
    assert "python3 -m venv .venv && . .venv/bin/activate" in q
    assert "py -m venv .venv" in q and ".venv\\Scripts\\activate" in q


def test_quickstart_commands_have_no_placeholders():
    commands = re.findall(r"`(python -m mor [^`]+)`", _quickstart())
    assert commands
    for cmd in commands:
        assert "<" not in cmd and ">" not in cmd, cmd


def test_quickstart_link_example_runs(tmp_path, capsys):
    cmd = next(c for c in re.findall(r"`(python -m mor link [^`]+)`", _quickstart()))
    args = shlex.split(cmd)[3:]
    args[args.index("LICENSE")] = str(ROOT / "LICENSE")
    assert main(args + ["--receipt", str(tmp_path / "r.json")]) == 0
    assert "zcash:utest1" in capsys.readouterr().out


def test_byte_sizes_in_readme_are_exact():
    found = re.findall(r"\[`([^`]+)`\]\([^)]+\) \(([\d,]+) bytes\)", README)
    assert found
    for path, size in found:
        assert (ROOT / path).stat().st_size == int(size.replace(",", "")), path
