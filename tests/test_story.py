"""The story at the top of the page (web/story.js): built only from bundled, cross-checked data, and small."""

import json
from pathlib import Path

import pytest

from mor import site

ROOT = Path(__file__).resolve().parent.parent


def test_departments_on_the_page_are_the_recorded_matrix():
    d = site.departments_data()
    names = [x["name"] for x in d["departments"]]
    assert len(names) == 2 and len(d["matrix"]) == 4
    for m in d["matrix"]:
        assert m["valid"] == (m["key"] == m["seal"]) == m["memoSeen"]
    rec = json.loads((ROOT / "examples" / "departments" / "disclosure.json").read_text(encoding="utf-8"))
    assert {x["txid"] for x in d["departments"]} == {x["txid"] for x in rec["departments"]}
    assert (ROOT / d["log"]).exists()


def test_a_matrix_where_a_key_opens_another_departments_seal_is_refused(tmp_path, monkeypatch):
    src = ROOT / "examples" / "departments"
    rec = json.loads((src / "disclosure.json").read_text(encoding="utf-8"))
    cross = next(m for m in rec["matrix"] if m["key"] != m["seal_of"])
    cross["result"], cross["memo_seen"] = "VALID", "MOR1|" + "0" * 64
    (tmp_path / "disclosure.json").write_text(json.dumps(rec), encoding="utf-8")
    monkeypatch.setattr(site, "DEPTS", tmp_path)
    with pytest.raises(ValueError, match="matrix"):
        site.departments_data()


def test_story_is_in_the_shell_loaded_after_its_data_and_under_100_kb():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert "story.js" in site.SHELL
    assert html.index('src="certificates.js"') < html.index('src="story.js"') and html.index('src="mor.js"') < html.index('src="story.js"')
    js = (ROOT / "web" / "story.js").read_text(encoding="utf-8")
    assert "fetch(" not in js and "XMLHttpRequest" not in js            # the story makes no network request
    extra = len(js.encode()) + len(html[html.index("/* --- story"):html.index("</style>")].encode()) \
        + len(html[html.index('<section class="story"'):html.index("</section>", html.index('<section class="story"'))].encode()) \
        + len(json.dumps(site.departments_data()).encode())
    assert extra < 100_000
