"use strict";

// A small, dependency-free semicircular SVG gauge, reused across device panels.
//
//   const g = makeGauge(svgEl, { min: -10000, max: 10000, unit: "W",
//                                zones: [{from:-10000,to:0,color:"#00a888"},
//                                        {from:0,to:10000,color:"#e76624"}] });
//   g.update(value, "1.5 kW export");   // second arg: optional caption text
//
// Angles: a 180° arc, min at the left (180°), max at the right (0°).

const GAUGE_NS = "http://www.w3.org/2000/svg";
const CX = 100;
const CY = 100;
const R = 78;

function polar(angleDeg, r = R) {
  const a = (angleDeg * Math.PI) / 180;
  return { x: CX + r * Math.cos(a), y: CY - r * Math.sin(a) };
}

function arcPath(startAngle, endAngle, r = R) {
  const s = polar(startAngle, r);
  const e = polar(endAngle, r);
  const large = Math.abs(endAngle - startAngle) > 180 ? 1 : 0;
  // startAngle > endAngle as we sweep left (180) -> right (0): sweep flag 1.
  return `M ${s.x.toFixed(1)} ${s.y.toFixed(1)} A ${r} ${r} 0 ${large} 1 ${e.x.toFixed(1)} ${e.y.toFixed(1)}`;
}

function el(tag, attrs) {
  const node = document.createElementNS(GAUGE_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}

export function makeGauge(svg, opts) {
  const { min, max, unit = "", zones = [] } = opts;
  const span = max - min;
  const angleFor = (v) => 180 - 180 * ((Math.max(min, Math.min(max, v)) - min) / span);

  svg.setAttribute("viewBox", "0 0 200 118");
  svg.innerHTML = "";

  // Track.
  svg.appendChild(el("path", { d: arcPath(180, 0), fill: "none", stroke: "#303030", "stroke-width": 12, "stroke-linecap": "round" }));
  // Coloured zones.
  for (const z of zones) {
    svg.appendChild(el("path", {
      d: arcPath(angleFor(z.from), angleFor(z.to)),
      fill: "none", stroke: z.color, "stroke-width": 12,
    }));
  }

  const needle = el("line", { x1: CX, y1: CY, x2: CX, y2: CY - (R - 12), stroke: "#efefef", "stroke-width": 3, "stroke-linecap": "round" });
  svg.appendChild(needle);
  svg.appendChild(el("circle", { cx: CX, cy: CY, r: 5, fill: "#efefef" }));

  const value = el("text", { x: CX, y: CY - 24, "text-anchor": "middle", fill: "#efefef", "font-size": 22, "font-weight": 600 });
  svg.appendChild(value);
  const caption = el("text", { x: CX, y: CY + 2, "text-anchor": "middle", fill: "#9c9c9c", "font-size": 11 });
  svg.appendChild(caption);

  return {
    update(v, captionText) {
      const p = polar(angleFor(v), R - 12);
      needle.setAttribute("x2", p.x.toFixed(1));
      needle.setAttribute("y2", p.y.toFixed(1));
      value.textContent = `${Math.round(v).toLocaleString()} ${unit}`.trim();
      caption.textContent = captionText || "";
    },
  };
}
