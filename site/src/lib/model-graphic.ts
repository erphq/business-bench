import { dateLabel, modelColor, percent, type Row } from "./model-comparison";

const ink = "#142338", muted = "#536477", violet = "#7845e6";
const escape = (s: string) => s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const text = (x: number, y: number, value: string, size = 17, color = ink, align = "start", weight = 400, serif = false) =>
  `<text x="${x}" y="${y}" text-anchor="${align}" font-family="${serif ? "Georgia, serif" : "Arial, sans-serif"}" font-weight="${weight}" font-size="${size}" fill="${color}">${escape(value)}</text>`;
const line = (x: number, y: number, x2: number, y2: number, dashed = false) =>
  `<path d="M${x} ${y} L${x2} ${y2}" stroke="${dashed ? "#c7d2df" : "#b3bfcd"}" ${dashed ? 'stroke-dasharray="3 5"' : ""}/>`;
const dot = (x: number, y: number, color: string) => `<circle cx="${x}" cy="${y}" r="9" fill="${color}" stroke="white" stroke-width="2"/>`;

// Only join non-dominated points. A single best result has no line segment.
export function frontier(rows: Row[]) {
  const sorted = rows.filter(r => r.cost !== null && r.cost > 0).sort((a, b) => a.cost! - b.cost! || b.rate - a.rate);
  const best: Row[] = [];
  for (const r of sorted) if (!best.length || r.rate > best[best.length - 1].rate) best.push(r);
  return best;
}

export function modelGraphic(rows: Row[], tasks: number, focus = "", label = "All file tasks") {
  const priced = rows.filter(r => r.cost !== null && r.cost > 0).sort((a, b) => a.cost! - b.cost!);
  const missing = rows.filter(r => r.cost === null || r.cost === 0);
  const w = Math.max(1060, 114 + 186 * rows.length), left = 86, right = w - 40;
  // The first 556.5 units are also the 1200 × 630 social preview at the standard width.
  const step = (right - left) / rows.length, baseline = 430, barHeight = 234;
  const h = 1020 + Math.max(0, missing.length - 3) * 70;
  const color = (r: Row) => focus ? (focus === r.model ? ink : "#c5d3e7") : modelColor(r.model);
  const bestRate = Math.max(...rows.map(r => r.rate));
  const leaders = rows.filter(r => r.rate === bestRate).length;
  const details = [
    tasks + (label.startsWith("ERP") ? " ERP workflows" : " file tasks"),
    rows.reduce((n, r) => n + r.attempts, 0).toLocaleString("en-US") + " attempts",
    leaders > 1 ? `${leaders} setups tied for first` : "A pass meets every required check",
  ].join("  ·  ");
  const parts = [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><rect width="100%" height="100%" fill="white"/>`,
    '<rect x="38" y="31" width="40" height="40" rx="8" fill="#142338"/><path d="M48 62v-10h5v10zm15 0V40h5v22z" fill="white"/><path d="M55.5 62V46h5v16z" fill="#74abff"/>',
    text(91, 62, "Business Bench", 35, ink, "start", 400, true),
    text(right, 58, "businessbench.org", 19, muted, "end"),
    line(40, 90, right, 90),
    text(40, 132, label + "  ·  Pass rate by model and agent", 34, ink, "start", 400, true),
    text(40, 163, details, 18, muted),
  ];
  if (tasks < 10) parts.push(text(right, 163, "Small sample", 18, "#944512", "end", 700));
  for (let n = 0; n <= 100; n += 25) {
    const y = baseline - n * barHeight / 100;
    parts.push(text(left - 12, y + 6, n + "%", 16, muted, "end"), line(left, y, right, y, n > 0));
  }
  rows.forEach((r, i) => {
    const x = left + step * (i + 0.5), height = barHeight * r.rate, y = baseline - height;
    const fill = color(r), fg = focus && r.model !== focus ? ink : "white";
    // Move labels outside short bars. Zero passes must leave the baseline empty.
    const outside = height < 82, labelTop = outside ? y - 80 : y;
    const radius = Math.min(7, height);
    if (height > 0) parts.push(
      `<path d="M${x - 66} ${baseline}V${y + radius}q0 -${radius} ${radius} -${radius}h${132 - radius * 2}q${radius} 0 ${radius} ${radius}V${baseline}Z" fill="${fill}"/>`
    );
    if (outside) parts.push(`<rect x="${x - 64}" y="${labelTop + 12}" width="128" height="60" fill="white"/>`);
    parts.push(
      text(x, labelTop + 42, percent(r.rate), 30, outside ? ink : fg, "middle", 700),
      text(x, (outside ? y : baseline) - 15, r.passed + " / " + r.attempts, 17, outside ? muted : fg, "middle"),
      text(x, 459, r.model, 16, ink, "middle", 700),
      text(x, 483, r.agent + " · " + dateLabel(r.date), 16, muted, "middle"),
      text(x, 519, r.seconds === null ? "Time unavailable" : r.seconds.toFixed(1) + " s median", 17, ink, "middle"),
    );
    if (focus === r.model) parts.push(`<path d="M${x + (outside ? 97 : 81)} ${outside ? y - 37 : y + 8}q-10 -40 -42 -15m3 -13 -4 14 15 1" stroke="${violet}" stroke-linecap="round" stroke-linejoin="round" stroke-width="5" fill="none"/>`);
  });
  parts.push(line(40, 557, right, 557),
    text(40, 600, "Pass rate vs. estimated cost", 34, ink, "start", 400, true),
    text(40, 630, "The upper left shows higher pass rates at lower cost per attempt.", 18, muted));

  const top = 665, bottom = h - 126, end = missing.length ? right - 345 : right;
  if (priced.length) {
    const costs = priced.map(r => Math.log2(r.cost!));
    const lo = Math.floor(Math.min(...costs) - 0.5), hi = Math.ceil(Math.max(...costs) + 0.5);
    const base = 0.01 * 2 ** Math.floor(lo - Math.log2(0.01));
    const steps = Math.ceil(hi - Math.log2(base));
    const x = (cost: number) => left + (end - left) * Math.log2(cost / base) / steps;
    // Round the endpoints to keep the four intervals in whole percentage points.
    const rates = priced.map(r => r.rate * 100);
    const max = Math.max(8, Math.min(100, Math.ceil((Math.max(...rates) + 1) / 4) * 4));
    const min = Math.max(0, Math.min(max - 8, Math.floor((Math.min(...rates) - 1) / 4) * 4));
    const y = (rate: number) => bottom - (bottom - top) * (100 * rate - min) / (max - min);
    parts.push(`<rect x="${left}" y="${top}" width="${(end - left)/2}" height="${(bottom - top)/2}" fill="#e3f7ed"/>`);
    for (let j = 0; j <= 4; j++) {
      const tick = min + j * (max - min) / 4, py = y(tick / 100);
      parts.push(line(left, py, end, py, j > 0), text(left - 12, py + 5, tick + "%", 16, muted, "end"));
    }
    for (let j = 0; j <= steps; j += Math.ceil(steps / 7)) {
      const price = base * 2 ** j, px = x(price);
      parts.push(line(px, bottom, px, bottom + 6), text(px, bottom + 27, "$" + Number(price.toFixed(5)), 16, muted, "middle"));
    }
    parts.push(text((left + end)/2, bottom + 59, "Mean cost per attempt (USD, log scale)", 17, ink, "middle"));
    const best = frontier(priced);
    if (best.length > 1) parts.push(text(right, 630, "Dotted line · Pareto frontier", 16, muted, "end"), `<polyline points="${best.map(r => x(r.cost!) + "," + y(r.rate)).join(" ")}" stroke="${muted}" stroke-width="3" stroke-dasharray="3 6" fill="none"/>`);
    priced.forEach((r, i) => {
      // Reserve opposite halves for the two priced configurations, even for equal costs.
      const px = x(r.cost!), py = y(r.rate), nearLeft = priced.length === 2 ? i === 0 : px < (left + end)/2;
      const align = "middle", middle = (left + end)/2;
      const labelX = nearLeft ? Math.min(middle-135, Math.max(left+130, px)) : Math.max(middle+135, Math.min(end-130, px));
      const above = py > bottom - 55 || (best.length > 1 && nearLeft && py > top + 50);
      const labelY = above ? py - 42 : py + 35;
      // Keep grid lines and the frontier out of the two-line labels without erasing the quadrant.
      const lx = Math.round(labelX) - 131, ly = Math.round(labelY) - 23;
      parts.push(`<rect x="${lx}" y="${ly}" width="262" height="48" fill="white"/>`);
      if (lx < middle && ly < (top + bottom) / 2)
        parts.push(`<rect x="${lx}" y="${ly}" width="${Math.min(262, middle - lx)}" height="${Math.min(48, (top + bottom)/2 - ly)}" fill="#e3f7ed"/>`);
      parts.push(dot(px, py, color(r)),
        text(labelX, labelY - 4, r.model + " · " + r.agent, 17, ink, align, 700),
        text(labelX, labelY + 19, "$" + r.cost!.toFixed(4) + "  ·  " + percent(r.rate) + " · " + dateLabel(r.date), 16, muted, align));
    });
  } else parts.push(text(left, top + 30, "No published cost estimates", 20));
  if (missing.length) {
    const x = end + 56;
    parts.push(line(x - 32, top - 8, x - 32, bottom + 50),
      text(x, top + 10, "Cost unavailable", 20, ink, "start", 700));
    missing.forEach((r, i) => {
      const y = top + 57 + i * 70;
      parts.push(dot(x + 8, y - 6, color(r)), text(x + 28, y, r.model, 16, ink, "start", 700),
        text(right, y, percent(r.rate), 17, ink, "end", 700),
        text(x + 28, y + 23, r.agent + " · " + dateLabel(r.date), 16, muted));
    });
  }
  parts.push(line(40, h - 48, right, h - 48),
    text(40, h - 18, "Costs use recorded token usage and API list prices. Actual charges may differ.", 16, muted),
    text(right, h - 18, "ERP.AI Research", 16, ink, "end", 700), "</svg>");
  return parts.join("\n");
}
