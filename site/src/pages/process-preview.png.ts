import sharp from "sharp";
import { astraId, checked } from "@/lib/pricing";
import { basket, processCost, processRates } from "@/lib/process-costs";

const sample = [
  astraId,
  "anthropic/claude-fable-5.2",
  "google/gemini-4-neon",
  "moonshotai/kimi-k3.1-pro",
  "qwen/qwen4-35b-a3b",
];
const ink = "#142338", muted = "#536477", accent = "#6341c9";
const text = (x: number, y: number, s: string, size: number, fill = ink, bold = false, end = false, serif = false) =>
  `<text x="${x}" y="${y}" fill="${fill}" font-family="${serif ? "Georgia" : "Arial"}" font-size="${size}" font-weight="${bold ? 700 : 400}" text-anchor="${end ? "end" : "start"}">${s.replaceAll("&","&amp;").replaceAll("<","&lt;")}</text>`;

export async function GET() {
  const rows = sample.map(model => {
    const rate = processRates.find(r => r.model === model && !r.discount && !r.offPeak);
    if (!rate) throw new Error("Review the process chart sample for " + model);
    return {
      name: rate.name,
      cost: processCost(rate, basket),
      uncached: processCost({ ...rate, cached:rate.input }, basket),
    };
  });
  const max = Math.max(...rows.map(row => row.cost));
  const cached = (100 * basket.cached / (basket.input + basket.cached)).toFixed(1);
  const date = new Date(checked).toLocaleDateString("en-GB", {day:"numeric",month:"short",year:"numeric",timeZone:"UTC"});
  const usd = new Intl.NumberFormat("en-US", {style:"currency",currency:"USD"});
  const parts = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630"><rect width="1200" height="630" fill="white"/>',
    '<rect x="46" y="35" width="40" height="40" rx="8" fill="#142338"/><path d="M56 66v-10h5v10zm15 0V44h5v22z" fill="white"/><path d="M63.5 66V50h5v16z" fill="#74abff"/>',
    text(100, 67, "Business Bench", 34, ink, false, false, true),
    text(1154, 63, "businessbench.org", 23, muted, false, true),
    text(46, 145, "AI costs per 100 business task attempts", 54, ink, false, false, true),
    text(46, 189, `Estimates in USD using the same historical token counts from ${basket.tasks} tasks for every model.`, 25, muted),
    text(46, 248, "Model", 22, muted),
    text(355, 248, `${cached}% of input tokens cached`, 22, muted),
    text(1154, 248, "No caching", 22, muted, false, true),
    '<rect x="30" y="264" width="1140" height="58" rx="8" fill="#f2efff"/>',
  ];
  rows.forEach((row, i) => {
    const y = 293 + i * 59;
    parts.push(
      text(46, y + 9, row.name, 25, i ? ink : accent, true),
      `<rect x="355" y="${y-13}" width="425" height="26" rx="4" fill="#e8edf5"/>`,
      `<rect x="355" y="${y-13}" width="${425*row.cost/max}" height="26" rx="4" fill="${i ? "#899bb7" : accent}"/>`,
      text(905, y + 9, usd.format(row.cost), 27, i ? ink : accent, true, true),
      text(1154, y + 9, usd.format(row.uncached), 26, i ? muted : accent, false, true),
    );
  });
  parts.push('<path d="M46 562H1154" stroke="#ced5df"/>',
    text(46, 601, "OpenRouter rates  ·  " + date, 21, muted),
    text(1154, 601, "Historical usage from Business Bench  ·  No new model runs", 21, muted, false, true), "</svg>");
  const png = await sharp(Buffer.from(parts.join("")), { density:144 }).resize(1200, 630).png().toBuffer();
  return new Response(new Uint8Array(png), { headers: { "Content-Type":"image/png" } });
}
