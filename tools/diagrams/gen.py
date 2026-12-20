#!/usr/bin/env python3
"""Generate editable Excalidraw (.excalidraw) diagram sources for the handbook.

Excalidraw scene files are plain JSON. This builds them from a small declarative spec so
coordinates stay consistent and the JSON is always well-formed. The rendered SVGs are a
separate step — see this folder's README.md (GitHub does not render .excalidraw inline).

Run:  python tools/diagrams/gen.py
Out:  docs/assets/<name>.excalidraw
"""

from __future__ import annotations

import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parents[2] / "docs" / "assets"

_seed = 1


def _nextseed() -> int:
    global _seed
    _seed += 7919
    return _seed


def _base(type_: str, x, y, w, h, **extra) -> dict:
    el = {
        "id": extra.pop("id"),
        "type": type_,
        "x": x,
        "y": y,
        "width": w,
        "height": h,
        "angle": 0,
        "strokeColor": extra.pop("strokeColor", "#1e1e1e"),
        "backgroundColor": extra.pop("backgroundColor", "transparent"),
        "fillStyle": extra.pop("fillStyle", "solid"),
        "strokeWidth": extra.pop("strokeWidth", 2),
        "strokeStyle": extra.pop("strokeStyle", "solid"),
        "roughness": extra.pop("roughness", 1),
        "opacity": 100,
        "groupIds": [],
        "frameId": None,
        "roundness": extra.pop("roundness", None),
        "seed": _nextseed(),
        "versionNonce": _nextseed(),
        "version": 1,
        "isDeleted": False,
        "boundElements": [],
        "updated": 1,
        "link": None,
        "locked": False,
    }
    el.update(extra)
    return el


def box(id, x, y, w, h, bg, stroke="#1e1e1e", dashed=False):
    return _base(
        "rectangle",
        x,
        y,
        w,
        h,
        id=id,
        backgroundColor=bg,
        strokeColor=stroke,
        strokeStyle="dashed" if dashed else "solid",
        roundness={"type": 3},
    )


def text(id, s, x, y, size=16, color="#1e1e1e", align="center", w=None):
    tw = w if w is not None else int(len(s) * size * 0.58)
    th = int(size * 1.25)
    return _base(
        "text",
        x,
        y,
        tw,
        th,
        id=id,
        strokeColor=color,
        fontSize=size,
        fontFamily=1,
        text=s,
        textAlign=align,
        verticalAlign="middle",
        containerId=None,
        originalText=s,
        lineHeight=1.25,
        baseline=int(size * 0.9),
    )


def centered_text(id, s, bx, by, bw, bh, size=16, color="#1e1e1e"):
    tw = int(len(s) * size * 0.58)
    return text(id, s, bx + (bw - tw) // 2, by + (bh - int(size * 1.25)) // 2, size, color, w=tw)


def arrow(id, x1, y1, x2, y2, color="#1e1e1e", dashed=False, label=None):
    els = [
        _base(
            "arrow",
            x1,
            y1,
            abs(x2 - x1),
            abs(y2 - y1),
            id=id,
            strokeColor=color,
            strokeStyle="dashed" if dashed else "solid",
            roundness={"type": 2},
            points=[[0, 0], [x2 - x1, y2 - y1]],
            lastCommittedPoint=None,
            startBinding=None,
            endBinding=None,
            startArrowhead=None,
            endArrowhead="arrow",
        )
    ]
    if label:
        mx, my = (x1 + x2) // 2, (y1 + y2) // 2
        els.append(text(id + "-l", label, mx, my - 20, size=13, color=color))
    return els


def scene(elements) -> dict:
    return {
        "type": "excalidraw",
        "version": 2,
        "source": "pwn-modbus/tools/diagrams/gen.py",
        "elements": elements,
        "appState": {"gridSize": None, "viewBackgroundColor": "#ffffff"},
        "files": {},
    }


# -- palette (Excalidraw defaults; dark-mode export inverts cleanly) --------------
BLUE, GREEN, YELLOW, GRAY, RED = "#a5d8ff", "#b2f2bb", "#ffec99", "#e9ecef", "#ffc9c9"
REDLINE = "#e03131"


def architecture() -> dict:
    els: list[dict] = []

    # field_net container
    els.append(box("field", 40, 70, 400, 450, "transparent", stroke="#868e96", dashed=True))
    els.append(text("field-t", "field_net  (internal)", 56, 80, size=15, color="#495057", w=220))

    devs = [
        ("solar", "Solar inverter", 70, 120),
        ("hp", "Heat pump", 250, 120),
        ("meter", "Energy meter", 70, 220),
        ("mvhr", "MVHR", 250, 220),
        ("vfd", "VFD pump", 70, 320),
        ("ups", "UPS", 250, 320),
        ("ev", "EV charger", 70, 420),
    ]
    for did, label, x, y in devs:
        els.append(box(did, x, y, 150, 70, BLUE))
        els.append(centered_text(did + "-t", label, x, y, 150, 70, size=15))
        els.append(text(did + "-p", ":502", x + 8, y + 46, size=11, color="#495057", w=40))

    # gateway
    els.append(box("gw", 570, 250, 190, 100, GREEN))
    els.append(centered_text("gw-t", "ICS gateway", 570, 262, 190, 30))
    els.append(text("gw-t2", "+ HEMS  :8001", 600, 310, size=12, color="#495057", w=140))

    # control_net + HMI
    els.append(box("control", 780, 110, 250, 130, "transparent", stroke="#868e96", dashed=True))
    els.append(text("control-t", "control_net", 796, 118, size=14, color="#495057", w=120))
    els.append(box("hmi", 820, 160, 170, 60, YELLOW))
    els.append(centered_text("hmi-t", "HMI  :8000", 820, 160, 170, 60))

    # browser
    els.append(box("browser", 820, 290, 170, 56, GRAY))
    els.append(centered_text("browser-t", "Your browser", 820, 290, 170, 56))

    # exposed_net + attacker
    els.append(box("exposed", 530, 430, 500, 180, "transparent", stroke=REDLINE, dashed=True))
    els.append(
        text("exposed-t", "exposed_net  (overlay only)", 546, 438, size=14, color=REDLINE, w=260)
    )
    els.append(box("att", 700, 475, 170, 70, RED, stroke=REDLINE))
    els.append(centered_text("att-t", "Attacker", 700, 475, 170, 70, color=REDLINE))
    els.append(
        text("att-note", "no auth (exposed overlay only)", 672, 562, size=13, color=REDLINE, w=226)
    )

    # conduits
    els += arrow("a-field-gw", 440, 300, 570, 300)
    els.append(text("a-field-gw-l", "Modbus/TCP ×7", 456, 280, size=13, color="#1e1e1e", w=98))
    els += arrow("a-gw-hmi", 760, 270, 820, 200)
    els.append(text("a-gw-hmi-l", "REST / WS", 785, 245, size=13, color="#1e1e1e", w=67))
    els += arrow("a-br-hmi", 905, 290, 905, 220)
    els += arrow("a-att-field", 700, 500, 440, 440, color=REDLINE, dashed=True)

    return scene(els)


DIAGRAMS = {"architecture": architecture}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in DIAGRAMS.items():
        path = OUT / f"{name}.excalidraw"
        path.write_text(json.dumps(fn(), indent=2) + "\n")
        print(f"wrote {path.relative_to(OUT.parents[1])}")


if __name__ == "__main__":
    main()
