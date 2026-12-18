#!/usr/bin/env python3
"""Render every docs/assets/*.excalidraw into a single light-background PNG.

A no-browser rasterizer (Pillow only) for the element subset these diagrams use:
rounded/dashed rectangles, straight arrows with heads, and single/multi-line text.
It draws on a white background so the PNG can be referenced with plain Markdown
`![alt](path.png)` — no `<picture>` element, hence no inline-HTML lint warnings.
It supersamples and downscales with LANCZOS so text and edges stay crisp.

    uv run --with pillow python tools/diagrams/pngrender.py

Writes docs/assets/<name>.png next to each source.
"""

from __future__ import annotations

import itertools
import json
import math
import pathlib

from PIL import Image, ImageDraw, ImageFont

ASSETS = pathlib.Path(__file__).resolve().parent.parent.parent / "docs" / "assets"
PAD = 20
SS = 4  # supersample factor while drawing
OUT = 2  # final image scale (device px per diagram unit); OUT < SS downsamples
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BG = (255, 255, 255)


def hex_rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i : i + 2], 16) for i in (0, 2, 4))


def bounds(elements):
    xs, ys = [], []
    for e in elements:
        x, y = e["x"], e["y"]
        if e["type"] == "arrow":
            for px, py in e["points"]:
                xs.append(x + px)
                ys.append(y + py)
        else:
            xs += [x, x + e.get("width", 0)]
            ys += [y, y + e.get("height", 0)]
    return min(xs), min(ys), max(xs), max(ys)


def dashed_line(draw, p0, p1, fill, width, dash=22, gap=14):
    x0, y0 = p0
    x1, y1 = p1
    length = math.hypot(x1 - x0, y1 - y0)
    if length == 0:
        return
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    pos = 0.0
    while pos < length:
        seg = min(dash, length - pos)
        a = (x0 + ux * pos, y0 + uy * pos)
        b = (x0 + ux * (pos + seg), y0 + uy * (pos + seg))
        draw.line([a, b], fill=fill, width=width)
        pos += dash + gap


def dashed_rect(draw, box, fill, width, dash=22, gap=14):
    x0, y0, x1, y1 = box
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for i in range(4):
        dashed_line(draw, corners[i], corners[(i + 1) % 4], fill, width, dash, gap)


def arrowhead(draw, tip, frm, fill, size):
    """Filled triangle at `tip`, pointing away from `frm`."""
    ang = math.atan2(tip[1] - frm[1], tip[0] - frm[0])
    spread = math.radians(26)
    p1 = (tip[0] - size * math.cos(ang - spread), tip[1] - size * math.sin(ang - spread))
    p2 = (tip[0] - size * math.cos(ang + spread), tip[1] - size * math.sin(ang + spread))
    draw.polygon([tip, p1, p2], fill=fill)


def render(scene: dict) -> Image.Image:
    els = [e for e in scene["elements"] if not e.get("isDeleted")]
    minx, miny, maxx, maxy = bounds(els)
    w = (maxx - minx + 2 * PAD) * SS
    h = (maxy - miny + 2 * PAD) * SS
    dx, dy = (PAD - minx) * SS, (PAD - miny) * SS

    img = Image.new("RGB", (round(w), round(h)), BG)
    draw = ImageDraw.Draw(img)
    fonts: dict[int, ImageFont.FreeTypeFont] = {}

    def font_for(size: int):
        key = round(size * SS)
        if key not in fonts:
            fonts[key] = ImageFont.truetype(FONT_PATH, key)
        return fonts[key]

    def sx(v):
        return v * SS + dx

    def sy(v):
        return v * SS + dy

    # Rectangles first.
    for e in els:
        if e["type"] != "rectangle":
            continue
        x0, y0 = sx(e["x"]), sy(e["y"])
        x1, y1 = sx(e["x"] + e["width"]), sy(e["y"] + e["height"])
        stroke = hex_rgb(e["strokeColor"])
        lw = max(1, round(e.get("strokeWidth", 2) * SS * 0.8))
        bg = e.get("backgroundColor")
        fill = None if bg in (None, "transparent") else hex_rgb(bg)
        if e.get("strokeStyle") == "dashed":
            if fill:
                draw.rectangle([x0, y0, x1, y1], fill=fill)
            dashed_rect(draw, (x0, y0, x1, y1), stroke, lw, dash=18 * SS // 2, gap=12 * SS // 2)
        else:
            rad = min(16, e["width"] * 0.12, e["height"] * 0.12) * SS if e.get("roundness") else 0
            draw.rounded_rectangle(
                [x0, y0, x1, y1], radius=rad, fill=fill, outline=stroke, width=lw
            )

    # Arrows.
    for e in els:
        if e["type"] != "arrow":
            continue
        pts = [(sx(e["x"] + px), sy(e["y"] + py)) for px, py in e["points"]]
        stroke = hex_rgb(e["strokeColor"])
        lw = max(1, round(e.get("strokeWidth", 2) * SS * 0.8))
        for a, b in itertools.pairwise(pts):
            if e.get("strokeStyle") == "dashed":
                dashed_line(draw, a, b, stroke, lw, dash=16 * SS // 2, gap=11 * SS // 2)
            else:
                draw.line([a, b], fill=stroke, width=lw)
        hsize = 12 * SS
        if e.get("endArrowhead") == "arrow":
            arrowhead(draw, pts[-1], pts[-2], stroke, hsize)
        if e.get("startArrowhead") == "arrow":
            arrowhead(draw, pts[0], pts[1], stroke, hsize)

    # Text on top.
    for e in els:
        if e["type"] != "text":
            continue
        fill = hex_rgb(e["strokeColor"])
        font = font_for(e["fontSize"])
        lh = e["fontSize"] * e.get("lineHeight", 1.25) * SS
        lines = e["text"].split("\n")
        cx = sx(e["x"] + e["width"] / 2)
        top = sy(e["y"])
        if e.get("verticalAlign") == "middle":
            top += (e["height"] * SS - lh * len(lines)) / 2
        anchor = {"left": "la", "center": "ma", "right": "ra"}[e.get("textAlign", "left")]
        ax = cx if anchor == "ma" else (sx(e["x"]) if anchor == "la" else sx(e["x"] + e["width"]))
        for i, line in enumerate(lines):
            draw.text((ax, top + lh * i), line, font=font, fill=fill, anchor=anchor)

    final = (round((maxx - minx + 2 * PAD) * OUT), round((maxy - miny + 2 * PAD) * OUT))
    return img.resize(final, Image.LANCZOS)


def main() -> None:
    sources = sorted(ASSETS.glob("*.excalidraw"))
    if not sources:
        print("no .excalidraw sources in", ASSETS)
        return
    for src in sources:
        scene = json.loads(src.read_text())
        out = ASSETS / f"{src.stem}.png"
        render(scene).save(out)
        print("wrote", out.relative_to(ASSETS.parent.parent))


if __name__ == "__main__":
    main()
