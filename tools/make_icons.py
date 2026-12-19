"""Render web/icons/icon.svg to the PNG sizes the manifest and iOS need (needs Playwright + Chromium).

    python tools/make_icons.py

The PNGs are committed; this script only has to run again when icon.svg changes. The maskable icon keeps the
seal inside the central safe zone (a circle of 80% of the width) on a full-bleed background, as Android crops it.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / "web" / "icons"
PAPER = "#f6f1e7"


def page(svg: str, size: int, scale: float, radius: bool) -> str:
    inner = int(size * scale)
    svg = svg.replace('rx="96"', 'rx="96"' if radius else 'rx="0"')
    return (f'<html><body style="margin:0;width:{size}px;height:{size}px;background:{PAPER if not radius else "transparent"};'
            f'display:grid;place-items:center">'
            f'<div style="width:{inner}px;height:{inner}px">{svg.replace("<svg ", f"<svg width={inner} height={inner} ")}</div>'
            "</body></html>")


def main() -> None:
    from playwright.sync_api import sync_playwright
    svg = (ICONS / "icon.svg").read_text(encoding="utf-8")
    jobs = [("icon-192.png", 192, 1.0, True), ("icon-512.png", 512, 1.0, True),
            ("maskable-512.png", 512, 0.8, False), ("apple-touch-icon.png", 180, 1.0, False)]
    with sync_playwright() as p:
        b = p.chromium.launch()
        for name, size, scale, radius in jobs:
            pg = b.new_page(viewport={"width": size, "height": size})
            pg.set_content(page(svg, size, scale, radius))
            pg.screenshot(path=str(ICONS / name), omit_background=radius)
            pg.close()
            print(name, size)
        b.close()


if __name__ == "__main__":
    main()
