"use strict";

const SVG_NS = "http://www.w3.org/2000/svg";
const W = 640, H = 400, PAD = { l: 60, r: 20, t: 20, b: 50 };

function el(tag, attrs, text) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  return node;
}

function fmt(v) {
  if (v >= 1000 || v < 0.01) return v.toExponential(1);
  return Number(v.toPrecision(3)).toString();
}

function drawChart(peak, bw, ai, attainable) {
  const svg = document.getElementById("chart");
  svg.replaceChildren();

  const ridge = (1000 * peak) / bw;
  const xMin = Math.min(ai, ridge) / 10;
  const xMax = Math.max(ai, ridge) * 10;
  const yMax = peak * 4;
  const yMin = Math.min(attainable, (bw * xMin) / 1000) / 4;

  const lx0 = Math.log10(xMin), lx1 = Math.log10(xMax);
  const ly0 = Math.log10(yMin), ly1 = Math.log10(yMax);
  const sx = (x) => PAD.l + ((Math.log10(x) - lx0) / (lx1 - lx0)) * (W - PAD.l - PAD.r);
  const sy = (y) => H - PAD.b - ((Math.log10(y) - ly0) / (ly1 - ly0)) * (H - PAD.t - PAD.b);

  for (let e = Math.ceil(lx0); e <= Math.floor(lx1); e++) {
    const x = sx(10 ** e);
    svg.append(el("line", { class: "grid", x1: x, x2: x, y1: PAD.t, y2: H - PAD.b }));
    svg.append(el("text", { class: "tick", x, y: H - PAD.b + 16, "text-anchor": "middle" }, fmt(10 ** e)));
  }
  for (let e = Math.ceil(ly0); e <= Math.floor(ly1); e++) {
    const y = sy(10 ** e);
    svg.append(el("line", { class: "grid", x1: PAD.l, x2: W - PAD.r, y1: y, y2: y }));
    svg.append(el("text", { class: "tick", x: PAD.l - 6, y: y + 4, "text-anchor": "end" }, fmt(10 ** e)));
  }

  svg.append(el("line", { class: "axis", x1: PAD.l, x2: PAD.l, y1: PAD.t, y2: H - PAD.b }));
  svg.append(el("line", { class: "axis", x1: PAD.l, x2: W - PAD.r, y1: H - PAD.b, y2: H - PAD.b }));
  svg.append(el("text", { class: "tick", x: (W + PAD.l) / 2, y: H - 10, "text-anchor": "middle" },
    "Arithmetic intensity (FLOP/byte, log)"));
  svg.append(el("text", { class: "tick", x: 14, y: H / 2, "text-anchor": "middle",
    transform: `rotate(-90 14 ${H / 2})` }, "TFLOPS (log)"));

  const roof = [
    [xMin, (bw * xMin) / 1000],
    [ridge, peak],
    [xMax, peak],
  ].map(([x, y]) => `${sx(x)},${sy(y)}`).join(" ");
  svg.append(el("polyline", { class: "roof", points: roof }));

  svg.append(el("circle", { class: "point", cx: sx(ai), cy: sy(attainable), r: 7 }));
}

async function run(event) {
  if (event) event.preventDefault();
  const errorBox = document.getElementById("error");
  errorBox.hidden = true;

  const peak = parseFloat(document.getElementById("peak").value);
  const bw = parseFloat(document.getElementById("bw").value);
  const ai = parseFloat(document.getElementById("ai").value);

  let res;
  try {
    res = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ peak_tflops: peak, memory_bandwidth_gbps: bw, arithmetic_intensity: ai }),
    });
  } catch (err) {
    errorBox.textContent = "Network error: " + err.message;
    errorBox.hidden = false;
    return;
  }

  const data = await res.json();
  if (!res.ok) {
    const details = Array.isArray(data.detail)
      ? data.detail.map((d) => `${d.loc[d.loc.length - 1]}: ${d.msg}`).join("; ")
      : String(data.detail);
    errorBox.textContent = "Invalid input. " + details;
    errorBox.hidden = false;
    return;
  }

  document.getElementById("r-att").textContent = data.attainable_tflops.toFixed(2) + " TFLOPS";
  document.getElementById("r-bn").textContent = data.bottleneck;
  document.getElementById("r-util").textContent = data.compute_utilization_percent.toFixed(1) + " %";
  document.getElementById("r-ridge").textContent = fmt(data.ridge_point) + " FLOP/B";
  drawChart(peak, bw, ai, data.attainable_tflops);
}

document.getElementById("form").addEventListener("submit", run);
run();
