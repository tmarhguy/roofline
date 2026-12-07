"use strict";

const SVG_NS = "http://www.w3.org/2000/svg";
const W = 640;
const H = 400;
const PAD = { l: 64, r: 28, t: 28, b: 56 };

function prefersReducedMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function el(tag, attrs, text) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  return node;
}

function fmt(v) {
  if (!Number.isFinite(v)) return String(v);
  if (v >= 1000 || (v > 0 && v < 0.01)) return v.toExponential(1);
  return Number(v.toPrecision(3)).toString();
}

function drawChart(peak, bw, ai, attainable, ridge) {
  const svg = document.getElementById("chart");
  svg.replaceChildren();

  const xMin = Math.min(ai, ridge) / 10;
  const xMax = Math.max(ai, ridge) * 10;
  const yMax = peak * 4;
  const yMin = Math.min(attainable, (bw * xMin) / 1000) / 4;

  const lx0 = Math.log10(xMin);
  const lx1 = Math.log10(xMax);
  const ly0 = Math.log10(yMin);
  const ly1 = Math.log10(yMax);
  const sx = (x) => PAD.l + ((Math.log10(x) - lx0) / (lx1 - lx0)) * (W - PAD.l - PAD.r);
  const sy = (y) => H - PAD.b - ((Math.log10(y) - ly0) / (ly1 - ly0)) * (H - PAD.t - PAD.b);

  for (let e = Math.ceil(lx0); e <= Math.floor(lx1); e++) {
    const x = sx(10 ** e);
    svg.append(el("line", { class: "grid", x1: x, x2: x, y1: PAD.t, y2: H - PAD.b }));
    svg.append(
      el("text", { class: "tick", x, y: H - PAD.b + 16, "text-anchor": "middle" }, fmt(10 ** e)),
    );
  }
  for (let e = Math.ceil(ly0); e <= Math.floor(ly1); e++) {
    const y = sy(10 ** e);
    svg.append(el("line", { class: "grid", x1: PAD.l, x2: W - PAD.r, y1: y, y2: y }));
    svg.append(
      el("text", { class: "tick", x: PAD.l - 8, y: y + 4, "text-anchor": "end" }, fmt(10 ** e)),
    );
  }

  const ridgeX = sx(ridge);
  const plotBottom = H - PAD.b;
  const plotTop = PAD.t;
  const left = PAD.l;
  const right = W - PAD.r;

  svg.append(el("line", { class: "axis", x1: left, x2: left, y1: plotTop, y2: plotBottom }));
  svg.append(el("line", { class: "axis", x1: left, x2: right, y1: plotBottom, y2: plotBottom }));
  svg.append(
    el(
      "text",
      { class: "tick", x: (W + PAD.l) / 2, y: H - 12, "text-anchor": "middle" },
      "Arithmetic intensity (FLOP/byte, log)",
    ),
  );
  svg.append(
    el(
      "text",
      {
        class: "tick",
        x: 16,
        y: H / 2,
        "text-anchor": "middle",
        transform: `rotate(-90 16 ${H / 2})`,
      },
      "Attainable TFLOPS (log)",
    ),
  );

  svg.append(
    el("line", {
      class: "ridge-line",
      x1: ridgeX,
      x2: ridgeX,
      y1: plotTop,
      y2: plotBottom,
    }),
  );
  svg.append(
    el(
      "text",
      {
        class: "ridge-label",
        x: ridgeX + 6,
        y: plotTop + 12,
        "text-anchor": "start",
      },
      `ridge ${fmt(ridge)}`,
    ),
  );

  const roofPts = [
    [xMin, (bw * xMin) / 1000],
    [ridge, peak],
    [xMax, peak],
  ]
    .map(([x, y]) => `${sx(x)},${sy(y)}`)
    .join(" ");
  svg.append(el("polyline", { class: "roof", points: roofPts }));

  const cx = sx(ai);
  const cy = sy(attainable);
  svg.append(el("circle", { class: "point-halo", cx, cy, r: 14 }));
  const point = el("circle", { class: "point", cx, cy, r: 7 });
  svg.append(point);

  if (!prefersReducedMotion()) {
    point.classList.add("animate");
  }
}

function setReadout(data) {
  const readout = document.getElementById("readout");
  const bnMetric = document.getElementById("bottleneck-metric");

  document.getElementById("r-att").textContent = `${data.attainable_tflops.toFixed(2)} TFLOPS`;
  document.getElementById("r-bn").textContent = data.bottleneck;
  document.getElementById("r-util").textContent =
    `${data.compute_utilization_percent.toFixed(1)} %`;
  document.getElementById("r-ridge").textContent = `${fmt(data.ridge_point)} FLOP/B`;

  bnMetric.dataset.bottleneck = data.bottleneck;
  readout.dataset.state = "ready";
  // retrigger CSS animation
  readout.style.animation = "none";
  void readout.offsetWidth;
  readout.style.animation = "";
}

function clearReadoutVisual() {
  const readout = document.getElementById("readout");
  const bnMetric = document.getElementById("bottleneck-metric");
  readout.dataset.state = "idle";
  bnMetric.dataset.bottleneck = "";
}

function formatError(data) {
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((d) => {
        const field = Array.isArray(d.loc) ? d.loc[d.loc.length - 1] : "input";
        return `${field}: ${d.msg}`;
      })
      .join(" · ");
  }
  if (data.detail != null) return String(data.detail);
  return "Check that all values are positive finite numbers.";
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
      body: JSON.stringify({
        peak_tflops: peak,
        memory_bandwidth_gbps: bw,
        arithmetic_intensity: ai,
      }),
    });
  } catch (err) {
    clearReadoutVisual();
    errorBox.textContent = `Network error — ${err.message}`;
    errorBox.hidden = false;
    return;
  }

  const data = await res.json();
  if (!res.ok) {
    clearReadoutVisual();
    errorBox.textContent = `Invalid input — ${formatError(data)}`;
    errorBox.hidden = false;
    return;
  }

  setReadout(data);
  drawChart(peak, bw, ai, data.attainable_tflops, data.ridge_point);
}

document.getElementById("form").addEventListener("submit", run);
run();
