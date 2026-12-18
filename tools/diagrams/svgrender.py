#!/usr/bin/env python3
"""Render every docs/assets/*.excalidraw into a light + dark SVG pair.

A dependency-free, no-browser alternative to render.mjs: it reads the Excalidraw
scene JSON directly and emits clean SVG, so it runs anywhere Python does (no
puppeteer, no Chrome, no network). It supports the element subset these diagrams
use - rectangles (optionally rounded / dashed), straight arrows, and single- or
multi-line text - and themes each colour for a light or dark GitHub background.

    python3 tools/diagrams/svgrender.py

Writes docs/assets/<name>.light.svg and <name>.dark.svg next to each source.
"""

from __future__ import annotations

import html
import json
import pathlib

ASSETS = pathlib.Path(__file__).resolve().parent.parent.parent / "docs" / "assets"
PAD = 16
FONT = '"Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif'

# Per-theme colour maps. Light keeps Excalidraw's palette; dark re-tints every
# stroke, ink and fill so the diagram reads on a dark surface (not an auto-invert).
THEMES = {
    "light": {
        "bg": "#ffffff",
        "stroke": {},  # identity
        "fill": {},  # identity
    },
    "dark": {
        "bg": "#161718",
        "stroke": {
            "#1e1e1e": "#e8eaed",  # primary ink / arrows / borders
            "#495057": "#b0b6bd",  # secondary ink
            "#868e96": "#9aa2aa",  # zone dashed border
            "#e03131": "#ff6b6b",  # danger red
        },
        "fill": {
            "#a5d8ff": "#16394f",  # blue
            "#b2f2bb": "#1c3b26",  # green
            "#ffc9c9": "#45211f",  # red / pink
            "#ffec99": "#43391a",  # yellow
            "#e9ecef": "#26292b",  # neutral panel
        },
    },
}


def map_color(table: dict, color: str) -> str:
    if color in (None, "transparent"):
        return "none"
    return table.get(color, color)


def bounds(elements):
    xs, ys = [], []
    for e in elements:
        if e.get("isDeleted"):
            continue
        x, y = e["x"], e["y"]
        if e["type"] == "arrow":
            for px, py in e["points"]:
                xs.append(x + px)
                ys.append(y + py)
        else:
            xs += [x, x + e.get("width", 0)]
            ys += [y, y + e.get("height", 0)]
    return min(xs), min(ys), max(xs), max(ys)


def render(scene: dict, theme_name: str) -> str:
    theme = THEMES[theme_name]
    els = [e for e in scene["elements"] if not e.get("isDeleted")]
    minx, miny, maxx, maxy = bounds(els)
    w = maxx - minx + 2 * PAD
    h = maxy - miny + 2 * PAD
    dx, dy = PAD - minx, PAD - miny  # translate so content starts at PAD,PAD

    arrow_colors = {
        map_color(theme["stroke"], e["strokeColor"]) for e in els if e["type"] == "arrow"
    }
    out = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" '
            f"viewBox=\"0 0 {w:.0f} {h:.0f}\" font-family='{FONT}'>"
        ),
        "<defs>",
    ]
    for i, c in enumerate(sorted(arrow_colors)):
        out.append(
            f'<marker id="arrow{i}" viewBox="0 0 10 10" refX="9" refY="5" '
            f'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
        )
    marker_id = {c: f"arrow{i}" for i, c in enumerate(sorted(arrow_colors))}
    out.append("</defs>")
    out.append(f'<rect width="{w:.0f}" height="{h:.0f}" fill="{theme["bg"]}"/>')

    # Draw order: rectangles, then arrows, then text on top.
    for e in els:
        if e["type"] != "rectangle":
            continue
        x, y = e["x"] + dx, e["y"] + dy
        bw, bh = e["width"], e["height"]
        rx = min(16, bw * 0.12, bh * 0.12) if e.get("roundness") else 0
        stroke = map_color(theme["stroke"], e["strokeColor"])
        fill = map_color(theme["fill"], e.get("backgroundColor"))
        dash = ' stroke-dasharray="8 6"' if e.get("strokeStyle") == "dashed" else ""
        out.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" '
            f'rx="{rx:.1f}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{e.get("strokeWidth", 2)}"{dash}/>'
        )

    for e in els:
        if e["type"] != "arrow":
            continue
        x, y = e["x"] + dx, e["y"] + dy
        pts = e["points"]
        d = "M " + " L ".join(f"{x + px:.1f},{y + py:.1f}" for px, py in pts)
        stroke = map_color(theme["stroke"], e["strokeColor"])
        dash = ' stroke-dasharray="7 6"' if e.get("strokeStyle") == "dashed" else ""
        marker = ""
        if e.get("endArrowhead") == "arrow":
            marker += f' marker-end="url(#{marker_id[stroke]})"'
        if e.get("startArrowhead") == "arrow":
            marker += f' marker-start="url(#{marker_id[stroke]})"'
        out.append(
            f'<path d="{d}" fill="none" stroke="{stroke}" '
            f'stroke-width="{e.get("strokeWidth", 2)}" stroke-linecap="round" '
            f'stroke-linejoin="round"{dash}{marker}/>'
        )

    for e in els:
        if e["type"] != "text":
            continue
        fill = map_color(theme["stroke"], e["strokeColor"])
        size = e["fontSize"]
        lh = size * e.get("lineHeight", 1.25)
        lines = e["text"].split("\n")
        anchor = {"left": "start", "center": "middle", "right": "end"}[e.get("textAlign", "left")]
        if anchor == "start":
            tx = e["x"] + dx
        elif anchor == "end":
            tx = e["x"] + dx + e["width"]
        else:
            tx = e["x"] + dx + e["width"] / 2
        top = e["y"] + dy
        if e.get("verticalAlign") == "middle":
            top += (e["height"] - lh * len(lines)) / 2
        for i, line in enumerate(lines):
            ty = top + lh * i + size * 0.82  # baseline within the line box
            out.append(
                f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="{size}" '
                f'text-anchor="{anchor}" fill="{fill}">{html.escape(line)}</text>'
            )

    out.append("</svg>")
    return "\n".join(out) + "\n"


def main() -> None:
    sources = sorted(ASSETS.glob("*.excalidraw"))
    if not sources:
        print("no .excalidraw sources in", ASSETS)
        return
    for src in sources:
        scene = json.loads(src.read_text())
        for theme in ("light", "dark"):
            out = ASSETS / f"{src.stem}.{theme}.svg"
            out.write_text(render(scene, theme))
            print("wrote", out.relative_to(ASSETS.parent.parent))


if __name__ == "__main__":
    main()
