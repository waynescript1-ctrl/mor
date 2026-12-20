"""README.md: the quickstart copies and runs as written, and the numbers it states are the files' own."""

import hashlib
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


# --- the Category III table quotes the category page exactly -------------------------------

PAGE = (ROOT / "docs" / "category-iii.txt").read_text(encoding="utf-8").splitlines()


def _page_pairs(start: str, end: str | None) -> list[tuple[str, str]]:
    """(title, description) pairs of one part of the saved page text."""
    lines = PAGE[PAGE.index(start) + 1:PAGE.index(end) if end else None]
    lines = [ln for ln in lines if not ln.startswith("[") and ln not in ("Resource", "Description", "Links")]
    if start == "Project ideas":
        lines = lines[1:]  # the intro sentence
    out, i = [], 0
    while i + 1 < len(lines):
        out.append((lines[i], lines[i + 1]))
        i += 2
        while i < len(lines) and lines[i] in ("GitHub", "Grant discussion", "Draft specification", "Discussion",
                                              "Proposal and discussion", "Swift", "Kotlin", "Testnet Guide"):
            i += 1
    return out


IDEAS = _page_pairs("Project ideas", "These ideas are starting points; teams can choose one or more workflows or explore their own.")
RESOURCES = _page_pairs("Developer resources", None)


def _category_rows() -> list[str]:
    part = README.split("### Category III: what is asked", 1)[1].split("\n## ", 1)[0]
    return [ln for ln in part.splitlines() if ln.startswith("| **")]


def test_saved_page_has_eight_ideas_and_nine_resources():
    assert [t for t, _ in IDEAS] == ["Payment receipts", "Expense verification", "Selective financial disclosure",
                                     "Document verification", "Grant expenditure verification",
                                     "Certificate verification", "Sealed submissions", "Proof of funds"]
    assert len(RESOURCES) == 9 and RESOURCES[4][0] == "zOpenTimestamps"


def test_one_row_per_idea_and_resource_quoting_the_page():
    rows = _category_rows()
    assert len(rows) == len(IDEAS) + len(RESOURCES)
    for (title, desc), row in zip(IDEAS + RESOURCES, rows):
        assert row.startswith(f"| **{title}**: “{desc}”"), (title, row[:120])


def test_every_row_has_evidence_or_says_not_done():
    for row in _category_rows():
        cells = [c.strip() for c in row.strip("|").split(" | ")]
        assert len(cells) == 3, row[:80]
        evidence, status = cells[1], cells[2]
        assert re.search(r"\]\([^)]+\)|`tests/|`[0-9a-f]{8}…", evidence) or "not done" in status, row[:80]


def test_every_resource_link_of_the_page_is_in_readme_or_compare():
    compare = (ROOT / "docs" / "COMPARE.md").read_text(encoding="utf-8")
    links = [ln[1:-1] for ln in PAGE if ln.startswith("[http")]
    assert len(links) == 12
    for url in links:
        assert url in README or url in compare, url


def test_evidence_files_named_in_the_table_exist():
    part = README.split("### Category III: what is asked", 1)[1].split("\n## ", 1)[0]
    for target in re.findall(r"\]\(((?:docs|examples|tests|proof)/[^)#]+)", part):
        assert (ROOT / target).exists(), target


def test_zopentimestamps_run_is_recorded_and_cited():
    run = ROOT / "docs" / "runs" / "zots-2026-12-20.txt"
    log = run.read_text(encoding="utf-8")
    sealed = hashlib.sha256((ROOT / "proof" / "sealed-on-testnet.txt").read_bytes()).hexdigest()
    assert "a83e060c2fe753657e0d7bc94895dea60da33e47" in log      # the commit COMPARE.md read
    assert sealed in log                                          # the same file Mör sealed in seal 1
    compare = (ROOT / "docs" / "COMPARE.md").read_text(encoding="utf-8")
    section = compare.split("## zOpenTimestamps", 1)[1].split("\n## ", 1)[0]
    assert "(runs/zots-2026-12-20.txt)" in section and "Run on 2026-12-20" in section
    assert "Not built or run" not in compare
    assert "docs/runs/zots-2026-12-20.txt" in README


def test_readme_states_the_exact_test_count():
    import subprocess
    import sys
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
                         cwd=ROOT, capture_output=True, text=True).stdout
    collected = int(re.search(r"(\d+) tests? collected", out).group(1))
    stated = int(re.search(r"ends with `(\d+) passed`", README).group(1))
    assert stated == collected
    assert f"`{collected - 1} passed, 1 skipped` where no zip321-kit" in README


def test_readme_states_how_many_browser_tests_skip_without_chromium():
    import subprocess
    import sys
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
                          "tests/test_browser.py"], cwd=ROOT, capture_output=True, text=True).stdout
    n = int(re.search(r"(\d+) tests? collected", out).group(1))
    total = int(re.search(r"ends with `(\d+) passed`", README).group(1))
    assert f"the {n} browser tests are skipped too: `{total - n - 1} passed, {n + 1} skipped`" in README
    assert f"or `{total - n} passed, {n} skipped` when zip321-kit is present" in README
    assert (f"with neither Playwright nor the Rust `tools/mor-vk` build (the common setup), `{total - n - 1} passed, "
            f"{n + 1} skipped` when zip321-kit is present and `{total - n - 2} passed, {n + 2} skipped` without it") in README


def test_readme_site_file_count_is_what_the_build_writes(tmp_path):
    from mor import site
    n = len(site.build(tmp_path / "site"))
    assert f"`web/example.js regenerated; {n} file(s) -> dist/site`" in README
